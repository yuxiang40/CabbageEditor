"""
AI Service 子包

提供各类 AI 服务的入口函数。
为避免循环导入，这些函数通过延迟导入方式暴露。
"""


def __getattr__(name: str):
    """延迟导入以避免循环依赖"""
    if name == "handle_integrated_entrance":
        from Backend.artificial_intelligence.service.integrated import (
            handle_integrated_entrance,
        )

        return handle_integrated_entrance
    elif name == "handle_integrated_entrance_stream":
        from Backend.artificial_intelligence.service.integrated import (
            handle_integrated_entrance_stream,
        )

        return handle_integrated_entrance_stream
    elif name == "handle_image_generation":
        from Backend.artificial_intelligence.service.image import (
            handle_image_generation,
        )

        return handle_image_generation
    elif name == "handle_video_generation":
        from Backend.artificial_intelligence.service.video import (
            handle_video_generation,
        )

        return handle_video_generation
    elif name == "handle_text_generation":
        from Backend.artificial_intelligence.service.text import handle_text_generation

        return handle_text_generation
    elif name == "handle_speech_generation":
        from Backend.artificial_intelligence.service.speech import (
            handle_speech_generation,
        )

        return handle_speech_generation
    elif name == "handle_music_generation":
        from Backend.artificial_intelligence.service.music import (
            handle_music_generation,
        )

        return handle_music_generation
    elif name == "get_concurrency_manager":
        from Backend.artificial_intelligence.service.concurrency import (
            get_concurrency_manager,
        )

        return get_concurrency_manager
    elif name == "session_concurrency":
        from Backend.artificial_intelligence.service.concurrency import (
            session_concurrency,
        )

        return session_concurrency
    elif name == "get_media_registry":
        from Backend.artificial_intelligence.service.media_registry import (
            get_media_registry,
        )

        return get_media_registry
    elif name == "get_file_registry":
        # 兼容别名
        from Backend.artificial_intelligence.service.media_registry import (
            get_file_registry,
        )

        return get_file_registry
    elif name == "warmup_all":
        from Backend.artificial_intelligence.service.warmup import warmup_all

        return warmup_all
    elif name == "warmup_minimal":
        from Backend.artificial_intelligence.service.warmup import warmup_minimal

        return warmup_minimal
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "handle_integrated_entrance",
    "handle_image_generation",
    "handle_video_generation",
    "handle_text_generation",
    "handle_speech_generation",
    "handle_music_generation",
    "get_concurrency_manager",
    "session_concurrency",
    "get_media_registry",
    "get_file_registry",  # 兼容别名
    "warmup_all",
    "warmup_minimal",
]
