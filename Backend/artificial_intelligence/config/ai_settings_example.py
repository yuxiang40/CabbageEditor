from __future__ import annotations

from typing import Any, Dict

DEFAULT_SYSTEM_PROMPT = (
    "你是 CabbageEditor 的内置助手。请在回答前检查可用工具，不要编造答案。"
    "必要时调用 MCP、图像或视频工具。回答时用中文简洁回答。"
)

AI_SETTINGS: Dict[str, Any] = {
    "runtime": {
        "enable_gpu": False,
        "log_level": "INFO",
    },
    "network": {
        "request_timeout": 60,
        "download_timeout": 300,
        "download_chunk_size": 8192,
        "download_retries": 2,
        "download_backoff_factor": 0.5,
    },
    "polling": {
        "max_wait_seconds": 600,
        "default_interval": 3.0,
        "service_intervals": {
            "speech": 2.0,
            "music": 5.0,
            "video": 3.0,
        },
    },
    "session": {
        "ttl_seconds": 86400,  # 24 hours
        "max_sessions": 10000,
        "max_messages_per_session": 100,
    },
    "providers": [
        {
            "name": "siliconflow",
            "type": "openai-compatible",
            "base_url": "https://api.siliconflow.cn/v1",
            "api_key": "sk-xxxxx",
        },
        {
            "name": "closeai",
            "type": "openai-compatible",
            "base_url": "https://api.openai-proxy.org/v1",
            "api_key": "sk-xxxxx",
        },
        {
            "name": "lingya",
            "type": "openai-compatible",
            "base_url": "https://api.lingyaai.cn/v1",
            "api_key": "sk-xxxxx",
        },
        {
            "name": "dashscope",
            "type": "dashscope",
            "base_url": "https://dashscope.aliyuncs.com/api/v1",
            "api_key": "sk-xxxxx",
        },
        {
            "name": "doubao",
            "type": "openai-compatible",
            "base_url": "https://ark.cn-beijing.volces.com/api/v3",
            "api_key": "sk-your-doubao-key",
        },
    ],
    "llm": {
        "chat": {
            "provider": "siliconflow",
            "model": "deepseek-ai/DeepSeek-V3.2-Exp",
            "temperature": 0.95,
            "request_timeout": 60,
            "system_prompt": DEFAULT_SYSTEM_PROMPT,
        },
        "tool_models": {
            "mcp": {
                "provider": "siliconflow",
                "model": "deepseek-ai/DeepSeek-V3.2-Exp",
            }
        },
    },
    "media": {
        "audio": {
            "sample_rate": 24000,
            "bitrate": 160,
        },
        "image": {
            "enable": True,
            "provider": "lingya",
            "model": "nano-banana",
            "base_url": "https://api.lingyaai.cn/v1/images/generations",
            "max_size": 2000,
            "min_size": 360,
        },
        "video": {
            "enable": True,
            "provider": "dashscope",
            "model": "wan2.2-i2v-flash",
            "base_url": "https://dashscope.aliyuncs.com/api/v1",
        },
        "omni": {
            "enable": True,
            "provider": "siliconflow",
            "model": "Qwen/Qwen3-Omni-30B-A3B-Instruct",
            "max_frames": 16,
            "fps": 1.0,
            "image_detail": "high",
            "request_timeout": 120.0,
        },
    },
    "tts": {
        # 火山引擎 TTS 配置
        # 获取方式: https://www.volcengine.com/docs/6561/196768
        "appid": "your-tts-appid",
        "token": "your-tts-token",
    },
    "music": {
        # Suno API 配置 (文本到背景音乐 BGM 生成)
        # 获取方式: https://www.sunoapi.org
        "api_key": "your-key",
        "base_url": "https://api.sunoapi.org",
    },
}
