"""
文本到背景音乐 (BGM) 生成工具

基于 Suno API 的简单封装：根据文本提示词生成可用作背景音乐的音频。
"""

from __future__ import annotations

import os
import threading
from typing import Optional

from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

from Backend.artificial_intelligence.config.ai_config import AIConfig, ProviderConfig
from Backend.artificial_intelligence.models.client_music import SunoMusicClient
from Backend.artificial_intelligence.service.context import get_current_session
from Backend.artificial_intelligence.service.media_registry import get_media_registry
from Backend.artificial_intelligence.service.storage_adapter import get_storage_adapter
from Backend.artificial_intelligence.tools.response_adapter import (
    build_part,
    build_success_result,
    build_error_result,
)

_DEFAULT_BASE_URL = "https://api.sunoapi.org"


# 客户端单例缓存（线程安全）
_MUSIC_CLIENT_CACHE: Optional[SunoMusicClient] = None
_MUSIC_CLIENT_LOCK = threading.Lock()


class TextToBGMInput(BaseModel):
    """文本到背景音乐生成输入"""

    prompt: str = Field(..., description="音乐内容或氛围的描述性文本提示词")
    style: Optional[str] = Field(
        default=None,
        description="可选的风格标签，例如 'lofi', 'ambient', 'fantasy', 'epic orchestral' 等",
    )
    model: str = Field(
        default="V5",
        description="Suno 模型版本，例如: V5, V4_5PLUS, V4_5, V4, V3_5",
    )
    duration: int = Field(
        default=20,
        description="期望的音乐时长（秒）。不同模型可能有上限，超出会被后端裁剪或拒绝。",
    )
    wait: bool = Field(
        default=True,
        description="是否同步等待任务完成。True 将轮询任务详情并在成功后下载音频。False 立即返回任务ID。",
    )
    max_wait_seconds: int = Field(
        default=None,
        description="最大等待时间（秒），从CONFIG读取。",
    )
    poll_interval: float = Field(
        default=None,
        description="轮询间隔（秒），从CONFIG读取。",
    )


def _resolve_suno_provider(config: AIConfig) -> Optional[ProviderConfig]:
    """
    解析 Suno API 配置，优先级：
    1. config.music 配置（独立配置项）
    2. 环境变量 SUNO_API_KEY
    """
    music_cfg = config.music
    api_key = music_cfg.api_key if music_cfg else None
    base_url = music_cfg.base_url if music_cfg else _DEFAULT_BASE_URL

    # 如果没有配置，尝试从环境变量读取
    if not api_key:
        api_key = os.getenv("SUNO_API_KEY")

    if not api_key:
        return None

    return ProviderConfig(
        name="suno",
        type="http",
        base_url=(base_url or _DEFAULT_BASE_URL).rstrip("/"),
        api_key=api_key.strip(),
    )


def load_music_tools(config: AIConfig):
    global _MUSIC_CLIENT_CACHE

    provider = _resolve_suno_provider(config)
    if provider is None:
        # 未配置 API Key 时不加载工具，保持系统正常
        print(
            "[警告] 未找到 Suno API 密钥，文本到BGM工具未启用。请设置环境变量 SUNO_API_KEY 或在 app_config.toml 中配置 provider 'suno'."
        )
        return []

    # 使用双重检查锁定获取或创建客户端单例
    if _MUSIC_CLIENT_CACHE is None:
        with _MUSIC_CLIENT_LOCK:
            if _MUSIC_CLIENT_CACHE is None:
                _MUSIC_CLIENT_CACHE = SunoMusicClient(provider)

    client = _MUSIC_CLIENT_CACHE
    media_registry = get_media_registry()
    storage_adapter = get_storage_adapter()

    def _generate_bgm(
        prompt: str,
        style: str | None = None,
        model: str = "V5",
        duration: int = 20,
        wait: bool = True,
        max_wait_seconds: int = None,
        poll_interval: float = None,
    ) -> str:
        # 应用配置默认值
        if max_wait_seconds is None or poll_interval is None:
            try:
                from Backend.artificial_intelligence.config.ai_config import (
                    get_ai_config,
                )

                config = get_ai_config()
                if max_wait_seconds is None:
                    max_wait_seconds = config.polling.max_wait_seconds
                if poll_interval is None:
                    poll_interval = config.polling.music_interval
            except Exception:
                # 回退到硬编码默认值
                if max_wait_seconds is None:
                    max_wait_seconds = 600
                if poll_interval is None:
                    poll_interval = 3.0

        data = TextToBGMInput(
            prompt=prompt,
            style=style,
            model=model,
            duration=duration,
            wait=wait,
            max_wait_seconds=max_wait_seconds,
            poll_interval=poll_interval,
        )

        if not data.prompt.strip():
            return build_error_result(error_message="提示词不能为空").to_envelope(
                interface_type="music"
            )

        # 异步返回模式（不等待结果）
        if not data.wait:
            try:
                result = client.generate_music(
                    prompt=data.prompt,
                    style=data.style,
                    model=data.model,
                    wait=False,
                    max_wait_seconds=data.max_wait_seconds,
                    poll_interval=data.poll_interval,
                )
                part = build_part(
                    content_type="text",
                    content_text=f"任务已提交，ID: {result.get('task_id')}",
                    parameter={
                        "music_style": data.style,
                    },
                )
                return build_success_result(
                    parts=[part],
                ).to_envelope(interface_type="music")
            except Exception as e:
                return build_error_result(error_message=str(e)).to_envelope(
                    interface_type="music"
                )

        # 获取当前 session_id
        session_id = get_current_session()

        # 定义后台任务：调用 API 生成音乐 + 存储（可能返回多个音频）
        # 返回格式：{"url": "主URL", "title": "...", ...} 或
        #          {"url": "主URL", "extra_file_ids": [{"file_id": "...", "title": "...", ...}, ...]}
        def task():
            result = client.generate_music(
                prompt=data.prompt,
                style=data.style,
                model=data.model,
                wait=True,
                max_wait_seconds=data.max_wait_seconds,
                poll_interval=data.poll_interval,
            )

            # 处理结果，可能有多个音频
            audio_items = []
            if isinstance(result, list) and len(result) > 0:
                for item in result:
                    audio_url = item.get("audio_url")
                    if audio_url:
                        # 通过存储适配器保存
                        local_url = storage_adapter.save_from_url(
                            cloud_url=audio_url,
                            session_id=session_id,
                            resource_type="audio",
                        )
                        audio_items.append(
                            {
                                "url": local_url,
                                "title": item.get("title") or data.prompt,
                                "duration": item.get("duration"),
                                "image_url": item.get("image_url"),
                            }
                        )

            if not audio_items:
                raise RuntimeError("未在结果中找到音频数据")

            # 单个音频：直接返回 URL 字符串
            if len(audio_items) == 1:
                return audio_items[0]["url"]

            # 多个音频：第一个作为主音频，其余注册为额外 file_id
            primary = audio_items[0]
            extra_file_ids = []

            for extra_item in audio_items[1:]:
                # 为每个额外音频创建一个简单任务，直接返回 URL
                extra_url = extra_item["url"]
                extra_fid = media_registry.submit(
                    task_fn=lambda u=extra_url: u,
                    resource_type="audio",
                    session_id=session_id,
                    content_text=extra_item.get("title", ""),
                )
                extra_file_ids.append(
                    {
                        "file_id": extra_fid,
                        "title": extra_item.get("title", ""),
                        "duration": extra_item.get("duration"),
                        "image_url": extra_item.get("image_url"),
                    }
                )

            return {
                "url": primary["url"],
                "title": primary.get("title", ""),
                "duration": primary.get("duration"),
                "image_url": primary.get("image_url"),
                "extra_file_ids": extra_file_ids,
            }

        try:
            # 提交任务到注册表，立即返回 file_id
            file_id = media_registry.submit(
                task_fn=task,
                resource_type="audio",
                session_id=session_id,
                content_text=data.prompt,
            )

            # 构建 part，使用 file_id（content_url 为 fileid://{id}，延迟解析）
            # 多音频场景在 resolve 时会通过 extra_file_ids 递归展开
            part = build_part(
                content_type="audio",
                content_text=data.prompt,
                file_id=file_id,
                parameter={
                    "music_style": data.style,
                },
            )

            return build_success_result(
                parts=[part],
            ).to_envelope(interface_type="music")

        except Exception as e:
            return build_error_result(error_message=str(e)).to_envelope(
                interface_type="music"
            )

    tool = StructuredTool(
        name="generate_bgm_music",
        description=(
            "根据文本提示词生成背景音乐 (BGM)。支持指定模型版本、风格标签；"
            "可选择同步等待生成完成或立即返回任务ID。"
            "返回 JSON 字符串，包含任务ID、状态、可用的音频URL列表。"
        ),
        args_schema=TextToBGMInput,
        func=_generate_bgm,
    )

    return [tool]


__all__ = ["load_music_tools"]
