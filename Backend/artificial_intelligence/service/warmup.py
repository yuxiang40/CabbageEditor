"""
AI 系统预热模块

在应用启动时预热所有缓存和连接，减少首次请求延迟。
设计目标：快速、并行、无阻塞。

预热内容：
0. 提示词覆盖（从 InnerAgentWorkflow 加载自定义提示词）
1. 配置加载（AI 配置、App 配置）
2. 存储单例（媒体存储、媒体注册表、会话存储、并发管理器）
3. HTTP 客户端连接池（图像、TTS、音乐）
4. Agent 缓存（包含 LLM 和工具链）

使用方式：
    from Backend.artificial_intelligence.service.warmup import warmup_all
    executor.submit(warmup_all)  # 后台线程执行
"""

from __future__ import annotations

import logging
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable, List, Tuple

logger = logging.getLogger(__name__)

# 提示词覆盖状态（避免重复应用）
_PROMPTS_APPLIED = False


# ---------------------------------------------------------------------------
# 分层预热函数
# ---------------------------------------------------------------------------


def warmup_prompts() -> None:
    """
    应用提示词覆盖（第零层，最先执行）

    从 InnerAgentWorkflow/prompts 目录加载自定义提示词，
    覆盖默认的 Agent 系统提示词和工具描述。

    注意：此函数幂等，多次调用只会执行一次。
    """
    global _PROMPTS_APPLIED
    if _PROMPTS_APPLIED:
        return

    try:
        # 定位 InnerAgentWorkflow/prompts 目录
        prompts_dir = (
            Path(__file__).parent.parent.parent.parent
            / "InnerAgentWorkflow"
            / "prompts"
        )

        if not prompts_dir.exists():
            logger.debug(f"提示词目录不存在: {prompts_dir}")
            return

        # 确保 InnerAgentWorkflow 在 sys.path 中
        inner_workflow_path = str(prompts_dir.parent.parent)
        if inner_workflow_path not in sys.path:
            sys.path.insert(0, inner_workflow_path)

        from InnerAgentWorkflow.prompts import apply_overrides

        apply_overrides()
        _PROMPTS_APPLIED = True
    except Exception as e:
        logger.debug(f"提示词覆盖跳过: {e}")


def warmup_configs() -> None:
    """
    预热配置单例（第一层，其他组件依赖配置）

    预热：
    - get_ai_config(): AI 专属配置（LLM、媒体工具等）
    - get_app_config(): 全局应用配置（路径等）
    """
    try:
        from Backend.artificial_intelligence.config.ai_config import get_ai_config

        get_ai_config()
    except Exception as e:
        logger.debug(f"AI 配置预热跳过: {e}")

    try:
        from config.app_config import get_app_config

        get_app_config()
    except Exception as e:
        logger.debug(f"App 配置预热跳过: {e}")


def warmup_storage() -> None:
    """
    预热存储和注册表单例（第二层）

    预热：
    - get_media_store(): 本地媒体存储管理器
    - get_media_registry(): 媒体资源注册表（含线程池）
    - get_conversation_store(): 会话历史存储
    - get_concurrency_manager(): 并发控制管理器
    """
    try:
        from Backend.local_storage.utils import get_media_store

        get_media_store()
    except Exception as e:
        logger.debug(f"媒体存储预热跳过: {e}")

    try:
        from Backend.artificial_intelligence.service.media_registry import (
            get_media_registry,
        )

        get_media_registry()
    except Exception as e:
        logger.debug(f"媒体注册表预热跳过: {e}")

    try:
        from Backend.artificial_intelligence.agent.conversation_store import (
            get_conversation_store,
        )

        get_conversation_store()
    except Exception as e:
        logger.debug(f"会话存储预热跳过: {e}")

    try:
        from Backend.artificial_intelligence.service.concurrency import (
            get_concurrency_manager,
        )

        get_concurrency_manager()
    except Exception as e:
        logger.debug(f"并发管理器预热跳过: {e}")


def warmup_http_clients() -> None:
    """
    预热 HTTP 客户端连接池（第二层，可与存储并行）

    预热：
    - _get_image_http_client(): 图像生成 HTTP 客户端
    - _get_tts_http_client(): TTS HTTP 客户端
    - _get_music_http_client(): 音乐生成 HTTP 客户端
    """
    try:
        from Backend.artificial_intelligence.models.client_image import (
            _get_image_http_client,
        )

        _get_image_http_client()
    except Exception as e:
        logger.debug(f"图像客户端预热跳过: {e}")

    try:
        from Backend.artificial_intelligence.models.client_speech import (
            _get_tts_http_client,
        )

        _get_tts_http_client()
    except Exception as e:
        logger.debug(f"TTS 客户端预热跳过: {e}")

    try:
        from Backend.artificial_intelligence.models.client_music import (
            _get_music_http_client,
        )

        _get_music_http_client()
    except Exception as e:
        logger.debug(f"音乐客户端预热跳过: {e}")


def warmup_agent() -> None:
    """
    预热 Agent 缓存（第三层，依赖配置）

    预热：
    - create_default_agent(): 默认 Agent（包含 LLM 实例和工具链）

    注意：这会创建 LLM 实例，但不会发送实际请求。
    """
    try:
        from Backend.artificial_intelligence.agent.executor import create_default_agent

        create_default_agent()
    except Exception as e:
        logger.debug(f"Agent 预热跳过: {e}")


# ---------------------------------------------------------------------------
# 统一预热入口
# ---------------------------------------------------------------------------


def warmup_all(*, parallel: bool = True) -> None:
    """
    预热所有组件（推荐入口）

    参数:
    - parallel: 是否并行预热（默认 True，加速启动）

    预热策略：
    1. 配置必须最先加载（其他组件依赖）
    2. 存储、HTTP 客户端可并行
    3. Agent 最后加载（依赖配置和部分存储）

    总耗时预估：
    - 串行: ~500ms（取决于配置复杂度和网络）
    - 并行: ~200ms
    """
    start_time = time.perf_counter()

    # 第零层：提示词覆盖（最先执行）
    warmup_prompts()
    prompts_time = time.perf_counter()

    # 第一层：配置（必须先完成）
    warmup_configs()
    config_time = time.perf_counter()

    if parallel:
        # 第二层：存储和 HTTP 客户端并行
        layer2_tasks: List[Tuple[str, Callable[[], None]]] = [
            ("storage", warmup_storage),
            ("http_clients", warmup_http_clients),
        ]
        with ThreadPoolExecutor(
            max_workers=2, thread_name_prefix="warmup_"
        ) as executor:
            futures = {executor.submit(fn): name for name, fn in layer2_tasks}
            for future in as_completed(futures):
                name = futures[future]
                try:
                    future.result()
                except Exception as e:
                    logger.warning(f"预热 {name} 失败: {e}")
    else:
        # 串行预热
        warmup_storage()
        warmup_http_clients()

    layer2_time = time.perf_counter()

    # 第三层：Agent
    warmup_agent()

    total_time = time.perf_counter() - start_time
    logger.info(
        f"系统预热完成: 提示词 {(prompts_time - start_time) * 1000:.1f}ms, "
        f"配置 {(config_time - prompts_time) * 1000:.1f}ms, "
        f"存储/客户端 {(layer2_time - config_time) * 1000:.1f}ms, "
        f"Agent {(time.perf_counter() - layer2_time) * 1000:.1f}ms, "
        f"总计 {total_time * 1000:.1f}ms"
    )


def warmup_minimal() -> None:
    """
    最小预热（仅提示词、配置和 Agent）

    适用于需要快速启动的场景，跳过存储和 HTTP 客户端预热。
    """
    start_time = time.perf_counter()

    warmup_prompts()
    warmup_configs()
    warmup_agent()

    total_time = time.perf_counter() - start_time
    logger.info(f"最小预热完成: {total_time * 1000:.1f}ms")


__all__ = [
    "warmup_prompts",
    "warmup_configs",
    "warmup_storage",
    "warmup_http_clients",
    "warmup_agent",
    "warmup_all",
    "warmup_minimal",
]
