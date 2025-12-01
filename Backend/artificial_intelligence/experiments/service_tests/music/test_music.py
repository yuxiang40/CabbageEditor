"""
音乐服务并发和边界测试

覆盖音乐服务的并发能力和边界条件测试。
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

from Backend.artificial_intelligence.service.music import handle_music_generation
from fixtures import patch_music_service, create_music_mock_config


class TestMusicConcurrency:
    """音乐服务并发测试"""

    @pytest.mark.concurrent
    @pytest.mark.music
    def test_music_concurrent_requests(self):
        """测试音乐服务并发请求"""
        mock_config = create_music_mock_config()
        mock_client = MagicMock()
        mock_client.generate_music.return_value = [
            {
                "audio_url": "http://mock/music.mp3",
                "duration": 30,
                "title": "Test Song",
                "model": "V5",
            }
        ]

        num_requests = 15
        results = []

        def make_request(idx: int) -> Dict[str, Any]:
            payload = {
                "session_id": f"music_concurrent_{idx}",
                "llm_content": [
                    {
                        "role": "user",
                        "interface_type": "music",
                        "part": [
                            {
                                "content_type": "text",
                                "content_text": f"Music test {idx}",
                            }
                        ],
                    }
                ],
            }
            return json.loads(handle_music_generation(payload))

        with patch_music_service(mock_client, mock_config):
            with ThreadPoolExecutor(max_workers=10) as executor:
                futures = [
                    executor.submit(make_request, i) for i in range(num_requests)
                ]
                results = [f.result() for f in as_completed(futures)]

        successful = [r for r in results if r.get("error_code") == 0]
        assert (
            len(successful) >= num_requests * 0.9
        ), f"音乐并发成功率 {len(successful)}/{num_requests} 过低"

        print(f"\n音乐并发测试: {len(successful)}/{num_requests} 成功")


class TestMusicBoundary:
    """音乐服务边界测试"""

    @pytest.mark.boundary
    @pytest.mark.music
    def test_music_empty_prompt(self):
        """测试空 prompt"""
        mock_config = create_music_mock_config()
        mock_client = MagicMock()

        payload = {
            "session_id": "test",
            "llm_content": [
                {
                    "role": "user",
                    "interface_type": "music",
                    "part": [{"content_type": "text", "content_text": ""}],
                }
            ],
        }

        with patch_music_service(mock_client, mock_config):
            response = json.loads(handle_music_generation(payload))

        assert response["error_code"] != 0, "空 prompt 应该返回错误"

    @pytest.mark.boundary
    @pytest.mark.music
    def test_music_various_styles(self):
        """测试各种音乐风格"""
        mock_config = create_music_mock_config()
        mock_client = MagicMock()
        mock_client.generate_music.return_value = [
            {
                "audio_url": "http://mock/music.mp3",
                "duration": 30,
                "title": "Test",
                "model": "V5",
            }
        ]

        styles = [
            "Pop",
            "Rock",
            "Jazz",
            "Classical",
            "Hip-Hop",
            "Electronic",
            "Country",
            "R&B",
            "Metal",
            "Folk",
            "中国风",
            "日系动漫",
            "unknown_style",
            "",
        ]

        results = []
        for style in styles:
            payload = {
                "session_id": "test",
                "llm_content": [
                    {
                        "role": "user",
                        "interface_type": "music",
                        "part": [
                            {
                                "content_type": "text",
                                "content_text": "Test music",
                                "parameter": {"style": style, "wait": True},
                            }
                        ],
                    }
                ],
            }

            with patch_music_service(mock_client, mock_config):
                response = json.loads(handle_music_generation(payload))
                results.append({"style": style, "error_code": response["error_code"]})

        print("\n音乐风格测试:")
        for r in results:
            print(f"  {r['style']!r}: error_code={r['error_code']}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short"])
