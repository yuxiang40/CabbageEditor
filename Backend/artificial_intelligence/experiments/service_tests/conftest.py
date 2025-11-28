"""
并发测试基础设施

提供测试 fixtures、Mock 工厂和并发度量收集器。
"""

import os
import sys
import time
import json
import threading
import logging
from typing import Any, Callable, Dict, List, Optional
from dataclasses import dataclass, field
from concurrent.futures import ThreadPoolExecutor, as_completed
from unittest.mock import MagicMock, patch
from contextlib import contextmanager

import pytest

# 添加项目根目录到 sys.path
sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../.."))
)

from Backend.artificial_intelligence.config.ai_config import AIConfig
from Backend.artificial_intelligence.service.concurrency import (
    SessionConcurrencyManager,
    get_concurrency_manager,
)

# 配置日志
logging.basicConfig(
    level=logging.DEBUG, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)


# ==================== 数据类 ====================


@dataclass
class ConcurrencyMetrics:
    """并发测试度量收集器"""

    total_requests: int = 0
    successful_requests: int = 0
    failed_requests: int = 0
    timeout_requests: int = 0
    rejected_requests: int = 0  # 被并发限制拒绝

    # 时间度量
    min_latency: float = float("inf")
    max_latency: float = 0.0
    total_latency: float = 0.0
    latencies: List[float] = field(default_factory=list)

    # 并发度量
    peak_concurrent: int = 0
    current_concurrent: int = 0
    _concurrent_lock: threading.Lock = field(default_factory=threading.Lock)

    # 错误记录
    errors: List[Dict[str, Any]] = field(default_factory=list)

    def record_start(self) -> float:
        """记录请求开始，返回开始时间"""
        with self._concurrent_lock:
            self.total_requests += 1
            self.current_concurrent += 1
            if self.current_concurrent > self.peak_concurrent:
                self.peak_concurrent = self.current_concurrent
        return time.time()

    def record_success(self, start_time: float) -> None:
        """记录成功请求"""
        latency = time.time() - start_time
        with self._concurrent_lock:
            self.successful_requests += 1
            self.current_concurrent -= 1
            self._update_latency(latency)

    def record_failure(self, start_time: float, error: Exception) -> None:
        """记录失败请求"""
        latency = time.time() - start_time
        with self._concurrent_lock:
            self.failed_requests += 1
            self.current_concurrent -= 1
            self._update_latency(latency)
            self.errors.append(
                {
                    "type": type(error).__name__,
                    "message": str(error),
                    "latency": latency,
                }
            )

    def record_timeout(self, start_time: float) -> None:
        """记录超时请求"""
        latency = time.time() - start_time
        with self._concurrent_lock:
            self.timeout_requests += 1
            self.current_concurrent -= 1
            self._update_latency(latency)

    def record_rejected(self) -> None:
        """记录被拒绝的请求"""
        with self._concurrent_lock:
            self.rejected_requests += 1
            self.total_requests += 1

    def _update_latency(self, latency: float) -> None:
        """更新延迟统计（需在锁内调用）"""
        self.latencies.append(latency)
        self.total_latency += latency
        if latency < self.min_latency:
            self.min_latency = latency
        if latency > self.max_latency:
            self.max_latency = latency

    @property
    def avg_latency(self) -> float:
        """平均延迟"""
        if not self.latencies:
            return 0.0
        return self.total_latency / len(self.latencies)

    @property
    def p95_latency(self) -> float:
        """P95 延迟"""
        if not self.latencies:
            return 0.0
        sorted_latencies = sorted(self.latencies)
        idx = int(len(sorted_latencies) * 0.95)
        return sorted_latencies[min(idx, len(sorted_latencies) - 1)]

    @property
    def p99_latency(self) -> float:
        """P99 延迟"""
        if not self.latencies:
            return 0.0
        sorted_latencies = sorted(self.latencies)
        idx = int(len(sorted_latencies) * 0.99)
        return sorted_latencies[min(idx, len(sorted_latencies) - 1)]

    @property
    def success_rate(self) -> float:
        """成功率"""
        if self.total_requests == 0:
            return 0.0
        return self.successful_requests / self.total_requests

    def summary(self) -> Dict[str, Any]:
        """返回统计摘要"""
        return {
            "total_requests": self.total_requests,
            "successful_requests": self.successful_requests,
            "failed_requests": self.failed_requests,
            "timeout_requests": self.timeout_requests,
            "rejected_requests": self.rejected_requests,
            "success_rate": f"{self.success_rate:.2%}",
            "peak_concurrent": self.peak_concurrent,
            "latency": {
                "min": (
                    f"{self.min_latency:.3f}s"
                    if self.min_latency != float("inf")
                    else "N/A"
                ),
                "max": f"{self.max_latency:.3f}s",
                "avg": f"{self.avg_latency:.3f}s",
                "p95": f"{self.p95_latency:.3f}s",
                "p99": f"{self.p99_latency:.3f}s",
            },
            "errors": self.errors[:10],  # 只返回前10个错误
        }

    def __str__(self) -> str:
        return json.dumps(self.summary(), indent=2, ensure_ascii=False)


@dataclass
class RequestResult:
    """单个请求的结果"""

    success: bool
    response: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    latency: float = 0.0
    session_id: str = ""
    request_id: int = 0


# ==================== Mock 工厂 ====================


class MockClientFactory:
    """Mock 客户端工厂，用于创建各种服务的 Mock 客户端"""

    @staticmethod
    def create_image_client(
        delay: float = 0.1,
        success: bool = True,
        error_rate: float = 0.0,
        url: str = "http://mock.url/image.png",
    ) -> MagicMock:
        """创建图像客户端 Mock

        Args:
            delay: 模拟延迟（秒）
            success: 是否成功
            error_rate: 随机错误率（0-1）
            url: 返回的图片 URL
        """
        import random

        mock_client = MagicMock()

        def mock_generate(*args, **kwargs):
            time.sleep(delay)
            if not success or (error_rate > 0 and random.random() < error_rate):
                raise RuntimeError("Mock image generation failed")
            return (url, "image/png")

        mock_client.generate.side_effect = mock_generate
        return mock_client

    @staticmethod
    def create_video_client(
        delay: float = 1.0,
        success: bool = True,
        error_rate: float = 0.0,
        url: str = "http://mock.url/video.mp4",
    ) -> MagicMock:
        """创建视频客户端 Mock"""
        import random

        mock_client = MagicMock()
        mock_client.model = "wan2.1"

        def mock_generate(*args, **kwargs):
            time.sleep(delay)
            if not success or (error_rate > 0 and random.random() < error_rate):
                raise RuntimeError("Mock video generation failed")
            return {
                "output": {
                    "video_url": url,
                    "actual_prompt": "expanded prompt",
                }
            }

        mock_client.generate_video_from_image.side_effect = mock_generate
        return mock_client

    @staticmethod
    def create_music_client(
        delay: float = 0.5,
        success: bool = True,
        error_rate: float = 0.0,
        url: str = "http://mock.url/music.mp3",
    ) -> MagicMock:
        """创建音乐客户端 Mock"""
        import random

        mock_client = MagicMock()

        def mock_generate(*args, **kwargs):
            time.sleep(delay)
            if not success or (error_rate > 0 and random.random() < error_rate):
                raise RuntimeError("Mock music generation failed")
            return [
                {
                    "audio_url": url,
                    "duration": 30,
                    "title": "Mock Song",
                    "model": "V5",
                }
            ]

        mock_client.generate_music.side_effect = mock_generate
        return mock_client

    @staticmethod
    def create_speech_client(
        delay: float = 0.2,
        success: bool = True,
        error_rate: float = 0.0,
        url: str = "http://mock.url/speech.mp3",
    ) -> MagicMock:
        """创建语音客户端 Mock"""
        import random

        mock_client = MagicMock()

        def mock_synthesize(*args, **kwargs):
            time.sleep(delay)
            if not success or (error_rate > 0 and random.random() < error_rate):
                raise RuntimeError("Mock speech synthesis failed")
            return {
                "audio_url": url,
                "duration": 5.5,
                "req_text_length": 10,
            }

        mock_client.synthesize_async.side_effect = mock_synthesize
        return mock_client

    @staticmethod
    def create_text_client(
        delay: float = 0.1,
        success: bool = True,
        error_rate: float = 0.0,
        content: str = "Mock generated text content.",
    ) -> MagicMock:
        """创建文本客户端 Mock (LLM)"""
        import random

        mock_llm = MagicMock()

        def mock_invoke(*args, **kwargs):
            time.sleep(delay)
            if not success or (error_rate > 0 and random.random() < error_rate):
                raise RuntimeError("Mock text generation failed")
            return MagicMock(content=content)

        mock_llm.invoke.side_effect = mock_invoke
        return mock_llm


class MockConfigFactory:
    """Mock 配置工厂"""

    @staticmethod
    def create_ai_config(
        max_concurrent_requests: int = 0,
        ttl_seconds: int = 86400,
        max_wait_seconds: float = 600.0,
    ) -> MagicMock:
        """创建 AI 配置 Mock

        Args:
            max_concurrent_requests: 最大并发数，0 表示不限制
            ttl_seconds: 会话 TTL
            max_wait_seconds: 最大等待时间
        """
        mock_config = MagicMock(spec=AIConfig)

        # Session 配置
        mock_config.session = MagicMock()
        mock_config.session.max_concurrent_requests = max_concurrent_requests
        mock_config.session.ttl_seconds = ttl_seconds
        mock_config.session.max_sessions = 10000
        mock_config.session.max_messages_per_session = 100
        mock_config.session.file_registry_max_workers = None

        # Polling 配置
        mock_config.polling = MagicMock()
        mock_config.polling.max_wait_seconds = max_wait_seconds
        mock_config.polling.default_interval = 3.0
        mock_config.polling.speech_interval = 2.0
        mock_config.polling.music_interval = 5.0
        mock_config.polling.video_interval = 3.0

        # Media 配置
        mock_config.media = MagicMock()
        mock_config.media.image = MagicMock()
        mock_config.media.image.enable = True
        mock_config.media.image.provider = "lingya"
        mock_config.media.image.model = "v1"
        mock_config.media.image.max_size = 2000
        mock_config.media.image.min_size = 360

        mock_config.media.video = MagicMock()
        mock_config.media.video.enable = True
        mock_config.media.video.provider = "aliyun"
        mock_config.media.video.model = "wan2.1"

        # Provider 配置
        mock_provider = MagicMock()
        mock_provider.api_key = "mock_api_key"
        mock_provider.base_url = "http://mock.api/v1"
        mock_provider.name = "lingya"

        mock_config.providers = {
            "lingya": mock_provider,
            "aliyun": mock_provider,
        }

        # Music 配置
        mock_config.music = MagicMock()
        mock_config.music.api_key = "suno_key"
        mock_config.music.base_url = "https://suno.api"

        # TTS 配置
        mock_config.tts = MagicMock()
        mock_config.tts.appid = "app_123"
        mock_config.tts.token = "token_123"

        return mock_config


# ==================== 并发执行器 ====================


class ConcurrentExecutor:
    """并发测试执行器"""

    def __init__(self, max_workers: int = 10):
        self.max_workers = max_workers
        self.metrics = ConcurrencyMetrics()

    def execute_concurrent(
        self,
        task_fn: Callable[[], RequestResult],
        num_requests: int,
        ramp_up_time: float = 0.0,
    ) -> List[RequestResult]:
        """并发执行任务

        Args:
            task_fn: 任务函数，返回 RequestResult
            num_requests: 请求数量
            ramp_up_time: 渐进启动时间（秒），0 表示立即全部启动

        Returns:
            结果列表
        """
        results: List[RequestResult] = []

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = []

            for i in range(num_requests):
                if ramp_up_time > 0:
                    # 渐进启动
                    delay = (ramp_up_time / num_requests) * i
                    time.sleep(delay)

                future = executor.submit(self._execute_single, task_fn, i)
                futures.append(future)

            for future in as_completed(futures):
                try:
                    result = future.result()
                    results.append(result)
                except Exception as e:
                    logger.error(f"任务执行异常: {e}")

        return results

    def _execute_single(
        self,
        task_fn: Callable[[], RequestResult],
        request_id: int,
    ) -> RequestResult:
        """执行单个任务并记录度量"""
        start_time = self.metrics.record_start()

        try:
            result = task_fn()
            result.request_id = request_id
            result.latency = time.time() - start_time

            if result.success:
                self.metrics.record_success(start_time)
            else:
                self.metrics.record_failure(
                    start_time, Exception(result.error or "Unknown error")
                )

            return result
        except Exception as e:
            self.metrics.record_failure(start_time, e)
            return RequestResult(
                success=False,
                error=str(e),
                latency=time.time() - start_time,
                request_id=request_id,
            )

    def execute_batch_sessions(
        self,
        task_fn: Callable[[str], RequestResult],
        session_ids: List[str],
        requests_per_session: int = 1,
    ) -> Dict[str, List[RequestResult]]:
        """按 session 批量执行任务

        Args:
            task_fn: 任务函数，接收 session_id，返回 RequestResult
            session_ids: session ID 列表
            requests_per_session: 每个 session 的请求数

        Returns:
            {session_id: [RequestResult, ...]}
        """
        results: Dict[str, List[RequestResult]] = {sid: [] for sid in session_ids}

        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {}

            for session_id in session_ids:
                for i in range(requests_per_session):
                    future = executor.submit(
                        self._execute_single,
                        lambda sid=session_id: task_fn(sid),
                        i,
                    )
                    futures[future] = session_id

            for future in as_completed(futures):
                session_id = futures[future]
                try:
                    result = future.result()
                    result.session_id = session_id
                    results[session_id].append(result)
                except Exception as e:
                    logger.error(f"Session {session_id} 任务异常: {e}")

        return results


# ==================== Pytest Fixtures ====================


@pytest.fixture
def metrics():
    """并发度量收集器"""
    return ConcurrencyMetrics()


@pytest.fixture
def mock_client_factory():
    """Mock 客户端工厂"""
    return MockClientFactory()


@pytest.fixture
def mock_config_factory():
    """Mock 配置工厂"""
    return MockConfigFactory()


@pytest.fixture
def concurrent_executor():
    """并发执行器"""
    return ConcurrentExecutor(max_workers=20)


@pytest.fixture
def fresh_concurrency_manager():
    """创建新的并发管理器（不使用全局单例）"""

    def _create(max_concurrent: int = 5, ttl_seconds: int = 3600):
        return SessionConcurrencyManager(
            max_concurrent_requests=max_concurrent,
            session_ttl_seconds=ttl_seconds,
            cleanup_interval=60,
        )

    return _create


@pytest.fixture
def mock_image_config():
    """预配置的图像服务 Mock 配置"""
    return MockConfigFactory.create_ai_config(max_concurrent_requests=5)


@pytest.fixture
def mock_unlimited_config():
    """不限制并发的 Mock 配置"""
    return MockConfigFactory.create_ai_config(max_concurrent_requests=0)


@pytest.fixture(autouse=True)
def reset_global_state():
    """每个测试前重置全局状态"""
    # 清理全局并发管理器
    manager = get_concurrency_manager()
    manager.clear_all()

    yield

    # 测试后清理
    manager.clear_all()


# ==================== 辅助函数 ====================


def generate_session_ids(count: int, prefix: str = "test_session") -> List[str]:
    """生成测试用 session ID 列表"""
    import uuid

    return [f"{prefix}_{uuid.uuid4().hex[:8]}" for _ in range(count)]


def create_image_payload(
    session_id: str = "default",
    prompt: str = "A test image",
    aspect_ratio: str = "1:1",
    image_urls: Optional[List[str]] = None,
    image_size: str = "1K",
) -> Dict[str, Any]:
    """创建图像生成请求 payload"""
    parts = [
        {
            "content_type": "text",
            "content_text": prompt,
            "parameter": {
                "resolution": aspect_ratio,
                "image_size": image_size,
            },
        }
    ]

    if image_urls:
        for url in image_urls:
            parts.append(
                {
                    "content_type": "image",
                    "content_url": url,
                }
            )

    return {
        "session_id": session_id,
        "llm_content": [
            {
                "role": "user",
                "interface_type": "image",
                "part": parts,
            }
        ],
        "metadata": {},
    }


def create_video_payload(
    session_id: str = "default",
    prompt: str = "A test video",
    image_url: str = "http://img.com/src.png",
    resolution: str = "720P",
) -> Dict[str, Any]:
    """创建视频生成请求 payload"""
    return {
        "session_id": session_id,
        "llm_content": [
            {
                "role": "user",
                "interface_type": "video",
                "part": [
                    {
                        "content_type": "text",
                        "content_text": prompt,
                        "parameter": {"resolution": resolution},
                    },
                    {
                        "content_type": "image",
                        "content_url": image_url,
                    },
                ],
            }
        ],
        "metadata": {},
    }


def create_music_payload(
    session_id: str = "default",
    prompt: str = "A test music",
    style: str = "Pop",
) -> Dict[str, Any]:
    """创建音乐生成请求 payload"""
    return {
        "session_id": session_id,
        "llm_content": [
            {
                "role": "user",
                "interface_type": "music",
                "part": [
                    {
                        "content_type": "text",
                        "content_text": prompt,
                        "parameter": {"style": style, "wait": True},
                    }
                ],
            }
        ],
        "metadata": {},
    }


def create_speech_payload(
    session_id: str = "default",
    text: str = "Hello, this is a test.",
    voice_type: str = "female",
) -> Dict[str, Any]:
    """创建语音生成请求 payload"""
    return {
        "session_id": session_id,
        "llm_content": [
            {
                "role": "user",
                "interface_type": "speech",
                "part": [
                    {
                        "content_type": "text",
                        "content_text": text,
                        "parameter": {"voice_type": voice_type},
                    }
                ],
            }
        ],
        "metadata": {},
    }


def create_text_payload(
    session_id: str = "default",
    instruction: str = "Write a product description",
    text_type: str = "product",
    style: str = "Professional",
) -> Dict[str, Any]:
    """创建文本生成请求 payload"""
    return {
        "session_id": session_id,
        "llm_content": [
            {
                "role": "user",
                "interface_type": "text",
                "part": [
                    {
                        "content_type": "text",
                        "content_text": instruction,
                        "parameter": {
                            "text_type": text_type,
                            "style": style,
                            "length": "Medium",
                        },
                    }
                ],
            }
        ],
        "metadata": {},
    }


@contextmanager
def patch_image_service(
    mock_client: MagicMock,
    mock_config: MagicMock,
):
    """Patch 图像服务的依赖"""
    with patch(
        "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
    ) as mock_client_cls, patch(
        "Backend.artificial_intelligence.service.image.get_ai_config"
    ) as mock_get_config:
        mock_client_cls.return_value = mock_client
        mock_get_config.return_value = mock_config
        yield


@contextmanager
def patch_video_service(
    mock_client: MagicMock,
    mock_config: MagicMock,
):
    """Patch 视频服务的依赖"""
    with patch(
        "Backend.artificial_intelligence.tools.media.video_tools.DashScopeVideoClient"
    ) as mock_client_cls, patch(
        "Backend.artificial_intelligence.service.video.get_ai_config"
    ) as mock_get_config:
        mock_client_cls.return_value = mock_client
        mock_get_config.return_value = mock_config
        yield


@contextmanager
def patch_music_service(
    mock_client: MagicMock,
    mock_config: MagicMock,
):
    """Patch 音乐服务的依赖"""
    with patch(
        "Backend.artificial_intelligence.tools.media.music_tools.SunoMusicClient"
    ) as mock_client_cls, patch(
        "Backend.artificial_intelligence.service.music.get_ai_config"
    ) as mock_get_config:
        mock_client_cls.return_value = mock_client
        mock_get_config.return_value = mock_config
        yield


@contextmanager
def patch_speech_service(
    mock_client: MagicMock,
    mock_config: MagicMock,
):
    """Patch 语音服务的依赖"""
    with patch(
        "Backend.artificial_intelligence.tools.media.speech_tools.create_speech_client"
    ) as mock_create_client, patch(
        "Backend.artificial_intelligence.service.speech.get_ai_config"
    ) as mock_get_config:
        mock_create_client.return_value = mock_client
        mock_get_config.return_value = mock_config
        yield


@contextmanager
def patch_text_service(
    mock_llm: MagicMock,
    mock_config: MagicMock,
):
    """Patch 文本服务的依赖"""
    with patch(
        "Backend.artificial_intelligence.tools.text_tools.get_chat_model"
    ) as mock_get_chat_model, patch(
        "Backend.artificial_intelligence.service.text.get_ai_config"
    ) as mock_get_config:
        mock_get_chat_model.return_value = mock_llm
        mock_get_config.return_value = mock_config
        yield


# ==================== Pytest 标记 ====================

# 可用的测试标记
# @pytest.mark.slow - 慢速测试（压力测试）
# @pytest.mark.concurrent - 并发测试
# @pytest.mark.boundary - 边界测试
# @pytest.mark.image - 图像服务测试
# @pytest.mark.video - 视频服务测试
# @pytest.mark.music - 音乐服务测试
# @pytest.mark.speech - 语音服务测试
# @pytest.mark.text - 文本服务测试


def pytest_configure(config):
    """注册自定义标记"""
    config.addinivalue_line("markers", "slow: 标记为慢速测试")
    config.addinivalue_line("markers", "concurrent: 标记为并发测试")
    config.addinivalue_line("markers", "boundary: 标记为边界测试")
    config.addinivalue_line("markers", "stress: 标记为压力测试")
    config.addinivalue_line("markers", "image: 图像服务测试")
    config.addinivalue_line("markers", "video: 视频服务测试")
    config.addinivalue_line("markers", "music: 音乐服务测试")
    config.addinivalue_line("markers", "speech: 语音服务测试")
    config.addinivalue_line("markers", "text: 文本服务测试")
