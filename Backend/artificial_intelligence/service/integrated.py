# file: Backend/artificial_intelligence/service/integrated.py

from __future__ import annotations


import json
import time
import logging

from typing import Any, Dict, List, Optional
from langchain_core.messages import AIMessage, ToolMessage, BaseMessage, HumanMessage

from Backend.artificial_intelligence.agent.executor import fallback_completion
from Backend.artificial_intelligence.agent.interface import process_chat_request
from Backend.artificial_intelligence.service.common import (
    ensure_dict,
    build_error_response,
    build_success_response,
)

logger = logging.getLogger(__name__)


def _parse_tool_parts(content: str) -> List[Dict[str, Any]]:
    """
    [修改] 解析工具返回的完整 API 响应 Envelope。
    现在支持提取所有类型的 part (包括 text)，不仅仅是媒体。
    """
    found_parts = []
    try:
        # 1. 清洗 content
        clean_content = content.strip()
        if clean_content.startswith("```"):
            if clean_content.startswith("```json"):
                clean_content = clean_content[7:]
            else:
                clean_content = clean_content[3:]
            if clean_content.endswith("```"):
                clean_content = clean_content[:-3]

        # 2. 解析 JSON
        data = json.loads(clean_content.strip())
        logger.debug(f"解析工具内容成功: {data}")

        # 3. 钻取: llm_content -> list -> part -> list
        if isinstance(data, dict):
            llm_content = data.get("llm_content", [])
            if isinstance(llm_content, list):
                for item in llm_content:
                    parts = item.get("part", [])
                    if isinstance(parts, list):
                        for p in parts:
                            if isinstance(p, dict):
                                c_type = p.get("content_type")
                                if c_type in ["image", "audio", "video", "text"]:
                                    found_parts.append(p)
    except Exception as e:
        logger.error(f"工具内容解析失败: {e} 内容: {content}")
    return found_parts


def _extract_text_parts(msg: AIMessage) -> List[Dict[str, Any]]:
    """从 AIMessage 提取纯文本部分"""
    parts: List[Dict[str, Any]] = []
    content_str = ""

    if isinstance(msg.content, str):
        content_str = msg.content
    elif isinstance(msg.content, list):
        texts = []
        for block in msg.content:
            if isinstance(block, dict) and block.get("type") == "text":
                texts.append(block.get("text", ""))
        content_str = "\n".join(texts)

    if content_str:
        parts.append(
            {
                "content_type": "text",
                "content_text": content_str,
                "content_url": "",
                "parameter": {},
            }
        )
    logger.debug(f"提取文本部分: {parts}")
    return parts


def handle_integrated_entrance(payload: Any) -> str:
    """
    统一聊天接口
    执行逻辑：Assistant (Thought) -> Tool (Result) [挂载到前者]
    特殊情况：Tool (Text) -> 独立消息
    """
    request_data: Dict[str, Any] = ensure_dict(payload)
    metadata = request_data.get("metadata", {})

    try:
        logger.info("收到 integrated 请求")
        logger.debug(f"请求详情: {request_data}")
        llm_content = request_data.get("llm_content", [])
        if not isinstance(llm_content, list) or not llm_content:
            raise ValueError("llm_content 不能为空")

        # 运行 Agent
        result = process_chat_request(request_data)
        logger.debug(f"Agent 运行结果: {result}")
        messages: List[BaseMessage] = result["messages"]
        session_id = result["session_id"]
        pending_history = result["pending_history"]

        llm_content_list: List[Dict[str, Any]] = []

        # --- 1. 确定处理范围 ---
        start_index = 0
        for i in range(len(messages) - 1, -1, -1):
            if isinstance(messages[i], HumanMessage):
                start_index = i + 1
                break

        relevant_messages = messages[start_index:]
        logger.debug(f"相关消息: {relevant_messages}")

        # --- 2. 核心处理逻辑 ---
        last_assistant_entry: Optional[Dict[str, Any]] = None

        for msg in relevant_messages:
            if isinstance(msg, AIMessage):
                text_parts = _extract_text_parts(msg)
                if text_parts:
                    new_entry = {
                        "role": "assistant",
                        "interface_type": "integrated",
                        "sent_time_stamp": int(time.time()),
                        "part": text_parts,
                    }
                    llm_content_list.append(new_entry)
                    last_assistant_entry = new_entry
                    logger.debug(f"添加 AIMessage entry: {new_entry}")

            elif isinstance(msg, ToolMessage):
                tool_parts = _parse_tool_parts(msg.content)
                logger.debug(f"解析 ToolMessage 得到 parts: {tool_parts}")
                for part in tool_parts:
                    c_type = part.get("content_type")
                    if c_type in ["image", "audio", "video"]:
                        if last_assistant_entry is not None:
                            last_assistant_entry["part"].append(part)
                            logger.debug(f"挂载媒体 part 到上一个 entry: {part}")
                        else:
                            new_entry = {
                                "role": "assistant",
                                "interface_type": "integrated",
                                "sent_time_stamp": int(time.time()),
                                "part": [part],
                            }
                            llm_content_list.append(new_entry)
                            last_assistant_entry = new_entry
                            logger.debug(f"新建媒体 entry: {new_entry}")
                    elif c_type == "text":
                        new_entry = {
                            "role": "assistant",
                            "interface_type": "integrated",
                            "sent_time_stamp": int(time.time()),
                            "part": [part],
                        }
                        llm_content_list.append(new_entry)
                        last_assistant_entry = new_entry
                        logger.debug(f"新建文本 entry: {new_entry}")

        # --- Fallback 处理 ---
        if not llm_content_list:
            logger.warning("llm_content_list 为空，进入 fallback 处理")
            fallback_text = fallback_completion(pending_history)
            if not fallback_text:
                logger.error("Agent 未返回有效响应，fallback 也失败")
                raise ValueError("Agent 未返回有效响应")

            entry = {
                "role": "assistant",
                "interface_type": "integrated",
                "sent_time_stamp": int(time.time()),
                "part": [
                    {
                        "content_type": "text",
                        "content_text": fallback_text,
                        "content_url": "",
                        "parameter": {},
                    }
                ],
            }
            llm_content_list.append(entry)
            logger.debug(f"添加 fallback entry: {entry}")

        response = build_success_response(
            interface_type="integrated",
            session_id=session_id,
            metadata=metadata,
            llm_content=llm_content_list,
        )
        logger.info("integrated 请求处理完成")
        logger.debug(f"返回成功响应: {response}")
        return response

    except Exception as exc:
        session_id = request_data.get("session_id", "default")
        logger.error(f"处理 integrated 入口异常: {exc}")
        response = build_error_response(
            interface_type="integrated",
            session_id=session_id,
            metadata=metadata,
            exc=exc,
        )
        logger.debug(f"返回错误响应: {response}")
        return response


__all__ = ["handle_integrated_entrance"]
