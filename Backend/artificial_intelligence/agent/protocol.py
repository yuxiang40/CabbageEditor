# file: Backend/artificial_intelligence/agent/protocol.py

from __future__ import annotations
import json
import uuid
import time
import base64
import mimetypes

from typing import Any, Dict, List
from urllib.request import url2pathname
from urllib.parse import urlparse

from langchain_core.messages import AIMessage, ToolMessage

# [配置] 开启人工工具构造模式
USE_ARTIFICIAL_TOOL_FOR_MEDIA = True


def file_url_to_data_uri(file_url):
    """
    如果输入是 file:// URL，则转换为 Data URI (base64)；
    否则（如 http:// 或普通路径）原样返回输入。
    """
    # 1. 解析 URL
    parsed = urlparse(file_url)

    # [新增判定] 如果协议不是 file (例如 http, https, 或无协议头)，直接返回原字符串
    if parsed.scheme != "file":
        return file_url

    # 2. 转换为本地系统路径
    file_path = url2pathname(parsed.path)

    try:
        # 3. 自动判断 MIME 类型
        mime_type, _ = mimetypes.guess_type(file_path)
        if not mime_type:
            mime_type = "application/octet-stream"

        # 4. 读取并编码
        with open(file_path, "rb") as f:
            base64_data = base64.b64encode(f.read()).decode("utf-8")
            return f"data:{mime_type};base64,{base64_data}"

    except (FileNotFoundError, PermissionError):
        # 可选：如果文件不存在或无权读取，也可选择原样返回或抛出异常
        # 这里保持原样返回作为一种容错策略，或者你可以 raise
        return file_url


def extract_session_id(payload: Any, default_session: str) -> str:
    if isinstance(payload, dict):
        return str(payload.get("session_id") or default_session)
    return default_session


def extract_user_parts(payload: Any) -> List[Dict[str, Any]]:
    """提取用户输入中的 part 列表 (保持原逻辑)"""
    if isinstance(payload, dict) and "llm_content" in payload:
        llm_content = payload.get("llm_content", [])
        if isinstance(llm_content, list):
            for content in reversed(llm_content):
                if content.get("role") == "user":
                    return list(content.get("part", []))
    if isinstance(payload, str):
        return [{"content_type": "text", "content_text": payload}]
    return []


def wrap_part_as_tool_message(part: Dict[str, Any], session_id: str) -> ToolMessage:
    """
    将 part 封装为工具消息。
    构造一个符合 llms.txt 定义的完整 API 响应结构作为 content。

    Args:
        part: 媒体资源部分
        session_id: 当前会话ID (关键修正)
    """
    call_id = f"call_upload_{uuid.uuid4().hex[:8]}"

    envelope = {
        "session_id": session_id,
        "error_code": 0,
        "status_info": "success",
        "llm_content": [
            {
                "role": "tool",
                "interface_type": part.get("content_type", "unknown"),
                "sent_time_stamp": int(time.time()),
                "part": [part],
            }
        ],
        "metadata": {"source": "user_attachment"},
    }

    # 序列化整个 Envelope
    json_content = json.dumps(envelope, ensure_ascii=False)

    return ToolMessage(
        content=json_content, tool_call_id=call_id, name="upload_attachment_tool"
    )


def extract_assistant_messages(messages: List[Any]) -> List[AIMessage]:
    result: List[AIMessage] = []
    for msg in messages:
        if isinstance(msg, AIMessage):
            result.append(msg)
        elif isinstance(msg, dict) and msg.get("role") == "assistant":
            content = msg.get("content")
            if isinstance(content, str):
                content = [{"type": "text", "text": content}]
            result.append(AIMessage(content=content))
    return result


def extract_tool_media_parts(messages: List[Any]) -> List[Dict[str, Any]]:
    """
    从 Agent 返回的 messages 中提取工具产生的媒体 part

    遍历所有 ToolMessage，解析其 content（JSON 格式），
    提取 llm_content[].part[] 中 content_type 为 image/video/audio 的 part。

    Args:
        messages: Agent 返回的消息列表

    Returns:
        媒体 part 列表
    """
    media_parts: List[Dict[str, Any]] = []

    for msg in messages:
        # 只处理 ToolMessage
        if not isinstance(msg, ToolMessage):
            continue

        content = msg.content
        if not isinstance(content, str):
            continue

        try:
            envelope = json.loads(content)
        except (json.JSONDecodeError, TypeError):
            continue

        # 解析 llm_content
        llm_content = envelope.get("llm_content", [])
        if not isinstance(llm_content, list):
            continue

        for content_block in llm_content:
            parts = content_block.get("part", [])
            if not isinstance(parts, list):
                continue

            for part in parts:
                content_type = part.get("content_type")
                if content_type in ("image", "video", "audio"):
                    media_parts.append(part)

    return media_parts


def build_media_history_tool_message(
    parts: List[Dict[str, Any]],
    session_id: str,
) -> ToolMessage:
    """
    将媒体历史记录构造为汇总 ToolMessage

    Args:
        parts: 媒体 part 列表
        session_id: 会话 ID

    Returns:
        包含所有媒体资源的 ToolMessage
    """
    call_id = f"call_media_history_{uuid.uuid4().hex[:8]}"

    # 按类型分组统计
    type_counts: Dict[str, int] = {}
    for part in parts:
        ct = part.get("content_type", "unknown")
        type_counts[ct] = type_counts.get(ct, 0) + 1

    summary = ", ".join([f"{count}个{t}" for t, count in type_counts.items()])

    envelope = {
        "session_id": session_id,
        "error_code": 0,
        "status_info": "success",
        "llm_content": [
            {
                "role": "tool",
                "interface_type": "media_history",
                "sent_time_stamp": int(time.time()),
                "part": parts,
            }
        ],
        "metadata": {
            "source": "media_history",
            "summary": f"历史媒体资源汇总: {summary}",
            "total_count": len(parts),
        },
    }

    json_content = json.dumps(envelope, ensure_ascii=False)

    return ToolMessage(
        content=json_content,
        tool_call_id=call_id,
        name="media_history_tool",
    )


__all__ = [
    "extract_session_id",
    "extract_user_parts",
    "wrap_part_as_tool_message",
    "extract_assistant_messages",
    "extract_tool_media_parts",
    "build_media_history_tool_message",
    "file_url_to_data_uri",
    "USE_ARTIFICIAL_TOOL_FOR_MEDIA",
]
