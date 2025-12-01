"""
图像服务压力测试

测试图像服务在高负载下的表现，包括：
- 批量请求（50-100 并发）
- 持续负载测试
- 突发负载测试
- 错误恢复能力测试
"""

import json
import sys
import os
import time
from concurrent.futures import (
    ThreadPoolExecutor,
    as_completed,
    TimeoutError as FutureTimeout,
)
from typing import Optional, Tuple
from unittest.mock import patch

import pytest

sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../../.."))
)
sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
)

from Backend.artificial_intelligence.service.image import handle_image_generation
from fixtures import (
    StressTestResult,
    create_image_mock_config,
    create_variable_delay_client,
    create_mock_storage_adapter,
)


class TestImageStress:
    """图像服务压力测试"""

    @pytest.mark.stress
    @pytest.mark.slow
    @pytest.mark.image
    def test_batch_50_requests(self):
        """批量 50 个并发请求"""
        result = self._run_batch_test(
            num_requests=50,
            max_workers=50,
            test_name="batch_50_requests",
        )

        print(f"\n批量 50 请求测试结果:\n{result}")

        # 验证
        assert result.success_rate >= 0.95, f"成功率 {result.success_rate:.2%} 低于 95%"
        assert result.throughput > 0, "吞吐量应该大于 0"

    @pytest.mark.stress
    @pytest.mark.slow
    @pytest.mark.image
    def test_batch_100_requests(self):
        """批量 100 个并发请求"""
        result = self._run_batch_test(
            num_requests=100,
            max_workers=50,
            test_name="batch_100_requests",
        )

        print(f"\n批量 100 请求测试结果:\n{result}")

        assert result.success_rate >= 0.90, f"成功率 {result.success_rate:.2%} 低于 90%"

    @pytest.mark.stress
    @pytest.mark.slow
    @pytest.mark.image
    def test_sustained_load_30s(self):
        """持续负载测试（30秒）"""
        duration = 30  # 秒
        target_rps = 10  # 目标请求/秒

        result = self._run_sustained_load_test(
            duration=duration,
            target_rps=target_rps,
            test_name="sustained_load_30s",
        )

        print(f"\n持续负载测试结果:\n{result}")

        assert result.success_rate >= 0.90, f"成功率 {result.success_rate:.2%} 低于 90%"

    @pytest.mark.stress
    @pytest.mark.slow
    @pytest.mark.image
    def test_burst_load(self):
        """突发负载测试

        模拟突然涌入大量请求的场景。
        """
        mock_config = create_image_mock_config()
        mock_client = create_variable_delay_client(base_delay=0.02)
        mock_storage = create_mock_storage_adapter()

        num_requests = 200
        results = []
        errors = []
        latencies = []

        start_time = time.time()

        def make_request(idx: int) -> Tuple[bool, float, Optional[str]]:
            req_start = time.time()
            try:
                payload = {
                    "session_id": f"burst_{idx % 20}",  # 20 个 session
                    "llm_content": [
                        {
                            "role": "user",
                            "interface_type": "image",
                            "part": [
                                {
                                    "content_type": "text",
                                    "content_text": f"Burst test {idx}",
                                }
                            ],
                        }
                    ],
                }
                response_str = handle_image_generation(payload)
                response = json.loads(response_str)
                latency = time.time() - req_start

                if response.get("error_code") == 0:
                    return (True, latency, None)
                else:
                    return (False, latency, response.get("status_info"))
            except Exception as e:
                return (False, time.time() - req_start, str(e))

        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools._IMAGE_CLIENT_CACHE",
            mock_client,
        ), patch(
            "Backend.artificial_intelligence.tools.media.image_tools.get_storage_adapter",
            return_value=mock_storage,
        ), patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_get_config.return_value = mock_config

            with ThreadPoolExecutor(max_workers=100) as executor:
                futures = [
                    executor.submit(make_request, i) for i in range(num_requests)
                ]

                for future in as_completed(futures):
                    success, latency, error = future.result()
                    results.append(success)
                    latencies.append(latency)
                    if error:
                        errors.append(error)

        total_duration = time.time() - start_time

        result = StressTestResult(
            test_name="burst_load",
            total_requests=num_requests,
            successful_requests=sum(results),
            failed_requests=num_requests - sum(results),
            total_duration=total_duration,
            latencies=latencies,
            errors=[{"error": e} for e in errors[:10]],
        )

        print(f"\n突发负载测试结果:\n{result}")

        assert result.success_rate >= 0.85, f"成功率 {result.success_rate:.2%} 低于 85%"

    @pytest.mark.stress
    @pytest.mark.image
    def test_error_resilience(self):
        """错误恢复能力测试

        模拟部分请求失败的场景，验证系统不会因为部分错误而整体崩溃。

        注意：由于 handle_image_generation 是异步的（立即返回 file_id），
        需要通过 resolve_parts 等待任务完成并检查 _resolve_error 来判断真正的成功/失败。
        """
        from Backend.artificial_intelligence.tools.response_adapter import resolve_parts

        mock_config = create_image_mock_config()
        # 20% 错误率
        mock_client = create_variable_delay_client(base_delay=0.02, error_rate=0.2)
        mock_storage = create_mock_storage_adapter()

        num_requests = 100
        results = []

        def make_request(idx: int) -> bool:
            try:
                payload = {
                    "session_id": f"error_test_{idx}",
                    "llm_content": [
                        {
                            "role": "user",
                            "interface_type": "image",
                            "part": [
                                {
                                    "content_type": "text",
                                    "content_text": f"Error test {idx}",
                                }
                            ],
                        }
                    ],
                }
                response_str = handle_image_generation(payload)
                response = json.loads(response_str)

                # 首先检查同步阶段是否出错
                if response.get("error_code") != 0:
                    return False

                # 提取 parts 并等待异步任务完成
                llm_content = response.get("llm_content", [])
                if not llm_content:
                    return False

                parts = llm_content[0].get("part", [])
                if not parts:
                    return False

                # 解析 file_id，等待异步任务完成
                resolved_parts = resolve_parts(parts, timeout=30.0)

                # 检查是否有解析错误（表示异步任务失败）
                for part in resolved_parts:
                    if part.get("parameter", {}).get("_resolve_error"):
                        return False
                    # 检查 content_url 是否为空（也表示失败）
                    if not part.get("content_url"):
                        return False

                return True
            except Exception:
                return False

        # 需要同时 patch 单例缓存和存储适配器
        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools._IMAGE_CLIENT_CACHE",
            mock_client,
        ), patch(
            "Backend.artificial_intelligence.tools.media.image_tools.get_storage_adapter",
            return_value=mock_storage,
        ), patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_get_config.return_value = mock_config

            with ThreadPoolExecutor(max_workers=20) as executor:
                futures = [
                    executor.submit(make_request, i) for i in range(num_requests)
                ]
                results = [f.result() for f in as_completed(futures)]

        success_count = sum(results)
        success_rate = success_count / num_requests

        print(
            f"\n错误恢复测试: 成功={success_count}, 失败={num_requests - success_count}, 成功率={success_rate:.2%}"
        )

        # 成功率应该接近 80%（因为模拟了 20% 错误率）
        assert success_rate >= 0.6, f"成功率 {success_rate:.2%} 过低"
        assert (
            success_rate <= 0.95
        ), f"成功率 {success_rate:.2%} 异常高（错误模拟可能失效）"

    def _run_batch_test(
        self,
        num_requests: int,
        max_workers: int,
        test_name: str,
    ) -> StressTestResult:
        """执行批量测试"""
        mock_config = create_image_mock_config()
        mock_client = create_variable_delay_client(base_delay=0.03)
        mock_storage = create_mock_storage_adapter()

        results = []
        latencies = []
        errors = []

        start_time = time.time()

        def make_request(idx: int) -> Tuple[bool, float, Optional[str]]:
            req_start = time.time()
            try:
                payload = {
                    "session_id": f"batch_{idx}",
                    "llm_content": [
                        {
                            "role": "user",
                            "interface_type": "image",
                            "part": [
                                {
                                    "content_type": "text",
                                    "content_text": f"Batch test {idx}",
                                    "parameter": {"resolution": "1:1"},
                                }
                            ],
                        }
                    ],
                }
                response_str = handle_image_generation(payload)
                response = json.loads(response_str)
                latency = time.time() - req_start

                if response.get("error_code") == 0:
                    return (True, latency, None)
                else:
                    return (False, latency, response.get("status_info"))
            except Exception as e:
                return (False, time.time() - req_start, str(e))

        # Patch 单例缓存和存储适配器
        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools._IMAGE_CLIENT_CACHE",
            mock_client,
        ), patch(
            "Backend.artificial_intelligence.tools.media.image_tools.get_storage_adapter",
            return_value=mock_storage,
        ), patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_get_config.return_value = mock_config

            with ThreadPoolExecutor(max_workers=max_workers) as executor:
                futures = [
                    executor.submit(make_request, i) for i in range(num_requests)
                ]

                for future in as_completed(futures):
                    success, latency, error = future.result()
                    results.append(success)
                    latencies.append(latency)
                    if error:
                        errors.append({"error": error})

        total_duration = time.time() - start_time

        return StressTestResult(
            test_name=test_name,
            total_requests=num_requests,
            successful_requests=sum(results),
            failed_requests=num_requests - sum(results),
            total_duration=total_duration,
            latencies=latencies,
            errors=errors,
        )

    def _run_sustained_load_test(
        self,
        duration: float,
        target_rps: float,
        test_name: str,
    ) -> StressTestResult:
        """执行持续负载测试"""
        mock_config = create_image_mock_config()
        mock_client = create_variable_delay_client(base_delay=0.02)
        mock_storage = create_mock_storage_adapter()

        results = []
        latencies = []
        errors = []
        request_count = 0

        start_time = time.time()
        interval = 1.0 / target_rps  # 请求间隔

        def make_request(idx: int) -> Tuple[bool, float, Optional[str]]:
            req_start = time.time()
            try:
                payload = {
                    "session_id": f"sustained_{idx % 10}",
                    "llm_content": [
                        {
                            "role": "user",
                            "interface_type": "image",
                            "part": [
                                {
                                    "content_type": "text",
                                    "content_text": f"Sustained test {idx}",
                                }
                            ],
                        }
                    ],
                }
                response_str = handle_image_generation(payload)
                response = json.loads(response_str)
                latency = time.time() - req_start

                if response.get("error_code") == 0:
                    return (True, latency, None)
                else:
                    return (False, latency, response.get("status_info"))
            except Exception as e:
                return (False, time.time() - req_start, str(e))

        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools._IMAGE_CLIENT_CACHE",
            mock_client,
        ), patch(
            "Backend.artificial_intelligence.tools.media.image_tools.get_storage_adapter",
            return_value=mock_storage,
        ), patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_get_config.return_value = mock_config

            with ThreadPoolExecutor(max_workers=int(target_rps * 2)) as executor:
                futures = []

                while time.time() - start_time < duration:
                    future = executor.submit(make_request, request_count)
                    futures.append(future)
                    request_count += 1
                    time.sleep(interval)

                # 等待所有请求完成（最多等待 10 秒）
                for future in as_completed(futures, timeout=10):
                    try:
                        success, latency, error = future.result()
                        results.append(success)
                        latencies.append(latency)
                        if error:
                            errors.append({"error": error})
                    except FutureTimeout:
                        results.append(False)
                        errors.append({"error": "timeout"})

        total_duration = time.time() - start_time

        return StressTestResult(
            test_name=test_name,
            total_requests=request_count,
            successful_requests=sum(results),
            failed_requests=request_count - sum(results),
            total_duration=total_duration,
            latencies=latencies,
            errors=errors,
        )


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short", "-m", "stress"])
