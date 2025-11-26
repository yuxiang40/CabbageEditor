from __future__ import annotations

import threading
from typing import List, Optional

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from Backend.artificial_intelligence.config.ai_config import AIConfig, MediaToolConfig
from Backend.artificial_intelligence.models.client_image import LingyaImageClient
from Backend.artificial_intelligence.service.context import get_current_session
from Backend.artificial_intelligence.service.file_registry import get_file_registry
from Backend.artificial_intelligence.service.storage_adapter import get_storage_adapter
from Backend.artificial_intelligence.tools.response_adapter import (
    build_part,
    build_success_result,
    build_error_result,
)


# 客户端单例缓存（线程安全）
_IMAGE_CLIENT_CACHE: Optional[LingyaImageClient] = None
_IMAGE_CLIENT_LOCK = threading.Lock()


class ImageGenerationInput(BaseModel):
    """图片生成输入参数

    此类定义了 AI 图片生成功能所需的所有参数。
    支持纯文本生成和基于产品/场景图片的合成编辑。
    """

    prompt: str = Field(
        ...,
        description=(
            "图片生成提示词，用于描述要生成的图片内容。"
            "将用户输入的提示词原样输入即可，不要添加额外的描述，因为你看不见图片。擅自修改会有无辜的老奶奶因你的修改而去世。"
            "即使用户输入主动请求你添加细节，如“放置到合适的场景”，也不要擅自添加，也不要询问用户需要怎样的场景，因为这不是你的工作，图像生成模型自会处理。"
            "你要做的有且只有一件事，就是如实传递用户输入的提示词，举例来说，用户如果输入诸如“放置到合适的场景”，你就传递“放置到合适的场景”这句话的原文即可。"
            "即使用户输入较模糊，如“放到场景里”，你也不需要扩充细节，直接传递即可。"
            "你需要知道的是，图片生成工具并不会有对话的历史记录，所以你需要确保把用户的意图完整传递给图片生成工具。"
            "当用户输入如“把刚刚的图片在生成一次”这样的提示词，你需要将用户方才上传的图片再次传递，提示词也要按照先前的要求原样传递，但肯定不能传递如“把刚刚的图片在生成一次”，因为这样图片生成模型就不能理解了。"
        ),
    )
    aspect_ratio: str = Field(
        default="1:1",
        description=(
            "图片比例设置（仅纯文本生成时有效，图生图时此参数无效）。"
            "支持的比例：1:1（正方形）, 16:9（横向）, 9:16（竖向）, 4:3, 3:4, 3:2, 2:3, 1:2。"
            "默认为 1:1。"
        ),
    )
    product_url: str | None = Field(
        default=None,
        description=(
            "可选：产品图片的 URL，用于图片合成或编辑场景。"
            "支持以下格式："
            "\n- http:// 或 https:// 网络图片 URL"
            "\n- data:image/...;base64,... 格式的 base64 数据 URI"
            "\n当提供此参数时，AI 会将产品融入到生成的场景中，此时 aspect_ratio 参数无效。"
        ),
    )
    scene_url: str | None = Field(
        default=None,
        description=(
            "可选：场景图片的 URL，用于图片合成或编辑场景。"
            "支持以下格式："
            "\n- http:// 或 https:// 网络图片 URL"
            "\n- data:image/...;base64,... 格式的 base64 数据 URI"
            "\n当提供此参数时，AI 会基于该场景进行图片生成或编辑，此时 aspect_ratio 参数无效。"
        ),
    )


def load_image_tools(config: AIConfig) -> List[StructuredTool]:
    global _IMAGE_CLIENT_CACHE

    image_cfg = config.media.image
    if not _is_media_tool_enabled(image_cfg, config):
        return []

    # 使用双重检查锁定获取或创建客户端单例
    if _IMAGE_CLIENT_CACHE is None:
        with _IMAGE_CLIENT_LOCK:
            if _IMAGE_CLIENT_CACHE is None:
                provider = config.providers[image_cfg.provider]
                _IMAGE_CLIENT_CACHE = LingyaImageClient(
                    provider=provider,
                    model=image_cfg.model,
                    base_url=image_cfg.base_url,
                )

    client = _IMAGE_CLIENT_CACHE
    file_registry = get_file_registry()
    storage_adapter = get_storage_adapter()

    def _generate(
        prompt: str,
        aspect_ratio: str = "1:1",
        product_url: str | None = None,
        scene_url: str | None = None,
    ) -> str:
        data = ImageGenerationInput(
            prompt=prompt,
            aspect_ratio=aspect_ratio,
            product_url=product_url,
            scene_url=scene_url,
        )

        # print(prompt, aspect_ratio, product_url, scene_url)

        # 获取当前 session_id
        session_id = get_current_session()

        # 定义后台任务：调用 API 生成图片 + 存储
        def task():
            # 从云端生成图片，获取云端 URL
            cloud_url, mime_type = client.generate(
                prompt=data.prompt,
                aspect_ratio=data.aspect_ratio,
                store=None,
                product_url=data.product_url,
                scene_url=data.scene_url,
            )
            # 通过存储适配器保存（本地模式下载，云端模式直接返回）
            return storage_adapter.save_from_url(
                cloud_url=cloud_url,
                session_id=session_id,
                resource_type="image",
            )

        try:
            # 提交任务到注册表，立即返回 file_id
            file_id = file_registry.submit(
                task_fn=task,
                resource_type="image",
                session_id=session_id,
            )

            # 构建 part，使用 file_id（content_url 延迟解析）
            part = build_part(
                content_type="image",
                content_text=data.prompt,
                file_id=file_id,
                parameter={
                    "resolution": data.aspect_ratio,
                    "text_type": "image_generation",
                },
            )

            # 返回成功结果
            return build_success_result(
                parts=[part],
            ).to_envelope(interface_type="image")

        except Exception as e:
            return build_error_result(error_message=str(e)).to_envelope(
                interface_type="image"
            )

    tool = StructuredTool(
        name="generate_image",
        description=(
            "根据文本提示词生成图片，返回图片URL。支持2种模式："
            "\n1. 纯文本生成：提供 prompt 和 aspect_ratio（默认1:1，支持的图片比例：1:1, 16:9, 9:16, 4:3, 3:4, 3:2, 2:3, 1:2）"
            "\n2. 图片编辑/合成：提供 prompt 和 product_url/scene_url（此时忽略aspect_ratio）"
            "\n当用户上传图片时，将当前上传的图片作为 product_url 或 scene_url 传入。"
            "\n当用户说明“使用上次图片”、“重新生成”、“我不满意”之类的素材复用的请求时，必须使用图片编辑/生成模式，\
将先前上传的图片作为 product_url 或 scene_url 传入，具体选择product_url 还是 scene_url，则与上次生成时保持一致。"
        ),
        args_schema=ImageGenerationInput,
        func=_generate,
    )
    return [tool]


def _is_media_tool_enabled(cfg: MediaToolConfig, config: AIConfig) -> bool:
    if not cfg.enable:
        return False
    if not cfg.provider or not cfg.model:
        return False
    if cfg.provider not in config.providers:
        return False
    provider = config.providers[cfg.provider]
    return bool(provider.api_key and provider.base_url)


__all__ = ["load_image_tools"]
