"""
混合服务压力测试

测试多种服务同时运行时的资源隔离和性能表现。
"""

import json
import sys
import os
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../../.."))
)
sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
)

from Backend.artificial_intelligence.service.image import handle_image_generation
from Backend.artificial_intelligence.service.video import handle_video_generation
from Backend.artificial_intelligence.service.music import handle_music_generation
from Backend.artificial_intelligence.service.speech import handle_speech_generation
from Backend.artificial_intelligence.service.text import handle_text_generation
from fixtures import (
    create_image_mock_config,
    create_video_mock_config,
    create_music_mock_config,
    create_speech_mock_config,
    create_text_mock_config,
    create_mock_storage_adapter,
)


class TestMixedServiceStress:
    """混合服务压力测试"""

    @pytest.mark.stress
    @pytest.mark.slow
    def test_mixed_service_concurrent(self):
        """混合服务并发测试

        同时调用多种服务，验证资源隔离。
        """
        num_per_service = 20
        results = {
            "image": [],
            "video": [],
            "music": [],
            "speech": [],
            "text": [],
        }

        # Mock 配置和客户端
        mock_image_config = create_image_mock_config()
        mock_video_config = create_video_mock_config()
        mock_music_config = create_music_mock_config()
        mock_speech_config = create_speech_mock_config()
        mock_text_config = create_text_mock_config()

        mock_image_client = MagicMock()
        mock_image_client.generate.return_value = ("http://mock/image.png", "image/png")

        mock_video_client = MagicMock()
        mock_video_client.model = "wan2.1"
        mock_video_client.generate_video_from_image.return_value = {
            "output": {"video_url": "http://mock/video.mp4"}
        }

        mock_music_client = MagicMock()
        mock_music_client.generate_music.return_value = [
            {
                "audio_url": "http://mock/music.mp3",
                "duration": 30,
                "title": "Test",
                "model": "V5",
            }
        ]

        mock_speech_client = MagicMock()
        mock_speech_client.synthesize_async.return_value = {
            "audio_url": "http://mock/speech.mp3",
            "duration": 5.5,
        }

        mock_text_llm = MagicMock()
        mock_text_llm.invoke.return_value = MagicMock(content="Generated text")

        def make_image_request(idx: int) -> bool:
            try:
                payload = {
                    "session_id": f"mixed_image_{idx}",
                    "llm_content": [
                        {
                            "role": "user",
                            "interface_type": "image",
                            "part": [
                                {"content_type": "text", "content_text": f"Image {idx}"}
                            ],
                        }
                    ],
                }
                response = json.loads(handle_image_generation(payload))
                return response.get("error_code") == 0
            except Exception:
                return False

        def make_video_request(idx: int) -> bool:
            try:
                payload = {
                    "session_id": f"mixed_video_{idx}",
                    "llm_content": [
                        {
                            "role": "user",
                            "interface_type": "video",
                            "part": [
                                {
                                    "content_type": "text",
                                    "content_text": f"Video {idx}",
                                },
                                {
                                    "content_type": "image",
                                    "content_url": "http://img.com/src.png",
                                },
                            ],
                        }
                    ],
                }
                response = json.loads(handle_video_generation(payload))
                return response.get("error_code") == 0
            except Exception:
                return False

        def make_music_request(idx: int) -> bool:
            try:
                payload = {
                    "session_id": f"mixed_music_{idx}",
                    "llm_content": [
                        {
                            "role": "user",
                            "interface_type": "music",
                            "part": [
                                {"content_type": "text", "content_text": f"Music {idx}"}
                            ],
                        }
                    ],
                }
                response = json.loads(handle_music_generation(payload))
                return response.get("error_code") == 0
            except Exception:
                return False

        def make_speech_request(idx: int) -> bool:
            try:
                payload = {
                    "session_id": f"mixed_speech_{idx}",
                    "llm_content": [
                        {
                            "role": "user",
                            "interface_type": "speech",
                            "part": [
                                {
                                    "content_type": "text",
                                    "content_text": f"Speech {idx}",
                                }
                            ],
                        }
                    ],
                }
                response = json.loads(handle_speech_generation(payload))
                return response.get("error_code") == 0
            except Exception:
                return False

        def make_text_request(idx: int) -> bool:
            try:
                payload = {
                    "session_id": f"mixed_text_{idx}",
                    "llm_content": [
                        {
                            "role": "user",
                            "interface_type": "text",
                            "part": [
                                {
                                    "content_type": "text",
                                    "content_text": f"Text {idx}",
                                    "parameter": {"text_type": "product"},
                                }
                            ],
                        }
                    ],
                }
                response = json.loads(handle_text_generation(payload))
                return response.get("error_code") == 0
            except Exception:
                return False

        start_time = time.time()

        # 创建通用的 mock storage adapter
        mock_storage = create_mock_storage_adapter()

        # Patch 各服务的单例缓存和存储适配器
        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools._IMAGE_CLIENT_CACHE",
            mock_image_client,
        ), patch(
            "Backend.artificial_intelligence.tools.media.image_tools.get_storage_adapter",
            return_value=mock_storage,
        ), patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_igc, patch(
            "Backend.artificial_intelligence.tools.media.video_tools._VIDEO_CLIENT_CACHE",
            mock_video_client,
        ), patch(
            "Backend.artificial_intelligence.tools.media.video_tools.get_storage_adapter",
            return_value=mock_storage,
        ), patch(
            "Backend.artificial_intelligence.service.video.get_ai_config"
        ) as mock_vgc, patch(
            "Backend.artificial_intelligence.tools.media.music_tools._MUSIC_CLIENT_CACHE",
            mock_music_client,
        ), patch(
            "Backend.artificial_intelligence.tools.media.music_tools.get_storage_adapter",
            return_value=mock_storage,
        ), patch(
            "Backend.artificial_intelligence.service.music.get_ai_config"
        ) as mock_mgc, patch(
            "Backend.artificial_intelligence.tools.media.speech_tools._SPEECH_CLIENT_CACHE",
            mock_speech_client,
        ), patch(
            "Backend.artificial_intelligence.tools.media.speech_tools.get_storage_adapter",
            return_value=mock_storage,
        ), patch(
            "Backend.artificial_intelligence.service.speech.get_ai_config"
        ) as mock_sgc, patch(
            "Backend.artificial_intelligence.tools.text_tools.get_chat_model"
        ) as mock_tc, patch(
            "Backend.artificial_intelligence.service.text.get_ai_config"
        ) as mock_tgc:
            mock_igc.return_value = mock_image_config
            mock_vgc.return_value = mock_video_config
            mock_mgc.return_value = mock_music_config
            mock_sgc.return_value = mock_speech_config
            mock_tc.return_value = mock_text_llm
            mock_tgc.return_value = mock_text_config

            with ThreadPoolExecutor(max_workers=50) as executor:
                futures = []

                for i in range(num_per_service):
                    futures.append(("image", executor.submit(make_image_request, i)))
                    futures.append(("video", executor.submit(make_video_request, i)))
                    futures.append(("music", executor.submit(make_music_request, i)))
                    futures.append(("speech", executor.submit(make_speech_request, i)))
                    futures.append(("text", executor.submit(make_text_request, i)))

                for service_type, future in futures:
                    try:
                        result = future.result(timeout=30)
                        results[service_type].append(result)
                    except Exception:
                        results[service_type].append(False)

        total_duration = time.time() - start_time

        print("\n混合服务并发测试结果:")
        print(f"  总耗时: {total_duration:.2f}s")
        for service, service_results in results.items():
            success_count = sum(service_results)
            print(f"  {service}: {success_count}/{len(service_results)} 成功")

        # 验证：各服务都应该有成功请求
        for service, service_results in results.items():
            success_rate = (
                sum(service_results) / len(service_results) if service_results else 0
            )
            assert success_rate >= 0.8, f"{service} 成功率 {success_rate:.2%} 低于 80%"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short", "-m", "stress"])
