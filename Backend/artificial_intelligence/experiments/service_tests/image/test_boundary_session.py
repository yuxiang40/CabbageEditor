"""
图像服务 Session ID 边界测试

测试 Session ID 参数的边界条件。
"""

import json
import sys
import os
from typing import Any, Dict, List, Optional
from contextlib import contextmanager
from unittest.mock import MagicMock

import pytest

sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../../.."))
)

from Backend.artificial_intelligence.service.image import handle_image_generation
from fixtures import patch_image_service, create_image_mock_config


# ==================== Mock 工具函数 ====================


def create_mock_config():
    """创建 Mock 配置"""
    return create_image_mock_config()


def create_mock_client(
    success: bool = True,
    url: str = "http://mock.url/image.png",
    error_msg: str = "Mock error",
):
    """创建 Mock 图像客户端"""
    mock_client = MagicMock()

    if success:
        mock_client.generate.return_value = (url, "image/png")
    else:
        mock_client.generate.side_effect = RuntimeError(error_msg)

    return mock_client


@contextmanager
def patch_image_service_full(
    mock_client: MagicMock = None,
    mock_config: MagicMock = None,
    success: bool = True,
    error_msg: str = "Mock error",
):
    """完整 Patch 图像服务的便捷上下文管理器

    自动创建 Mock 客户端和配置（如果未提供），并 Mock 所有依赖
    包括 storage_adapter 和 media_registry，防止真实下载。
    """
    if mock_client is None:
        mock_client = create_mock_client(success=success, error_msg=error_msg)
    if mock_config is None:
        mock_config = create_mock_config()

    with patch_image_service(mock_client, mock_config):
        yield mock_client, mock_config


def make_image_payload(
    session_id: str = "default",
    prompt: Optional[str] = "Test prompt",
    aspect_ratio: Optional[str] = "1:1",
    image_size: Optional[str] = "1K",
    image_urls: Optional[List[str]] = None,
    include_prompt_part: bool = True,
) -> Dict[str, Any]:
    """创建图像生成请求 payload"""
    parts = []

    if include_prompt_part:
        text_part: Dict[str, Any] = {"content_type": "text"}
        if prompt is not None:
            text_part["content_text"] = prompt

        parameter = {}
        if aspect_ratio is not None:
            parameter["resolution"] = aspect_ratio
        if image_size is not None:
            parameter["image_size"] = image_size

        if parameter:
            text_part["parameter"] = parameter

        parts.append(text_part)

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


# ==================== Session ID 边界测试 ====================


class TestSessionIdBoundary:
    """Session ID 参数边界测试"""

    @pytest.mark.boundary
    @pytest.mark.image
    def test_valid_session_ids(self):
        """测试有效的 session ID"""
        valid_ids = [
            "default",
            "user_123",
            "a1b2c3d4-e5f6-7890-abcd-ef1234567890",  # UUID
            "中文会话",
            "session-with-dashes",
            "session_with_underscores",
            "123456",
        ]

        for session_id in valid_ids:
            payload = make_image_payload(session_id=session_id)

            with patch_image_service_full() as (mock_client, mock_config):
                response_str = handle_image_generation(payload)
                response = json.loads(response_str)

                assert (
                    response["error_code"] == 0
                ), f"Session ID '{session_id}' 应该成功"
                assert (
                    response["session_id"] == session_id
                ), "返回的 session_id 应该匹配"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_empty_session_id(self):
        """测试空 session ID"""
        payload = make_image_payload(session_id="")

        with patch_image_service_full() as (mock_client, mock_config):
            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        # 空 session_id 应该使用默认值
        assert response["error_code"] == 0, "空 session_id 应该使用默认值"
        assert (
            response["session_id"] == "default" or response["session_id"]
        ), "应该返回有效的 session_id"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_very_long_session_id(self):
        """测试超长 session ID"""
        long_id = "session_" + "x" * 1000
        payload = make_image_payload(session_id=long_id)

        with patch_image_service_full() as (mock_client, mock_config):
            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        # 超长 ID 不应崩溃
        assert "error_code" in response

    @pytest.mark.boundary
    @pytest.mark.image
    def test_special_characters_in_session_id(self):
        """测试 session ID 中的特殊字符"""
        special_ids = [
            "session/with/slashes",
            "session\\with\\backslashes",
            "session<with>brackets",
            "session{with}braces",
            "session|with|pipes",
        ]

        results = []

        for session_id in special_ids:
            payload = make_image_payload(session_id=session_id)

            with patch_image_service_full() as (mock_client, mock_config):
                response_str = handle_image_generation(payload)
                response = json.loads(response_str)
                results.append(
                    {
                        "session_id": session_id,
                        "error_code": response["error_code"],
                    }
                )

        print("\n特殊字符 session ID 测试结果:")
        for r in results:
            print(f"  {r['session_id']!r}: error_code={r['error_code']}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short"])
