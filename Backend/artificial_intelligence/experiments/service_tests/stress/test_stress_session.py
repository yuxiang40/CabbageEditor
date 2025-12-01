"""
Session 压力测试

测试 Session 管理在高负载下的表现，包括：
- Session 创建速率
- 并发 Session 限制
- Session 清理
"""

import json
import sys
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from unittest.mock import patch

import pytest

sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../../.."))
)
sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
)

from Backend.artificial_intelligence.service.image import handle_image_generation
from Backend.artificial_intelligence.service.concurrency import SessionConcurrencyManager
from fixtures import (
    create_image_mock_config,
    create_variable_delay_client,
    create_mock_storage_adapter,
)


class TestSessionStress:
    """Session 压力测试"""

    @pytest.mark.stress
    @pytest.mark.slow
    def test_session_creation_rate(self):
        """Session 创建速率测试"""
        mock_config = create_image_mock_config()
        mock_client = create_variable_delay_client(base_delay=0.01)
        mock_storage = create_mock_storage_adapter()

        num_sessions = 500
        sessions_created = []

        start_time = time.time()

        def create_session(idx: int) -> str:
            session_id = f"rate_test_{uuid.uuid4().hex[:8]}"
            payload = {
                "session_id": session_id,
                "llm_content": [
                    {
                        "role": "user",
                        "interface_type": "image",
                        "part": [
                            {
                                "content_type": "text",
                                "content_text": f"Session test {idx}",
                            }
                        ],
                    }
                ],
            }
            handle_image_generation(payload)
            return session_id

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

            with ThreadPoolExecutor(max_workers=50) as executor:
                futures = [
                    executor.submit(create_session, i) for i in range(num_sessions)
                ]
                sessions_created = [f.result() for f in as_completed(futures)]

        total_duration = time.time() - start_time
        creation_rate = num_sessions / total_duration

        print("\nSession 创建速率测试:")
        print(f"  创建数量: {num_sessions}")
        print(f"  总耗时: {total_duration:.2f}s")
        print(f"  创建速率: {creation_rate:.1f} sessions/s")

        # 验证：唯一 session 数量
        unique_sessions = len(set(sessions_created))
        assert (
            unique_sessions == num_sessions
        ), f"唯一 session 数量 {unique_sessions} != {num_sessions}"

    @pytest.mark.stress
    @pytest.mark.slow
    def test_concurrent_session_limit(self):
        """并发 Session 限制测试"""
        max_concurrent = 5
        manager = SessionConcurrencyManager(
            max_concurrent_requests=max_concurrent,
            session_ttl_seconds=3600,
        )

        session_id = "limit_test"
        num_requests = 50

        successful = []
        rejected = []

        def try_acquire():
            acquired, sem = manager.acquire(session_id, timeout=0.1)
            if acquired:
                time.sleep(0.2)  # 持有一段时间
                manager.release(sem)
                return True
            return False

        with ThreadPoolExecutor(max_workers=num_requests) as executor:
            futures = [executor.submit(try_acquire) for _ in range(num_requests)]
            results = [f.result() for f in as_completed(futures)]

        successful = sum(results)
        rejected = num_requests - successful

        print("\n并发 Session 限制测试:")
        print(f"  限制: {max_concurrent}")
        print(f"  请求数: {num_requests}")
        print(f"  成功: {successful}")
        print(f"  拒绝: {rejected}")

        # 应该有部分被拒绝
        assert rejected > 0, "应该有请求被拒绝"

        manager.clear_all()

    @pytest.mark.stress
    def test_session_cleanup(self):
        """Session 清理测试"""
        # 创建短 TTL 的管理器
        manager = SessionConcurrencyManager(
            max_concurrent_requests=5,
            session_ttl_seconds=1,  # 1 秒过期
            cleanup_interval=1,
        )

        # 创建多个 session
        for i in range(10):
            manager.acquire(f"cleanup_test_{i}", timeout=0.1)

        initial_stats = manager.get_stats()
        print(f"\n清理前: {initial_stats}")

        # 等待过期
        time.sleep(2)

        # 触发清理（通过获取新的信号量）
        manager.acquire("trigger_cleanup", timeout=0.1)

        final_stats = manager.get_stats()
        print(f"清理后: {final_stats}")

        # 验证：应该清理了大部分 session
        assert (
            final_stats["active_sessions"] < initial_stats["active_sessions"]
        ), "应该清理了过期的 session"

        manager.clear_all()


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short", "-m", "stress"])
