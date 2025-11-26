"""
存储适配器

根据运行模式（本地/云端）提供不同的存储策略：
- LocalStorageAdapter: 下载到本地，返回 file:// URL
- CloudStorageAdapter: 直接返回云端 URL（或对接远程存储服务）
"""

from __future__ import annotations

import os
import logging
from abc import ABC, abstractmethod
from typing import Optional

logger = logging.getLogger(__name__)


class StorageAdapter(ABC):
    """存储适配器抽象基类"""

    @abstractmethod
    def save_from_url(
        self,
        cloud_url: str,
        session_id: str,
        resource_type: str,
        original_name: Optional[str] = None,
    ) -> str:
        """
        保存资源并返回可访问的 URL

        参数:
        - cloud_url: 云端资源 URL
        - session_id: 会话 ID
        - resource_type: 资源类型（image/video/audio）
        - original_name: 原始文件名（可选）

        返回:
        - url: 可访问的 URL（本地 file:// 或云端 http(s)://）
        """
        pass


class LocalStorageAdapter(StorageAdapter):
    """
    本地存储适配器

    下载资源到本地，返回 file:// URL。
    桥接 Backend.local_storage.MediaStore。
    """

    def __init__(self):
        self._store = None

    def _get_store(self):
        """延迟初始化 MediaStore"""
        if self._store is None:
            from Backend.local_storage.utils import get_media_store

            self._store = get_media_store()
        return self._store

    def save_from_url(
        self,
        cloud_url: str,
        session_id: str,
        resource_type: str,
        original_name: Optional[str] = None,
    ) -> str:
        """下载资源到本地，返回 file:// URL"""
        store = self._get_store()
        local_url = store.save_resource_from_url(
            session_id=session_id,
            url=cloud_url,
            resource_type=resource_type,
            original_name=original_name,
        )
        logger.debug(f"资源已下载到本地: {cloud_url} -> {local_url}")
        return local_url


class CloudStorageAdapter(StorageAdapter):
    """
    云端存储适配器

    直接返回云端 URL，不进行本地下载。
    后续可扩展对接 OSS/S3 等远程存储服务。
    """

    def __init__(self):
        # 预留远程存储服务配置
        self._remote_storage_url = os.environ.get("REMOTE_STORAGE_URL")

    def save_from_url(
        self,
        cloud_url: str,
        session_id: str,
        resource_type: str,
        original_name: Optional[str] = None,
    ) -> str:
        """
        云端模式：直接返回云端 URL

        后续如需持久化，可在此添加上传到 OSS 的逻辑
        """
        # TODO: 如果配置了远程存储服务，可以先上传再返回持久化 URL
        # if self._remote_storage_url:
        #     return self._upload_to_remote(cloud_url, session_id, resource_type)

        logger.debug(f"云端模式，直接返回云端 URL: {cloud_url}")
        return cloud_url


# 单例缓存
_adapter_instance: Optional[StorageAdapter] = None


def get_storage_adapter() -> StorageAdapter:
    """
    根据运行模式获取存储适配器

    通过 APP_MODE 环境变量判断：
    - "client" (默认): 本地模式，使用 LocalStorageAdapter
    - "server": 云端模式，使用 CloudStorageAdapter
    """
    global _adapter_instance

    if _adapter_instance is None:
        app_mode = os.environ.get("APP_MODE", "client").lower()

        if app_mode == "server":
            _adapter_instance = CloudStorageAdapter()
            logger.info("存储适配器: CloudStorageAdapter (云端模式)")
        else:
            _adapter_instance = LocalStorageAdapter()
            logger.info("存储适配器: LocalStorageAdapter (本地模式)")

    return _adapter_instance


def reset_storage_adapter() -> None:
    """重置存储适配器（用于测试）"""
    global _adapter_instance
    _adapter_instance = None


__all__ = [
    "StorageAdapter",
    "LocalStorageAdapter",
    "CloudStorageAdapter",
    "get_storage_adapter",
    "reset_storage_adapter",
]
