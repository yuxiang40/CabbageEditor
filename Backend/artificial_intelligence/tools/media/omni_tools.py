"""
多模态理解工具 - 使用 Qwen3-Omni 模型理解图像、视频、音频内容
"""

from __future__ import annotations

import threading
from typing import List, Optional

from langchain_core.tools import StructuredTool
from openai import OpenAI
from pydantic import BaseModel, Field

from Backend.artificial_intelligence.config.ai_config import AIConfig, OmniModelConfig
from Backend.artificial_intelligence.service.context import get_current_session
from Backend.artificial_intelligence.service.media_registry import get_media_registry
from Backend.artificial_intelligence.tools.response_adapter import (
    FILEID_SCHEME,
    build_part,
    build_success_result,
    build_error_result,
)


# 客户端单例缓存（线程安全）
_OMNI_CLIENT_CACHE: Optional[OpenAI] = None
_OMNI_CLIENT_LOCK = threading.Lock()
_OMNI_CONFIG_CACHE: Optional[OmniModelConfig] = None


class MediaUnderstandingInput(BaseModel):
    """多模态理解输入参数"""

    prompt: str = Field(
        ...,
        description=(
            "分析提示词，描述你希望 AI 分析什么内容。"
            "例如：'描述这张图片的内容'、'总结这个视频讲了什么'、'转录这段音频的文字'"
        ),
    )
    image_urls: List[str] = Field(
        default_factory=list,
        description=(
            "可选：图片 URL 列表，支持以下格式："
            "\n- http:// 或 https:// 网络图片 URL"
            "\n- data:image/...;base64,... 格式的 base64 数据 URI"
            "\n- fileid://xxx 内部文件 ID（会自动解析为真实 URL）"
        ),
    )
    video_urls: List[str] = Field(
        default_factory=list,
        description=(
            "可选：视频 URL 列表，支持以下格式："
            "\n- http:// 或 https:// 网络视频 URL"
            "\n- fileid://xxx 内部文件 ID（会自动解析为真实 URL）"
        ),
    )
    audio_urls: List[str] = Field(
        default_factory=list,
        description=(
            "可选：音频 URL 列表，支持以下格式："
            "\n- http:// 或 https:// 网络音频 URL"
            "\n- data:audio/...;base64,... 格式的 base64 数据 URI"
            "\n- fileid://xxx 内部文件 ID（会自动解析为真实 URL）"
        ),
    )


def _resolve_url(url: str, timeout: float = 600.0) -> str:
    """
    解析 URL，如果是 fileid:// 格式则通过 media_registry 解析为真实 URL

    参数:
    - url: 原始 URL（可能是 fileid:// 或普通 URL）
    - timeout: 解析超时时间（秒）

    返回:
    - 解析后的真实 URL
    """
    if url.startswith(FILEID_SCHEME):
        file_id = url[len(FILEID_SCHEME):]
        registry = get_media_registry()
        result = registry.resolve(file_id, timeout=timeout, encode_to_base64=True)
        # 处理可能的字典格式返回
        if isinstance(result, dict):
            return result.get("url", "")
        return result
    return url


def _build_multimodal_content(
    prompt: str,
    image_urls: List[str],
    video_urls: List[str],
    audio_urls: List[str],
    config: OmniModelConfig,
) -> List[dict]:
    """
    构建多模态消息的 content 列表

    参数:
    - prompt: 文本提示词
    - image_urls: 图片 URL 列表（已解析）
    - video_urls: 视频 URL 列表（已解析）
    - audio_urls: 音频 URL 列表（已解析）
    - config: Omni 模型配置

    返回:
    - OpenAI 兼容的 content 列表
    """
    content = []

    # 添加图片
    for url in image_urls:
        content.append(
            {
                "type": "image_url",
                "image_url": {"url": url, "detail": config.image_detail},
            }
        )

    # 添加视频
    for url in video_urls:
        content.append(
            {
                "type": "video_url",
                "video_url": {
                    "url": url,
                    "detail": config.image_detail,
                    "max_frames": config.max_frames,
                    "fps": config.fps,
                },
            }
        )

    # 添加音频
    for url in audio_urls:
        content.append({"type": "audio_url", "audio_url": {"url": url}})

    # 添加文本提示（放在最后）
    content.append({"type": "text", "text": prompt})

    return content


def load_omni_tools(config: AIConfig) -> List[StructuredTool]:
    """加载多模态理解工具"""
    global _OMNI_CLIENT_CACHE, _OMNI_CONFIG_CACHE

    omni_cfg = config.media.omni
    if not omni_cfg.enable:
        return []

    if not omni_cfg.provider or not omni_cfg.model:
        return []

    if omni_cfg.provider not in config.providers:
        return []

    provider = config.providers[omni_cfg.provider]
    if not provider.api_key or not provider.base_url:
        return []

    # 使用双重检查锁定获取或创建客户端单例
    if _OMNI_CLIENT_CACHE is None:
        with _OMNI_CLIENT_LOCK:
            if _OMNI_CLIENT_CACHE is None:
                _OMNI_CLIENT_CACHE = OpenAI(
                    api_key=provider.api_key,
                    base_url=provider.base_url,
                    timeout=omni_cfg.request_timeout,
                )
                _OMNI_CONFIG_CACHE = omni_cfg

    client = _OMNI_CLIENT_CACHE
    omni_config = _OMNI_CONFIG_CACHE
    media_registry = get_media_registry()

    def _analyze_media(
        prompt: str,
        image_urls: List[str] | None = None,
        video_urls: List[str] | None = None,
        audio_urls: List[str] | None = None,
    ) -> str:
        """多模态内容理解"""
        data = MediaUnderstandingInput(
            prompt=prompt,
            image_urls=image_urls or [],
            video_urls=video_urls or [],
            audio_urls=audio_urls or [],
        )

        # 验证至少有一种媒体输入
        if not any([data.image_urls, data.video_urls, data.audio_urls]):
            return build_error_result(
                error_message="至少需要提供一种媒体输入（图片、视频或音频）"
            ).to_envelope(interface_type="omni")

        # 获取当前 session_id
        session_id = get_current_session()

        try:
            # 解析所有 URL（将 fileid:// 转换为真实 URL）
            resolved_image_urls = [
                _resolve_url(url, timeout=omni_config.request_timeout)
                for url in data.image_urls
            ]
            resolved_video_urls = [
                _resolve_url(url, timeout=omni_config.request_timeout)
                for url in data.video_urls
            ]
            resolved_audio_urls = [
                _resolve_url(url, timeout=omni_config.request_timeout)
                for url in data.audio_urls
            ]

            # 构建多模态消息
            content = _build_multimodal_content(
                prompt=data.prompt,
                image_urls=resolved_image_urls,
                video_urls=resolved_video_urls,
                audio_urls=resolved_audio_urls,
                config=omni_config,
            )

            # 调用 VLM API
            response = client.chat.completions.create(
                model=omni_config.model,
                messages=[{"role": "user", "content": content}],
            )

            # 提取 VLM 响应文本
            vlm_description = response.choices[0].message.content

            # 构建返回 parts：为每个输入媒体创建一个 part
            parts = []

            # 处理图片
            for original_url in data.image_urls:
                # 注册媒体到 registry 获取 file_id
                file_id = media_registry.register_upload(
                    session_id=session_id,
                    content_url=original_url,
                    resource_type="image",
                    content_text=vlm_description,
                    parameter={
                        "text_type": "media_understanding",
                        "original_prompt": data.prompt,
                    },
                )
                parts.append(
                    build_part(
                        content_type="image",
                        content_text=vlm_description,
                        file_id=file_id,
                        parameter={
                            "text_type": "media_understanding",
                            "original_prompt": data.prompt,
                        },
                    )
                )

            # 处理视频
            for original_url in data.video_urls:
                file_id = media_registry.register_upload(
                    session_id=session_id,
                    content_url=original_url,
                    resource_type="video",
                    content_text=vlm_description,
                    parameter={
                        "text_type": "media_understanding",
                        "original_prompt": data.prompt,
                    },
                )
                parts.append(
                    build_part(
                        content_type="video",
                        content_text=vlm_description,
                        file_id=file_id,
                        parameter={
                            "text_type": "media_understanding",
                            "original_prompt": data.prompt,
                        },
                    )
                )

            # 处理音频
            for original_url in data.audio_urls:
                file_id = media_registry.register_upload(
                    session_id=session_id,
                    content_url=original_url,
                    resource_type="audio",
                    content_text=vlm_description,
                    parameter={
                        "text_type": "media_understanding",
                        "original_prompt": data.prompt,
                    },
                )
                parts.append(
                    build_part(
                        content_type="audio",
                        content_text=vlm_description,
                        file_id=file_id,
                        parameter={
                            "text_type": "media_understanding",
                            "original_prompt": data.prompt,
                        },
                    )
                )

            # 返回成功结果
            return build_success_result(parts=parts).to_envelope(interface_type="omni")

        except Exception as e:
            return build_error_result(error_message=str(e)).to_envelope(
                interface_type="omni"
            )

    tool = StructuredTool(
        name="analyze_media",
        description=(
            "多模态内容理解工具，使用 Qwen3-Omni 模型分析图片、视频、音频内容。"
            "\n功能包括："
            "\n- 图片理解：描述图片内容、OCR 文字识别、图片对比分析"
            "\n- 视频理解：视频内容总结、动作识别、场景分析"
            "\n- 音频理解：语音转录、音频内容分析"
            "\n- 多模态融合：同时分析多种媒体类型"
            "\n使用时需提供分析提示词和至少一种媒体 URL。"
            "\n支持内部 fileid:// URL 自动解析。"
        ),
        args_schema=MediaUnderstandingInput,
        func=_analyze_media,
    )

    return [tool]


__all__ = ["load_omni_tools"]
