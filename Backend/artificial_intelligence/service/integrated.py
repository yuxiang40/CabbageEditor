# file: Backend/artificial_intelligence/service/integrated.py

from __future__ import annotations


import json
import time
import logging

from typing import Any, Dict, List, Optional
from langchain_core.messages import AIMessage, ToolMessage, BaseMessage, HumanMessage

from Backend.artificial_intelligence.agent.executor import (
    fallback_completion,
    stream_agent,
)
from Backend.artificial_intelligence.agent.interface import process_chat_request
from Backend.artificial_intelligence.config.ai_config import get_ai_config
from Backend.artificial_intelligence.service.common import (
    ensure_dict,
    build_error_response,
    build_success_response,
)
from Backend.artificial_intelligence.service.concurrency import session_concurrency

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
    session_id = request_data.get("session_id", "default")
    cfg = get_ai_config()

    # 使用统一的并发控制
    with session_concurrency(session_id, cfg) as acquired:
        if not acquired:
            return build_error_response(
                interface_type="integrated",
                session_id=session_id,
                metadata=metadata,
                exc=RuntimeError("并发繁忙，请稍后重试"),
            )
        return _handle_integrated_entrance_inner(request_data, session_id, metadata)


def _handle_integrated_entrance_inner(
    request_data: Dict[str, Any],
    session_id: str,
    metadata: Dict[str, Any],
) -> str:
    """统一聊天接口内部实现（在并发控制内执行）"""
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


def handle_integrated_entrance_stream(payload: Any):
    """
    流式统一聊天接口
    逐步返回：每个 AIMessage + 关联的 ToolMessage 作为一个完整的响应单元

    Yields:
        每个 yield 是一个完整的 JSON 响应字符串，包含一个 llm_content entry
    """
    request_data: Dict[str, Any] = ensure_dict(payload)
    metadata = request_data.get("metadata", {})
    session_id = request_data.get("session_id", "default")
    cfg = get_ai_config()

    # 使用统一的并发控制
    with session_concurrency(session_id, cfg) as acquired:
        if not acquired:
            error_response = build_error_response(
                interface_type="integrated",
                session_id=session_id,
                metadata=metadata,
                exc=RuntimeError("并发繁忙，请稍后重试"),
            )
            yield error_response
            return

        # 在并发控制内执行流式处理
        yield from _handle_integrated_entrance_stream_inner(
            request_data, session_id, metadata
        )


def _handle_integrated_entrance_stream_inner(
    request_data: Dict[str, Any],
    session_id: str,
    metadata: Dict[str, Any],
):
    """流式统一聊天接口内部实现（在并发控制内执行）"""
    try:
        logger.info("收到 integrated stream 请求")
        logger.debug(f"请求详情: {request_data}")
        llm_content = request_data.get("llm_content", [])
        if not isinstance(llm_content, list) or not llm_content:
            raise ValueError("llm_content 不能为空")

        # 获取 session_id 和准备历史
        from Backend.artificial_intelligence.agent.protocol import (
            extract_session_id,
            extract_user_parts,
            wrap_part_as_tool_message,
            build_media_history_tool_message,
            USE_ARTIFICIAL_TOOL_FOR_MEDIA,
            file_url_to_data_uri,
            extract_tool_media_parts,
        )
        from Backend.artificial_intelligence.agent.conversation import (
            default_session_id,
            get_history,
            update_history,
        )
        from Backend.artificial_intelligence.service.media_registry import (
            get_media_registry,
        )

        session_id = extract_session_id(request_data, default_session_id())
        stored_history = get_history(session_id)
        raw_parts = extract_user_parts(request_data)
        media_registry = get_media_registry()

        # 构建用户消息
        human_content_blocks: List[Dict[str, Any]] = []
        artificial_tool_messages: List[ToolMessage] = []
        uploaded_media_parts: List[Dict[str, Any]] = []

        for part in raw_parts:
            c_type = part.get("content_type")
            if c_type == "text":
                text = part.get("content_text", "").strip()
                if text:
                    human_content_blocks.append({"type": "text", "text": text})
            elif c_type in ["image", "video", "audio"]:
                url = part.get("content_url")
                if url:
                    uploaded_media_parts.append(part)
                    if USE_ARTIFICIAL_TOOL_FOR_MEDIA:
                        tool_msg = wrap_part_as_tool_message(part, session_id)
                        artificial_tool_messages.append(tool_msg)
                        if human_content_blocks:
                            human_content_blocks[0][
                                "text"
                            ] += f"[PS: 前文的工具信息包含上传的{c_type}。]"
                    else:
                        if c_type == "image":
                            human_content_blocks.append(
                                {
                                    "type": "image_url",
                                    "image_url": {"url": file_url_to_data_uri(url)},
                                }
                            )

        # 获取历史媒体资源
        media_history_parts = media_registry.get_session_parts(
            session_id, resolved_only=True
        )
        media_history_message: List[ToolMessage] = []
        if media_history_parts:
            media_history_message = [
                build_media_history_tool_message(media_history_parts, session_id)
            ]

        # 注册用户上传的媒体
        if uploaded_media_parts:
            media_registry.register_uploads(session_id, uploaded_media_parts)

        if not human_content_blocks:
            human_content_blocks.append(
                {"type": "text", "text": "[Attachment Uploaded]"}
            )

        current_human_message = HumanMessage(content=human_content_blocks)

        # 构建完整历史
        pending_history = [
            *stored_history,
            *media_history_message,
            *artificial_tool_messages,
            current_human_message,
        ]

        # 流式执行 Agent
        accumulated_messages = list(pending_history)
        last_assistant_entry: Optional[Dict[str, Any]] = None

        for chunk in stream_agent(pending_history):
            # chunk 格式: {"node_name": {"messages": [new_messages]}}
            for node_name, node_data in chunk.items():
                new_messages = node_data.get("messages", [])
                if not new_messages:
                    continue

                accumulated_messages.extend(new_messages)

                # 处理新消息
                for msg in new_messages:
                    if isinstance(msg, AIMessage):
                        # 创建新的 assistant entry
                        text_parts = _extract_text_parts(msg)
                        if text_parts:
                            last_assistant_entry = {
                                "role": "assistant",
                                "interface_type": "integrated",
                                "sent_time_stamp": int(time.time()),
                                "part": text_parts,
                            }
                            logger.debug(
                                f"[Stream] 创建 AIMessage entry: {last_assistant_entry}"
                            )

                    elif (
                        isinstance(msg, ToolMessage)
                        and last_assistant_entry is not None
                    ):
                        # 将工具结果附加到当前 assistant entry
                        tool_parts = _parse_tool_parts(msg.content)
                        logger.debug(f"[Stream] 解析 ToolMessage: {tool_parts}")

                        # 解析 parts 中的 fileid:// URL（流式输出也需要返回真实 URL 给用户）
                        from Backend.artificial_intelligence.tools.response_adapter import resolve_parts
                        try:
                            tool_parts = resolve_parts(tool_parts, timeout=600.0)
                            logger.debug(f"[Stream] 解析后的 tool_parts: {tool_parts}")
                        except Exception as e:
                            logger.warning(f"[Stream] 解析 tool_parts 中的 file_id 失败: {e}")

                        for part in tool_parts:
                            c_type = part.get("content_type")
                            if c_type in ["image", "audio", "video", "text"]:
                                last_assistant_entry["part"].append(part)
                                logger.debug(f"[Stream] 附加工具输出到 entry: {part}")

                        # 工具执行完成，发送这个完整的组合
                        response = build_success_response(
                            interface_type="integrated",
                            session_id=session_id,
                            metadata=metadata,
                            llm_content=[last_assistant_entry],
                        )
                        logger.debug(f"[Stream] Yield 组合响应: {response}")
                        yield response
                        last_assistant_entry = None

        # 如果最后还有未发送的 AIMessage（没有工具调用）
        if last_assistant_entry is not None:
            response = build_success_response(
                interface_type="integrated",
                session_id=session_id,
                metadata=metadata,
                llm_content=[last_assistant_entry],
            )
            logger.debug(f"[Stream] Yield 最终响应: {response}")
            yield response

        # 提取工具生成的媒体并注册
        tool_media_parts = extract_tool_media_parts(accumulated_messages)
        if tool_media_parts:
            media_registry.register_uploads(session_id, tool_media_parts)

        # 保存历史
        update_history(session_id, accumulated_messages)
        logger.info("integrated stream 请求处理完成")

    except Exception as exc:
        logger.error(f"处理 integrated stream 入口异常: {exc}", exc_info=True)
        error_response = build_error_response(
            interface_type="integrated",
            session_id=session_id,
            metadata=metadata,
            exc=exc,
        )
        yield error_response


__all__ = ["handle_integrated_entrance", "handle_integrated_entrance_stream"]
