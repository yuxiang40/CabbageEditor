"""
图像服务同 Session 并发测试

测试同一个 Session 下多个请求的并发控制行为。
"""

import json
import time
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict

import pytest

import sys
import os

sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../../.."))
)

from Backend.artificial_intelligence.service.image import handle_image_generation
from Backend.artificial_intelligence.service.concurrency import SessionConcurrencyManager

from fixtures import (
    ConcurrencyMetrics,
    MockClientFactory,
    MockConfigFactory,
    create_image_payload,
    patch_image_service,
)


class TestImageConcurrencySameSession:
    """同 Session 并发测试

    验证同一个 Session 下多个请求的并发控制行为。
    当 max_concurrent_requests > 0 时，应该限制同一 Session 的并发数。
    """

    @pytest.mark.concurrent
    @pytest.mark.image
    def test_same_session_sequential_requests(self):
        """测试同 Session 顺序请求（基准测试）"""
        session_id = f"test_seq_{uuid.uuid4().hex[:8]}"
        mock_config = MockConfigFactory.create_ai_config(max_concurrent_requests=0)
        mock_client = MockClientFactory.create_image_client(delay=0.05)

        results = []
        with patch_image_service(mock_client, mock_config):
            for i in range(5):
                payload = create_image_payload(
                    session_id=session_id,
                    prompt=f"Test image {i}",
                )
                response_str = handle_image_generation(payload)
                response = json.loads(response_str)
                results.append(response)

        # 验证所有请求都成功
        assert all(r["error_code"] == 0 for r in results)
        assert len(results) == 5

    @pytest.mark.concurrent
    @pytest.mark.image
    def test_same_session_concurrent_requests_no_limit(self):
        """测试同 Session 并发请求（无限制模式）

        当 max_concurrent_requests = 0 时，不限制并发，所有请求应该并行执行。
        """
        session_id = f"test_concurrent_nolimit_{uuid.uuid4().hex[:8]}"
        mock_config = MockConfigFactory.create_ai_config(max_concurrent_requests=0)
        mock_client = MockClientFactory.create_image_client(delay=0.1)

        num_requests = 10
        results = []
        metrics = ConcurrencyMetrics()

        def make_request(idx: int) -> Dict[str, Any]:
            start = metrics.record_start()
            try:
                payload = create_image_payload(
                    session_id=session_id,
                    prompt=f"Concurrent test {idx}",
                )
                response_str = handle_image_generation(payload)
                response = json.loads(response_str)
                metrics.record_success(start)
                return response
            except Exception as e:
                metrics.record_failure(start, e)
                return {"error_code": 1, "error": str(e)}

        with patch_image_service(mock_client, mock_config):
            with ThreadPoolExecutor(max_workers=num_requests) as executor:
                futures = [
                    executor.submit(make_request, i) for i in range(num_requests)
                ]
                results = [f.result() for f in as_completed(futures)]

        # 验证：所有请求都应成功
        successful = [r for r in results if r.get("error_code") == 0]
        assert (
            len(successful) == num_requests
        ), f"期望 {num_requests} 个成功，实际 {len(successful)}"

        # 验证：峰值并发应该接近请求数（因为无限制）
        assert (
            metrics.peak_concurrent >= num_requests // 2
        ), f"峰值并发 {metrics.peak_concurrent} 过低"

        print(f"\n无限制模式并发统计:\n{metrics}")

    @pytest.mark.concurrent
    @pytest.mark.image
    def test_same_session_concurrent_requests_with_limit(self):
        """测试同 Session 并发请求（有限制模式）

        当 max_concurrent_requests = 3 时，同一 Session 最多 3 个请求并行。
        """
        session_id = f"test_concurrent_limit_{uuid.uuid4().hex[:8]}"
        max_concurrent = 3

        # 创建独立的并发管理器
        manager = SessionConcurrencyManager(
            max_concurrent_requests=max_concurrent,
            session_ttl_seconds=3600,
        )

        MockConfigFactory.create_ai_config(
            max_concurrent_requests=max_concurrent
        )
        MockClientFactory.create_image_client(delay=0.2)

        num_requests = 10
        results = []
        concurrent_counter = {"current": 0, "peak": 0}
        counter_lock = threading.Lock()

        def make_request_with_limit(idx: int) -> Dict[str, Any]:
            # 使用自定义管理器获取信号量
            acquired, sem = manager.acquire(session_id, timeout=5.0)

            if not acquired:
                return {"error_code": 1, "error": "并发限制拒绝", "rejected": True}

            try:
                with counter_lock:
                    concurrent_counter["current"] += 1
                    if concurrent_counter["current"] > concurrent_counter["peak"]:
                        concurrent_counter["peak"] = concurrent_counter["current"]

                # 模拟请求处理
                time.sleep(0.2)

                with counter_lock:
                    concurrent_counter["current"] -= 1

                return {"error_code": 0, "idx": idx}
            finally:
                manager.release(sem)

        with ThreadPoolExecutor(max_workers=num_requests) as executor:
            futures = [
                executor.submit(make_request_with_limit, i) for i in range(num_requests)
            ]
            results = [f.result() for f in as_completed(futures)]

        # 验证：峰值并发不应超过限制
        assert (
            concurrent_counter["peak"] <= max_concurrent
        ), f"峰值并发 {concurrent_counter['peak']} 超过限制 {max_concurrent}"

        # 验证：所有请求最终都应完成（无论成功或被拒绝）
        assert len(results) == num_requests

        print(
            f"\n限制模式并发统计: 峰值={concurrent_counter['peak']}, 限制={max_concurrent}"
        )

        # 清理
        manager.clear_all()

    @pytest.mark.concurrent
    @pytest.mark.image
    def test_semaphore_timeout(self):
        """测试信号量超时

        当并发达到限制且超时时，后续请求应该超时失败。
        """
        session_id = f"test_timeout_{uuid.uuid4().hex[:8]}"
        max_concurrent = 2

        manager = SessionConcurrencyManager(
            max_concurrent_requests=max_concurrent,
            session_ttl_seconds=3600,
        )

        results = []
        timeout_count = {"count": 0}

        def long_running_task(idx: int, hold_time: float = 1.0) -> Dict[str, Any]:
            """长时间运行的任务"""
            acquired, sem = manager.acquire(session_id, timeout=0.3)  # 短超时

            if not acquired:
                timeout_count["count"] += 1
                return {"error_code": 1, "error": "timeout", "idx": idx}

            try:
                time.sleep(hold_time)  # 持有信号量
                return {"error_code": 0, "idx": idx}
            finally:
                manager.release(sem)

        # 启动比限制更多的并发请求
        num_requests = 6
        with ThreadPoolExecutor(max_workers=num_requests) as executor:
            futures = [
                executor.submit(long_running_task, i) for i in range(num_requests)
            ]
            results = [f.result() for f in as_completed(futures)]

        # 验证：应该有部分请求超时
        timeout_results = [r for r in results if r.get("error") == "timeout"]
        success_results = [r for r in results if r.get("error_code") == 0]

        assert len(timeout_results) > 0, "应该有请求超时"
        assert len(success_results) > 0, "应该有请求成功"

        print(f"\n超时测试: 成功={len(success_results)}, 超时={len(timeout_results)}")

        manager.clear_all()


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short"])
