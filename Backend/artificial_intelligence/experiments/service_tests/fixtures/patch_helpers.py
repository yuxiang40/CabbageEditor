"""
Patch 上下文管理器

提供 Mock 各服务依赖的上下文管理器。
"""

from contextlib import contextmanager
from unittest.mock import MagicMock, patch


@contextmanager
def patch_image_service(
    mock_client: MagicMock,
    mock_config: MagicMock,
    mock_url: str = "http://mock.url/image.png",
):
    """Patch 图像服务的依赖

    完整 Mock 图像服务的所有依赖，包括：
    - LingyaImageClient: 图像生成客户端
    - get_ai_config: 配置获取
    - get_storage_adapter: 存储适配器（防止真实下载）
    - get_media_registry: 媒体注册表（防止真实任务提交）

    Args:
        mock_client: Mock 图像客户端
        mock_config: Mock 配置
        mock_url: Mock 返回的 URL
    """
    with patch(
        "Backend.artificial_intelligence.tools.media.image_tools._IMAGE_CLIENT_CACHE",
        None,
    ), patch(
        "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
    ) as mock_client_cls, patch(
        "Backend.artificial_intelligence.tools.media.image_tools.get_storage_adapter"
    ) as mock_storage, patch(
        "Backend.artificial_intelligence.tools.media.image_tools.get_media_registry"
    ) as mock_registry, patch(
        "Backend.artificial_intelligence.service.media_registry.get_media_registry"
    ) as mock_resolve_registry, patch(
        "Backend.artificial_intelligence.service.image.get_ai_config"
    ) as mock_get_config:
        mock_client_cls.return_value = mock_client
        mock_get_config.return_value = mock_config

        # Mock storage adapter - 直接返回 URL，不执行真实下载
        mock_storage_instance = MagicMock()
        mock_storage_instance.save_from_url.return_value = mock_url
        mock_storage.return_value = mock_storage_instance

        # Mock media registry - 执行任务并传播异常
        mock_registry_instance = MagicMock()

        def submit_side_effect(task_fn, **kwargs):
            """执行任务函数并返回 mock file_id，如果任务失败则抛出异常"""
            try:
                task_fn()
            except Exception:
                # 重新抛出异常，让调用者处理
                raise
            return f"mock_file_id_{id(task_fn)}"

        mock_registry_instance.submit.side_effect = submit_side_effect
        mock_registry_instance.resolve.return_value = mock_url
        mock_registry.return_value = mock_registry_instance

        # Mock resolve registry for response_adapter
        mock_resolve_registry.return_value = mock_registry_instance

        yield


@contextmanager
def patch_video_service(
    mock_client: MagicMock,
    mock_config: MagicMock,
    mock_url: str = "http://mock.url/video.mp4",
):
    """Patch 视频服务的依赖

    完整 Mock 视频服务的所有依赖，包括：
    - DashScopeVideoClient: 视频生成客户端
    - get_ai_config: 配置获取
    - get_storage_adapter: 存储适配器（防止真实下载）
    - get_media_registry: 媒体注册表（防止真实任务提交）

    Args:
        mock_client: Mock 视频客户端
        mock_config: Mock 配置
        mock_url: Mock 返回的 URL
    """
    with patch(
        "Backend.artificial_intelligence.tools.media.video_tools.DashScopeVideoClient"
    ) as mock_client_cls, patch(
        "Backend.artificial_intelligence.tools.media.video_tools.get_storage_adapter"
    ) as mock_storage, patch(
        "Backend.artificial_intelligence.tools.media.video_tools.get_media_registry"
    ) as mock_registry, patch(
        "Backend.artificial_intelligence.service.media_registry.get_media_registry"
    ) as mock_resolve_registry, patch(
        "Backend.artificial_intelligence.service.video.get_ai_config"
    ) as mock_get_config:
        mock_client_cls.return_value = mock_client
        mock_get_config.return_value = mock_config

        # Mock storage adapter - 直接返回 URL，不执行真实下载
        mock_storage_instance = MagicMock()
        mock_storage_instance.save_from_url.return_value = mock_url
        mock_storage.return_value = mock_storage_instance

        # Mock media registry - 执行任务并传播异常
        mock_registry_instance = MagicMock()

        def submit_side_effect(task_fn, **kwargs):
            """执行任务函数并返回 mock file_id"""
            try:
                task_fn()
            except Exception:
                raise
            return f"mock_file_id_{id(task_fn)}"

        mock_registry_instance.submit.side_effect = submit_side_effect
        mock_registry_instance.resolve.return_value = mock_url
        mock_registry.return_value = mock_registry_instance

        # Mock resolve registry for response_adapter
        mock_resolve_registry.return_value = mock_registry_instance

        yield


@contextmanager
def patch_music_service(
    mock_client: MagicMock,
    mock_config: MagicMock,
    mock_url: str = "http://mock.url/music.mp3",
):
    """Patch 音乐服务的依赖

    完整 Mock 音乐服务的所有依赖，包括：
    - SunoMusicClient: 音乐生成客户端
    - get_ai_config: 配置获取
    - get_storage_adapter: 存储适配器（防止真实下载）
    - get_media_registry: 媒体注册表（防止真实任务提交）

    Args:
        mock_client: Mock 音乐客户端
        mock_config: Mock 配置
        mock_url: Mock 返回的 URL
    """
    with patch(
        "Backend.artificial_intelligence.tools.media.music_tools.SunoMusicClient"
    ) as mock_client_cls, patch(
        "Backend.artificial_intelligence.tools.media.music_tools.get_storage_adapter"
    ) as mock_storage, patch(
        "Backend.artificial_intelligence.tools.media.music_tools.get_media_registry"
    ) as mock_registry, patch(
        "Backend.artificial_intelligence.service.media_registry.get_media_registry"
    ) as mock_resolve_registry, patch(
        "Backend.artificial_intelligence.service.music.get_ai_config"
    ) as mock_get_config:
        mock_client_cls.return_value = mock_client
        mock_get_config.return_value = mock_config

        # Mock storage adapter - 直接返回 URL，不执行真实下载
        mock_storage_instance = MagicMock()
        mock_storage_instance.save_from_url.return_value = mock_url
        mock_storage.return_value = mock_storage_instance

        # Mock media registry - 执行任务并传播异常
        mock_registry_instance = MagicMock()

        def submit_side_effect(task_fn, **kwargs):
            """执行任务函数并返回 mock file_id"""
            try:
                task_fn()
            except Exception:
                raise
            return f"mock_file_id_{id(task_fn)}"

        mock_registry_instance.submit.side_effect = submit_side_effect
        mock_registry_instance.resolve.return_value = mock_url
        mock_registry.return_value = mock_registry_instance

        # Mock resolve registry for response_adapter
        mock_resolve_registry.return_value = mock_registry_instance

        yield


@contextmanager
def patch_speech_service(
    mock_client: MagicMock,
    mock_config: MagicMock,
    mock_url: str = "http://mock.url/speech.mp3",
):
    """Patch 语音服务的依赖

    完整 Mock 语音服务的所有依赖，包括：
    - TTSClient: 语音合成客户端
    - get_ai_config: 配置获取
    - get_storage_adapter: 存储适配器（防止真实下载）
    - get_media_registry: 媒体注册表（防止真实任务提交）

    Args:
        mock_client: Mock 语音客户端
        mock_config: Mock 配置
        mock_url: Mock 返回的 URL
    """
    with patch(
        "Backend.artificial_intelligence.tools.media.speech_tools.TTSClient"
    ) as mock_client_cls, patch(
        "Backend.artificial_intelligence.tools.media.speech_tools.get_storage_adapter"
    ) as mock_storage, patch(
        "Backend.artificial_intelligence.tools.media.speech_tools.get_media_registry"
    ) as mock_registry, patch(
        "Backend.artificial_intelligence.service.media_registry.get_media_registry"
    ) as mock_resolve_registry, patch(
        "Backend.artificial_intelligence.service.speech.get_ai_config"
    ) as mock_get_config:
        mock_client_cls.return_value = mock_client
        mock_get_config.return_value = mock_config

        # Mock storage adapter - 直接返回 URL，不执行真实下载
        mock_storage_instance = MagicMock()
        mock_storage_instance.save_from_url.return_value = mock_url
        mock_storage.return_value = mock_storage_instance

        # Mock media registry - 执行任务并传播异常
        mock_registry_instance = MagicMock()

        def submit_side_effect(task_fn, **kwargs):
            """执行任务函数并返回 mock file_id"""
            try:
                task_fn()
            except Exception:
                raise
            return f"mock_file_id_{id(task_fn)}"

        mock_registry_instance.submit.side_effect = submit_side_effect
        mock_registry_instance.resolve.return_value = mock_url
        mock_registry.return_value = mock_registry_instance

        # Mock resolve registry for response_adapter
        mock_resolve_registry.return_value = mock_registry_instance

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
