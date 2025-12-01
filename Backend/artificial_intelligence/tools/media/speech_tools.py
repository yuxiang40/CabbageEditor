"""
语音合成工具 - 使用火山引擎TTS进行HTTP非流式语音合成
"""

from __future__ import annotations

import threading
from typing import Optional

from pydantic import BaseModel, Field
from langchain_core.tools import StructuredTool

from Backend.artificial_intelligence.config.ai_config import AIConfig
from Backend.artificial_intelligence.models.client_speech import TTSClient
from Backend.artificial_intelligence.models.speech_config import AppConfig, AudioConfig
from Backend.artificial_intelligence.service.context import get_current_session
from Backend.artificial_intelligence.service.media_registry import get_media_registry
from Backend.artificial_intelligence.service.storage_adapter import get_storage_adapter
from Backend.artificial_intelligence.tools.response_adapter import (
    build_part,
    build_success_result,
    build_error_result,
)


# 客户端单例缓存（线程安全）
_SPEECH_CLIENT_CACHE: Optional[TTSClient] = None
_SPEECH_CLIENT_LOCK = threading.Lock()


class SpeechInput(BaseModel):
    """文本转语音的输入参数"""

    text: str = Field(description="待合成的文本内容")
    voice_type: str = Field(
        default="zh_female_cancan_mars_bigtts",
        description="音色类型，例如：zh_female_cancan_mars_bigtts（女声）、zh_male_M392_conversation_wvae_bigtts（男声）",
    )
    speed_ratio: float = Field(
        default=1.0,
        description="语速比例，范围 [0.1, 2.0]，1.0 为正常速度",
    )
    loudness_ratio: float = Field(
        default=1.0,
        description="音量比例，范围 [0.5, 2.0]，1.0 为正常音量",
    )
    encoding: str = Field(
        default="mp3", description="音频格式，可选：mp3、wav、ogg_opus、pcm"
    )
    rate: int = Field(default=None, description="采样率（从CONFIG读取）")
    max_wait_seconds: int = Field(
        default=None, description="最大等待时间（从CONFIG读取）"
    )
    poll_interval: float = Field(default=None, description="轮询间隔（从CONFIG读取）")


def load_speech_tools(config: AIConfig):
    """
    加载语音合成工具

    该工具使用火山引擎TTS进行语音合成，支持：
    - 多种音色选择
    - 语速和音量调节
    - 多种音频格式输出
    - 返回云端音频 URL

    Args:
        config: 应用配置

    Returns:
        StructuredTool 列表
    """
    global _SPEECH_CLIENT_CACHE

    # 从配置中获取TTS凭证
    speech_config = config.tts
    appid = speech_config.appid
    token = speech_config.token

    if not appid or not token:
        print(
            "[警告] 未配置火山引擎TTS凭证，语音合成工具将不可用。"
            "请在配置文件中配置 tts.appid 和 tts.token"
        )
        return []

    # 使用双重检查锁定获取或创建 TTS 客户端单例
    if _SPEECH_CLIENT_CACHE is None:
        with _SPEECH_CLIENT_LOCK:
            if _SPEECH_CLIENT_CACHE is None:
                app_config = AppConfig(appid=appid, token=token)
                _SPEECH_CLIENT_CACHE = TTSClient(app_config)

    speech_client = _SPEECH_CLIENT_CACHE
    media_registry = get_media_registry()
    storage_adapter = get_storage_adapter()

    def _text_to_speech(
        text: str,
        voice_type: str = "zh_female_cancan_mars_bigtts",
        speed_ratio: float = 1.0,
        loudness_ratio: float = 1.0,
        encoding: str = "mp3",
        rate: int = None,
        max_wait_seconds: int = None,
        poll_interval: float = None,
    ) -> str:
        """
        文本转语音

        Args:
            text: 待合成的文本
            voice_type: 音色类型
            speed_ratio: 语速比例
            loudness_ratio: 音量比例
            encoding: 音频格式
            rate: 采样率（从CONFIG读取）
            max_wait_seconds: 最大等待时间（从CONFIG读取）
            poll_interval: 轮询间隔（从CONFIG读取）

        Returns:
            JSON 格式的合成结果
        """
        # 应用配置默认值
        if rate is None or max_wait_seconds is None or poll_interval is None:
            try:
                from Backend.artificial_intelligence.config.ai_config import (
                    get_ai_config,
                )

                ai_config = get_ai_config()
                if rate is None:
                    rate = ai_config.media.audio.sample_rate
                if max_wait_seconds is None:
                    max_wait_seconds = ai_config.polling.max_wait_seconds
                if poll_interval is None:
                    poll_interval = ai_config.polling.speech_interval
            except Exception:
                # 回退到硬编码默认值
                if rate is None:
                    rate = 24000
                if max_wait_seconds is None:
                    max_wait_seconds = 60
                if poll_interval is None:
                    poll_interval = 2.0

        # 验证输入
        if not text or not text.strip():
            return build_error_result(error_message="文本内容不能为空").to_envelope(
                interface_type="speech"
            )

        if len(text) > 1000:
            return build_error_result(
                error_message="文本长度超过1000字符，请分段合成"
            ).to_envelope(interface_type="speech")

        if not (0.1 <= speed_ratio <= 2.0):
            return build_error_result(
                error_message="语速比例应在 0.1 到 2.0 之间"
            ).to_envelope(interface_type="speech")

        if not (0.5 <= loudness_ratio <= 2.0):
            return build_error_result(
                error_message="音量比例应在 0.5 到 2.0 之间"
            ).to_envelope(interface_type="speech")

        # 获取当前 session_id
        session_id = get_current_session()

        # 配置音频参数
        audio_config = AudioConfig(
            voice_type=voice_type,
            encoding=encoding,
            speed_ratio=speed_ratio,
            rate=rate,
            loudness_ratio=loudness_ratio,
        )

        # 定义后台任务：调用 API 合成语音 + 存储
        def task():
            # 提交任务并轮询
            result = speech_client.synthesize(
                text=text,
                audio_config=audio_config,
                max_wait_seconds=max_wait_seconds,
                poll_interval=poll_interval,
            )

            # 获取云端 URL
            cloud_url = result.get("audio_url")
            if not cloud_url:
                raise RuntimeError("语音合成成功但未返回 URL")

            # 通过存储适配器保存（本地模式下载，云端模式直接返回）
            return storage_adapter.save_from_url(
                cloud_url=cloud_url,
                session_id=session_id,
                resource_type="audio",
            )

        try:
            # 提交任务到注册表，立即返回 file_id
            file_id = media_registry.submit(
                task_fn=task,
                resource_type="audio",
                session_id=session_id,
            )

            # 构建 part，使用 file_id（content_url 延迟解析）
            part = build_part(
                content_type="audio",
                content_text=text,
                file_id=file_id,
                parameter={
                    "speech_type": voice_type,
                },
            )

            # 返回成功结果
            return build_success_result(
                parts=[part],
            ).to_envelope(interface_type="speech")

        except Exception as e:
            return build_error_result(error_message=str(e)).to_envelope(
                interface_type="speech"
            )

    # 创建结构化工具
    tool = StructuredTool.from_function(
        func=_text_to_speech,
        name="text_to_speech",
        description="使用火山引擎TTS将文本转换为语音。异步提交任务并返回音频URL，支持多种音色、语速、音量和格式调整。",
        args_schema=SpeechInput,
    )

    return [tool]


__all__ = ["load_speech_tools"]
