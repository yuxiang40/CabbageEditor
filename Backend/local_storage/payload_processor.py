from typing import Any, Dict
import logging

from .utils import get_media_store

logger = logging.getLogger(__name__)


def process_input_payload(payload: Dict[str, Any]):
    """
    预处理输入 Payload：将 Base64 图片转换为本地文件路径
    """
    store = get_media_store()
    session_id = payload.get("session_id", "default")
    if "llm_content" in payload and isinstance(payload["llm_content"], list):
        for content in payload["llm_content"]:
            if "part" in content and isinstance(content["part"], list):
                for part in content["part"]:
                    if part.get("content_type") == "image":
                        url = part.get("content_url", "")
                        if url.startswith("data:image"):
                            # 直接把 Base64 保存为本地文件并返回 file:// URL，前端可直接使用
                            file_url = store.save_base64_image(session_id, url)
                            part["content_url"] = file_url

    return payload


def process_output_payload(payload: Dict[str, Any]):
    """
    后处理输出 Payload
    
    注意：媒体资源的下载已在工具层完成，此处仅做必要的后处理。
    """
    # 目前无需额外处理，直接返回
    return payload
