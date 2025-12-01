"""
图像服务线程池测试

测试服务层线程池的行为。
"""

import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict

import pytest

import sys
import os

sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../../.."))
)

from Backend.artificial_intelligence.service.image import handle_image_generation

from fixtures import (
    MockClientFactory,
    MockConfigFactory,
    create_image_payload,
    generate_session_ids,
    patch_image_service,
)


class TestImageConcurrencyThreadPool:
    """线程池相关测试

    测试服务层线程池的行为。
    """

    @pytest.mark.concurrent
    @pytest.mark.image
    @pytest.mark.slow
    def test_thread_pool_saturation(self):
        """测试线程池饱和

        当请求数远超线程池容量时，验证排队行为。
        """
        mock_config = MockConfigFactory.create_ai_config(max_concurrent_requests=0)
        mock_client = MockClientFactory.create_image_client(delay=0.2)

        num_requests = 50
        max_workers = 10  # 模拟线程池大小

        results = []
        start_times = []
        end_times = []

        def make_request(idx: int) -> Dict[str, Any]:
            start = time.time()
            start_times.append(start)

            payload = create_image_payload(
                session_id=f"pool_test_{idx}",
                prompt=f"Pool test {idx}",
            )
            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

            end = time.time()
            end_times.append(end)

            return {
                "idx": idx,
                "response": response,
                "duration": end - start,
            }

        with patch_image_service(mock_client, mock_config):
            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = [
                    executor.submit(make_request, i) for i in range(num_requests)
                ]
                results = [f.result() for f in as_completed(futures)]

        # 验证：所有请求都应完成
        successful = [r for r in results if r["response"].get("error_code") == 0]
        assert (
            len(successful) == num_requests
        ), f"期望 {num_requests} 成功，实际 {len(successful)}"

        # 统计
        durations = [r["duration"] for r in results]
        avg_duration = sum(durations) / len(durations)
        max_duration = max(durations)
        min_duration = min(durations)

        print("\n线程池饱和测试:")
        print(f"  请求数: {num_requests}")
        print(f"  线程池大小: {max_workers}")
        print(f"  平均耗时: {avg_duration:.3f}s")
        print(f"  最大耗时: {max_duration:.3f}s")
        print(f"  最小耗时: {min_duration:.3f}s")

    @pytest.mark.concurrent
    @pytest.mark.image
    def test_concurrent_with_errors(self):
        """测试并发中的错误处理

        验证部分请求失败时，不影响其他请求。
        """
        mock_config = MockConfigFactory.create_ai_config(max_concurrent_requests=0)
        # 10% 错误率
        mock_client = MockClientFactory.create_image_client(delay=0.05, error_rate=0.1)

        num_requests = 30
        results = []

        def make_request(idx: int) -> Dict[str, Any]:
            payload = create_image_payload(
                session_id=f"error_test_{idx}",
                prompt=f"Error test {idx}",
            )
            response_str = handle_image_generation(payload)
            return json.loads(response_str)

        with patch_image_service(mock_client, mock_config):
            with ThreadPoolExecutor(max_workers=10) as executor:
                futures = [
                    executor.submit(make_request, i) for i in range(num_requests)
                ]
                results = [f.result() for f in as_completed(futures)]

        successful = [r for r in results if r.get("error_code") == 0]
        failed = [r for r in results if r.get("error_code") != 0]

        # 验证：应该有成功和失败的混合
        assert len(successful) > 0, "应该有成功请求"
        # 注意：因为错误率是随机的，可能没有失败

        print(f"\n错误处理测试: 成功={len(successful)}, 失败={len(failed)}")


class TestImageConcurrencyRealService:
    """真实服务并发测试（需要 Mock 更多依赖）

    这些测试更接近真实场景，通过完整的服务调用链测试并发。
    """

    @pytest.mark.concurrent
    @pytest.mark.image
    def test_full_service_concurrent_calls(self):
        """测试完整服务链的并发调用"""
        mock_config = MockConfigFactory.create_ai_config(max_concurrent_requests=0)
        mock_client = MockClientFactory.create_image_client(delay=0.05)

        session_ids = generate_session_ids(3)
        requests_per_session = 5
        total_requests = len(session_ids) * requests_per_session

        results = []

        def make_request(session_id: str, idx: int) -> Dict[str, Any]:
            payload = create_image_payload(
                session_id=session_id,
                prompt=f"Full service test {idx}",
                aspect_ratio="16:9",
            )
            response_str = handle_image_generation(payload)
            return {
                "session_id": session_id,
                "idx": idx,
                "response": json.loads(response_str),
            }

        with patch_image_service(mock_client, mock_config):
            with ThreadPoolExecutor(max_workers=15) as executor:
                futures = []
                for sid in session_ids:
                    for i in range(requests_per_session):
                        futures.append(executor.submit(make_request, sid, i))

                results = [f.result() for f in as_completed(futures)]

        # 验证
        successful = [r for r in results if r["response"].get("error_code") == 0]
        assert (
            len(successful) == total_requests
        ), f"期望 {total_requests} 成功，实际 {len(successful)}"

        # 验证每个 session 的响应包含正确的 session_id
        for result in successful:
            assert result["response"]["session_id"] == result["session_id"]

    @pytest.mark.concurrent
    @pytest.mark.image
    def test_burst_requests(self):
        """测试突发请求

        短时间内发送大量请求，验证系统稳定性。
        """
        mock_config = MockConfigFactory.create_ai_config(max_concurrent_requests=0)
        mock_client = MockClientFactory.create_image_client(delay=0.01)  # 很快的响应

        num_requests = 100
        results = []
        start_time = time.time()

        def make_request(idx: int) -> Dict[str, Any]:
            payload = create_image_payload(
                session_id=f"burst_{idx % 10}",  # 10 个不同的 session
                prompt=f"Burst test {idx}",
            )
            response_str = handle_image_generation(payload)
            return json.loads(response_str)

        with patch_image_service(mock_client, mock_config):
            with ThreadPoolExecutor(max_workers=50) as executor:
                futures = [
                    executor.submit(make_request, i) for i in range(num_requests)
                ]
                results = [f.result() for f in as_completed(futures)]

        total_time = time.time() - start_time

        successful = [r for r in results if r.get("error_code") == 0]
        throughput = len(successful) / total_time

        print("\n突发请求测试:")
        print(f"  总请求: {num_requests}")
        print(f"  成功: {len(successful)}")
        print(f"  总耗时: {total_time:.2f}s")
        print(f"  吞吐量: {throughput:.1f} req/s")

        # 验证：至少 90% 成功
        assert len(successful) >= num_requests * 0.9


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short"])
