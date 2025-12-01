"""
语音服务并发和边界测试

覆盖语音服务的并发能力和边界条件测试。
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

from Backend.artificial_intelligence.service.speech import handle_speech_generation
from fixtures import patch_speech_service, create_speech_mock_config


def _create_speech_mocks():
    """创建语音服务测试所需的 mock 对象"""
    mock_config = create_speech_mock_config()
    mock_config.media = MagicMock()
    mock_config.media.audio = MagicMock()
    mock_config.media.audio.sample_rate = 24000
    mock_config.polling = MagicMock()
    mock_config.polling.max_wait_seconds = 60
    mock_config.polling.speech_interval = 2.0
    return mock_config


class TestSpeechConcurrency:
    """语音服务并发测试"""

    @pytest.mark.concurrent
    @pytest.mark.speech
    def test_speech_concurrent_requests(self):
        """测试语音服务并发请求"""
        mock_config = _create_speech_mocks()

        mock_client = MagicMock()
        mock_client.synthesize.return_value = {
            "audio_url": "http://mock/speech.mp3",
            "duration": 5.5,
            "req_text_length": 20,
        }

        num_requests = 20
        results = []

        def make_request(idx: int) -> Dict[str, Any]:
            payload = {
                "session_id": f"speech_concurrent_{idx}",
                "llm_content": [
                    {
                        "role": "user",
                        "interface_type": "speech",
                        "part": [
                            {
                                "content_type": "text",
                                "content_text": f"Speech test {idx}",
                            }
                        ],
                    }
                ],
            }
            return json.loads(handle_speech_generation(payload))

        with patch_speech_service(mock_client, mock_config):
            with ThreadPoolExecutor(max_workers=10) as executor:
                futures = [
                    executor.submit(make_request, i) for i in range(num_requests)
                ]
                results = [f.result() for f in as_completed(futures)]

        successful = [r for r in results if r.get("error_code") == 0]
        assert (
            len(successful) >= num_requests * 0.9
        ), f"语音并发成功率 {len(successful)}/{num_requests} 过低"

        print(f"\n语音并发测试: {len(successful)}/{num_requests} 成功")


class TestSpeechBoundary:
    """语音服务边界测试"""

    @pytest.mark.boundary
    @pytest.mark.speech
    def test_speech_empty_text(self):
        """测试空文本"""
        mock_config = _create_speech_mocks()
        mock_client = MagicMock()

        payload = {
            "session_id": "test",
            "llm_content": [
                {
                    "role": "user",
                    "interface_type": "speech",
                    "part": [{"content_type": "text", "content_text": ""}],
                }
            ],
        }

        with patch_speech_service(mock_client, mock_config):
            response = json.loads(handle_speech_generation(payload))

        assert response["error_code"] != 0, "空文本应该返回错误"

    @pytest.mark.boundary
    @pytest.mark.speech
    def test_speech_very_long_text(self):
        """测试超长文本"""
        mock_config = _create_speech_mocks()
        mock_client = MagicMock()
        mock_client.synthesize.return_value = {
            "audio_url": "http://mock/speech.mp3",
            "duration": 60.0,
            "req_text_length": 10000,
        }

        long_text = "这是一段很长的测试文本。" * 500

        payload = {
            "session_id": "test",
            "llm_content": [
                {
                    "role": "user",
                    "interface_type": "speech",
                    "part": [{"content_type": "text", "content_text": long_text}],
                }
            ],
        }

        with patch_speech_service(mock_client, mock_config):
            response = json.loads(handle_speech_generation(payload))

        # 不应崩溃
        assert "error_code" in response
        print(f"\n超长文本测试: error_code={response['error_code']}")

    @pytest.mark.boundary
    @pytest.mark.speech
    def test_speech_voice_types(self):
        """测试各种语音类型"""
        mock_config = _create_speech_mocks()
        mock_client = MagicMock()
        mock_client.synthesize.return_value = {
            "audio_url": "http://mock/speech.mp3",
            "duration": 5.5,
        }

        voice_types = [
            "zh_female_cancan_mars_bigtts",
            "zh_male_chunhou_mars_bigtts",
            "en_female_sarah_mars_bigtts",
            "female",
            "male",
            "unknown_voice",
            "",
        ]

        results = []
        for voice in voice_types:
            payload = {
                "session_id": "test",
                "llm_content": [
                    {
                        "role": "user",
                        "interface_type": "speech",
                        "part": [
                            {
                                "content_type": "text",
                                "content_text": "Test speech",
                                "parameter": {"voice_type": voice},
                            }
                        ],
                    }
                ],
            }

            with patch_speech_service(mock_client, mock_config):
                response = json.loads(handle_speech_generation(payload))
                results.append({"voice": voice, "error_code": response["error_code"]})

        print("\n语音类型测试:")
        for r in results:
            print(f"  {r['voice']!r}: error_code={r['error_code']}")

    @pytest.mark.boundary
    @pytest.mark.speech
    def test_speech_speed_ratio(self):
        """测试语速比例"""
        mock_config = _create_speech_mocks()
        mock_client = MagicMock()
        mock_client.synthesize.return_value = {
            "audio_url": "http://mock/speech.mp3",
            "duration": 5.5,
        }

        speed_ratios = [0.5, 1.0, 1.5, 2.0, 0.0, -1.0, 10.0]

        results = []
        for speed in speed_ratios:
            payload = {
                "session_id": "test",
                "llm_content": [
                    {
                        "role": "user",
                        "interface_type": "speech",
                        "part": [
                            {
                                "content_type": "text",
                                "content_text": "Test speech",
                                "parameter": {"speed_ratio": speed},
                            }
                        ],
                    }
                ],
            }

            with patch_speech_service(mock_client, mock_config):
                response = json.loads(handle_speech_generation(payload))
                results.append({"speed": speed, "error_code": response["error_code"]})

        print("\n语速比例测试:")
        for r in results:
            print(f"  {r['speed']}: error_code={r['error_code']}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short"])
