"""
媒体资源注册表（MediaResourceRegistry）

统一管理所有媒体资源（图片、视频、音频）的 file_id -> URL 映射。
合并原 FileRegistry（异步任务调度）和 MediaHistoryStore（会话历史）功能。

核心设计：
- file_id 是内部流转的唯一标识，所有媒体资源（工具生成/用户上传）都通过 file_id 引用
- 仅在返回客户端 JSON 或调用上游 API 时解析为真实 URL
- 与 session TTL 对齐，支持自动过期清理
"""

from __future__ import annotations

import os
import logging
import threading
import time
import uuid
from concurrent.futures import (
    Future,
    ThreadPoolExecutor,
    TimeoutError as FutureTimeoutError,
)
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

from Backend.artificial_intelligence.config.ai_config import get_ai_config

logger = logging.getLogger(__name__)


class TaskStatus(Enum):
    """任务状态"""

    PENDING = "pending"
    DONE = "done"
    ERROR = "error"


@dataclass
class MediaRecord:
    """
    统一的媒体资源记录

    合并原 TaskRecord（异步任务）和媒体历史记录的功能
    """

    # 资源标识
    file_id: str
    session_id: str
    resource_type: str  # "image" | "video" | "audio"

    # URL 信息（解析后缓存）
    content_url: Optional[str] = None

    # 媒体元数据
    content_text: str = ""
    source: str = "tool"  # "tool" | "upload"
    timestamp: float = field(default_factory=time.time)
    parameter: Dict[str, Any] = field(default_factory=dict)

    # 任务信息（仅异步任务有值）
    future: Optional[Future] = None
    submit_time: Optional[float] = None
    start_time: Optional[float] = None
    end_time: Optional[float] = None
    error: Optional[str] = None

    @property
    def status(self) -> TaskStatus:
        """获取当前状态"""
        # 无 future 表示非异步任务（如用户上传），直接根据 URL 判断
        if self.future is None:
            return TaskStatus.DONE if self.content_url else TaskStatus.ERROR
        # 有 future 表示异步任务
        if not self.future.done():
            return TaskStatus.PENDING
        return TaskStatus.ERROR if self.error else TaskStatus.DONE

    def to_part(self, include_meta: bool = False) -> Dict[str, Any]:
        """
        转换为 part 结构（用于构建消息）

        参数:
        - include_meta: 是否包含 _meta 元数据（用于内部追踪）
        """
        part: Dict[str, Any] = {
            "content_type": self.resource_type,
            "content_text": self.content_text,
            "file_id": self.file_id,
        }
        if self.content_url:
            part["content_url"] = self.content_url
        if self.parameter:
            part["parameter"] = self.parameter
        if include_meta:
            part["_meta"] = {
                "source": self.source,
                "timestamp": self.timestamp,
            }
        return part


# 向后兼容别名
TaskRecord = MediaRecord


class MediaResourceRegistry:
    """
    媒体资源注册表（单例）

    统一管理 file_id -> MediaRecord 映射，支持：
    - submit(): 提交异步任务到线程池，立即返回 file_id
    - register_upload(): 注册用户上传的媒体，立即返回 file_id
    - resolve(): 阻塞等待任务完成，返回 URL（结果缓存）
    - get_by_file_id(): 获取完整的媒体记录
    - get_session_media(): 获取会话的所有媒体记录
    - cleanup_session(): 清理会话资源
    """

    _instance: Optional["MediaResourceRegistry"] = None
    _lock = threading.Lock()

    def __new__(cls) -> "MediaResourceRegistry":
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = super().__new__(cls)
                    cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return

        # 从配置获取参数
        session_ttl = 86400
        max_items_per_session = 50
        encode_local_to_base64 = False
        try:
            cfg = get_ai_config()
            session_cfg = getattr(cfg, "session", None)
            if session_cfg:
                if hasattr(session_cfg, "ttl_seconds"):
                    session_ttl = session_cfg.ttl_seconds
                # if hasattr(session_cfg, "encode_local_files_to_base64"):
                #     encode_local_to_base64 = session_cfg.encode_local_files_to_base64
        except Exception:
            pass

        # 线程池大小
        env_val = os.environ.get("FILE_REGISTRY_WORKERS")
        max_workers: int | None = None
        if env_val:
            try:
                iv = int(env_val)
                if iv > 0:
                    max_workers = iv
            except ValueError:
                pass
        if max_workers is None:
            try:
                cfg = get_ai_config()
                session_cfg = getattr(cfg, "session", None)
                if session_cfg and hasattr(session_cfg, "file_registry_max_workers"):
                    val = getattr(session_cfg, "file_registry_max_workers", None)
                    if isinstance(val, int) and val > 0:
                        max_workers = val
            except Exception:
                pass
        if max_workers is None:
            cpu = os.cpu_count() or 4
            max_workers = min(max(4, cpu), 32)

        self._executor = ThreadPoolExecutor(
            max_workers=max_workers, thread_name_prefix="media_registry_"
        )

        # 核心数据结构
        self._records: Dict[str, MediaRecord] = {}  # file_id -> MediaRecord
        self._session_file_ids: Dict[str, List[str]] = (
            {}
        )  # session_id -> [file_id, ...]
        self._session_timestamps: Dict[str, float] = (
            {}
        )  # session_id -> last_access_time

        self._records_lock = threading.Lock()
        self._session_ttl = session_ttl
        self._max_items_per_session = max_items_per_session
        self._encode_local_to_base64 = encode_local_to_base64
        self._cleanup_interval = 300  # 5 分钟清理一次
        self._last_cleanup = time.time()
        self._initialized = True

        logger.info(
            f"MediaResourceRegistry 初始化完成，线程池大小: {max_workers}, "
            f"session_ttl: {session_ttl}s, encode_local_to_base64: {encode_local_to_base64}"
        )

    def _generate_file_id(self) -> str:
        """生成 12 位十六进制 file_id"""
        return uuid.uuid4().hex[:12]

    def _touch_session(self, session_id: str) -> None:
        """更新会话最后访问时间（必须在锁内调用）"""
        self._session_timestamps[session_id] = time.time()

    def _add_to_session(self, session_id: str, file_id: str) -> None:
        """将 file_id 添加到会话列表（必须在锁内调用）"""
        if session_id not in self._session_file_ids:
            self._session_file_ids[session_id] = []
        self._session_file_ids[session_id].append(file_id)
        self._touch_session(session_id)

        # 限制每个会话的媒体数量
        if len(self._session_file_ids[session_id]) > self._max_items_per_session:
            # 移除最早的记录
            old_file_id = self._session_file_ids[session_id].pop(0)
            self._records.pop(old_file_id, None)

    def _cleanup_if_needed(self) -> None:
        """定期清理过期会话（必须在锁内调用）"""
        current_time = time.time()
        if current_time - self._last_cleanup < self._cleanup_interval:
            return

        expired_sessions = [
            sid
            for sid, ts in self._session_timestamps.items()
            if current_time - ts > self._session_ttl
        ]

        for sid in expired_sessions:
            file_ids = self._session_file_ids.pop(sid, [])
            for fid in file_ids:
                self._records.pop(fid, None)
            self._session_timestamps.pop(sid, None)

        if expired_sessions:
            logger.debug(f"清理了 {len(expired_sessions)} 个过期会话的媒体记录")

        self._last_cleanup = current_time

    def _convert_to_base64(self, file_url: str) -> str:
        """
        将本地 file:// URL 转换为 base64 data URI

        参数:
        - file_url: file:// 格式的本地文件 URL

        返回:
        - data URI 格式的 base64 字符串（data:image/xxx;base64,...）

        异常:
        - 如果文件不存在或无法读取，返回原 URL
        """
        try:
            from Backend.artificial_intelligence.models.utils import file_url_to_data_uri
            result = file_url_to_data_uri(file_url)
            logger.debug(f"本地文件已转换为 base64: {file_url[:50]}...")
            return result
        except Exception as e:
            logger.warning(f"base64 转换失败，返回原 URL: {e}")
            return file_url

    # ==================== 异步任务提交（原 FileRegistry 功能）====================

    def submit(
        self,
        task_fn: Callable[[], str],
        resource_type: str,
        session_id: str,
        content_text: str = "",
        parameter: Dict[str, Any] | None = None,
    ) -> str:
        """
        提交异步任务到线程池，立即返回 file_id

        参数:
        - task_fn: 无参 callable，执行后返回最终 URL
        - resource_type: 资源类型（image/video/audio）
        - session_id: 会话 ID
        - content_text: 媒体描述文本（如生成提示词）
        - parameter: 附加参数

        返回:
        - file_id: 12 位十六进制字符串
        """
        file_id = self._generate_file_id()

        def wrapped_task() -> str:
            with self._records_lock:
                if file_id in self._records:
                    self._records[file_id].start_time = time.time()
            try:
                result = task_fn()
                # 缓存解析结果
                with self._records_lock:
                    if file_id in self._records:
                        self._records[file_id].content_url = result
                logger.info(f"[{file_id}] 任务完成: {resource_type}")
                return result
            except Exception as e:
                logger.error(f"[{file_id}] 任务失败: {e}", exc_info=True)
                with self._records_lock:
                    if file_id in self._records:
                        self._records[file_id].error = str(e)
                raise
            finally:
                with self._records_lock:
                    if file_id in self._records:
                        self._records[file_id].end_time = time.time()

        submit_time = time.time()
        future = self._executor.submit(wrapped_task)

        record = MediaRecord(
            file_id=file_id,
            session_id=session_id,
            resource_type=resource_type,
            content_text=content_text,
            source="tool",
            timestamp=submit_time,
            parameter=parameter or {},
            future=future,
            submit_time=submit_time,
        )

        with self._records_lock:
            self._cleanup_if_needed()
            self._records[file_id] = record
            self._add_to_session(session_id, file_id)

        logger.debug(f"[{file_id}] 任务已提交: {resource_type}, session={session_id}")
        return file_id

    # ==================== 用户上传注册 ====================

    def register_upload(
        self,
        session_id: str,
        content_url: str,
        resource_type: str,
        content_text: str = "",
        parameter: Dict[str, Any] | None = None,
    ) -> str:
        """
        注册用户上传的媒体资源，立即返回 file_id

        参数:
        - session_id: 会话 ID
        - content_url: 媒体 URL
        - resource_type: 资源类型（image/video/audio）
        - content_text: 媒体描述
        - parameter: 附加参数

        返回:
        - file_id: 12 位十六进制字符串
        """
        file_id = self._generate_file_id()
        current_time = time.time()

        record = MediaRecord(
            file_id=file_id,
            session_id=session_id,
            resource_type=resource_type,
            content_url=content_url,
            content_text=content_text,
            source="upload",
            timestamp=current_time,
            parameter=parameter or {},
            # 无 future，表示非异步任务
        )

        with self._records_lock:
            self._cleanup_if_needed()
            self._records[file_id] = record
            self._add_to_session(session_id, file_id)

        logger.debug(f"[{file_id}] 注册上传: {resource_type}, session={session_id}")
        return file_id

    def register_uploads(
        self,
        session_id: str,
        parts: List[Dict[str, Any]],
    ) -> List[str]:
        """
        批量注册用户上传的媒体资源

        参数:
        - session_id: 会话 ID
        - parts: 媒体 part 列表，每个 part 需包含 content_type, content_url

        返回:
        - file_id 列表
        """
        file_ids = []
        for part in parts:
            content_type = part.get("content_type")
            content_url = part.get("content_url")

            if content_type not in ("image", "video", "audio"):
                continue
            if not content_url:
                continue

            file_id = self.register_upload(
                session_id=session_id,
                content_url=content_url,
                resource_type=content_type,
                content_text=part.get("content_text", ""),
                parameter=part.get("parameter"),
            )
            file_ids.append(file_id)

        return file_ids

    # ==================== URL 解析（原 FileRegistry 功能）====================

    def resolve(self, file_id: str, timeout: float = 600.0, encode_to_base64: bool | None = None) -> str:
        """
        获取 file_id 对应的 URL，异步任务会阻塞等待完成

        参数:
        - file_id: 任务 ID
        - timeout: 超时时间（秒），默认 600 秒
        - encode_to_base64: 是否将本地文件 URL 转换为 base64 编码
          - True: 强制转换本地文件为 base64
          - False: 不转换，保持原 URL
          - None: 使用全局配置 (默认)

        返回:
        - url: 最终 URL（如启用 base64 编码，本地文件会转为 data:image/xxx;base64,... 格式）

        异常:
        - KeyError: file_id 不存在
        - TimeoutError: 任务超时
        - RuntimeError: 任务执行失败
        """
        # 确定是否启用 base64 编码：优先使用参数，否则使用全局配置
        should_encode = encode_to_base64 if encode_to_base64 is not None else self._encode_local_to_base64

        with self._records_lock:
            if file_id not in self._records:
                raise KeyError(f"未知的 file_id: {file_id}")
            record = self._records[file_id]
            self._touch_session(record.session_id)

            # 如果已有缓存的 URL，直接返回
            if record.content_url:
                url = record.content_url
                # 如果启用 base64 编码且是本地文件，转换为 base64
                if should_encode and url.startswith("file://"):
                    return self._convert_to_base64(url)
                return url

        # 没有 future 表示非异步任务，但也没有 URL，说明出错了
        if record.future is None:
            raise RuntimeError(f"file_id {file_id} 没有有效的 URL")

        # 等待异步任务完成
        try:
            url = record.future.result(timeout=timeout)
            # 如果启用 base64 编码且是本地文件，转换为 base64
            if should_encode and url.startswith("file://"):
                return self._convert_to_base64(url)
            return url
        except FutureTimeoutError:
            raise TimeoutError(f"任务 {file_id} 超时（{timeout}秒）") from None
        except Exception as e:
            error_msg = record.error or str(e)
            raise RuntimeError(f"任务 {file_id} 失败: {error_msg}") from e

    def resolve_batch(
        self,
        file_ids: List[str],
        timeout: float = 600.0,
        encode_to_base64: bool | None = None,
    ) -> Dict[str, str]:
        """
        批量解析 file_ids

        参数:
        - file_ids: file_id 列表
        - timeout: 总超时时间（秒）
        - encode_to_base64: 是否将本地文件 URL 转换为 base64 编码（None 表示使用全局配置）

        返回:
        - {file_id: url} 映射（如启用 base64 编码，本地文件会转为 base64 格式）
        """
        results = {}
        for fid in file_ids:
            results[fid] = self.resolve(fid, timeout=timeout, encode_to_base64=encode_to_base64)
        return results

    # ==================== 记录查询 ====================

    def get_by_file_id(self, file_id: str) -> Optional[MediaRecord]:
        """
        根据 file_id 获取完整的媒体记录

        参数:
        - file_id: 媒体 ID

        返回:
        - MediaRecord 或 None
        """
        with self._records_lock:
            record = self._records.get(file_id)
            if record:
                self._touch_session(record.session_id)
            return record

    def get_session_media(
        self,
        session_id: str,
        limit: Optional[int] = None,
        source: Optional[str] = None,
    ) -> List[MediaRecord]:
        """
        获取会话的媒体记录列表

        参数:
        - session_id: 会话 ID
        - limit: 返回数量限制，None 表示全部
        - source: 来源过滤（"tool" / "upload"），None 表示全部

        返回:
        - MediaRecord 列表（按时间顺序，最新的在后）
        """
        with self._records_lock:
            self._touch_session(session_id)
            file_ids = self._session_file_ids.get(session_id, [])

            records = []
            for fid in file_ids:
                record = self._records.get(fid)
                if record is None:
                    continue
                if source is not None and record.source != source:
                    continue
                records.append(record)

            if limit is not None and limit < len(records):
                records = records[-limit:]

            return records

    def get_session_parts(
        self,
        session_id: str,
        limit: Optional[int] = None,
        source: Optional[str] = None,
        resolved_only: bool = False,
    ) -> List[Dict[str, Any]]:
        """
        获取会话的媒体 part 列表（转换为 dict 格式）

        参数:
        - session_id: 会话 ID
        - limit: 返回数量限制
        - source: 来源过滤
        - resolved_only: 是否只返回已解析的（有 content_url 的）

        返回:
        - part 字典列表
        """
        records = self.get_session_media(session_id, limit=limit, source=source)
        parts = []
        for record in records:
            if resolved_only and not record.content_url:
                continue
            parts.append(record.to_part())
        return parts

    def get_status(self, file_id: str) -> TaskStatus:
        """
        非阻塞查询任务状态

        参数:
        - file_id: 任务 ID

        返回:
        - TaskStatus: PENDING / DONE / ERROR
        """
        with self._records_lock:
            if file_id not in self._records:
                raise KeyError(f"未知的 file_id: {file_id}")
            record = self._records[file_id]
            return record.status

    def get_task_metrics(self, file_id: str) -> Dict[str, Optional[float | str]]:
        """
        获取任务时序指标

        返回字典：
        - status: 当前状态 (pending/done/error)
        - wait_time: 等待时间 (start_time - submit_time)
        - exec_time: 执行时间 (end_time - start_time)
        - total_time: 总耗时 (end_time - submit_time)
        - error: 错误信息（如果有）
        """
        with self._records_lock:
            if file_id not in self._records:
                raise KeyError(f"未知的 file_id: {file_id}")
            record = self._records[file_id]

            wait_time = None
            exec_time = None
            total_time = None

            if record.submit_time is not None and record.start_time is not None:
                wait_time = record.start_time - record.submit_time
            if record.start_time is not None and record.end_time is not None:
                exec_time = record.end_time - record.start_time
            if record.submit_time is not None and record.end_time is not None:
                total_time = record.end_time - record.submit_time

            return {
                "status": record.status.value,
                "wait_time": wait_time,
                "exec_time": exec_time,
                "total_time": total_time,
                "error": record.error,
            }

    # ==================== 会话管理 ====================

    def cleanup(self, file_id: str) -> None:
        """
        清理单个媒体记录

        参数:
        - file_id: 媒体 ID
        """
        with self._records_lock:
            record = self._records.pop(file_id, None)
            if record:
                session_file_ids = self._session_file_ids.get(record.session_id, [])
                if file_id in session_file_ids:
                    session_file_ids.remove(file_id)

    def cleanup_session(self, session_id: str) -> int:
        """
        清理指定会话的所有媒体记录

        参数:
        - session_id: 会话 ID

        返回:
        - 清理的记录数量
        """
        with self._records_lock:
            file_ids = self._session_file_ids.pop(session_id, [])
            self._session_timestamps.pop(session_id, None)

            count = 0
            for fid in file_ids:
                if self._records.pop(fid, None) is not None:
                    count += 1

            return count

    def get_session_summary(self, session_id: str) -> Dict[str, Any]:
        """
        获取会话的统计信息

        返回:
        - pending_tasks: 进行中的任务数
        - completed_tasks: 已完成的任务数
        - error_tasks: 失败的任务数
        - media_counts: {resource_type: count}
        - source_counts: {source: count}
        """
        with self._records_lock:
            file_ids = self._session_file_ids.get(session_id, [])

            pending = 0
            completed = 0
            error = 0
            media_counts: Dict[str, int] = {}
            source_counts: Dict[str, int] = {}

            for fid in file_ids:
                record = self._records.get(fid)
                if record is None:
                    continue

                status = record.status
                if status == TaskStatus.PENDING:
                    pending += 1
                elif status == TaskStatus.DONE:
                    completed += 1
                else:
                    error += 1

                media_counts[record.resource_type] = (
                    media_counts.get(record.resource_type, 0) + 1
                )
                source_counts[record.source] = source_counts.get(record.source, 0) + 1

            return {
                "pending_tasks": pending,
                "completed_tasks": completed,
                "error_tasks": error,
                "media_counts": media_counts,
                "source_counts": source_counts,
                "total": len(file_ids),
            }

    def shutdown(self, wait: bool = True) -> None:
        """
        关闭线程池

        参数:
        - wait: 是否等待所有任务完成
        """
        self._executor.shutdown(wait=wait)
        logger.info("MediaResourceRegistry 已关闭")


# ==================== 模块级便捷函数 ====================

_registry: Optional[MediaResourceRegistry] = None
_registry_lock = threading.Lock()


def get_media_registry() -> MediaResourceRegistry:
    """获取 MediaResourceRegistry 单例"""
    global _registry
    if _registry is None:
        with _registry_lock:
            if _registry is None:
                _registry = MediaResourceRegistry()
    return _registry


# 向后兼容别名
FileRegistry = MediaResourceRegistry
get_file_registry = get_media_registry


__all__ = [
    # 新接口
    "MediaResourceRegistry",
    "MediaRecord",
    "TaskStatus",
    "get_media_registry",
    # 向后兼容
    "FileRegistry",
    "TaskRecord",
    "get_file_registry",
]
