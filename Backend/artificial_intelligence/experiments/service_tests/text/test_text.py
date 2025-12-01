"""
文本服务并发和边界测试

覆盖文本服务的并发能力和边界条件测试。
"""

import json
import sys
import os
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict
from unittest.mock import MagicMock

import pytest

# 添加项目根目录到 sys.path
sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../../.."))
)
# 添加 service_tests 目录以导入 fixtures
sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
)

from Backend.artificial_intelligence.service.text import handle_text_generation
from fixtures import patch_text_service, create_text_mock_config


class TestTextConcurrency:
    """文本服务并发测试"""

    @pytest.mark.concurrent
    @pytest.mark.text
    def test_text_concurrent_requests(self):
        """测试文本服务并发请求"""
        mock_config = create_text_mock_config()
        mock_llm = MagicMock()
        mock_llm.invoke.return_value = MagicMock(content="Generated text content")

        num_requests = 20
        results = []

        def make_request(idx: int) -> Dict[str, Any]:
            payload = {
                "session_id": f"text_concurrent_{idx}",
                "llm_content": [
                    {
                        "role": "user",
                        "interface_type": "text",
                        "part": [
                            {
                                "content_type": "text",
                                "content_text": f"Text generation test {idx}",
                                "parameter": {"text_type": "product"},
                            }
                        ],
                    }
                ],
            }
            return json.loads(handle_text_generation(payload))

        with patch_text_service(mock_llm, mock_config):
            with ThreadPoolExecutor(max_workers=10) as executor:
                futures = [
                    executor.submit(make_request, i) for i in range(num_requests)
                ]
                results = [f.result() for f in as_completed(futures)]

        successful = [r for r in results if r.get("error_code") == 0]
        assert (
            len(successful) >= num_requests * 0.9
        ), f"文本并发成功率 {len(successful)}/{num_requests} 过低"

        print(f"\n文本并发测试: {len(successful)}/{num_requests} 成功")


class TestTextBoundary:
    """文本服务边界测试"""

    @pytest.mark.boundary
    @pytest.mark.text
    def test_text_empty_instruction(self):
        """测试空指令"""
        mock_config = create_text_mock_config()
        mock_llm = MagicMock()

        payload = {
            "session_id": "test",
            "llm_content": [
                {
                    "role": "user",
                    "interface_type": "text",
                    "part": [
                        {
                            "content_type": "text",
                            "content_text": "",
                            "parameter": {"text_type": "product"},
                        }
                    ],
                }
            ],
        }

        with patch_text_service(mock_llm, mock_config):
            response = json.loads(handle_text_generation(payload))

        assert response["error_code"] != 0, "空指令应该返回错误"

    @pytest.mark.boundary
    @pytest.mark.text
    def test_text_types(self):
        """测试各种文本类型"""
        mock_config = create_text_mock_config()
        mock_llm = MagicMock()
        mock_llm.invoke.return_value = MagicMock(content="Generated content")

        text_types = [
            "product",
            "marketing",
            "creative",
            "unknown_type",
            "",
        ]

        results = []
        for text_type in text_types:
            payload = {
                "session_id": "test",
                "llm_content": [
                    {
                        "role": "user",
                        "interface_type": "text",
                        "part": [
                            {
                                "content_type": "text",
                                "content_text": "Test text generation",
                                "parameter": {"text_type": text_type},
                            }
                        ],
                    }
                ],
            }

            with patch_text_service(mock_llm, mock_config):
                response = json.loads(handle_text_generation(payload))
                results.append(
                    {"text_type": text_type, "error_code": response["error_code"]}
                )

        print("\n文本类型测试:")
        for r in results:
            print(f"  {r['text_type']!r}: error_code={r['error_code']}")

    @pytest.mark.boundary
    @pytest.mark.text
    def test_text_very_long_instruction(self):
        """测试超长指令"""
        mock_config = create_text_mock_config()
        mock_llm = MagicMock()
        mock_llm.invoke.return_value = MagicMock(content="Generated content")

        long_instruction = (
            "Write a detailed product description for "
            + "a high-quality " * 500
            + "product."
        )

        payload = {
            "session_id": "test",
            "llm_content": [
                {
                    "role": "user",
                    "interface_type": "text",
                    "part": [
                        {
                            "content_type": "text",
                            "content_text": long_instruction,
                            "parameter": {"text_type": "product"},
                        }
                    ],
                }
            ],
        }

        with patch_text_service(mock_llm, mock_config):
            response = json.loads(handle_text_generation(payload))

        # 不应崩溃
        assert "error_code" in response
        print(f"\n超长指令测试: error_code={response['error_code']}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short"])
