from __future__ import annotations


from typing import Any, Dict, List
import logging

from Backend.artificial_intelligence.config.ai_config import get_ai_config

from Backend.artificial_intelligence.service.common import (
    ensure_dict,
    build_error_response,
    build_success_response,
    session_context,
    extract_parameter,
    parse_tool_response,
)

logger = logging.getLogger(__name__)


def _extract_prompt_from_llm_content(data: Dict[str, Any]) -> str:
    llm_content = data.get("llm_content")
    if not isinstance(llm_content, list) or not llm_content:
        return ""
    first = llm_content[0]
    parts = first.get("part", [])
    prompt = "".join(
        p.get("content_text", "") for p in parts if p.get("content_type") == "text"
    ).strip()
    logger.debug(f"提取到 prompt: {prompt}")
    return prompt


def _extract_images(request_data: Dict[str, Any]) -> List[str]:
    """从 llm_content 中提取图片 URL 列表。

    规则：
    1. 遍历 llm_content[0]["part"] 中的所有 image 类型 part。
    2. 按顺序收集所有图片 URL，图片用途由生成模型自行理解。
    """
    llm_content = request_data.get("llm_content", [])
    if not isinstance(llm_content, list) or not llm_content:
        return []

    parts = llm_content[0].get("part", [])
    image_urls: List[str] = []

    for part in parts:
        if part.get("content_type") != "image":
            continue
        url = part.get("content_url")
        if url:
            image_urls.append(url)

    logger.debug(f"提取到图片 URL 列表: {image_urls}")
    return image_urls


def handle_image_generation(payload: Any) -> str:
    """图像生成，返回三层结构。"""
    request_data: Dict[str, Any] = ensure_dict(payload)
    session_id = request_data.get("session_id") or "default"
    metadata = request_data.get("metadata", {})
    try:
        logger.debug(f"收到图像生成请求: {request_data}")
        prompt = _extract_prompt_from_llm_content(request_data)
        if not prompt:
            raise ValueError("缺少图像生成的 prompt")

        cfg = get_ai_config()
        from Backend.artificial_intelligence.tools.media.image_tools import (
            load_image_tools,
        )

        tools = load_image_tools(cfg)
        if not tools:
            raise RuntimeError("图像生成功能未启用或配置不完整")

        image_tool = tools[0]

        # 提取图片 URL 列表
        image_urls = _extract_images(request_data)
        logger.debug(f"提取到图片 URL 列表: {image_urls}")

        # 提取参数：图生图时忽略 aspect_ratio
        aspect_ratio = "1:1"
        if not image_urls:
            # 仅文生图时使用 aspect_ratio
            aspect_ratio = extract_parameter(request_data, "aspect_ratio", "1:1")
            # 兼容 resolution 参数
            if not aspect_ratio or aspect_ratio == "1:1":
                res = extract_parameter(request_data, "resolution")
                if res:
                    aspect_ratio = res
        logger.debug(f"使用 aspect_ratio: {aspect_ratio}")

        # 提取 image_size 参数（仅对 nano-banana-pro 模型有效）
        image_size = extract_parameter(request_data, "image_size", "1K")
        logger.debug(f"使用 image_size: {image_size}")

        with session_context(session_id) as sid:
            logger.debug(f"进入 session_context: {sid}")
            result_json = image_tool.func(
                prompt=prompt,
                aspect_ratio=aspect_ratio,
                image_urls=image_urls if image_urls else None,
                image_size=image_size,
            )
            session_id = sid  # 使用实际上下文 session
        logger.debug(f"image_tool 返回: {result_json}")

        # 解析 Tool 返回的 Envelope JSON
        tool_envelope = parse_tool_response(result_json)
        logger.debug(f"解析 tool_envelope: {tool_envelope}")

        # 检查错误
        if tool_envelope.get("error_code", 0) != 0:
            error_msg = tool_envelope.get("status_info", "未知错误")
            logger.error(f"图像生成失败: {error_msg}")
            raise RuntimeError(f"图像生成失败: {error_msg}")

        # 提取 llm_content
        llm_content = tool_envelope.get("llm_content", [])
        if not llm_content:
            logger.error("图像生成未返回有效内容")
            raise RuntimeError("图像生成未返回有效内容")

        # 提取并清洗 parts
        original_parts = llm_content[0].get("part", [])
        cleaned_parts = []
        for part in original_parts:
            cleaned_part = {
                "content_type": part.get("content_type"),
                "content_url": part.get("content_url"),
                "content_text": part.get("content_text", ""),
            }
            # 严格过滤 parameter
            if "parameter" in part:
                original_param = part["parameter"]
                cleaned_param = {}
                if "resolution" in original_param:
                    cleaned_param["resolution"] = original_param["resolution"]
                if "image_size" in original_param:
                    cleaned_param["image_size"] = original_param["image_size"]
                if cleaned_param:
                    cleaned_part["parameter"] = cleaned_param

            # 移除 None 值字段
            cleaned_part = {k: v for k, v in cleaned_part.items() if v is not None}
            cleaned_parts.append(cleaned_part)
        logger.debug(f"清洗后的 parts: {cleaned_parts}")

        if not cleaned_parts:
            logger.error("图像生成未返回有效的图片部分")
            raise RuntimeError("图像生成未返回有效的图片部分")

        return build_success_response(
            interface_type="image",
            session_id=session_id,
            metadata=metadata,
            parts=cleaned_parts,
        )
    except Exception as exc:  # noqa: BLE001
        logger.error(f"图像生成异常: {exc}")
        return build_error_response(
            interface_type="image",
            session_id=session_id,
            metadata=metadata,
            exc=exc,
        )


__all__ = ["handle_image_generation"]
