"""
媒体资源历史存储
记录工具产生的媒体资源（图片、视频、音频），供后续对话引用

特性：
- 线程安全
- 自动去重（基于 content_url）
- 支持过期清理
- 每个 session 限制最多 N 条记录
"""

from __future__ import annotations

import threading
import time
from typing import Any, Dict, List, Optional


class MediaHistoryStore:
    """
    线程安全的媒体资源历史存储

    存储结构：
    {
        session_id: [
            {
                "content_type": "image",
                "content_text": "生成提示词",
                "content_url": "...",
                "timestamp": 1234567890.0,
                "source": "tool" | "upload",
                ...
            },
            ...
        ]
    }
    """

    def __init__(
        self,
        max_items_per_session: int = 20,
        session_ttl_seconds: int | None = None,
        max_sessions: int | None = None,
    ) -> None:
        # 获取配置默认值
        if session_ttl_seconds is None or max_sessions is None:
            try:
                from Backend.artificial_intelligence.config.ai_config import (
                    get_ai_config,
                )

                config = get_ai_config()
                if session_ttl_seconds is None:
                    session_ttl_seconds = config.session.ttl_seconds
                if max_sessions is None:
                    max_sessions = config.session.max_sessions
            except Exception:
                # 回退到硬编码默认值
                if session_ttl_seconds is None:
                    session_ttl_seconds = 86400
                if max_sessions is None:
                    max_sessions = 10000

        self._lock = threading.RLock()
        self._history: Dict[str, List[Dict[str, Any]]] = {}
        self._timestamps: Dict[str, float] = {}  # session 最后访问时间
        self._max_items = max_items_per_session
        self._session_ttl = session_ttl_seconds
        self._max_sessions = max_sessions

    def append(
        self,
        session_id: str,
        parts: List[Dict[str, Any]],
        source: str = "tool",
    ) -> None:
        """
        追加媒体资源到历史

        Args:
            session_id: 会话 ID
            parts: 媒体 part 列表，每个 part 应包含 content_type, content_url 等
            source: 来源标识 ("tool" 表示工具生成，"upload" 表示用户上传)
        """
        if not parts:
            return

        with self._lock:
            self._cleanup_if_needed()

            if session_id not in self._history:
                self._history[session_id] = []

            current_time = time.time()
            self._timestamps[session_id] = current_time

            # 获取现有 URL 集合用于去重
            existing_urls = {
                p.get("content_url")
                for p in self._history[session_id]
                if p.get("content_url")
            }

            # 过滤媒体类型并添加时间戳
            for part in parts:
                content_type = part.get("content_type")
                content_url = part.get("content_url")

                # 只记录媒体类型
                if content_type not in ("image", "video", "audio"):
                    continue

                # 跳过无 URL 的 part
                if not content_url:
                    continue

                # 去重检查
                if content_url in existing_urls:
                    continue

                # 添加元数据
                record = {
                    **part,
                    "timestamp": current_time,
                    "source": source,
                }
                self._history[session_id].append(record)
                existing_urls.add(content_url)

            # 限制数量，保留最新的
            if len(self._history[session_id]) > self._max_items:
                self._history[session_id] = self._history[session_id][
                    -self._max_items:
                ]

    def get_recent(
        self,
        session_id: str,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """
        获取最近的媒体资源列表

        Args:
            session_id: 会话 ID
            limit: 返回数量限制，None 表示返回全部（最多 max_items_per_session）

        Returns:
            媒体 part 列表（按时间顺序，最新的在后）
        """
        with self._lock:
            self._timestamps[session_id] = time.time()
            history = self._history.get(session_id, [])

            if limit is not None and limit < len(history):
                return list(history[-limit:])
            return list(history)

    def clear(self, session_id: str) -> None:
        """清空指定会话的媒体历史"""
        with self._lock:
            self._history.pop(session_id, None)
            self._timestamps.pop(session_id, None)

    def _cleanup_if_needed(self) -> None:
        """清理过期或超量的会话（必须在锁内调用）"""
        current_time = time.time()

        # 清理过期会话
        expired = [
            sid
            for sid, ts in self._timestamps.items()
            if current_time - ts > self._session_ttl
        ]
        for sid in expired:
            self._history.pop(sid, None)
            self._timestamps.pop(sid, None)

        # 如果仍然超过最大数量，删除最旧的
        if len(self._history) > self._max_sessions:
            sorted_sessions = sorted(self._timestamps.items(), key=lambda x: x[1])
            to_remove = len(self._history) - self._max_sessions
            for sid, _ in sorted_sessions[:to_remove]:
                self._history.pop(sid, None)
                self._timestamps.pop(sid, None)


# 全局单例
_MEDIA_HISTORY_STORE: Optional[MediaHistoryStore] = None
_STORE_LOCK = threading.Lock()


def get_media_history_store() -> MediaHistoryStore:
    """获取全局媒体历史存储实例（懒加载单例）"""
    global _MEDIA_HISTORY_STORE
    if _MEDIA_HISTORY_STORE is None:
        with _STORE_LOCK:
            if _MEDIA_HISTORY_STORE is None:
                _MEDIA_HISTORY_STORE = MediaHistoryStore()
    return _MEDIA_HISTORY_STORE


__all__ = [
    "MediaHistoryStore",
    "get_media_history_store",
]
