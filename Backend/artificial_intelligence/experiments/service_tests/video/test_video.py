"""
视频服务并发和边界测试

覆盖视频服务的并发能力和边界条件测试。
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

from Backend.artificial_intelligence.service.video import handle_video_generation
from fixtures import patch_video_service, create_video_mock_config


class TestVideoConcurrency:
    """视频服务并发测试"""

    @pytest.mark.concurrent
    @pytest.mark.video
    def test_video_concurrent_requests(self):
        """测试视频服务并发请求"""
        mock_config = create_video_mock_config()
        mock_client = MagicMock()
        mock_client.model = "wan2.1"
        mock_client.generate_video_from_image.return_value = {
            "output": {
                "video_url": "http://mock/video.mp4",
                "actual_prompt": "expanded prompt",
            }
        }

        num_requests = 20
        results = []

        def make_request(idx: int) -> Dict[str, Any]:
            payload = {
                "session_id": f"video_concurrent_{idx}",
                "llm_content": [
                    {
                        "role": "user",
                        "interface_type": "video",
                        "part": [
                            {
                                "content_type": "text",
                                "content_text": f"Video test {idx}",
                            },
                            {
                                "content_type": "image",
                                "content_url": "http://img.com/src.png",
                            },
                        ],
                    }
                ],
            }
            return json.loads(handle_video_generation(payload))

        with patch_video_service(mock_client, mock_config):
            with ThreadPoolExecutor(max_workers=10) as executor:
                futures = [
                    executor.submit(make_request, i) for i in range(num_requests)
                ]
                results = [f.result() for f in as_completed(futures)]

        successful = [r for r in results if r.get("error_code") == 0]
        assert (
            len(successful) >= num_requests * 0.9
        ), f"视频并发成功率 {len(successful)}/{num_requests} 过低"

        print(f"\n视频并发测试: {len(successful)}/{num_requests} 成功")


class TestVideoBoundary:
    """视频服务边界测试"""

    @pytest.mark.boundary
    @pytest.mark.video
    def test_video_empty_prompt(self):
        """测试空 prompt"""
        mock_config = create_video_mock_config()
        mock_client = MagicMock()

        payload = {
            "session_id": "test",
            "llm_content": [
                {
                    "role": "user",
                    "interface_type": "video",
                    "part": [
                        {"content_type": "text", "content_text": ""},
                        {
                            "content_type": "image",
                            "content_url": "http://img.com/src.png",
                        },
                    ],
                }
            ],
        }

        with patch_video_service(mock_client, mock_config):
            response = json.loads(handle_video_generation(payload))

        assert response["error_code"] != 0, "空 prompt 应该返回错误"

    @pytest.mark.boundary
    @pytest.mark.video
    def test_video_missing_image(self):
        """测试缺少输入图片"""
        mock_config = create_video_mock_config()
        mock_client = MagicMock()

        payload = {
            "session_id": "test",
            "llm_content": [
                {
                    "role": "user",
                    "interface_type": "video",
                    "part": [
                        {"content_type": "text", "content_text": "Test video"},
                    ],
                }
            ],
        }

        with patch_video_service(mock_client, mock_config):
            response = json.loads(handle_video_generation(payload))

        assert response["error_code"] != 0, "缺少图片应该返回错误"

    @pytest.mark.boundary
    @pytest.mark.video
    def test_video_invalid_resolution(self):
        """测试无效分辨率"""
        mock_config = create_video_mock_config()
        mock_client = MagicMock()
        mock_client.model = "wan2.1"
        mock_client.generate_video_from_image.return_value = {
            "output": {"video_url": "http://mock/video.mp4"}
        }

        invalid_resolutions = ["4K", "8K", "240P", "abc", ""]

        results = []
        for res in invalid_resolutions:
            payload = {
                "session_id": "test",
                "llm_content": [
                    {
                        "role": "user",
                        "interface_type": "video",
                        "part": [
                            {
                                "content_type": "text",
                                "content_text": "Test",
                                "parameter": {"resolution": res},
                            },
                            {
                                "content_type": "image",
                                "content_url": "http://img.com/src.png",
                            },
                        ],
                    }
                ],
            }

            with patch_video_service(mock_client, mock_config):
                response = json.loads(handle_video_generation(payload))
                results.append(
                    {"resolution": res, "error_code": response["error_code"]}
                )

        print("\n视频无效分辨率测试:")
        for r in results:
            print(f"  {r['resolution']!r}: error_code={r['error_code']}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short"])
