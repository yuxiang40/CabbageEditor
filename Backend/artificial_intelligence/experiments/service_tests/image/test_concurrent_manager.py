"""
SessionConcurrencyManager 单元测试

测试并发管理器的基本功能。
"""

import time
from concurrent.futures import ThreadPoolExecutor, as_completed

import pytest

import sys
import os

sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../../.."))
)

from Backend.artificial_intelligence.service.concurrency import SessionConcurrencyManager


class TestConcurrencyManagerUnit:
    """SessionConcurrencyManager 单元测试"""

    @pytest.mark.concurrent
    def test_manager_basic_acquire_release(self):
        """测试基本的获取和释放"""
        manager = SessionConcurrencyManager(
            max_concurrent_requests=3,
            session_ttl_seconds=3600,
        )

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
    def test_manager_stats(self):
        """测试统计信息"""
        manager = SessionConcurrencyManager(
            max_concurrent_requests=5,
            session_ttl_seconds=3600,
        )

        # 创建多个 session
        sessions = ["s1", "s2", "s3"]
        for sid in sessions:
            manager.acquire(sid, timeout=1.0)

        stats = manager.get_stats()
        assert stats["active_sessions"] == 3
        assert stats["max_concurrent_per_session"] == 5

        manager.clear_all()

    @pytest.mark.concurrent
    def test_manager_session_cleanup(self):
        """测试会话清理"""
        manager = SessionConcurrencyManager(
            max_concurrent_requests=5,
            session_ttl_seconds=3600,
        )

        session_id = "cleanup_test"
        acquired, _ = manager.acquire(session_id, timeout=1.0)
        assert acquired

        # 清理
        manager.clear_session(session_id)

        stats = manager.get_stats()
        assert stats["active_sessions"] == 0

        manager.clear_all()

    @pytest.mark.concurrent
    def test_manager_no_limit_mode(self):
        """测试无限制模式"""
        manager = SessionConcurrencyManager(
            max_concurrent_requests=0,
            session_ttl_seconds=3600,
        )

        session_id = "no_limit_test"

        # 大量获取都应该成功
        for i in range(100):
            acquired, sem = manager.acquire(session_id, timeout=0.01)
            assert acquired, f"无限制模式第 {i+1} 次获取应该成功"
            assert sem is None, "无限制模式不应返回信号量"

        manager.clear_all()

    @pytest.mark.concurrent
    def test_manager_concurrent_access(self):
        """测试并发访问"""
        max_concurrent = 5
        manager = SessionConcurrencyManager(
            max_concurrent_requests=max_concurrent,
            session_ttl_seconds=3600,
        )

        session_id = "concurrent_access_test"
        num_requests = 20
        results = []

        def try_acquire():
            acquired, sem = manager.acquire(session_id, timeout=0.5)
            if acquired:
                time.sleep(0.1)  # 持有一段时间
                manager.release(sem)
                return True
            return False

        with ThreadPoolExecutor(max_workers=num_requests) as executor:
            futures = [executor.submit(try_acquire) for _ in range(num_requests)]
            results = [f.result() for f in as_completed(futures)]

        successful = sum(results)
        print(f"\n并发访问测试: {successful}/{num_requests} 成功")

        # 应该有成功的请求
        assert successful > 0, "应该有成功的请求"

        manager.clear_all()

    @pytest.mark.concurrent
    def test_manager_multiple_sessions(self):
        """测试多个 session 独立管理"""
        manager = SessionConcurrencyManager(
            max_concurrent_requests=2,
            session_ttl_seconds=3600,
        )

        session_a = "multi_session_a"
        session_b = "multi_session_b"

        # Session A 获取 2 个
        a_sems = []
        for _ in range(2):
            acquired, sem = manager.acquire(session_a, timeout=1.0)
            assert acquired
            a_sems.append(sem)

        # Session A 第 3 个应该失败
        acquired, _ = manager.acquire(session_a, timeout=0.1)
        assert not acquired, "Session A 应该达到限制"

        # Session B 仍然可以获取
        acquired, sem_b = manager.acquire(session_b, timeout=1.0)
        assert acquired, "Session B 应该不受 Session A 影响"

        manager.clear_all()


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short"])
