from __future__ import annotations


from typing import Any, Dict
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
from Backend.artificial_intelligence.service.concurrency import session_concurrency

logger = logging.getLogger(__name__)


def _extract_prompt(request_data: Dict[str, Any]) -> str:
    if "prompt" in request_data:
        return request_data.get("prompt", "")
    llm_content = request_data.get("llm_content")
    if isinstance(llm_content, list) and llm_content:
        parts = llm_content[0].get("part", [])
        prompt = "\n".join(
            p.get("content_text", "") for p in parts if p.get("content_type") == "text"
        ).strip()
        logger.debug(f"提取到 prompt: {prompt}")
        return prompt
    return ""


def handle_music_generation(payload: Any) -> str:
    """音乐生成三层结构。"""
    request_data: Dict[str, Any] = ensure_dict(payload)
    metadata = request_data.get("metadata", {})
    session_id = request_data.get("session_id") or "default"
    cfg = get_ai_config()

    # 使用统一的并发控制
    with session_concurrency(session_id, cfg) as acquired:
        if not acquired:
            return build_error_response(
                interface_type="music",
                session_id=session_id,
                metadata=metadata,
                exc=RuntimeError("并发繁忙，请稍后重试"),
            )
        return _handle_music_generation_inner(request_data, session_id, metadata, cfg)


def _handle_music_generation_inner(
    request_data: Dict[str, Any],
    session_id: str,
    metadata: Dict[str, Any],
    cfg,
) -> str:
    """音乐生成内部实现（在并发控制内执行）"""
    try:
        logger.debug(f"收到音乐生成请求: {request_data}")
        prompt = _extract_prompt(request_data)
        if not prompt:
            raise ValueError("缺少音乐生成的 prompt")

        from Backend.artificial_intelligence.tools.media.music_tools import (
            load_music_tools,
        )

        tools = load_music_tools(cfg)
        if not tools:
            raise RuntimeError("BGM音乐生成功能未启用或配置不完整")
        music_tool = tools[0]
        tool_params = {
            "prompt": prompt,
            "style": extract_parameter(request_data, "style", ""),
            "model": extract_parameter(request_data, "model", "V5"),
            "duration": extract_parameter(request_data, "duration", 20),
            "wait": extract_parameter(request_data, "wait", True),
            "max_wait_seconds": extract_parameter(
                request_data, "max_wait_seconds", 600
            ),
            "poll_interval": extract_parameter(request_data, "poll_interval", 5.0),
        }
        logger.debug(f"music_tool 参数: {tool_params}")
        with session_context(session_id) as sid:
            logger.debug(f"进入 session_context: {sid}")
            result_json = music_tool.func(**tool_params)
            session_id = sid
        logger.debug(f"music_tool 返回: {result_json}")

        # 解析 Tool 返回的 Envelope JSON
        tool_envelope = parse_tool_response(result_json)
        logger.debug(f"解析 tool_envelope: {tool_envelope}")

        # 检查错误
        if tool_envelope.get("error_code", 0) != 0:
            error_msg = tool_envelope.get("status_info", "未知错误")
            logger.error(f"音乐生成失败: {error_msg}")
            raise RuntimeError(f"音乐生成失败: {error_msg}")

        # 提取 llm_content
        llm_content = tool_envelope.get("llm_content", [])
        if not llm_content:
            logger.error("音乐生成未返回有效内容")
            raise RuntimeError("音乐生成未返回有效内容")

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
                if "music_style" in original_param:
                    cleaned_param["music_style"] = original_param["music_style"]
                if "duration" in original_param:
                    cleaned_param["duration"] = original_param["duration"]
                if cleaned_param:
                    cleaned_part["parameter"] = cleaned_param

            # 移除 None 值字段
            cleaned_part = {k: v for k, v in cleaned_part.items() if v is not None}
            cleaned_parts.append(cleaned_part)
        logger.debug(f"清洗后的 parts: {cleaned_parts}")

        if not cleaned_parts:
            logger.error("音乐生成未返回有效的音频部分")
            raise RuntimeError("音乐生成未返回有效的音频部分")

        return build_success_response(
            interface_type="music",
            session_id=session_id,
            metadata=metadata,
            parts=cleaned_parts,
        )
    except Exception as exc:  # noqa: BLE001
        logger.error(f"音乐生成异常: {exc}")
        return build_error_response(
            interface_type="music",
            session_id=session_id,
            metadata=metadata,
            exc=exc,
        )


__all__ = ["handle_music_generation"]
