"""
图像服务 URL 边界测试

测试 Image URLs 参数的边界条件（图生图模式）。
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


# ==================== Image URLs 边界测试 ====================


class TestImageUrlsBoundary:
    """Image URLs 参数边界测试（图生图模式）"""

    @pytest.mark.boundary
    @pytest.mark.image
    def test_valid_image_urls(self):
        """测试有效的图片 URL"""
        valid_urls = [
            ["http://example.com/image.png"],
            ["https://example.com/image.jpg"],
            ["http://cdn.example.com/path/to/image.webp"],
        ]

        for urls in valid_urls:
            payload = make_image_payload(image_urls=urls)

            with patch_image_service_full() as (mock_client, mock_config):
                response_str = handle_image_generation(payload)
                response = json.loads(response_str)

                assert response["error_code"] == 0, f"URL {urls} 应该成功"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_empty_image_urls_list(self):
        """测试空的图片 URL 列表"""
        payload = make_image_payload(image_urls=[])

        with patch_image_service_full() as (mock_client, mock_config):
            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        # 空列表应该退化为文生图模式，仍然成功
        assert response["error_code"] == 0, "空 URL 列表应该退化为文生图"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_invalid_image_urls(self):
        """测试无效的图片 URL"""
        invalid_url_cases = [
            ["not_a_url"],
            ["ftp://example.com/image.png"],  # 非 HTTP(S)
            ["file:///local/image.png"],  # 本地文件
            [""],  # 空字符串
            ["http://"],  # 不完整 URL
        ]

        results = []

        for urls in invalid_url_cases:
            payload = make_image_payload(image_urls=urls)

            with patch_image_service_full() as (mock_client, mock_config):
                response_str = handle_image_generation(payload)
                response = json.loads(response_str)
                results.append(
                    {
                        "urls": urls,
                        "error_code": response["error_code"],
                    }
                )

        print("\n无效 URL 测试结果:")
        for r in results:
            print(f"  {r['urls']}: error_code={r['error_code']}")

    @pytest.mark.boundary
    @pytest.mark.image
    def test_multiple_image_urls(self):
        """测试多个图片 URL"""
        # 多张输入图片
        urls = [
            "http://example.com/image1.png",
            "http://example.com/image2.png",
            "http://example.com/image3.png",
        ]

        payload = make_image_payload(image_urls=urls)

        with patch_image_service_full() as (mock_client, mock_config):
            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        # 多图应该成功处理
        assert response["error_code"] == 0, "多图输入应该成功"

        # 验证客户端调用参数
        mock_client.generate.assert_called_once()
        call_args = mock_client.generate.call_args
        assert call_args.kwargs.get("image_urls") == urls, "应该传递所有图片 URL"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_many_image_urls(self):
        """测试大量图片 URL"""
        # 50 张输入图片
        urls = [f"http://example.com/image{i}.png" for i in range(50)]

        payload = make_image_payload(image_urls=urls)

        with patch_image_service_full() as (mock_client, mock_config):
            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        # 不应崩溃
        assert "error_code" in response


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short"])
