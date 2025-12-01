"""
测试基础设施模块

提供共享的 fixtures、Mock 工厂、执行器和辅助函数。
"""

from .metrics import ConcurrencyMetrics, StressTestResult, RequestResult
from .mock_factories import MockClientFactory, MockConfigFactory
from .mock_configs import (
    create_image_mock_config,
    create_video_mock_config,
    create_music_mock_config,
    create_speech_mock_config,
    create_text_mock_config,
    create_variable_delay_client,
    create_mock_storage_adapter,
)
from .executors import ConcurrentExecutor
from .patch_helpers import (
    patch_image_service,
    patch_video_service,
    patch_music_service,
    patch_speech_service,
    patch_text_service,
)
from .payload_helpers import (
    generate_session_ids,
    create_image_payload,
    create_video_payload,
    create_music_payload,
    create_speech_payload,
    create_text_payload,
)

__all__ = [
    # 数据类
    "ConcurrencyMetrics",
    "StressTestResult",
    "RequestResult",
    # Mock 工厂
    "MockClientFactory",
    "MockConfigFactory",
    # Mock 配置函数
    "create_image_mock_config",
    "create_video_mock_config",
    "create_music_mock_config",
    "create_speech_mock_config",
    "create_text_mock_config",
    "create_variable_delay_client",
    "create_mock_storage_adapter",
    # 执行器
    "ConcurrentExecutor",
    # Patch 辅助函数
    "patch_image_service",
    "patch_video_service",
    "patch_music_service",
    "patch_speech_service",
    "patch_text_service",
    # Payload 辅助函数
    "generate_session_ids",
    "create_image_payload",
    "create_video_payload",
    "create_music_payload",
    "create_speech_payload",
    "create_text_payload",
]
