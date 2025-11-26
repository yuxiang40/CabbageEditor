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


__all__ = [
    "extract_session_id",
    "extract_user_parts",
    "wrap_part_as_tool_message",
    "extract_assistant_messages",
    "file_url_to_data_uri",
    "USE_ARTIFICIAL_TOOL_FOR_MEDIA",
]
