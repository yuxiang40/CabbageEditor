"""
Agent 执行模块
负责 Agent 的创建、运行和备用完成逻辑

并发安全说明：
- Agent 本身是无状态的（状态在 messages 中传递）
- 使用 RLock 保护 Agent 创建过程
- 支持多用户并发调用
"""

from __future__ import annotations

import threading
from typing import Any, Dict, List

from langchain_core.messages import BaseMessage, SystemMessage
from langchain.agents import create_agent

from Backend.artificial_intelligence.config.ai_config import AIConfig, get_ai_config
from Backend.artificial_intelligence.models import get_chat_model
from Backend.artificial_intelligence.tools import load_tools


_CACHED_AGENT: Any = None
_AGENT_LOCK = threading.RLock()  # 保护 Agent 创建


def _build_agent(config: AIConfig) -> Any:
    """构建 Agent 实例（内部函数）"""
    chat_cfg = config.chat
    llm = get_chat_model(
        config,
        provider_name=chat_cfg.provider,
        model_name=chat_cfg.model,
        temperature=chat_cfg.temperature,
        request_timeout=chat_cfg.request_timeout,
    )
    tools = load_tools(config)
    return create_agent(
        model=llm,
        tools=tools,
        system_prompt=chat_cfg.system_prompt,
    )


def create_default_agent(force_reload: bool = False) -> Any:
    """
    创建或获取缓存的默认 Agent（线程安全）

    LangChain 的 ReAct Agent 本身是无状态的：
    - 状态（messages）在每次调用时传入
    - Agent 只负责推理和工具调用
    - 因此可以安全地在多线程间共享
    """
    global _CACHED_AGENT

    # 双重检查锁定模式
    if _CACHED_AGENT is None or force_reload:
        with _AGENT_LOCK:
            if _CACHED_AGENT is None or force_reload:
                _CACHED_AGENT = _build_agent(get_ai_config())

    return _CACHED_AGENT


def run_agent(messages: List[BaseMessage]) -> Dict[str, Any]:
    """
    运行 agent，接受标准的 LangChain BaseMessage 列表

    Args:
        messages: LangChain BaseMessage 列表（HumanMessage, AIMessage 等）

    Returns:
        Agent 执行结果 {"messages": [...]}
    """
    agent = create_default_agent()
    return agent.invoke({"messages": messages})


def stream_agent(messages: List[BaseMessage]):
    """
    流式运行 agent，逐步返回 AIMessage + 关联的 ToolMessage 组合

    Args:
        messages: LangChain BaseMessage 列表

    Yields:
        每个 yield 包含：{"messages": [AIMessage, ToolMessage, ...]}
        - 每次 yield 一个完整的推理步骤（AI思考 + 工具调用结果）
    """
    agent = create_default_agent()

    # 使用 stream_mode="updates" 获取每个节点的更新
    for chunk in agent.stream({"messages": messages}, stream_mode="updates"):
        # chunk 格式: {"node_name": {"messages": [new_messages]}}
        yield chunk


def fallback_completion(history: List[BaseMessage]) -> str:
    """
    备用完成方法：直接使用 LLM 而不经过 agent

    Args:
        history: 对话历史

    Returns:
        LLM 生成的文本内容
    """
    cfg = get_ai_config()
    chat_cfg = cfg.chat
    llm = get_chat_model(
        cfg,
        provider_name=chat_cfg.provider,
        model_name=chat_cfg.model,
        temperature=chat_cfg.temperature,
        request_timeout=chat_cfg.request_timeout,
    )

    # 添加系统提示
    prompt_messages: List[BaseMessage] = [
        SystemMessage(content=chat_cfg.system_prompt),
        *history,
    ]

    ai_message = llm.invoke(prompt_messages)
    content = ai_message.content or ""

    # content 为数组时提取 text
    if isinstance(content, list):
        content = "\n".join([b["text"] for b in content if b.get("type") == "text"])

    print(f"[Fallback] {content}")
    return content


__all__ = [
    "create_default_agent",
    "run_agent",
    "stream_agent",
    "fallback_completion",
]
