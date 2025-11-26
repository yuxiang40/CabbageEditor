"""
文件 URL 注册表

管理 file_id -> Future[url] 映射，支持延迟解析。
工具层提交任务后立即返回 file_id，耗时操作（API 轮询 + 下载）在后台线程执行。
仅在返回前端 JSON 或发送给 LLM API 时阻塞等待并解析为真实 URL。
"""

from __future__ import annotations

import os
import logging
import threading
import uuid
from concurrent.futures import (
    Future,
    ThreadPoolExecutor,
    TimeoutError as FutureTimeoutError,
)
from dataclasses import dataclass
from enum import Enum
from typing import Callable, Dict, List, Optional

logger = logging.getLogger(__name__)


class TaskStatus(Enum):
    """任务状态"""

    PENDING = "pending"
    DONE = "done"
    ERROR = "error"


@dataclass
class TaskRecord:
    """任务记录"""

    file_id: str
    future: Future
    resource_type: str
    session_id: str
    error: Optional[str] = None


class FileRegistry:
    """
    文件 URL 注册表（单例）

    管理 file_id -> Future[url] 映射，支持：
    - submit(): 提交任务到线程池，立即返回 file_id
    - resolve(): 阻塞等待任务完成，返回 URL
    - resolve_batch(): 批量解析
    - get_status(): 非阻塞查询状态
    """

    _instance: Optional["FileRegistry"] = None
    _lock = threading.Lock()

    def __new__(cls) -> "FileRegistry":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return

        # 线程池大小：默认 4，可通过环境变量覆盖
        max_workers = int(os.environ.get("FILE_REGISTRY_WORKERS", "4"))
        self._executor = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="file_registry_"
        )
        self._tasks: Dict[str, TaskRecord] = {}
        self._tasks_lock = threading.Lock()
        self._initialized = True

        logger.info(f"FileRegistry 初始化完成，线程池大小: {max_workers}")

    def _generate_file_id(self) -> str:
        """生成 12 位十六进制 file_id"""
        return uuid.uuid4().hex[:12]

    def submit(
        self,
        task_fn: Callable[[], str],
        resource_type: str,
        session_id: str,
    ) -> str:
        """
        提交任务到线程池，立即返回 file_id

        参数:
        - task_fn: 无参 callable，执行后返回最终 URL
        - resource_type: 资源类型（image/video/audio）
        - session_id: 会话 ID

        返回:
        - file_id: 12 位十六进制字符串
        """
        file_id = self._generate_file_id()

        def wrapped_task() -> str:
            try:
                result = task_fn()
                logger.info(f"[{file_id}] 任务完成: {resource_type}")
                return result
            except Exception as e:
                logger.error(f"[{file_id}] 任务失败: {e}", exc_info=True)
                # 记录错误信息
                with self._tasks_lock:
                    if file_id in self._tasks:
                        self._tasks[file_id].error = str(e)
                raise

        future = self._executor.submit(wrapped_task)

        record = TaskRecord(
            file_id=file_id,
            future=future,
            resource_type=resource_type,
            session_id=session_id,
        )

        with self._tasks_lock:
            self._tasks[file_id] = record

        logger.debug(f"[{file_id}] 任务已提交: {resource_type}, session={session_id}")
        return file_id

    def resolve(self, file_id: str, timeout: float = 600.0) -> str:
        """
        阻塞等待任务完成，返回 URL

        参数:
        - file_id: 任务 ID
        - timeout: 超时时间（秒），默认 600 秒

        返回:
        - url: 最终 URL（本地 file:// 或云端 http(s)://）

        异常:
        - KeyError: file_id 不存在
        - TimeoutError: 任务超时
        - RuntimeError: 任务执行失败
        """
        with self._tasks_lock:
            if file_id not in self._tasks:
                raise KeyError(f"未知的 file_id: {file_id}")
            record = self._tasks[file_id]

        try:
            url = record.future.result(timeout=timeout)
            return url
        except FutureTimeoutError:
            raise TimeoutError(f"任务 {file_id} 超时（{timeout}秒）")
        except Exception as e:
            # 获取记录的错误信息
            error_msg = record.error or str(e)
            raise RuntimeError(f"任务 {file_id} 失败: {error_msg}") from e

    def resolve_batch(
        self,
        file_ids: List[str],
        timeout: float = 600.0,
    ) -> Dict[str, str]:
        """
        批量解析 file_ids

        参数:
        - file_ids: file_id 列表
        - timeout: 总超时时间（秒）

        返回:
        - {file_id: url} 映射

        注意:
        - 如果某个任务失败，会抛出异常
        - 所有任务共享同一个超时时间
        """
        results = {}
        for fid in file_ids:
            results[fid] = self.resolve(fid, timeout=timeout)
        return results

    def get_status(self, file_id: str) -> TaskStatus:
        """
        非阻塞查询任务状态

        参数:
        - file_id: 任务 ID

        返回:
        - TaskStatus: PENDING / DONE / ERROR
        """
        with self._tasks_lock:
            if file_id not in self._tasks:
                raise KeyError(f"未知的 file_id: {file_id}")
            record = self._tasks[file_id]

        if not record.future.done():
            return TaskStatus.PENDING

        try:
            record.future.result(timeout=0)
            return TaskStatus.DONE
        except Exception:
            return TaskStatus.ERROR

    def cleanup(self, file_id: str) -> None:
        """
        清理已完成的任务记录

        参数:
        - file_id: 任务 ID
        """
        with self._tasks_lock:
            self._tasks.pop(file_id, None)

    def cleanup_session(self, session_id: str) -> int:
        """
        清理指定会话的所有任务记录

        参数:
        - session_id: 会话 ID

        返回:
        - 清理的任务数量
        """
        count = 0
        with self._tasks_lock:
            to_remove = [
                fid
                for fid, record in self._tasks.items()
                if record.session_id == session_id and record.future.done()
            ]
            for fid in to_remove:
                del self._tasks[fid]
                count += 1
        return count

    def shutdown(self, wait: bool = True) -> None:
        """
        关闭线程池

        参数:
        - wait: 是否等待所有任务完成
        """
        self._executor.shutdown(wait=wait)
        logger.info("FileRegistry 已关闭")


# 模块级便捷函数
_registry: Optional[FileRegistry] = None
_registry_lock = threading.Lock()


def get_file_registry() -> FileRegistry:
    """获取 FileRegistry 单例"""
    global _registry
    if _registry is None:
        with _registry_lock:
            if _registry is None:
                _registry = FileRegistry()
    return _registry


__all__ = [
    "FileRegistry",
    "TaskStatus",
    "get_file_registry",
]
