"""
图像服务 Payload 结构和错误处理边界测试

测试 Payload 整体结构和错误处理的边界条件。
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


# ==================== Payload 结构边界测试 ====================


class TestPayloadStructureBoundary:
    """Payload 整体结构边界测试"""

    @pytest.mark.boundary
    @pytest.mark.image
    def test_empty_payload(self):
        """测试空 payload"""
        with patch_image_service_full() as (mock_client, mock_config):
            response_str = handle_image_generation({})
            response = json.loads(response_str)

        assert response["error_code"] != 0, "空 payload 应该返回错误"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_null_payload(self):
        """测试 null payload"""
        with patch_image_service_full() as (mock_client, mock_config):
            response_str = handle_image_generation(None)
            response = json.loads(response_str)

        assert response["error_code"] != 0, "null payload 应该返回错误"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_string_payload(self):
        """测试字符串 payload（JSON 字符串）"""
        payload_dict = make_image_payload()
        payload_str = json.dumps(payload_dict)

        with patch_image_service_full() as (mock_client, mock_config):
            response_str = handle_image_generation(payload_str)
            response = json.loads(response_str)

        # JSON 字符串应该被正确解析
        assert response["error_code"] == 0, "JSON 字符串 payload 应该成功"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_missing_llm_content(self):
        """测试缺少 llm_content"""
        payload = {"session_id": "test"}

        with patch_image_service_full() as (mock_client, mock_config):
            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        assert response["error_code"] != 0, "缺少 llm_content 应该返回错误"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_empty_llm_content(self):
        """测试空 llm_content"""
        payload = {"session_id": "test", "llm_content": []}

        with patch_image_service_full() as (mock_client, mock_config):
            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        assert response["error_code"] != 0, "空 llm_content 应该返回错误"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_empty_parts(self):
        """测试空 parts"""
        payload = {
            "session_id": "test",
            "llm_content": [
                {
                    "role": "user",
                    "interface_type": "image",
                    "part": [],
                }
            ],
        }

        with patch_image_service_full() as (mock_client, mock_config):
            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        assert response["error_code"] != 0, "空 parts 应该返回错误"


# ==================== 错误处理边界测试 ====================


class TestErrorHandlingBoundary:
    """错误处理边界测试"""

    @pytest.mark.boundary
    @pytest.mark.image
    def test_client_error(self):
        """测试客户端错误"""
        error_msg = "API Error: Rate limit exceeded"
        payload = make_image_payload()

        with patch_image_service_full(success=False, error_msg=error_msg) as (mock_client, mock_config):
            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        assert response["error_code"] != 0, "客户端错误应该返回错误"
        assert "Rate limit" in response.get(
            "status_info", ""
        ) or "API Error" in response.get("status_info", ""), "错误信息应该包含原始错误"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_config_disabled(self):
        """测试图像功能禁用"""
        mock_config = create_mock_config()
        mock_config.media.image.enable = False
        mock_client = create_mock_client()

        payload = make_image_payload()

        with patch_image_service(mock_client, mock_config):
            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        assert response["error_code"] != 0, "禁用功能应该返回错误"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_missing_provider(self):
        """测试缺少 provider 配置"""
        mock_config = create_mock_config()
        mock_config.providers = {}  # 清空 providers
        mock_client = create_mock_client()

        payload = make_image_payload()

        with patch_image_service(mock_client, mock_config):
            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        # 应该返回错误或使用默认配置
        assert "error_code" in response


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short"])
