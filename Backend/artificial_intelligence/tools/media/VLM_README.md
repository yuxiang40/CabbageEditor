# VLM 多模态理解工具

## 概述

使用 `Qwen/Qwen3-Omni-30B-A3B-Instruct` 模型实现的多模态理解工具，支持图像、视频、音频内容分析。

## 功能特性

### 支持的媒体类型
- **图像理解**：描述图片内容、OCR 文字识别、图片对比分析
- **视频理解**：视频内容总结、动作识别、场景分析
- **音频理解**：语音转录、音频内容分析
- **多模态融合**：同时分析多种媒体类型

### 支持的 URL 格式
- `http://` 或 `https://` - 网络资源 URL
- `data:image/...;base64,...` - Base64 数据 URI（图像/音频）
- `fileid://xxx` - 内部文件 ID（自动解析为真实 URL）

## 配置方式

在 `ai_settings.py` 的 `media` 配置中添加 `omni` 部分：

```python
"media": {
    # ... 其他配置 ...
    "omni": {
        "enable": True,                              # 是否启用
        "provider": "siliconflow",                   # 服务提供商
        "model": "Qwen/Qwen3-Omni-30B-A3B-Instruct", # 模型名称
        "max_frames": 16,                            # 视频最大帧数
        "fps": 1.0,                                  # 视频帧率
        "image_detail": "high",                      # 图片细节级别: low/high/auto
        "request_timeout": 120.0,                    # 请求超时时间（秒）
    },
}
```

## 工具调用

### 工具名称
`analyze_media`

### 输入参数

```python
{
    "prompt": str,              # 分析提示词（必需）
    "image_urls": List[str],    # 图片 URL 列表（可选）
    "video_urls": List[str],    # 视频 URL 列表（可选）
    "audio_urls": List[str],    # 音频 URL 列表（可选）
}
```

至少需要提供一种媒体输入。

### 调用示例

#### 1. 图片理解
```python
{
    "prompt": "描述这张图片的内容",
    "image_urls": ["https://example.com/image.jpg"]
}
```

#### 2. 视频分析
```python
{
    "prompt": "总结这个视频讲了什么",
    "video_urls": ["fileid://abc123"]
}
```

#### 3. 音频转录
```python
{
    "prompt": "转录这段音频的文字内容",
    "audio_urls": ["https://example.com/audio.mp3"]
}
```

#### 4. 多模态融合
```python
{
    "prompt": "对比分析这些图片和视频的内容",
    "image_urls": ["https://example.com/img1.jpg", "fileid://xyz789"],
    "video_urls": ["https://example.com/video.mp4"]
}
```

## 返回格式

返回包含媒体 part 的结果，每个输入媒体对应一个 part：

```json
{
    "session_id": "xxx",
    "error_code": 0,
    "status_info": "success",
    "llm_content": [
        {
            "role": "tools",
            "interface_type": "omni",
            "sent_time_stamp": 1234567890,
            "part": [
                {
                    "content_type": "image",
                    "content_text": "VLM 生成的图片描述...",
                    "content_url": "fileid://abc123",
                    "parameter": {
                        "text_type": "media_understanding",
                        "original_prompt": "描述这张图片的内容"
                    }
                }
            ]
        }
    ]
}
```

### 字段说明
- `content_type`: 媒体类型（`image`/`video`/`audio`）
- `content_text`: VLM 对该媒体的理解描述
- `content_url`: 内部 file_id（格式为 `fileid://xxx`）
- `parameter.text_type`: 固定为 `"media_understanding"`
- `parameter.original_prompt`: 原始分析提示词

## 内部机制

### URL 解析流程
1. 检测输入 URL 是否为 `fileid://` 格式
2. 如果是，调用 `media_registry.resolve()` 解析为真实 URL
3. 传递真实 URL 给 VLM API
4. VLM 返回描述后，重新注册媒体获取新的 `file_id`
5. 返回包含 `file_id` 的 part（保持内部流转一致性）

### 线程安全
使用双重检查锁定（DCL）确保 OpenAI 客户端单例线程安全。

## 注意事项

1. **超时时间**：VLM 分析可能耗时较长，默认超时 120 秒
2. **Token 消耗**：视觉理解会消耗较多 token，尤其是视频分析
3. **API 限制**：不同服务商对图片尺寸、视频长度有不同限制
4. **描述复用**：所有输入媒体共享同一个 VLM 生成的描述（如需分别描述，需多次调用）

## 依赖项

- `openai` - OpenAI SDK（兼容 SiliconFlow API）
- `langchain_core` - LangChain 工具框架
- `pydantic` - 参数验证

## 实现文件

- 配置：`Backend/artificial_intelligence/config/ai_config.py`
- 工具：`Backend/artificial_intelligence/tools/media/omni_tools.py`
- 加载：`Backend/artificial_intelligence/tools/load_tools.py`
