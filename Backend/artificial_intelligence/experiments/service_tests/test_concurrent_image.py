"""
图像服务并发测试

测试图像生成服务的并发能力，包括：
- 同 Session 多请求竞争
- 跨 Session 并发
- 信号量超时
- 线程池耗尽
- 并发限流验证
"""

import json
import time
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List

import pytest

from conftest import (
    ConcurrencyMetrics,
    MockClientFactory,
    MockConfigFactory,
    create_image_payload,
    generate_session_ids,
    patch_image_service,
)

# 导入被测试的服务
import sys
import os

sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../.."))
)

from Backend.artificial_intelligence.service.image import handle_image_generation
from Backend.artificial_intelligence.service.concurrency import SessionConcurrencyManager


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


class TestConcurrencyManagerUnit:
    """SessionConcurrencyManager 单元测试"""

    @pytest.mark.concurrent
    def test_manager_basic_acquire_release(self, fresh_concurrency_manager):
        """测试基本的获取和释放"""
        manager = fresh_concurrency_manager(max_concurrent=3)

        session_id = "test_basic"

        # 获取 3 个信号量
        results = []
        for i in range(3):
            acquired, sem = manager.acquire(session_id, timeout=1.0)
            assert acquired, f"第 {i+1} 次获取应该成功"
            results.append(sem)

        # 第 4 个应该超时（如果 timeout 很短）
        acquired, _ = manager.acquire(session_id, timeout=0.1)
        assert not acquired, "超过并发限制应该超时"

        # 释放一个
        manager.release(results[0])

        # 现在应该能获取
        acquired, sem = manager.acquire(session_id, timeout=1.0)
        assert acquired, "释放后应该能获取"

        manager.clear_all()

    @pytest.mark.concurrent
    def test_manager_stats(self, fresh_concurrency_manager):
        """测试统计信息"""
        manager = fresh_concurrency_manager(max_concurrent=5)

        # 创建多个 session
        sessions = ["s1", "s2", "s3"]
        for sid in sessions:
            manager.acquire(sid, timeout=1.0)

        stats = manager.get_stats()
        assert stats["active_sessions"] == 3
        assert stats["max_concurrent_per_session"] == 5

        manager.clear_all()

    @pytest.mark.concurrent
    def test_manager_session_cleanup(self, fresh_concurrency_manager):
        """测试会话清理"""
        manager = fresh_concurrency_manager(max_concurrent=5)

        session_id = "cleanup_test"
        acquired, _ = manager.acquire(session_id, timeout=1.0)
        assert acquired

        # 清理
        manager.clear_session(session_id)

        stats = manager.get_stats()
        assert stats["active_sessions"] == 0

        manager.clear_all()

    @pytest.mark.concurrent
    def test_manager_no_limit_mode(self, fresh_concurrency_manager):
        """测试无限制模式"""
        manager = fresh_concurrency_manager(max_concurrent=0)  # 0 表示不限制

        session_id = "no_limit_test"

        # 大量获取都应该成功
        for i in range(100):
            acquired, sem = manager.acquire(session_id, timeout=0.01)
            assert acquired, f"无限制模式第 {i+1} 次获取应该成功"
            assert sem is None, "无限制模式不应返回信号量"

        manager.clear_all()


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short"])
