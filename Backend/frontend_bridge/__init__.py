"""Qt WebChannel service adapters (Lazy Loading)."""

import typing
from importlib import import_module

# 1. 类型提示专用块 (IDE 和 Type Checker 读取，运行时跳过)
if typing.TYPE_CHECKING:
    from Backend.frontend_bridge.ai_bridge import AIService  # noqa: F401

    # from Backend.frontend_bridge.image_generation_bridge import ImageGenerationService  # noqa: F401
    from Backend.frontend_bridge.app_bridge import AppService  # noqa: F401
    from Backend.frontend_bridge.project_bridge import ProjectService  # noqa: F401
    from Backend.frontend_bridge.scene_bridge import SceneService  # noqa: F401
    from Backend.frontend_bridge.scripting_bridge import ScriptingService  # noqa: F401
    from Backend.frontend_bridge.webchannel import setup_webchannel_for_view  # noqa: F401
    from Backend.frontend_bridge.webchannel import teardown_webchannel_for_view  # noqa: F401

# 2. 映射表 (字符串引用，不会触发导入)
_ATTR_MAP = {
    "AIService": ("Backend.frontend_bridge.ai_bridge", "AIService"),
    "ImageGenerationService": (
        "Backend.frontend_bridge.image_generation_bridge",
        "ImageGenerationService",
    ),
    "AppService": ("Backend.frontend_bridge.app_bridge", "AppService"),
    "ProjectService": ("Backend.frontend_bridge.project_bridge", "ProjectService"),
    "SceneService": ("Backend.frontend_bridge.scene_bridge", "SceneService"),
    "ScriptingService": (
        "Backend.frontend_bridge.scripting_bridge",
        "ScriptingService",
    ),
    "setup_webchannel_for_view": (
        "Backend.frontend_bridge.webchannel",
        "setup_webchannel_for_view",
    ),
    "teardown_webchannel_for_view": (
        "Backend.frontend_bridge.webchannel",
        "teardown_webchannel_for_view",
    ),
}

__all__ = list(_ATTR_MAP.keys())


def __getattr__(name: str) -> typing.Any:
    """懒加载核心逻辑：只有在被访问时才导入。"""
    if name not in _ATTR_MAP:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

    module_path, attr_name = _ATTR_MAP[name]
    module = import_module(module_path)
    value = getattr(module, attr_name)

    # 缓存到当前模块全局变量，下次访问直接命中
    globals()[name] = value
    return value


def __dir__() -> list[str]:
    return sorted(__all__)
