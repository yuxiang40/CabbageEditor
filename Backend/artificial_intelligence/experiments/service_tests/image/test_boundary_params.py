"""
图像服务参数边界测试

测试 Aspect Ratio 和 Image Size 参数的边界条件。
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


# ==================== Aspect Ratio 边界测试 ====================


class TestAspectRatioBoundary:
    """Aspect Ratio 参数边界测试"""

    @pytest.mark.boundary
    @pytest.mark.image
    def test_valid_aspect_ratios(self):
        """测试有效的 aspect ratio 值"""
        valid_ratios = ["1:1", "16:9", "9:16", "4:3", "3:4", "3:2", "2:3", "1:2"]

        results = []

        for ratio in valid_ratios:
            payload = make_image_payload(aspect_ratio=ratio)

            with patch_image_service_full() as (mock_client, mock_config):
                response_str = handle_image_generation(payload)
                response = json.loads(response_str)
                results.append(
                    {
                        "ratio": ratio,
                        "error_code": response["error_code"],
                    }
                )

        # 所有有效比例都应该成功
        for result in results:
            assert result["error_code"] == 0, f"有效比例 {result['ratio']} 应该成功"

        print("\n有效 aspect ratio 测试通过")

    @pytest.mark.boundary
    @pytest.mark.image
    def test_invalid_aspect_ratios(self):
        """测试无效的 aspect ratio 值"""
        invalid_ratios = [
            "0:0",
            "1:0",
            "0:1",
            "-1:1",
            "1:-1",
            "abc",
            "16/9",
            "16x9",
            "100:1",
            "1:100",
            "",
            ":::",
            "1:1:1",
        ]

        results = []

        for ratio in invalid_ratios:
            payload = make_image_payload(aspect_ratio=ratio)

            with patch_image_service_full() as (mock_client, mock_config):
                response_str = handle_image_generation(payload)
                response = json.loads(response_str)
                results.append(
                    {
                        "ratio": ratio,
                        "error_code": response["error_code"],
                    }
                )

        # 打印结果（无效值可能被忽略并使用默认值，或返回错误）
        print("\n无效 aspect ratio 测试结果:")
        for r in results:
            print(f"  {r['ratio']!r}: error_code={r['error_code']}")

    @pytest.mark.boundary
    @pytest.mark.image
    def test_aspect_ratio_case_sensitivity(self):
        """测试 aspect ratio 大小写敏感性"""
        # 这些是无意义的大小写变体（比例应该是数字）
        # 主要测试不会崩溃
        ratios = ["1:1", "16:9"]

        for ratio in ratios:
            payload = make_image_payload(aspect_ratio=ratio)

            with patch_image_service_full() as (mock_client, mock_config):
                response_str = handle_image_generation(payload)
                response = json.loads(response_str)

                assert response["error_code"] == 0, f"比例 {ratio} 应该成功"


# ==================== Image Size 边界测试 ====================


class TestImageSizeBoundary:
    """Image Size 参数边界测试"""

    @pytest.mark.boundary
    @pytest.mark.image
    def test_valid_image_sizes(self):
        """测试有效的 image size 值"""
        valid_sizes = ["1K", "2K", "4K", "1k", "2k", "4k"]

        results = []

        for size in valid_sizes:
            payload = make_image_payload(image_size=size)

            with patch_image_service_full() as (mock_client, mock_config):
                response_str = handle_image_generation(payload)
                response = json.loads(response_str)
                results.append(
                    {
                        "size": size,
                        "error_code": response["error_code"],
                    }
                )

        # 所有有效尺寸都应该成功
        for result in results:
            assert result["error_code"] == 0, f"有效尺寸 {result['size']} 应该成功"

        print("\n有效 image size 测试通过")

    @pytest.mark.boundary
    @pytest.mark.image
    def test_invalid_image_sizes(self):
        """测试无效的 image size 值"""
        invalid_sizes = [
            "0K",
            "3K",
            "5K",
            "8K",
            "100K",
            "K",
            "1024",
            "1080p",
            "HD",
            "FHD",
            "UHD",
            "",
            "abc",
        ]

        results = []

        for size in invalid_sizes:
            payload = make_image_payload(image_size=size)

            with patch_image_service_full() as (mock_client, mock_config):
                response_str = handle_image_generation(payload)
                response = json.loads(response_str)
                results.append(
                    {
                        "size": size,
                        "error_code": response["error_code"],
                    }
                )

        print("\n无效 image size 测试结果:")
        for r in results:
            print(f"  {r['size']!r}: error_code={r['error_code']}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short"])
