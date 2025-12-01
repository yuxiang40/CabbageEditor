"""
图像服务跨 Session 并发测试

测试不同 Session 之间的并发隔离性。
"""

import json
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List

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
    generate_session_ids,
    patch_image_service,
)


class TestImageConcurrencyCrossSession:
    """跨 Session 并发测试

    验证不同 Session 之间的并发隔离性。
    """

    @pytest.mark.concurrent
    @pytest.mark.image
    def test_cross_session_parallel(self):
        """测试跨 Session 并行请求

        不同 Session 的请求应该独立并行，互不影响。
        """
        session_ids = generate_session_ids(5, prefix="cross_session")
        mock_config = MockConfigFactory.create_ai_config(max_concurrent_requests=2)
        mock_client = MockClientFactory.create_image_client(delay=0.1)

        results_by_session: Dict[str, List] = {sid: [] for sid in session_ids}
        metrics = ConcurrencyMetrics()

        def make_request(session_id: str, idx: int) -> Dict[str, Any]:
            start = metrics.record_start()
            try:
                payload = create_image_payload(
                    session_id=session_id,
                    prompt=f"Cross session test {idx}",
                )
                response_str = handle_image_generation(payload)
                response = json.loads(response_str)
                metrics.record_success(start)
                return {"session_id": session_id, "response": response}
            except Exception as e:
                metrics.record_failure(start, e)
                return {"session_id": session_id, "error": str(e)}

        with patch_image_service(mock_client, mock_config):
            with ThreadPoolExecutor(max_workers=20) as executor:
                futures = []
                for session_id in session_ids:
                    for i in range(3):  # 每个 session 3 个请求
                        future = executor.submit(make_request, session_id, i)
                        futures.append(future)

                for future in as_completed(futures):
                    result = future.result()
                    sid = result["session_id"]
                    results_by_session[sid].append(result)

        # 验证：每个 session 的请求都应成功
        for sid, results in results_by_session.items():
            successful = [
                r for r in results if r.get("response", {}).get("error_code") == 0
            ]
            assert (
                len(successful) == 3
            ), f"Session {sid} 应该有 3 个成功请求，实际 {len(successful)}"

        # 验证：峰值并发应该较高（因为跨 session 并行）
        assert metrics.peak_concurrent >= len(
            session_ids
        ), f"峰值并发 {metrics.peak_concurrent} 过低，应至少 {len(session_ids)}"

        print(f"\n跨 Session 并发统计:\n{metrics}")

    @pytest.mark.concurrent
    @pytest.mark.image
    def test_session_isolation(self):
        """测试 Session 隔离性

        一个 Session 的并发限制不应影响其他 Session。
        """
        max_concurrent = 1  # 每个 session 只允许 1 个并发

        manager = SessionConcurrencyManager(
            max_concurrent_requests=max_concurrent,
            session_ttl_seconds=3600,
        )

        session_a = "session_isolation_a"
        session_b = "session_isolation_b"

        results = {"a": [], "b": []}

        def task_for_session(session_id: str, key: str, hold_time: float = 0.5):
            acquired, sem = manager.acquire(session_id, timeout=0.1)
            if not acquired:
                results[key].append({"status": "rejected"})
                return

            try:
                time.sleep(hold_time)
                results[key].append({"status": "success"})
            finally:
                manager.release(sem)

        with ThreadPoolExecutor(max_workers=10) as executor:
            # Session A 启动 5 个请求
            futures_a = [
                executor.submit(task_for_session, session_a, "a", 0.5) for _ in range(5)
            ]

            # Session B 同时启动 5 个请求
            futures_b = [
                executor.submit(task_for_session, session_b, "b", 0.5) for _ in range(5)
            ]

            # 等待完成
            for f in futures_a + futures_b:
                f.result()

        # 验证：两个 session 都应该有成功的请求
        # （虽然各自有并发限制，但相互独立）
        success_a = len([r for r in results["a"] if r["status"] == "success"])
        success_b = len([r for r in results["b"] if r["status"] == "success"])

        assert success_a >= 1, "Session A 应该有成功请求"
        assert success_b >= 1, "Session B 应该有成功请求"

        print(f"\nSession 隔离测试: A 成功={success_a}, B 成功={success_b}")

        manager.clear_all()


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short"])
