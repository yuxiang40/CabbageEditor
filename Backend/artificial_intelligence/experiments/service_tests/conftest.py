"""
并发测试基础设施

提供测试 fixtures、Mock 工厂和并发度量收集器。

此模块现在作为 fixtures 包的入口，所有可复用的测试组件已移至 fixtures/ 子目录。
"""

import os
import sys
import logging

import pytest

# 添加项目根目录到 sys.path
sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../.."))
)

# 从 fixtures 包导入所有可复用组件
from fixtures import (
    # 数据类
    ConcurrencyMetrics,
    RequestResult,
    StressTestResult,
    # Mock 工厂
    MockClientFactory,
    MockConfigFactory,
    # 执行器
    ConcurrentExecutor,
    # Patch helpers
    patch_image_service,
    patch_video_service,
    patch_music_service,
    patch_speech_service,
    patch_text_service,
    # Payload helpers
    generate_session_ids,
    create_image_payload,
    create_video_payload,
    create_music_payload,
    create_speech_payload,
    create_text_payload,
    # Mock config helpers
    create_image_mock_config,
    create_video_mock_config,
    create_music_mock_config,
    create_speech_mock_config,
    create_text_mock_config,
    create_variable_delay_client,
    create_mock_storage_adapter,
)

from Backend.artificial_intelligence.service.concurrency import (
    SessionConcurrencyManager,
    get_concurrency_manager,
)

# 配置日志
logging.basicConfig(
    level=logging.DEBUG, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
logger = logging.getLogger(__name__)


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


# 重新导出所有组件，以便其他模块可以从 conftest 导入
__all__ = [
    # 数据类
    "ConcurrencyMetrics",
    "RequestResult",
    "StressTestResult",
    # Mock 工厂
    "MockClientFactory",
    "MockConfigFactory",
    # 执行器
    "ConcurrentExecutor",
    # Patch helpers
    "patch_image_service",
    "patch_video_service",
    "patch_music_service",
    "patch_speech_service",
    "patch_text_service",
    # Payload helpers
    "generate_session_ids",
    "create_image_payload",
    "create_video_payload",
    "create_music_payload",
    "create_speech_payload",
    "create_text_payload",
    # Mock config helpers
    "create_image_mock_config",
    "create_video_mock_config",
    "create_music_mock_config",
    "create_speech_mock_config",
    "create_text_mock_config",
    "create_variable_delay_client",
    "create_mock_storage_adapter",
    # Logger
    "logger",
]
