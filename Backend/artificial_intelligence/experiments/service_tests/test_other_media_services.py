"""
其他媒体服务并发和边界测试

覆盖视频、音乐、语音、文本服务的并发能力和边界条件测试。
"""

import json
import sys
import os
import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Any, Dict, List, Optional, Tuple
from unittest.mock import MagicMock, patch

import pytest

# 添加项目根目录到 sys.path
sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../.."))
)

from Backend.artificial_intelligence.service.image import handle_image_generation
from Backend.artificial_intelligence.service.video import handle_video_generation
from Backend.artificial_intelligence.service.music import handle_music_generation
from Backend.artificial_intelligence.service.speech import handle_speech_generation
from Backend.artificial_intelligence.service.text import handle_text_generation


# ==================== Mock 配置工厂 ====================


def create_video_mock_config():
    """创建视频服务 Mock 配置"""
    mock_config = MagicMock()
    mock_config.media.video.enable = True
    mock_config.media.video.provider = "aliyun"
    mock_config.media.video.model = "wan2.1"
    mock_config.session.max_concurrent_requests = 0
    mock_config.session.ttl_seconds = 86400
    mock_config.polling.max_wait_seconds = 600.0
    mock_config.polling.video_interval = 3.0

    mock_provider = MagicMock()
    mock_provider.api_key = "mock_key"
    mock_provider.name = "aliyun"
    mock_config.providers = {"aliyun": mock_provider}

    return mock_config


def create_music_mock_config():
    """创建音乐服务 Mock 配置"""
    mock_config = MagicMock()
    mock_config.music.api_key = "suno_key"
    mock_config.music.base_url = "https://suno.api"
    mock_config.session.max_concurrent_requests = 0
    mock_config.session.ttl_seconds = 86400
    mock_config.polling.max_wait_seconds = 600.0
    mock_config.polling.music_interval = 5.0

    return mock_config


def create_speech_mock_config():
    """创建语音服务 Mock 配置"""
    mock_config = MagicMock()
    mock_config.tts.appid = "app_123"
    mock_config.tts.token = "token_123"
    mock_config.session.max_concurrent_requests = 0
    mock_config.session.ttl_seconds = 86400
    mock_config.polling.max_wait_seconds = 60.0
    mock_config.polling.speech_interval = 2.0

    return mock_config


def create_text_mock_config():
    """创建文本服务 Mock 配置"""
    mock_config = MagicMock()
    mock_config.providers = {"doubao": MagicMock()}
    mock_config.session.max_concurrent_requests = 0
    mock_config.session.ttl_seconds = 86400

    return mock_config


# ==================== 视频服务测试 ====================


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

        with patch(
            "Backend.artificial_intelligence.tools.media.video_tools.DashScopeVideoClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.service.video.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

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

        with patch(
            "Backend.artificial_intelligence.tools.media.video_tools.DashScopeVideoClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.service.video.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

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

        with patch(
            "Backend.artificial_intelligence.tools.media.video_tools.DashScopeVideoClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.service.video.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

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

            with patch(
                "Backend.artificial_intelligence.tools.media.video_tools.DashScopeVideoClient"
            ) as mock_client_cls, patch(
                "Backend.artificial_intelligence.service.video.get_ai_config"
            ) as mock_get_config:
                mock_client_cls.return_value = mock_client
                mock_get_config.return_value = mock_config

                response = json.loads(handle_video_generation(payload))
                results.append(
                    {"resolution": res, "error_code": response["error_code"]}
                )

        print("\n视频无效分辨率测试:")
        for r in results:
            print(f"  {r['resolution']!r}: error_code={r['error_code']}")


# ==================== 音乐服务测试 ====================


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

        with patch(
            "Backend.artificial_intelligence.tools.media.music_tools.SunoMusicClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.service.music.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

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

        with patch(
            "Backend.artificial_intelligence.tools.media.music_tools.SunoMusicClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.service.music.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config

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

            with patch(
                "Backend.artificial_intelligence.tools.media.music_tools.SunoMusicClient"
            ) as mock_client_cls, patch(
                "Backend.artificial_intelligence.service.music.get_ai_config"
            ) as mock_get_config:
                mock_client_cls.return_value = mock_client
                mock_get_config.return_value = mock_config

                response = json.loads(handle_music_generation(payload))
                results.append({"style": style, "error_code": response["error_code"]})

        print("\n音乐风格测试:")
        for r in results:
            print(f"  {r['style']!r}: error_code={r['error_code']}")


# ==================== 语音服务测试 ====================


class TestSpeechConcurrency:
    """语音服务并发测试"""

    @pytest.mark.concurrent
    @pytest.mark.speech
    def test_speech_concurrent_requests(self):
        """测试语音服务并发请求"""
        mock_config = create_speech_mock_config()
        mock_config.media = MagicMock()
        mock_config.media.audio = MagicMock()
        mock_config.media.audio.sample_rate = 24000
        mock_config.polling = MagicMock()
        mock_config.polling.max_wait_seconds = 60
        mock_config.polling.speech_interval = 2.0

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

        with patch(
            "Backend.artificial_intelligence.tools.media.speech_tools.TTSClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.tools.media.speech_tools.get_storage_adapter"
        ) as mock_storage, patch(
            "Backend.artificial_intelligence.tools.media.speech_tools.get_media_registry"
        ) as mock_registry, patch(
            "Backend.artificial_intelligence.service.speech.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config
            # Mock storage adapter to return the URL directly
            mock_storage_instance = MagicMock()
            mock_storage_instance.save_from_url.return_value = "http://mock/speech.mp3"
            mock_storage.return_value = mock_storage_instance
            # Mock media registry to bypass async task submission
            mock_registry_instance = MagicMock()
            mock_registry_instance.submit.side_effect = lambda task_fn, **kwargs: task_fn() or "mock_file_id"
            mock_registry_instance.resolve.return_value = "http://mock/speech.mp3"
            mock_registry.return_value = mock_registry_instance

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

        with patch(
            "Backend.artificial_intelligence.tools.media.speech_tools.TTSClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.tools.media.speech_tools.get_storage_adapter"
        ) as mock_storage, patch(
            "Backend.artificial_intelligence.tools.media.speech_tools.get_media_registry"
        ) as mock_registry, patch(
            "Backend.artificial_intelligence.service.speech.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config
            mock_storage_instance = MagicMock()
            mock_storage.return_value = mock_storage_instance
            mock_registry_instance = MagicMock()
            mock_registry.return_value = mock_registry_instance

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

        with patch(
            "Backend.artificial_intelligence.tools.media.speech_tools.TTSClient"
        ) as mock_client_cls, patch(
            "Backend.artificial_intelligence.tools.media.speech_tools.get_storage_adapter"
        ) as mock_storage, patch(
            "Backend.artificial_intelligence.tools.media.speech_tools.get_media_registry"
        ) as mock_registry, patch(
            "Backend.artificial_intelligence.service.speech.get_ai_config"
        ) as mock_get_config:
            mock_client_cls.return_value = mock_client
            mock_get_config.return_value = mock_config
            mock_storage_instance = MagicMock()
            mock_storage_instance.save_from_url.return_value = "http://mock/speech.mp3"
            mock_storage.return_value = mock_storage_instance
            mock_registry_instance = MagicMock()
            mock_registry_instance.submit.side_effect = lambda task_fn, **kwargs: task_fn() or "mock_file_id"
            mock_registry_instance.resolve.return_value = "http://mock/speech.mp3"
            mock_registry.return_value = mock_registry_instance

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

            with patch(
                "Backend.artificial_intelligence.tools.media.speech_tools.TTSClient"
            ) as mock_client_cls, patch(
                "Backend.artificial_intelligence.tools.media.speech_tools.get_storage_adapter"
            ) as mock_storage, patch(
                "Backend.artificial_intelligence.tools.media.speech_tools.get_media_registry"
            ) as mock_registry, patch(
                "Backend.artificial_intelligence.service.speech.get_ai_config"
            ) as mock_get_config:
                mock_client_cls.return_value = mock_client
                mock_get_config.return_value = mock_config
                mock_storage_instance = MagicMock()
                mock_storage_instance.save_from_url.return_value = "http://mock/speech.mp3"
                mock_storage.return_value = mock_storage_instance
                mock_registry_instance = MagicMock()
                mock_registry_instance.submit.side_effect = lambda task_fn, **kwargs: task_fn() or "mock_file_id"
                mock_registry_instance.resolve.return_value = "http://mock/speech.mp3"
                mock_registry.return_value = mock_registry_instance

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

            with patch(
                "Backend.artificial_intelligence.tools.media.speech_tools.TTSClient"
            ) as mock_client_cls, patch(
                "Backend.artificial_intelligence.tools.media.speech_tools.get_storage_adapter"
            ) as mock_storage, patch(
                "Backend.artificial_intelligence.tools.media.speech_tools.get_media_registry"
            ) as mock_registry, patch(
                "Backend.artificial_intelligence.service.speech.get_ai_config"
            ) as mock_get_config:
                mock_client_cls.return_value = mock_client
                mock_get_config.return_value = mock_config
                mock_storage_instance = MagicMock()
                mock_storage_instance.save_from_url.return_value = "http://mock/speech.mp3"
                mock_storage.return_value = mock_storage_instance
                mock_registry_instance = MagicMock()
                mock_registry_instance.submit.side_effect = lambda task_fn, **kwargs: task_fn() or "mock_file_id"
                mock_registry_instance.resolve.return_value = "http://mock/speech.mp3"
                mock_registry.return_value = mock_registry_instance

                response = json.loads(handle_speech_generation(payload))
                results.append({"speed": speed, "error_code": response["error_code"]})

        print("\n语速比例测试:")
        for r in results:
            print(f"  {r['speed']}: error_code={r['error_code']}")


# ==================== 文本服务测试 ====================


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

        with patch(
            "Backend.artificial_intelligence.tools.text_tools.get_chat_model"
        ) as mock_get_model, patch(
            "Backend.artificial_intelligence.service.text.get_ai_config"
        ) as mock_get_config:
            mock_get_model.return_value = mock_llm
            mock_get_config.return_value = mock_config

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

        with patch(
            "Backend.artificial_intelligence.tools.text_tools.get_chat_model"
        ) as mock_get_model, patch(
            "Backend.artificial_intelligence.service.text.get_ai_config"
        ) as mock_get_config:
            mock_get_model.return_value = mock_llm
            mock_get_config.return_value = mock_config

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

            with patch(
                "Backend.artificial_intelligence.tools.text_tools.get_chat_model"
            ) as mock_get_model, patch(
                "Backend.artificial_intelligence.service.text.get_ai_config"
            ) as mock_get_config:
                mock_get_model.return_value = mock_llm
                mock_get_config.return_value = mock_config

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

        with patch(
            "Backend.artificial_intelligence.tools.text_tools.get_chat_model"
        ) as mock_get_model, patch(
            "Backend.artificial_intelligence.service.text.get_ai_config"
        ) as mock_get_config:
            mock_get_model.return_value = mock_llm
            mock_get_config.return_value = mock_config

            response = json.loads(handle_text_generation(payload))

        # 不应崩溃
        assert "error_code" in response
        print(f"\n超长指令测试: error_code={response['error_code']}")


# ==================== 跨服务测试 ====================


class TestCrossServiceBoundary:
    """跨服务边界测试"""

    @pytest.mark.boundary
    def test_wrong_interface_type(self):
        """测试错误的 interface_type"""
        mock_config = MagicMock()
        mock_config.media.image.enable = True
        mock_config.session.max_concurrent_requests = 0
        mock_config.session.ttl_seconds = 86400
        mock_config.providers = {}

        # 图像请求发送到错误的 interface_type
        payload = {
            "session_id": "test",
            "llm_content": [
                {
                    "role": "user",
                    "interface_type": "wrong_type",  # 错误类型
                    "part": [{"content_type": "text", "content_text": "Test"}],
                }
            ],
        }

        # 各服务应该能处理不匹配的 interface_type
        services = [
            (
                "image",
                handle_image_generation,
                "Backend.artificial_intelligence.service.image.get_ai_config",
            ),
            (
                "video",
                handle_video_generation,
                "Backend.artificial_intelligence.service.video.get_ai_config",
            ),
            (
                "music",
                handle_music_generation,
                "Backend.artificial_intelligence.service.music.get_ai_config",
            ),
            (
                "speech",
                handle_speech_generation,
                "Backend.artificial_intelligence.service.speech.get_ai_config",
            ),
            (
                "text",
                handle_text_generation,
                "Backend.artificial_intelligence.service.text.get_ai_config",
            ),
        ]

        results = []
        for name, handler, config_path in services:
            with patch(config_path) as mock_get_config:
                mock_get_config.return_value = mock_config
                try:
                    response = json.loads(handler(payload))
                    results.append(
                        {"service": name, "error_code": response.get("error_code")}
                    )
                except Exception as e:
                    results.append({"service": name, "exception": str(e)})

        print("\n错误 interface_type 测试:")
        for r in results:
            if "exception" in r:
                print(f"  {r['service']}: 异常 - {r['exception'][:50]}")
            else:
                print(f"  {r['service']}: error_code={r['error_code']}")

    @pytest.mark.boundary
    def test_malformed_payload_all_services(self):
        """测试畸形 payload 对所有服务的影响"""
        malformed_payloads = [
            {},
            None,
            "not a dict",
            {"llm_content": "not a list"},
            {"llm_content": [{"part": "not a list"}]},
            {"llm_content": [{"part": []}]},
        ]

        services = [
            ("image", handle_image_generation),
            ("video", handle_video_generation),
            ("music", handle_music_generation),
            ("speech", handle_speech_generation),
            ("text", handle_text_generation),
        ]

        print("\n畸形 payload 测试:")
        for payload_desc, payload in zip(
            [
                "empty",
                "None",
                "string",
                "llm_content not list",
                "part not list",
                "empty part",
            ],
            malformed_payloads,
        ):
            print(f"\n  Payload: {payload_desc}")
            for name, handler in services:
                try:
                    response = json.loads(handler(payload))
                    print(f"    {name}: error_code={response.get('error_code')}")
                except Exception as e:
                    print(f"    {name}: 异常 - {type(e).__name__}")


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short"])
