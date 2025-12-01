"""
图像服务 Prompt 边界测试

测试 prompt 参数的边界条件，包括：
- 空 prompt
- 仅空白字符 prompt
- 超长 prompt
- 特殊字符 prompt
- 缺少/null prompt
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


# ==================== Prompt 边界测试 ====================


class TestPromptBoundary:
    """Prompt 参数边界测试"""

    @pytest.mark.boundary
    @pytest.mark.image
    def test_empty_prompt(self):
        """测试空 prompt"""
        payload = make_image_payload(prompt="")

        with patch_image_service_full() as (mock_client, mock_config):
            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        # 空 prompt 应该返回错误
        assert response["error_code"] != 0, "空 prompt 应该返回错误"
        assert "prompt" in response.get(
            "status_info", ""
        ).lower() or "缺少" in response.get(
            "status_info", ""
        ), f"错误信息应提及 prompt: {response.get('status_info')}"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_whitespace_only_prompt(self):
        """测试仅包含空白字符的 prompt"""
        payload = make_image_payload(prompt="   \t\n  ")

        with patch_image_service_full() as (mock_client, mock_config):
            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        # 仅空白的 prompt 应该返回错误
        assert response["error_code"] != 0, "仅空白 prompt 应该返回错误"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_very_long_prompt(self):
        """测试超长 prompt"""
        # 创建一个 10000 字符的 prompt
        long_prompt = "A beautiful landscape with " + "mountains and rivers " * 500
        payload = make_image_payload(prompt=long_prompt)

        with patch_image_service_full() as (mock_client, mock_config):
            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        # 超长 prompt 可能成功（取决于上游 API 限制）或返回错误
        # 这里主要验证不会崩溃
        assert "error_code" in response, "应该返回有效的响应结构"
        print(f"\n超长 prompt 测试结果: error_code={response['error_code']}")

    @pytest.mark.boundary
    @pytest.mark.image
    def test_special_characters_in_prompt(self):
        """测试 prompt 中的特殊字符"""
        special_prompts = [
            'Prompt with "quotes"',
            "Prompt with 'single quotes'",
            "Prompt with <html> tags",
            "Prompt with & ampersand",
            "Prompt with \\ backslash",
            "Prompt with / slash",
            "Prompt with 中文字符",
            "Prompt with émojis 🎨🖼️",
            "Prompt with\nnewlines\nand\ttabs",
            'Prompt with {"json": "content"}',
        ]

        results = []

        for prompt in special_prompts:
            payload = make_image_payload(prompt=prompt)

            with patch_image_service_full() as (mock_client, mock_config):
                response_str = handle_image_generation(payload)
                response = json.loads(response_str)
                results.append(
                    {
                        "prompt": prompt[:50] + "..." if len(prompt) > 50 else prompt,
                        "error_code": response["error_code"],
                    }
                )

        # 特殊字符不应导致崩溃
        for result in results:
            assert "error_code" in result, f"Prompt '{result['prompt']}' 应返回有效响应"

        # 打印结果
        print("\n特殊字符 prompt 测试结果:")
        for r in results:
            print(f"  {r['prompt']}: error_code={r['error_code']}")

    @pytest.mark.boundary
    @pytest.mark.image
    def test_missing_prompt_part(self):
        """测试缺少 prompt part"""
        # 不包含 text part
        payload = make_image_payload(include_prompt_part=False)

        with patch_image_service_full() as (mock_client, mock_config):
            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        assert response["error_code"] != 0, "缺少 prompt 应该返回错误"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_null_prompt(self):
        """测试 null/None prompt"""
        # content_text 为 None
        payload = {
            "session_id": "test",
            "llm_content": [
                {
                    "role": "user",
                    "interface_type": "image",
                    "part": [
                        {
                            "content_type": "text",
                            "content_text": None,
                        }
                    ],
                }
            ],
        }

        with patch_image_service_full() as (mock_client, mock_config):
            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        assert response["error_code"] != 0, "None prompt 应该返回错误"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short"])
