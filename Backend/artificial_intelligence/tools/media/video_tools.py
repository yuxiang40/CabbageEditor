"""
视频生成工具
提供基于 LangChain 的视频生成功能（图生视频）
"""

from __future__ import annotations

import os
import threading
import logging
from typing import List, Optional

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from Backend.artificial_intelligence.config.ai_config import AIConfig, MediaToolConfig
from Backend.artificial_intelligence.models.client_video import DashScopeVideoClient
from Backend.artificial_intelligence.models.utils import resize_image_with_constraints
from Backend.artificial_intelligence.service.context import get_current_session
from Backend.artificial_intelligence.service.media_registry import get_media_registry
from Backend.artificial_intelligence.service.storage_adapter import get_storage_adapter
from Backend.artificial_intelligence.tools.response_adapter import (
    build_part,
    build_success_result,
    build_error_result,
)

logger = logging.getLogger(__name__)

# 客户端单例缓存（线程安全）
_VIDEO_CLIENT_CACHE: Optional[DashScopeVideoClient] = None
_VIDEO_CLIENT_LOCK = threading.Lock()


class VideoGenerationInput(BaseModel):
    """视频生成输入参数

    此类定义了图生视频功能所需的所有参数。
    支持基于单张图片和文本提示词生成动态视频内容。
    """

    prompt: str = Field(
        ...,
        description=(
            "视频生成提示词，用于描述要生成的视频内容。"
            "应详细描述视频中的动作、场景、运动方式、氛围等元素。"
            "例如：'镜头缓慢推进，树叶在微风中轻轻摇曳，阳光透过枝叶洒下斑驳光影'。"
            "提示词越详细，生成的视频效果越精确。"
        ),
    )
    image_url: str = Field(
        ...,
        description=(
            "输入图片的 URL，作为视频生成的起始帧。支持以下格式："
            "\n1) http:// 或 https:// - 网络图片 URL；"
            "\n2) file:// - 本地文件路径（需要是绝对路径）。"
            "\n注意：图片会被解析并转换为模型可接受的格式，如果图片无法加载将返回错误。"
        ),
    )
    resolution: str = Field(
        default="720P",
        description=(
            "视频输出分辨率，影响视频清晰度和文件大小。"
            "支持三种规格："
            "\n- '480P'：标清，文件较小，生成速度较快；"
            "\n- '720P'：高清，平衡质量与性能（默认推荐）；"
            "\n- '1080P'：全高清，最佳画质但文件较大，生成时间较长。"
            "\n注意：必须使用准确的字符串值（区分大小写），否则会返回参数错误。"
        ),
    )
    prompt_extend: bool = Field(
        default=True,
        description=(
            "是否启用提示词智能扩展功能。"
            "当设置为 True 时，模型会自动优化和扩展用户的提示词，补充更多细节以提升生成质量。"
            "扩展后的提示词会在返回结果的 'actual_prompt' 字段中体现，"
            "原始提示词会保留在 'orig_prompt' 字段中。"
            "建议保持默认开启以获得更好的视频效果。"
        ),
    )


def load_video_tools(config: AIConfig) -> List[StructuredTool]:
    """
    加载视频生成工具

    参数:
    - config: 应用配置

    返回:
    - LangChain StructuredTool 列表
    """
    global _VIDEO_CLIENT_CACHE

    video_cfg = config.media.video
    if not _is_media_tool_enabled(video_cfg, config):
        return []

    # 使用双重检查锁定获取或创建客户端单例
    if _VIDEO_CLIENT_CACHE is None:
        with _VIDEO_CLIENT_LOCK:
            if _VIDEO_CLIENT_CACHE is None:
                provider = config.providers[video_cfg.provider]
                _VIDEO_CLIENT_CACHE = DashScopeVideoClient(
                    provider=provider,
                    model=video_cfg.model or "wan2.2-i2v-flash",
                    base_url=video_cfg.base_url,
                )

    client = _VIDEO_CLIENT_CACHE
    media_registry = get_media_registry()
    storage_adapter = get_storage_adapter()

    def _generate_video(
        prompt: str,
        image_url: str,
        resolution: str = "720P",
        prompt_extend: bool = True,
    ) -> str:
        """图生视频：根据图片和提示词生成视频。"""
        data = VideoGenerationInput(
            prompt=prompt,
            image_url=image_url,
            resolution=resolution,
            prompt_extend=prompt_extend,
        )

        # 验证分辨率参数
        valid_resolutions = {"480P", "720P", "1080P"}
        if data.resolution not in valid_resolutions:
            return build_error_result(
                error_message=f"无效的分辨率: {data.resolution}，支持的值: {', '.join(valid_resolutions)}"
            ).to_envelope(interface_type="video")

        # 验证图片 URL 是否存在
        if not data.image_url or not data.image_url.strip():
            return build_error_result(
                error_message="图生视频必须提供图片 URL"
            ).to_envelope(interface_type="video")

        # 准备图片 URL
        input_image_url = data.image_url

        # 如果是 fileid:// URL，解析为真实 URL
        if input_image_url.startswith("fileid://"):
            file_id = input_image_url[9:]  # 提取 "fileid://" 后的部分
            try:
                input_image_url = media_registry.resolve(file_id, timeout=600.0)
                logger.debug(f"解析 file_id {file_id} -> {input_image_url}")
            except Exception as e:
                logger.error(f"解析 file_id {file_id} 失败: {e}")
                return build_error_result(
                    error_message=f"无法解析图片 file_id: {e}"
                ).to_envelope(interface_type="video")

        # 如果是本地文件，尝试压缩以避免上传超时
        if input_image_url.startswith("file://"):
            try:
                local_path = input_image_url[7:]
                if os.path.exists(local_path):
                    # 压缩图片 (限制最大边长 1280，兼顾质量和速度)
                    resized_path = resize_image_with_constraints(
                        local_path, max_size=1280
                    )
                    input_image_url = f"file://{resized_path}"
            except Exception as e:
                logger.warning(f"图片压缩失败: {e}")

        # 获取当前 session_id
        session_id = get_current_session()

        # 定义后台任务：调用 API 生成视频 + 存储
        def task():
            result = client.generate_video_from_image(
                prompt=data.prompt,
                image_url=input_image_url,
                resolution=data.resolution,
                prompt_extend=data.prompt_extend,
                max_wait_seconds=600,
                poll_interval=5.0,
            )

            # 获取云端 URL
            cloud_url = result.get("output", {}).get("video_url")
            if not cloud_url:
                raise RuntimeError("视频生成成功但未返回 URL")

            # 通过存储适配器保存（本地模式下载，云端模式直接返回）
            return storage_adapter.save_from_url(
                cloud_url=cloud_url,
                session_id=session_id,
                resource_type="video",
            )

        try:
            # 提交任务到注册表，立即返回 file_id
            file_id = media_registry.submit(
                task_fn=task,
                resource_type="video",
                session_id=session_id,
                content_text=data.prompt,
            )

            # 构建 part，使用 file_id（content_url 延迟解析）
            part = build_part(
                content_type="video",
                content_text=data.prompt,
                file_id=file_id,
                parameter={
                    "resolution": data.resolution,
                },
            )

            # 返回成功结果
            return build_success_result(
                parts=[part],
            ).to_envelope(interface_type="video")

        except Exception as e:
            logger.error(f"视频生成失败: {e}", exc_info=True)
            return build_error_result(error_message=str(e)).to_envelope(
                interface_type="video"
            )

    tool = StructuredTool(
        name="generate_video_from_image",
        description=(
            "根据图片和文本提示词生成视频（图生视频），返回云端视频 URL。"
            "输入需要包含："
            "1) 视频生成提示词（描述动作、场景、运动等）；"
            "2) 输入图片的 URL（支持HTTP(S) URL 或 file:// URL）。"
            "可选参数包括分辨率（480P/720P/1080P，默认720P）和提示词扩展开关（默认开启）。"
        ),
        args_schema=VideoGenerationInput,
        func=_generate_video,
    )

    return [tool]


def _is_media_tool_enabled(cfg: MediaToolConfig, config: AIConfig) -> bool:
    """检查媒体工具是否启用"""
    if not cfg.enable:
        return False
    if not cfg.provider or not cfg.model:
        return False
    if cfg.provider not in config.providers:
        return False
    provider = config.providers[cfg.provider]
    return bool(provider.api_key)


__all__ = ["load_video_tools"]
