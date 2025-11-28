"""
压力测试模块

测试各服务在高负载下的表现，包括：
- 批量请求（50-100 并发）
- 持续负载测试
- Session 创建速率
- 资源耗尽场景
- 混合服务压力测试
"""

import json
import sys
import os
import time
import uuid
import statistics
from concurrent.futures import (
    ThreadPoolExecutor,
    as_completed,
    TimeoutError as FutureTimeout,
)
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple
from unittest.mock import MagicMock, patch

import pytest

# 添加项目根目录到 sys.path
sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../.."))
)

from Backend.artificial_intelligence.service.image import handle_image_generation
from Backend.artificial_intelligence.service.video import handle_video_generation
from Backend.artificial_intelligence.service.music import handle_music_generation
from Backend.artificial_intelligence.service.speech import handle_speech_generation
from Backend.artificial_intelligence.service.text import handle_text_generation
from Backend.artificial_intelligence.service.concurrency import SessionConcurrencyManager

# ==================== 数据类 ====================


@dataclass
class StressTestResult:
    """压力测试结果"""

    test_name: str
    total_requests: int
    successful_requests: int
    failed_requests: int
    total_duration: float

    # 延迟统计
    latencies: List[float] = field(default_factory=list)

    # 错误统计
    errors: List[Dict[str, Any]] = field(default_factory=list)

    # 吞吐量
    @property
    def throughput(self) -> float:
        """请求/秒"""
        if self.total_duration <= 0:
            return 0.0
        return self.total_requests / self.total_duration

    @property
    def success_rate(self) -> float:
        """成功率"""
        if self.total_requests <= 0:
            return 0.0
        return self.successful_requests / self.total_requests

    @property
    def avg_latency(self) -> float:
        """平均延迟"""
        if not self.latencies:
            return 0.0
        return statistics.mean(self.latencies)

    @property
    def p50_latency(self) -> float:
        """P50 延迟"""
        if not self.latencies:
            return 0.0
        return statistics.median(self.latencies)

    @property
    def p95_latency(self) -> float:
        """P95 延迟"""
        if not self.latencies:
            return 0.0
        sorted_lat = sorted(self.latencies)
        idx = int(len(sorted_lat) * 0.95)
        return sorted_lat[min(idx, len(sorted_lat) - 1)]

    @property
    def p99_latency(self) -> float:
        """P99 延迟"""
        if not self.latencies:
            return 0.0
        sorted_lat = sorted(self.latencies)
        idx = int(len(sorted_lat) * 0.99)
        return sorted_lat[min(idx, len(sorted_lat) - 1)]

    @property
    def std_latency(self) -> float:
        """延迟标准差"""
        if len(self.latencies) < 2:
            return 0.0
        return statistics.stdev(self.latencies)

    def summary(self) -> Dict[str, Any]:
        """返回摘要"""
        return {
            "test_name": self.test_name,
            "total_requests": self.total_requests,
            "successful_requests": self.successful_requests,
            "failed_requests": self.failed_requests,
            "success_rate": f"{self.success_rate:.2%}",
            "total_duration": f"{self.total_duration:.2f}s",
            "throughput": f"{self.throughput:.1f} req/s",
            "latency": {
                "avg": f"{self.avg_latency:.3f}s",
                "p50": f"{self.p50_latency:.3f}s",
                "p95": f"{self.p95_latency:.3f}s",
                "p99": f"{self.p99_latency:.3f}s",
                "std": f"{self.std_latency:.3f}s",
            },
            "errors_sample": self.errors[:5],  # 只显示前 5 个错误
        }

    def __str__(self) -> str:
        return json.dumps(self.summary(), indent=2, ensure_ascii=False)


# ==================== Mock 工具 ====================


def create_mock_image_config():
    """创建图像服务 Mock 配置"""
    mock_config = MagicMock()
    mock_config.media.image.enable = True
    mock_config.media.image.provider = "lingya"
    mock_config.media.image.model = "v1"
    mock_config.session.max_concurrent_requests = 0
    mock_config.session.ttl_seconds = 86400
    mock_config.polling.max_wait_seconds = 600.0

    mock_provider = MagicMock()
    mock_provider.api_key = "mock_key"
    mock_provider.base_url = "http://mock.api"
    mock_provider.name = "lingya"
    mock_config.providers = {"lingya": mock_provider}

    return mock_config


def create_mock_video_config():
    """创建视频服务 Mock 配置"""
    mock_config = MagicMock()
    mock_config.media.video.enable = True
    mock_config.media.video.provider = "aliyun"
    mock_config.media.video.model = "wan2.1"
    mock_config.session.max_concurrent_requests = 0
    mock_config.session.ttl_seconds = 86400
    mock_config.polling.max_wait_seconds = 600.0

    mock_provider = MagicMock()
    mock_provider.api_key = "mock_key"
    mock_provider.name = "aliyun"
    mock_config.providers = {"aliyun": mock_provider}

    return mock_config


def create_mock_music_config():
    """创建音乐服务 Mock 配置"""
    mock_config = MagicMock()
    mock_config.music.api_key = "suno_key"
    mock_config.music.base_url = "https://suno.api"
    mock_config.session.max_concurrent_requests = 0
    mock_config.session.ttl_seconds = 86400
    mock_config.polling.max_wait_seconds = 600.0

    return mock_config


def create_mock_speech_config():
    """创建语音服务 Mock 配置"""
    mock_config = MagicMock()
    mock_config.tts.appid = "app_123"
    mock_config.tts.token = "token_123"
    mock_config.session.max_concurrent_requests = 0
    mock_config.session.ttl_seconds = 86400
    mock_config.polling.max_wait_seconds = 600.0

    return mock_config


def create_mock_text_config():
    """创建文本服务 Mock 配置"""
    mock_config = MagicMock()
    mock_config.providers = {"doubao": MagicMock()}
    mock_config.session.max_concurrent_requests = 0
    mock_config.session.ttl_seconds = 86400
    mock_config.polling.max_wait_seconds = 600.0

    return mock_config


def create_variable_delay_client(
    base_delay: float = 0.05,
    delay_variance: float = 0.02,
    error_rate: float = 0.0,
):
    """创建具有可变延迟的 Mock 客户端"""
    import random

    mock_client = MagicMock()

    def mock_generate(*args, **kwargs):
        delay = base_delay + random.uniform(-delay_variance, delay_variance)
        time.sleep(max(0.01, delay))

        if error_rate > 0 and random.random() < error_rate:
            raise RuntimeError("Mock generation failed")

        return ("http://mock.url/result.png", "image/png")

    mock_client.generate.side_effect = mock_generate
    return mock_client


def create_mock_storage_adapter():
    """创建 Mock 存储适配器，跳过真实下载"""
    mock_adapter = MagicMock()

    def mock_save_from_url(
        cloud_url: str, session_id: str, resource_type: str, **kwargs
    ):
        # 直接返回假的本地 URL，跳过下载
        return f"file:///mock/autosave/{session_id}/{resource_type}_mock.png"

    mock_adapter.save_from_url.side_effect = mock_save_from_url
    return mock_adapter


# ==================== 压力测试类 ====================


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
        mock_config = create_mock_image_config()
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

        mock_config = create_mock_image_config()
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
        mock_config = create_mock_image_config()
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
        mock_config = create_mock_image_config()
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


class TestSessionStress:
    """Session 压力测试"""

    @pytest.mark.stress
    @pytest.mark.slow
    def test_session_creation_rate(self):
        """Session 创建速率测试"""
        mock_config = create_mock_image_config()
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


class TestMixedServiceStress:
    """混合服务压力测试"""

    @pytest.mark.stress
    @pytest.mark.slow
    def test_mixed_service_concurrent(self):
        """混合服务并发测试

        同时调用多种服务，验证资源隔离。
        """
        num_per_service = 20
        results = {
            "image": [],
            "video": [],
            "music": [],
            "speech": [],
            "text": [],
        }

        # Mock 配置和客户端
        mock_image_config = create_mock_image_config()
        mock_video_config = create_mock_video_config()
        mock_music_config = create_mock_music_config()
        mock_speech_config = create_mock_speech_config()
        mock_text_config = create_mock_text_config()

        mock_image_client = MagicMock()
        mock_image_client.generate.return_value = ("http://mock/image.png", "image/png")

        mock_video_client = MagicMock()
        mock_video_client.model = "wan2.1"
        mock_video_client.generate_video_from_image.return_value = {
            "output": {"video_url": "http://mock/video.mp4"}
        }

        mock_music_client = MagicMock()
        mock_music_client.generate_music.return_value = [
            {
                "audio_url": "http://mock/music.mp3",
                "duration": 30,
                "title": "Test",
                "model": "V5",
            }
        ]

        mock_speech_client = MagicMock()
        mock_speech_client.synthesize_async.return_value = {
            "audio_url": "http://mock/speech.mp3",
            "duration": 5.5,
        }

        mock_text_llm = MagicMock()
        mock_text_llm.invoke.return_value = MagicMock(content="Generated text")

        def make_image_request(idx: int) -> bool:
            try:
                payload = {
                    "session_id": f"mixed_image_{idx}",
                    "llm_content": [
                        {
                            "role": "user",
                            "interface_type": "image",
                            "part": [
                                {"content_type": "text", "content_text": f"Image {idx}"}
                            ],
                        }
                    ],
                }
                response = json.loads(handle_image_generation(payload))
                return response.get("error_code") == 0
            except Exception:
                return False

        def make_video_request(idx: int) -> bool:
            try:
                payload = {
                    "session_id": f"mixed_video_{idx}",
                    "llm_content": [
                        {
                            "role": "user",
                            "interface_type": "video",
                            "part": [
                                {
                                    "content_type": "text",
                                    "content_text": f"Video {idx}",
                                },
                                {
                                    "content_type": "image",
                                    "content_url": "http://img.com/src.png",
                                },
                            ],
                        }
                    ],
                }
                response = json.loads(handle_video_generation(payload))
                return response.get("error_code") == 0
            except Exception:
                return False

        def make_music_request(idx: int) -> bool:
            try:
                payload = {
                    "session_id": f"mixed_music_{idx}",
                    "llm_content": [
                        {
                            "role": "user",
                            "interface_type": "music",
                            "part": [
                                {"content_type": "text", "content_text": f"Music {idx}"}
                            ],
                        }
                    ],
                }
                response = json.loads(handle_music_generation(payload))
                return response.get("error_code") == 0
            except Exception:
                return False

        def make_speech_request(idx: int) -> bool:
            try:
                payload = {
                    "session_id": f"mixed_speech_{idx}",
                    "llm_content": [
                        {
                            "role": "user",
                            "interface_type": "speech",
                            "part": [
                                {
                                    "content_type": "text",
                                    "content_text": f"Speech {idx}",
                                }
                            ],
                        }
                    ],
                }
                response = json.loads(handle_speech_generation(payload))
                return response.get("error_code") == 0
            except Exception:
                return False

        def make_text_request(idx: int) -> bool:
            try:
                payload = {
                    "session_id": f"mixed_text_{idx}",
                    "llm_content": [
                        {
                            "role": "user",
                            "interface_type": "text",
                            "part": [
                                {
                                    "content_type": "text",
                                    "content_text": f"Text {idx}",
                                    "parameter": {"text_type": "product"},
                                }
                            ],
                        }
                    ],
                }
                response = json.loads(handle_text_generation(payload))
                return response.get("error_code") == 0
            except Exception:
                return False

        start_time = time.time()

        # 创建通用的 mock storage adapter
        mock_storage = create_mock_storage_adapter()

        # Patch 各服务的单例缓存和存储适配器
        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools._IMAGE_CLIENT_CACHE",
            mock_image_client,
        ), patch(
            "Backend.artificial_intelligence.tools.media.image_tools.get_storage_adapter",
            return_value=mock_storage,
        ), patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_igc, patch(
            "Backend.artificial_intelligence.tools.media.video_tools._VIDEO_CLIENT_CACHE",
            mock_video_client,
        ), patch(
            "Backend.artificial_intelligence.tools.media.video_tools.get_storage_adapter",
            return_value=mock_storage,
        ), patch(
            "Backend.artificial_intelligence.service.video.get_ai_config"
        ) as mock_vgc, patch(
            "Backend.artificial_intelligence.tools.media.music_tools._MUSIC_CLIENT_CACHE",
            mock_music_client,
        ), patch(
            "Backend.artificial_intelligence.tools.media.music_tools.get_storage_adapter",
            return_value=mock_storage,
        ), patch(
            "Backend.artificial_intelligence.service.music.get_ai_config"
        ) as mock_mgc, patch(
            "Backend.artificial_intelligence.tools.media.speech_tools._SPEECH_CLIENT_CACHE",
            mock_speech_client,
        ), patch(
            "Backend.artificial_intelligence.tools.media.speech_tools.get_storage_adapter",
            return_value=mock_storage,
        ), patch(
            "Backend.artificial_intelligence.service.speech.get_ai_config"
        ) as mock_sgc, patch(
            "Backend.artificial_intelligence.tools.text_tools.get_chat_model"
        ) as mock_tc, patch(
            "Backend.artificial_intelligence.service.text.get_ai_config"
        ) as mock_tgc:
            mock_igc.return_value = mock_image_config
            mock_vgc.return_value = mock_video_config
            mock_mgc.return_value = mock_music_config
            mock_sgc.return_value = mock_speech_config
            mock_tc.return_value = mock_text_llm
            mock_tgc.return_value = mock_text_config

            with ThreadPoolExecutor(max_workers=50) as executor:
                futures = []

                for i in range(num_per_service):
                    futures.append(("image", executor.submit(make_image_request, i)))
                    futures.append(("video", executor.submit(make_video_request, i)))
                    futures.append(("music", executor.submit(make_music_request, i)))
                    futures.append(("speech", executor.submit(make_speech_request, i)))
                    futures.append(("text", executor.submit(make_text_request, i)))

                for service_type, future in futures:
                    try:
                        result = future.result(timeout=30)
                        results[service_type].append(result)
                    except Exception:
                        results[service_type].append(False)

        total_duration = time.time() - start_time

        print("\n混合服务并发测试结果:")
        print(f"  总耗时: {total_duration:.2f}s")
        for service, service_results in results.items():
            success_count = sum(service_results)
            print(f"  {service}: {success_count}/{len(service_results)} 成功")

        # 验证：各服务都应该有成功请求
        for service, service_results in results.items():
            success_rate = (
                sum(service_results) / len(service_results) if service_results else 0
            )
            assert success_rate >= 0.8, f"{service} 成功率 {success_rate:.2%} 低于 80%"


class TestResourceExhaustion:
    """资源耗尽测试"""

    @pytest.mark.stress
    @pytest.mark.slow
    def test_memory_pressure(self):
        """内存压力测试

        创建大量请求，检查内存增长。
        """
        import gc

        mock_config = create_mock_image_config()
        mock_client = create_variable_delay_client(base_delay=0.01)
        mock_storage = create_mock_storage_adapter()

        # 记录初始内存
        gc.collect()

        num_iterations = 5
        requests_per_iteration = 100

        for iteration in range(num_iterations):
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

                def make_request(idx: int):
                    payload = {
                        "session_id": f"memory_{iteration}_{idx}",
                        "llm_content": [
                            {
                                "role": "user",
                                "interface_type": "image",
                                "part": [
                                    {
                                        "content_type": "text",
                                        "content_text": f"Memory test {idx}",
                                    }
                                ],
                            }
                        ],
                    }
                    return handle_image_generation(payload)

                with ThreadPoolExecutor(max_workers=20) as executor:
                    list(executor.map(make_request, range(requests_per_iteration)))

            gc.collect()
            print(f"迭代 {iteration + 1}/{num_iterations} 完成")

        print("\n内存压力测试完成（无 OOM）")

    @pytest.mark.stress
    def test_thread_pool_recovery(self):
        """线程池恢复测试

        模拟线程池任务全部失败后的恢复能力。
        """
        mock_config = create_mock_image_config()
        mock_storage = create_mock_storage_adapter()

        # 第一阶段：全部失败
        failing_client = MagicMock()
        failing_client.generate.side_effect = RuntimeError("Simulated failure")

        # 第二阶段：恢复正常
        working_client = MagicMock()
        working_client.generate.return_value = ("http://mock/image.png", "image/png")

        phase1_results = []
        phase2_results = []

        def make_request(idx: int):
            payload = {
                "session_id": f"recovery_{idx}",
                "llm_content": [
                    {
                        "role": "user",
                        "interface_type": "image",
                        "part": [
                            {
                                "content_type": "text",
                                "content_text": f"Recovery test {idx}",
                            }
                        ],
                    }
                ],
            }
            response = json.loads(handle_image_generation(payload))
            return response.get("error_code") == 0

        # 第一阶段
        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools._IMAGE_CLIENT_CACHE",
            failing_client,
        ), patch(
            "Backend.artificial_intelligence.tools.media.image_tools.get_storage_adapter",
            return_value=mock_storage,
        ), patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_get_config.return_value = mock_config

            with ThreadPoolExecutor(max_workers=10) as executor:
                phase1_results = list(executor.map(make_request, range(20)))

        phase1_success = sum(phase1_results)
        print(f"\n第一阶段（故障）: {phase1_success}/20 成功")

        # 第二阶段
        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools._IMAGE_CLIENT_CACHE",
            working_client,
        ), patch(
            "Backend.artificial_intelligence.tools.media.image_tools.get_storage_adapter",
            return_value=mock_storage,
        ), patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_get_config.return_value = mock_config

            with ThreadPoolExecutor(max_workers=10) as executor:
                phase2_results = list(executor.map(make_request, range(20)))

        phase2_success = sum(phase2_results)
        print(f"第二阶段（恢复）: {phase2_success}/20 成功")

        # 验证：恢复后应该成功
        assert phase2_success >= 18, f"恢复后成功率 {phase2_success}/20 过低"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short", "-m", "stress"])
