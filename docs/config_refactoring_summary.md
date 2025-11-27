# 硬编码参数配置化重构总结

## 重构概述

将分散在各个模块中的硬编码参数集中到配置文件中，提高可维护性和可配置性。

## 配置结构

### ai_settings.py 新增配置节

#### 1. network（网络配置）
```python
"network": {
    "request_timeout": 60,           # HTTP 请求超时（秒）
    "download_timeout": 300,         # 文件下载超时（秒）
    "download_chunk_size": 8192,     # 下载块大小（字节）
    "download_retries": 2,           # 下载重试次数
    "download_backoff_factor": 0.5,  # 重试退避系数
}
```

#### 2. polling（异步任务轮询配置）
```python
"polling": {
    "max_wait_seconds": 600,         # 任务最大等待时间（秒）
    "default_interval": 3.0,         # 默认轮询间隔（秒）
    "service_intervals": {           # 各服务特定轮询间隔
        "speech": 2.0,               # 语音合成轮询间隔
        "music": 5.0,                # 音乐生成轮询间隔
        "video": 3.0,                # 视频生成轮询间隔
    },
}
```

#### 3. session（会话管理配置）
```python
"session": {
    "ttl_seconds": 86400,            # 会话过期时间（24小时）
    "max_sessions": 10000,           # 最大会话数
    "max_messages_per_session": 100, # 单会话最大消息数
}
```

#### 4. media（媒体配置扩展）
```python
"media": {
    "audio": {                       # 新增音频配置
        "sample_rate": 24000,        # 音频采样率（Hz）
        "bitrate": 160,              # 音频比特率（kbps）
    },
    "image": {
        # ... 现有配置 ...
        "max_size": 2000,            # 图像最大尺寸（像素）
        "min_size": 360,             # 图像最小尺寸（像素）
    },
    "video": {
        # ... 现有配置 ...
    },
}
```

### ai_config.py 新增配置类

#### 1. NetworkConfig
```python
@dataclass(frozen=True)
class NetworkConfig:
    """网络配置"""
    request_timeout: int = 60
    download_timeout: int = 300
    download_chunk_size: int = 8192
    download_retries: int = 2
    download_backoff_factor: float = 0.5
```

#### 2. PollingConfig
```python
@dataclass(frozen=True)
class PollingConfig:
    """异步任务轮询配置"""
    max_wait_seconds: int = 600
    default_interval: float = 3.0
    speech_interval: float = 2.0
    music_interval: float = 5.0
    video_interval: float = 3.0
```

#### 3. AudioConfig
```python
@dataclass(frozen=True)
class AudioConfig:
    """音频配置"""
    sample_rate: int = 24000
    bitrate: int = 160
```

#### 4. ImageConstraintsConfig
```python
@dataclass(frozen=True)
class ImageConstraintsConfig:
    """图像尺寸约束配置"""
    max_size: int = 2000
    min_size: int = 360
```

#### 5. SessionConfig
```python
@dataclass(frozen=True)
class SessionConfig:
    """会话管理配置"""
    ttl_seconds: int = 86400
    max_sessions: int = 10000
    max_messages_per_session: int = 100
```

#### 6. 更新 AIConfig
```python
@dataclass(frozen=True)
class AIConfig:
    """AI 配置"""
    providers: Dict[str, ProviderConfig]
    chat: ChatModelConfig
    tool_models: Dict[str, ToolModelConfig]
    network: NetworkConfig           # 新增
    polling: PollingConfig           # 新增
    session: SessionConfig           # 新增
    media: MediaConfig               # 扩展
    tts: TTSConfig
    music: MusicConfig
```

## 代码迁移

### 迁移的文件和函数

#### 1. local_storage/downloader.py
- ✅ `download_file()`: 使用 `config.network.*`
- ✅ `download_file_async()`: 使用 `config.network.*`
- ✅ 新增 `_get_network_defaults()` 辅助函数

#### 2. local_storage/manager.py
- ✅ `save_resource_from_url()`: 使用 `config.network.*`
- ✅ `save_resource_from_url_async()`: 使用 `config.network.*`

#### 3. models/utils.py
- ✅ `resize_image_with_constraints()`: 使用 `config.media.image_constraints.*`
- ✅ `TaskPoller.__init__()`: 使用 `config.polling.*`

#### 4. agent/conversation_store.py
- ✅ `ThreadSafeConversationStore.__init__()`: 使用 `config.session.*`

#### 5. agent/media_history.py
- ✅ `MediaHistoryStore.__init__()`: 使用 `config.session.*`

#### 6. tools/media/speech_tools.py
- ✅ `TextToSpeechInput`: 使用配置默认值
- ✅ `_text_to_speech()`: 使用 `config.media.audio.*` 和 `config.polling.speech_interval`

#### 7. tools/media/music_tools.py
- ✅ `TextToBGMInput`: 使用配置默认值
- ✅ `_generate_bgm()`: 使用 `config.polling.*`

## 向后兼容性

所有修改都保持了向后兼容：

1. **参数默认值**: 函数签名中的默认值改为 `None`，在函数内部从配置读取
2. **异常处理**: 配置读取失败时回退到硬编码默认值
3. **显式传参**: 调用方仍可显式传递参数，配置仅在参数为 `None` 时生效

示例：
```python
# 使用配置默认值
download_file(url, path)  

# 显式传参（覆盖配置）
download_file(url, path, timeout=600)  
```

## 未迁移的内容

以下内容保持原状，不纳入配置：

1. **协议标识符**: `FILEID_SCHEME = "fileid://"` （response_adapter.py）
2. **第三方 API 固定值**: 错误码 `20000000` （client_speech.py）
3. **模块级变量**: Logger 实例、线程锁
4. **DEFAULT_SYSTEM_PROMPT**: 保持在 ai_settings.py 作为常量

## 使用方式

### 访问配置
```python
from Backend.artificial_intelligence.config.ai_config import get_ai_config

config = get_ai_config()
timeout = config.network.download_timeout
sample_rate = config.media.audio.sample_rate
ttl = config.session.ttl_seconds
```

### 修改配置
编辑 `Backend/artificial_intelligence/config/ai_settings.py` 文件：
```python
AI_SETTINGS: Dict[str, Any] = {
    "network": {
        "download_timeout": 600,  # 修改为 10 分钟
    },
    # ...
}
```

### 重新加载配置
```python
from Backend.artificial_intelligence.config.ai_config import reload_ai_config
reload_ai_config()
```

## 测试验证

所有修改已通过以下测试：
- ✅ 配置加载测试
- ✅ 网络组件测试
- ✅ 轮询组件测试
- ✅ 会话存储测试
- ✅ 向后兼容性测试

## 优势

1. **集中管理**: 所有可配置参数集中在一个文件中
2. **类型安全**: 使用 dataclass 提供类型检查
3. **易于调整**: 无需修改代码即可调整参数
4. **环境差异化**: 不同环境可使用不同配置文件
5. **向后兼容**: 不破坏现有代码

## 后续建议

1. **环境变量支持**: 为关键参数（如超时、重试）添加环境变量覆盖
2. **配置验证**: 添加配置值范围校验（如 sample_rate 必须在 [8000, 48000]）
3. **配置热更新**: 考虑为网络/会话配置提供独立的重载机制
4. **配置文档**: 为每个配置项添加详细的注释说明
