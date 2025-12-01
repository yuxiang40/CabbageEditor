"""
Mock 配置函数

提供为各服务创建 Mock 配置的便捷函数。
这些函数统一了之前在多个测试文件中重复定义的 create_*_mock_config 函数。
"""

from unittest.mock import MagicMock


def create_image_mock_config() -> MagicMock:
    """创建图像服务 Mock 配置"""
    mock_config = MagicMock()
    mock_config.media.image.enable = True
    mock_config.media.image.provider = "lingya"
    mock_config.media.image.model = "v1"
    mock_config.media.image.base_url = None
    mock_config.media.image.max_size = 2000
    mock_config.media.image.min_size = 360
    mock_config.session.max_concurrent_requests = 0
    mock_config.session.ttl_seconds = 86400
    mock_config.polling.max_wait_seconds = 600.0

    mock_provider = MagicMock()
    mock_provider.api_key = "mock_key"
    mock_provider.base_url = "http://mock.api"
    mock_provider.name = "lingya"
    mock_config.providers = {"lingya": mock_provider}

    return mock_config


def create_video_mock_config() -> MagicMock:
    """创建视频服务 Mock 配置"""
    mock_config = MagicMock()
    mock_config.media.video.enable = True
    mock_config.media.video.provider = "aliyun"
    mock_config.media.video.model = "wan2.1"
    mock_config.session.max_concurrent_requests = 0
    mock_config.session.ttl_seconds = 86400
    mock_config.polling.max_wait_seconds = 600.0
    mock_config.polling.video_interval = 3.0

    mock_provider = MagicMock()
    mock_provider.api_key = "mock_key"
    mock_provider.name = "aliyun"
    mock_config.providers = {"aliyun": mock_provider}

    return mock_config


def create_music_mock_config() -> MagicMock:
    """创建音乐服务 Mock 配置"""
    mock_config = MagicMock()
    mock_config.music.api_key = "suno_key"
    mock_config.music.base_url = "https://suno.api"
    mock_config.session.max_concurrent_requests = 0
    mock_config.session.ttl_seconds = 86400
    mock_config.polling.max_wait_seconds = 600.0
    mock_config.polling.music_interval = 5.0

    return mock_config


def create_speech_mock_config() -> MagicMock:
    """创建语音服务 Mock 配置"""
    mock_config = MagicMock()
    mock_config.tts.appid = "app_123"
    mock_config.tts.token = "token_123"
    mock_config.session.max_concurrent_requests = 0
    mock_config.session.ttl_seconds = 86400
    mock_config.polling.max_wait_seconds = 60.0
    mock_config.polling.speech_interval = 2.0

    return mock_config


def create_text_mock_config() -> MagicMock:
    """创建文本服务 Mock 配置"""
    mock_config = MagicMock()
    mock_config.providers = {"doubao": MagicMock()}
    mock_config.session.max_concurrent_requests = 0
    mock_config.session.ttl_seconds = 86400

    return mock_config


def create_variable_delay_client(
    base_delay: float = 0.05,
    delay_variance: float = 0.02,
    error_rate: float = 0.0,
) -> MagicMock:
    """创建具有可变延迟的 Mock 客户端（用于压力测试）"""
    import random
    import time

    mock_client = MagicMock()

    def mock_generate(*args, **kwargs):
        delay = base_delay + random.uniform(-delay_variance, delay_variance)
        time.sleep(max(0.01, delay))

        if error_rate > 0 and random.random() < error_rate:
            raise RuntimeError("Mock generation failed")

        return ("http://mock.url/result.png", "image/png")

    mock_client.generate.side_effect = mock_generate
    return mock_client


def create_mock_storage_adapter() -> MagicMock:
    """创建 Mock 存储适配器，跳过真实下载"""
    mock_adapter = MagicMock()

    def mock_save_from_url(
        cloud_url: str, session_id: str, resource_type: str, **kwargs
    ):
        # 直接返回假的本地 URL，跳过下载
        return f"file:///mock/autosave/{session_id}/{resource_type}_mock.png"

    mock_adapter.save_from_url.side_effect = mock_save_from_url
    return mock_adapter
