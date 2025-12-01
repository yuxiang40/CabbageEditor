"""
Payload 辅助函数

提供创建各种服务请求 payload 的辅助函数。
"""

import uuid
from typing import Any, Dict, List, Optional


def generate_session_ids(count: int, prefix: str = "test_session") -> List[str]:
    """生成测试用 session ID 列表"""
    return [f"{prefix}_{uuid.uuid4().hex[:8]}" for _ in range(count)]


def create_image_payload(
    session_id: str = "default",
    prompt: str = "A test image",
    aspect_ratio: str = "1:1",
    image_urls: Optional[List[str]] = None,
    image_size: str = "1K",
) -> Dict[str, Any]:
    """创建图像生成请求 payload"""
    parts = [
        {
            "content_type": "text",
            "content_text": prompt,
            "parameter": {
                "resolution": aspect_ratio,
                "image_size": image_size,
            },
        }
    ]

    if image_urls:
        for url in image_urls:
            parts.append(
                {
                    "content_type": "image",
                    "content_url": url,
                }
            )

    return {
        "session_id": session_id,
        "llm_content": [
            {
                "role": "user",
                "interface_type": "image",
                "part": parts,
            }
        ],
        "metadata": {},
    }


def create_video_payload(
    session_id: str = "default",
    prompt: str = "A test video",
    image_url: str = "http://img.com/src.png",
    resolution: str = "720P",
) -> Dict[str, Any]:
    """创建视频生成请求 payload"""
    return {
        "session_id": session_id,
        "llm_content": [
            {
                "role": "user",
                "interface_type": "video",
                "part": [
                    {
                        "content_type": "text",
                        "content_text": prompt,
                        "parameter": {"resolution": resolution},
                    },
                    {
                        "content_type": "image",
                        "content_url": image_url,
                    },
                ],
            }
        ],
        "metadata": {},
    }


def create_music_payload(
    session_id: str = "default",
    prompt: str = "A test music",
    style: str = "Pop",
) -> Dict[str, Any]:
    """创建音乐生成请求 payload"""
    return {
        "session_id": session_id,
        "llm_content": [
            {
                "role": "user",
                "interface_type": "music",
                "part": [
                    {
                        "content_type": "text",
                        "content_text": prompt,
                        "parameter": {"style": style, "wait": True},
                    }
                ],
            }
        ],
        "metadata": {},
    }


def create_speech_payload(
    session_id: str = "default",
    text: str = "Hello, this is a test.",
    voice_type: str = "female",
) -> Dict[str, Any]:
    """创建语音生成请求 payload"""
    return {
        "session_id": session_id,
        "llm_content": [
            {
                "role": "user",
                "interface_type": "speech",
                "part": [
                    {
                        "content_type": "text",
                        "content_text": text,
                        "parameter": {"voice_type": voice_type},
                    }
                ],
            }
        ],
        "metadata": {},
    }


def create_text_payload(
    session_id: str = "default",
    instruction: str = "Write a product description",
    text_type: str = "product",
    style: str = "Professional",
) -> Dict[str, Any]:
    """创建文本生成请求 payload"""
    return {
        "session_id": session_id,
        "llm_content": [
            {
                "role": "user",
                "interface_type": "text",
                "part": [
                    {
                        "content_type": "text",
                        "content_text": instruction,
                        "parameter": {
                            "text_type": text_type,
                            "style": style,
                            "length": "Medium",
                        },
                    }
                ],
            }
        ],
        "metadata": {},
    }
