#!/usr/bin/env python3
"""
流式 API 测试脚本

测试 /api/ai/message/stream 端点是否符合 llms.txt 标准格式
"""

import requests
import json
import time
from typing import Dict, Any


def validate_response(data: Dict[str, Any]) -> bool:
    """
    验证响应是否符合 llms.txt 标准格式

    必需字段：
    - session_id: String
    - error_code: Number (0 表示成功)
    - status_info: String
    - llm_content: Array
    """
    required_fields = ["session_id", "error_code", "status_info", "llm_content"]

    for field in required_fields:
        if field not in data:
            print(f"❌ 缺少必需字段: {field}")
            return False

    if not isinstance(data["session_id"], str):
        print(f"❌ session_id 类型错误: {type(data['session_id'])}")
        return False

    if not isinstance(data["error_code"], int):
        print(f"❌ error_code 类型错误: {type(data['error_code'])}")
        return False

    if not isinstance(data["llm_content"], list):
        print(f"❌ llm_content 类型错误: {type(data['llm_content'])}")
        return False

    # 验证 llm_content 结构
    for entry in data["llm_content"]:
        required_entry_fields = ["role", "interface_type", "sent_time_stamp", "part"]
        for field in required_entry_fields:
            if field not in entry:
                print(f"❌ llm_content entry 缺少字段: {field}")
                return False

        # 验证 part 结构
        for part in entry["part"]:
            required_part_fields = ["content_type", "content_text", "content_url"]
            for field in required_part_fields:
                if field not in part:
                    print(f"❌ part 缺少字段: {field}")
                    return False

    print("✓ 响应格式验证通过")
    return True


def test_streaming_api(base_url: str = "http://localhost:20100"):
    """测试流式 API"""

    print("=" * 60)
    print("流式 API 测试")
    print("=" * 60)

    # 构建符合标准格式的请求
    test_session_id = f"test-session-{int(time.time())}"

    payload = {
        "session_id": test_session_id,
        "llm_content": [
            {
                "role": "user",
                "interface_type": "integrated",
                "sent_time_stamp": int(time.time()),
                "part": [
                    {
                        "content_type": "text",
                        "content_text": "你好，请简单介绍一下自己",
                        "content_url": "",
                        "parameter": {},
                    }
                ],
            }
        ],
        "metadata": {},
    }

    print("\n📤 发送请求:")
    print(f"  URL: {base_url}/api/ai/message/stream")
    print(f"  Session ID: {test_session_id}")
    print(f"  用户消息: {payload['llm_content'][0]['part'][0]['content_text']}")

    try:
        response = requests.post(
            f"{base_url}/api/ai/message/stream",
            json=payload,
            stream=True,
            headers={"Content-Type": "application/json"},
            timeout=60,
        )

        if response.status_code != 200:
            print(f"❌ HTTP 错误: {response.status_code}")
            print(response.text)
            return False

        print(f"\n✓ 连接成功 (HTTP {response.status_code})")
        print(f"  Content-Type: {response.headers.get('Content-Type')}")
        print("\n" + "=" * 60)
        print("接收流式响应:")
        print("=" * 60)

        event_count = 0
        valid_count = 0

        for line in response.iter_lines():
            if line:
                line_str = line.decode("utf-8")

                if line_str.startswith("data: "):
                    event_count += 1
                    data = json.loads(line_str[6:])

                    print(f"\n📨 事件 #{event_count}")
                    print(f"  Session ID: {data.get('session_id')}")
                    print(f"  Error Code: {data.get('error_code')}")
                    print(f"  Status: {data.get('status_info')}")

                    # 验证格式
                    if validate_response(data):
                        valid_count += 1

                        # 显示内容
                        if data.get("error_code") == 0:
                            for entry in data.get("llm_content", []):
                                print(f"\n  角色: {entry.get('role')}")
                                print(f"  接口类型: {entry.get('interface_type')}")
                                print(f"  时间戳: {entry.get('sent_time_stamp')}")
                                print(f"  内容部分数量: {len(entry.get('part', []))}")

                                for idx, part in enumerate(entry.get("part", []), 1):
                                    content_type = part.get("content_type")
                                    print(f"\n    Part #{idx}:")
                                    print(f"      类型: {content_type}")

                                    if content_type == "text":
                                        text = part.get("content_text", "")
                                        preview = (
                                            text[:100] + "..."
                                            if len(text) > 100
                                            else text
                                        )
                                        print(f"      文本: {preview}")
                                    elif content_type in ["image", "video", "audio"]:
                                        print(
                                            f"      URL: {part.get('content_url', '')}"
                                        )
                        else:
                            print(f"\n  ⚠️  错误响应: {data.get('status_info')}")

        print("\n" + "=" * 60)
        print("测试结果:")
        print("=" * 60)
        print(f"  总事件数: {event_count}")
        print(f"  格式验证通过: {valid_count}")

        if event_count > 0 and valid_count == event_count:
            print("\n✅ 测试通过！所有响应都符合 llms.txt 标准格式")
            return True
        elif event_count == 0:
            print("\n❌ 测试失败：未收到任何事件")
            return False
        else:
            print(f"\n⚠️  部分失败：{event_count - valid_count} 个事件格式不正确")
            return False

    except requests.exceptions.Timeout:
        print("\n❌ 请求超时")
        return False
    except requests.exceptions.ConnectionError:
        print(f"\n❌ 连接失败：无法连接到 {base_url}")
        print("   请确保服务器正在运行")
        return False
    except Exception as e:
        print(f"\n❌ 测试失败: {e}")
        import traceback

        traceback.print_exc()
        return False


if __name__ == "__main__":
    import sys

    # 允许通过命令行参数指定 URL
    base_url = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:20100"

    success = test_streaming_api(base_url)
    sys.exit(0 if success else 1)
