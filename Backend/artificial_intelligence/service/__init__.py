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
    elif name == "handle_image_generation":
        from Backend.artificial_intelligence.service.image import handle_image_generation

        return handle_image_generation
    elif name == "handle_video_generation":
        from Backend.artificial_intelligence.service.video import handle_video_generation

        return handle_video_generation
    elif name == "handle_text_generation":
        from Backend.artificial_intelligence.service.text import handle_text_generation

        return handle_text_generation
    elif name == "handle_speech_generation":
        from Backend.artificial_intelligence.service.speech import handle_speech_generation

        return handle_speech_generation
    elif name == "handle_music_generation":
        from Backend.artificial_intelligence.service.music import handle_music_generation

        return handle_music_generation
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "handle_integrated_entrance",
    "handle_image_generation",
    "handle_video_generation",
    "handle_text_generation",
    "handle_speech_generation",
    "handle_music_generation",
]
