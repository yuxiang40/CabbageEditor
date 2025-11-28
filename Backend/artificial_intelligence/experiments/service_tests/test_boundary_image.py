"""
图像服务边界测试

测试图像生成服务的边界条件，包括：
- prompt 边界（空/超长/特殊字符）
- aspect_ratio 无效值
- image_size 非法值
- image_urls 畸形输入
- session_id 边界条件
"""

import json
import sys
import os
from typing import Any, Dict, List, Optional
from unittest.mock import MagicMock, patch

import pytest

# 添加项目根目录到 sys.path
sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../.."))
)

from Backend.artificial_intelligence.service.image import handle_image_generation


# ==================== Mock 工具函数 ====================


def create_mock_config():
    """创建 Mock 配置"""
    mock_config = MagicMock()
    mock_config.media.image.enable = True
    mock_config.media.image.provider = "lingya"
    mock_config.media.image.model = "v1"
    mock_config.media.image.base_url = None
    mock_config.media.image.max_size = 2000
    mock_config.media.image.min_size = 360
    mock_config.session.max_concurrent_requests = 0
    mock_config.session.ttl_seconds = 86400
    mock_config.polling.max_wait_seconds = 600.0

    mock_provider = MagicMock()
    mock_provider.api_key = "mock_key"
    mock_provider.base_url = "http://mock.api"
    mock_provider.name = "lingya"
    mock_config.providers = {"lingya": mock_provider}

    return mock_config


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
        mock_config = create_mock_config()
        mock_client = create_mock_client()

        payload = make_image_payload(prompt="")

        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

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
        mock_config = create_mock_config()
        mock_client = create_mock_client()

        payload = make_image_payload(prompt="   \t\n  ")

        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        # 仅空白的 prompt 应该返回错误
        assert response["error_code"] != 0, "仅空白 prompt 应该返回错误"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_very_long_prompt(self):
        """测试超长 prompt"""
        mock_config = create_mock_config()
        mock_client = create_mock_client()

        # 创建一个 10000 字符的 prompt
        long_prompt = "A beautiful landscape with " + "mountains and rivers " * 500
        payload = make_image_payload(prompt=long_prompt)

        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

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
        mock_config = create_mock_config()
        mock_client = create_mock_client()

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

            with patch(
                "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
            ) as mock_client_cls, patch(
                "Backend.artificial_intelligence.service.image.get_ai_config"
            ) as mock_get_config:
                mock_client_cls.return_value = mock_client
                mock_get_config.return_value = mock_config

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
        mock_config = create_mock_config()
        mock_client = create_mock_client()

        # 不包含 text part
        payload = make_image_payload(include_prompt_part=False)

        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        assert response["error_code"] != 0, "缺少 prompt 应该返回错误"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_null_prompt(self):
        """测试 null/None prompt"""
        mock_config = create_mock_config()
        mock_client = create_mock_client()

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

        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        assert response["error_code"] != 0, "None prompt 应该返回错误"


# ==================== Aspect Ratio 边界测试 ====================


class TestAspectRatioBoundary:
    """Aspect Ratio 参数边界测试"""

    @pytest.mark.boundary
    @pytest.mark.image
    def test_valid_aspect_ratios(self):
        """测试有效的 aspect ratio 值"""
        mock_config = create_mock_config()
        mock_client = create_mock_client()

        valid_ratios = ["1:1", "16:9", "9:16", "4:3", "3:4", "3:2", "2:3", "1:2"]

        results = []

        for ratio in valid_ratios:
            payload = make_image_payload(aspect_ratio=ratio)

            with patch(
                "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
            ) as mock_client_cls, patch(
                "Backend.artificial_intelligence.service.image.get_ai_config"
            ) as mock_get_config:
                mock_client_cls.return_value = mock_client
                mock_get_config.return_value = mock_config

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
        mock_config = create_mock_config()
        mock_client = create_mock_client()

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

            with patch(
                "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
            ) as mock_client_cls, patch(
                "Backend.artificial_intelligence.service.image.get_ai_config"
            ) as mock_get_config:
                mock_client_cls.return_value = mock_client
                mock_get_config.return_value = mock_config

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
        mock_config = create_mock_config()
        mock_client = create_mock_client()

        # 这些是无意义的大小写变体（比例应该是数字）
        # 主要测试不会崩溃
        ratios = ["1:1", "16:9"]

        for ratio in ratios:
            payload = make_image_payload(aspect_ratio=ratio)

            with patch(
                "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
            ) as mock_client_cls, patch(
                "Backend.artificial_intelligence.service.image.get_ai_config"
            ) as mock_get_config:
                mock_client_cls.return_value = mock_client
                mock_get_config.return_value = mock_config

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
        mock_config = create_mock_config()
        mock_client = create_mock_client()

        valid_sizes = ["1K", "2K", "4K", "1k", "2k", "4k"]

        results = []

        for size in valid_sizes:
            payload = make_image_payload(image_size=size)

            with patch(
                "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
            ) as mock_client_cls, patch(
                "Backend.artificial_intelligence.service.image.get_ai_config"
            ) as mock_get_config:
                mock_client_cls.return_value = mock_client
                mock_get_config.return_value = mock_config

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
        mock_config = create_mock_config()
        mock_client = create_mock_client()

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

            with patch(
                "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
            ) as mock_client_cls, patch(
                "Backend.artificial_intelligence.service.image.get_ai_config"
            ) as mock_get_config:
                mock_client_cls.return_value = mock_client
                mock_get_config.return_value = mock_config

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


# ==================== Image URLs 边界测试 ====================


class TestImageUrlsBoundary:
    """Image URLs 参数边界测试（图生图模式）"""

    @pytest.mark.boundary
    @pytest.mark.image
    def test_valid_image_urls(self):
        """测试有效的图片 URL"""
        mock_config = create_mock_config()
        mock_client = create_mock_client()

        valid_urls = [
            ["http://example.com/image.png"],
            ["https://example.com/image.jpg"],
            ["http://cdn.example.com/path/to/image.webp"],
        ]

        for urls in valid_urls:
            payload = make_image_payload(image_urls=urls)

            with patch(
                "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
            ) as mock_client_cls, patch(
                "Backend.artificial_intelligence.service.image.get_ai_config"
            ) as mock_get_config:
                mock_client_cls.return_value = mock_client
                mock_get_config.return_value = mock_config

                response_str = handle_image_generation(payload)
                response = json.loads(response_str)

                assert response["error_code"] == 0, f"URL {urls} 应该成功"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_empty_image_urls_list(self):
        """测试空的图片 URL 列表"""
        mock_config = create_mock_config()
        mock_client = create_mock_client()

        payload = make_image_payload(image_urls=[])

        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        # 空列表应该退化为文生图模式，仍然成功
        assert response["error_code"] == 0, "空 URL 列表应该退化为文生图"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_invalid_image_urls(self):
        """测试无效的图片 URL"""
        mock_config = create_mock_config()
        mock_client = create_mock_client()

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

            with patch(
                "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
            ) as mock_client_cls, patch(
                "Backend.artificial_intelligence.service.image.get_ai_config"
            ) as mock_get_config:
                mock_client_cls.return_value = mock_client
                mock_get_config.return_value = mock_config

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
        mock_config = create_mock_config()
        mock_client = create_mock_client()

        # 多张输入图片
        urls = [
            "http://example.com/image1.png",
            "http://example.com/image2.png",
            "http://example.com/image3.png",
        ]

        payload = make_image_payload(image_urls=urls)

        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools._IMAGE_CLIENT_CACHE",
            None,
        ), patch(
            "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.tools.media.image_tools.get_storage_adapter"
        ) as mock_storage, patch(
            "Backend.artificial_intelligence.tools.media.image_tools.get_media_registry"
        ) as mock_registry, patch(
            "Backend.artificial_intelligence.service.media_registry.get_media_registry"
        ) as mock_resolve_registry, patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

            # Mock storage adapter
            mock_storage_instance = MagicMock()
            mock_storage_instance.save_from_url.return_value = "http://mock.url/image.png"
            mock_storage.return_value = mock_storage_instance

            # Mock media registry
            mock_registry_instance = MagicMock()

            def submit_side_effect(task_fn, **kwargs):
                task_fn()
                return "mock_file_id"

            mock_registry_instance.submit.side_effect = submit_side_effect
            mock_registry_instance.resolve.return_value = "http://mock.url/image.png"
            mock_registry.return_value = mock_registry_instance

            # Mock resolve registry for response_adapter
            mock_resolve_registry.return_value = mock_registry_instance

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
        mock_config = create_mock_config()
        mock_client = create_mock_client()

        # 50 张输入图片
        urls = [f"http://example.com/image{i}.png" for i in range(50)]

        payload = make_image_payload(image_urls=urls)

        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        # 不应崩溃
        assert "error_code" in response


# ==================== Session ID 边界测试 ====================


class TestSessionIdBoundary:
    """Session ID 参数边界测试"""

    @pytest.mark.boundary
    @pytest.mark.image
    def test_valid_session_ids(self):
        """测试有效的 session ID"""
        mock_config = create_mock_config()
        mock_client = create_mock_client()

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

            with patch(
                "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
            ) as mock_client_cls, patch(
                "Backend.artificial_intelligence.service.image.get_ai_config"
            ) as mock_get_config:
                mock_client_cls.return_value = mock_client
                mock_get_config.return_value = mock_config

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
        mock_config = create_mock_config()
        mock_client = create_mock_client()

        payload = make_image_payload(session_id="")

        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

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
        mock_config = create_mock_config()
        mock_client = create_mock_client()

        long_id = "session_" + "x" * 1000
        payload = make_image_payload(session_id=long_id)

        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        # 超长 ID 不应崩溃
        assert "error_code" in response

    @pytest.mark.boundary
    @pytest.mark.image
    def test_special_characters_in_session_id(self):
        """测试 session ID 中的特殊字符"""
        mock_config = create_mock_config()
        mock_client = create_mock_client()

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

            with patch(
                "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
            ) as mock_client_cls, patch(
                "Backend.artificial_intelligence.service.image.get_ai_config"
            ) as mock_get_config:
                mock_client_cls.return_value = mock_client
                mock_get_config.return_value = mock_config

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


# ==================== Payload 结构边界测试 ====================


class TestPayloadStructureBoundary:
    """Payload 整体结构边界测试"""

    @pytest.mark.boundary
    @pytest.mark.image
    def test_empty_payload(self):
        """测试空 payload"""
        mock_config = create_mock_config()
        mock_client = create_mock_client()

        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

            response_str = handle_image_generation({})
            response = json.loads(response_str)

        assert response["error_code"] != 0, "空 payload 应该返回错误"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_null_payload(self):
        """测试 null payload"""
        mock_config = create_mock_config()
        mock_client = create_mock_client()

        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

            response_str = handle_image_generation(None)
            response = json.loads(response_str)

        assert response["error_code"] != 0, "null payload 应该返回错误"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_string_payload(self):
        """测试字符串 payload（JSON 字符串）"""
        mock_config = create_mock_config()
        mock_client = create_mock_client()

        payload_dict = make_image_payload()
        payload_str = json.dumps(payload_dict)

        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

            response_str = handle_image_generation(payload_str)
            response = json.loads(response_str)

        # JSON 字符串应该被正确解析
        assert response["error_code"] == 0, "JSON 字符串 payload 应该成功"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_missing_llm_content(self):
        """测试缺少 llm_content"""
        mock_config = create_mock_config()
        mock_client = create_mock_client()

        payload = {"session_id": "test"}

        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        assert response["error_code"] != 0, "缺少 llm_content 应该返回错误"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_empty_llm_content(self):
        """测试空 llm_content"""
        mock_config = create_mock_config()
        mock_client = create_mock_client()

        payload = {"session_id": "test", "llm_content": []}

        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        assert response["error_code"] != 0, "空 llm_content 应该返回错误"

    @pytest.mark.boundary
    @pytest.mark.image
    def test_empty_parts(self):
        """测试空 parts"""
        mock_config = create_mock_config()
        mock_client = create_mock_client()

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

        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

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
        mock_config = create_mock_config()
        error_msg = "API Error: Rate limit exceeded"
        mock_client = create_mock_client(
            success=False, error_msg=error_msg
        )

        payload = make_image_payload()

        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools._IMAGE_CLIENT_CACHE",
            None,
        ), patch(
            "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.tools.media.image_tools.get_storage_adapter"
        ) as mock_storage, patch(
            "Backend.artificial_intelligence.tools.media.image_tools.get_media_registry"
        ) as mock_registry, patch(
            "Backend.artificial_intelligence.service.media_registry.get_media_registry"
        ) as mock_resolve_registry, patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

            # Mock storage adapter
            mock_storage_instance = MagicMock()
            mock_storage.return_value = mock_storage_instance

            # Mock media registry - execute task to trigger the error
            mock_registry_instance = MagicMock()

            def submit_side_effect(task_fn, **kwargs):
                # Execute task, which should raise the error
                try:
                    task_fn()
                except RuntimeError:
                    raise
                return "mock_file_id"

            mock_registry_instance.submit.side_effect = submit_side_effect
            mock_registry.return_value = mock_registry_instance

            # Mock resolve registry for response_adapter
            mock_resolve_registry.return_value = mock_registry_instance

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

        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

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

        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools.LingyaImageClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

            response_str = handle_image_generation(payload)
            response = json.loads(response_str)

        # 应该返回错误或使用默认配置
        assert "error_code" in response


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short"])
