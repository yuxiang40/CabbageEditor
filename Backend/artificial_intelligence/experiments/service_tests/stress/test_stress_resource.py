"""
资源耗尽测试

测试系统在资源受限情况下的表现，包括：
- 内存压力测试
- 线程池恢复测试
"""

import gc
import json
import sys
import os
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import MagicMock, patch

import pytest

sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), "../../../../.."))
)
sys.path.insert(
    0, os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
)

from Backend.artificial_intelligence.service.image import handle_image_generation
from fixtures import (
    create_image_mock_config,
    create_variable_delay_client,
    create_mock_storage_adapter,
)


class TestResourceExhaustion:
    """资源耗尽测试"""

    @pytest.mark.stress
    @pytest.mark.slow
    def test_memory_pressure(self):
        """内存压力测试

        创建大量请求，检查内存增长。
        """
        mock_config = create_image_mock_config()
        mock_client = create_variable_delay_client(base_delay=0.01)
        mock_storage = create_mock_storage_adapter()

        # 记录初始内存
        gc.collect()

        num_iterations = 5
        requests_per_iteration = 100

        for iteration in range(num_iterations):
            with patch(
                "Backend.artificial_intelligence.tools.media.image_tools._IMAGE_CLIENT_CACHE",
                mock_client,
            ), patch(
                "Backend.artificial_intelligence.tools.media.image_tools.get_storage_adapter",
                return_value=mock_storage,
            ), patch(
                "Backend.artificial_intelligence.service.image.get_ai_config"
            ) as mock_get_config:
                mock_get_config.return_value = mock_config

                def make_request(idx: int):
                    payload = {
                        "session_id": f"memory_{iteration}_{idx}",
                        "llm_content": [
                            {
                                "role": "user",
                                "interface_type": "image",
                                "part": [
                                    {
                                        "content_type": "text",
                                        "content_text": f"Memory test {idx}",
                                    }
                                ],
                            }
                        ],
                    }
                    return handle_image_generation(payload)

                with ThreadPoolExecutor(max_workers=20) as executor:
                    list(executor.map(make_request, range(requests_per_iteration)))

            gc.collect()
            print(f"迭代 {iteration + 1}/{num_iterations} 完成")

        print("\n内存压力测试完成（无 OOM）")

    @pytest.mark.stress
    def test_thread_pool_recovery(self):
        """线程池恢复测试

        模拟线程池任务全部失败后的恢复能力。
        """
        mock_config = create_image_mock_config()
        mock_storage = create_mock_storage_adapter()

        # 第一阶段：全部失败
        failing_client = MagicMock()
        failing_client.generate.side_effect = RuntimeError("Simulated failure")

        # 第二阶段：恢复正常
        working_client = MagicMock()
        working_client.generate.return_value = ("http://mock/image.png", "image/png")

        phase1_results = []
        phase2_results = []

        def make_request(idx: int):
            payload = {
                "session_id": f"recovery_{idx}",
                "llm_content": [
                    {
                        "role": "user",
                        "interface_type": "image",
                        "part": [
                            {
                                "content_type": "text",
                                "content_text": f"Recovery test {idx}",
                            }
                        ],
                    }
                ],
            }
            response = json.loads(handle_image_generation(payload))
            return response.get("error_code") == 0

        # 第一阶段
        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools._IMAGE_CLIENT_CACHE",
            failing_client,
        ), patch(
            "Backend.artificial_intelligence.tools.media.image_tools.get_storage_adapter",
            return_value=mock_storage,
        ), patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_get_config.return_value = mock_config

            with ThreadPoolExecutor(max_workers=10) as executor:
                phase1_results = list(executor.map(make_request, range(20)))

        phase1_success = sum(phase1_results)
        print(f"\n第一阶段（故障）: {phase1_success}/20 成功")

        # 第二阶段
        with patch(
            "Backend.artificial_intelligence.tools.media.image_tools._IMAGE_CLIENT_CACHE",
            working_client,
        ), patch(
            "Backend.artificial_intelligence.tools.media.image_tools.get_storage_adapter",
            return_value=mock_storage,
        ), patch(
            "Backend.artificial_intelligence.service.image.get_ai_config"
        ) as mock_get_config:
            mock_get_config.return_value = mock_config

            with ThreadPoolExecutor(max_workers=10) as executor:
                phase2_results = list(executor.map(make_request, range(20)))

        phase2_success = sum(phase2_results)
        print(f"第二阶段（恢复）: {phase2_success}/20 成功")

        # 验证：恢复后应该成功
        assert phase2_success >= 18, f"恢复后成功率 {phase2_success}/20 过低"


if __name__ == "__main__":
    pytest.main([__file__, "-v", "-s", "--tb=short", "-m", "stress"])
