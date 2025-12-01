"""
Mock 客户端和配置工厂

提供创建各种服务 Mock 客户端和配置的工厂类。
"""

import time
from unittest.mock import MagicMock

import sys
import os

sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../../.."))
)

from Backend.artificial_intelligence.config.ai_config import AIConfig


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
