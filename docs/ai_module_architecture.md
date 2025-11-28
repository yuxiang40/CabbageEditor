# AI 模块架构文档

> **模块路径**: `Backend/artificial_intelligence/`
>
> **最后更新**: 2025-11-28

## 1. 模块概述

`artificial_intelligence` 模块是 CabbageEditor 的 AI 核心，基于 **LangChain** 框架实现多模态 Agent 能力，支持：

- **文本对话**：基于 OpenAI Compatible API 的多轮对话
- **图像生成**：文生图、图生图、多图合成
- **视频生成**：文生视频、图生视频
- **语音合成**：TTS 文本转语音
- **音乐生成**：文本描述生成音乐
- **场景操控**：通过 MCP 工具查询/变换 3D 场景

---

## 2. 目录结构

```
artificial_intelligence/
├── __init__.py              # 模块入口，支持 InnerAgentWorkflow 提示词覆盖
├── service.py               # 服务入口薄层（转发到 service/*.py）
│
├── agent/                   # Agent 执行层
│   ├── executor.py          # Agent 创建、运行（run_agent/stream_agent）
│   ├── conversation.py      # 会话历史访问接口
│   ├── conversation_store.py # 线程安全会话存储（ThreadSafeConversationStore）
│   ├── interface.py         # 请求处理入口（process_chat_request）
│   └── protocol.py          # 消息协议（part 封装、媒体历史构建）
│
├── config/                  # 配置管理
│   ├── ai_config.py         # AIConfig 数据类定义与加载
│   ├── ai_settings.py       # 配置数据源（从 toml 加载）
│   └── ai_settings.toml     # 配置文件模板
│
├── models/                  # LLM 客户端
│   ├── chat_loader.py       # 聊天模型工厂（get_chat_model）
│   ├── client_openai.py     # OpenAI Compatible 客户端
│   ├── client_image.py      # 图像生成客户端（LingyaImageClient）
│   ├── client_video.py      # 视频生成客户端
│   ├── client_speech.py     # TTS 客户端
│   └── client_music.py      # 音乐生成客户端
│
├── service/                 # 服务层（对外接口）
│   ├── integrated.py        # 统一对话入口（handle_integrated_entrance）
│   ├── image.py             # 图像生成服务
│   ├── video.py             # 视频生成服务
│   ├── speech.py            # 语音合成服务
│   ├── music.py             # 音乐生成服务
│   ├── text.py              # 文案生成服务
│   ├── common.py            # 公共函数（响应构建、参数提取）
│   ├── context.py           # 会话上下文（ContextVar）
│   ├── concurrency.py       # 并发控制（SessionConcurrencyManager）
│   ├── media_registry.py    # 媒体资源注册表（file_id 管理）
│   └── storage_adapter.py   # 存储适配器（本地/云端）
│
├── tools/                   # Agent 工具
│   ├── load_tools.py        # 工具加载器
│   ├── response_adapter.py  # 工具响应适配器（ToolResult）
│   ├── text_tools.py        # 文案生成工具
│   ├── mcp/                 # MCP 场景工具
│   │   ├── scene_tools.py   # scene_query, transform_model
│   │   └── registry.py      # 工具注册
│   └── media/               # 媒体生成工具
│       ├── image_tools.py   # generate_image
│       ├── video_tools.py   # generate_video
│       ├── speech_tools.py  # generate_speech
│       └── music_tools.py   # generate_music
│
└── experiments/             # 实验性代码（不纳入生产）
    ├── llm_agents/          # Agent 实验
    ├── media_tests/         # 媒体生成测试
    └── service_tests/       # 服务接口测试
```

---

## 3. 架构分层

```
┌─────────────────────────────────────────────────────────────────┐
│                        HTTP API / WebChannel                     │
│              (network_service/server.py, frontend_bridge/)       │
└───────────────────────────────┬─────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────┐
│                         Service Layer                            │
│   service/integrated.py  service/image.py  service/video.py ...  │
│   ┌─────────────────────────────────────────────────────────┐   │
│   │  • 请求解析 (ensure_dict, extract_parameter)            │   │
│   │  • 并发控制 (session_concurrency)                       │   │
│   │  • 响应构建 (build_success_response, build_error_response)│   │
│   └─────────────────────────────────────────────────────────┘   │
└───────────────────────────────┬─────────────────────────────────┘
                                │
                                ▼
┌─────────────────────────────────────────────────────────────────┐
│                          Agent Layer                             │
│        agent/executor.py  agent/interface.py  agent/protocol.py  │
│   ┌─────────────────────────────────────────────────────────┐   │
│   │  • Agent 创建 (create_default_agent)                    │   │
│   │  • 执行运行 (run_agent / stream_agent)                  │   │
│   │  • 会话管理 (conversation_store)                        │   │
│   │  • 消息协议 (wrap_part_as_tool_message)                 │   │
│   └─────────────────────────────────────────────────────────┘   │
└───────────────────────────────┬─────────────────────────────────┘
                                │
                    ┌───────────┴───────────┐
                    ▼                       ▼
┌───────────────────────────┐   ┌───────────────────────────────┐
│       Models Layer        │   │         Tools Layer           │
│   models/chat_loader.py   │   │   tools/load_tools.py         │
│   models/client_*.py      │   │   tools/media/*.py            │
│ ┌───────────────────────┐ │   │   tools/mcp/*.py              │
│ │ • LLM 客户端抽象      │ │   │ ┌───────────────────────────┐ │
│ │ • OpenAI Compatible   │ │   │ │ • StructuredTool 封装     │ │
│ │ • 媒体生成 API 封装   │ │   │ │ • 响应适配 (ToolResult)   │ │
│ └───────────────────────┘ │   │ │ • file_id 延迟解析        │ │
└───────────────────────────┘   │ └───────────────────────────┘ │
                                └───────────────────────────────┘
                                                │
                                                ▼
                                ┌───────────────────────────────┐
                                │    Media Registry Layer       │
                                │   service/media_registry.py   │
                                │ ┌───────────────────────────┐ │
                                │ │ • file_id 生成与管理      │ │
                                │ │ • 异步任务线程池          │ │
                                │ │ • URL 解析与缓存          │ │
                                │ │ • 会话级资源清理          │ │
                                │ └───────────────────────────┘ │
                                └───────────────────────────────┘
```

---

## 4. 核心组件详解

### 4.1 Agent 执行器 (`agent/executor.py`)

负责 LangChain Agent 的创建和执行。

#### 关键函数

| 函数 | 描述 |
|------|------|
| `create_default_agent(force_reload)` | 创建/获取缓存的 Agent 单例（线程安全，双重检查锁定） |
| `run_agent(messages)` | 同步执行 Agent，返回完整结果 `{"messages": [...]}` |
| `stream_agent(messages)` | 流式执行 Agent，逐步 yield 每个推理步骤 |
| `fallback_completion(history)` | 备用方案：直接调用 LLM（不经过 Agent） |

#### 并发安全说明

```python
# Agent 本身是无状态的：
# - 状态（messages）在每次调用时传入
# - Agent 只负责推理和工具调用
# - 因此可以安全地在多线程间共享

_CACHED_AGENT: Any = None
_AGENT_LOCK = threading.RLock()  # 保护 Agent 创建
```

---

### 4.2 会话存储 (`agent/conversation_store.py`)

线程安全的多用户会话历史管理。

#### ThreadSafeConversationStore

```python
class ThreadSafeConversationStore:
    """
    特性：
    - 使用 RLock 保护所有读写操作
    - 支持会话过期清理（TTL）
    - 支持最大会话数限制
    - 支持单会话最大消息数限制
    """
    
    def snapshot(self, session_id: str) -> List[BaseMessage]:
        """获取会话历史快照（线程安全）"""
        
    def update(self, session_id: str, messages: Sequence[BaseMessage]) -> None:
        """更新会话历史（线程安全，自动截断超限消息）"""
        
    def delete(self, session_id: str) -> bool:
        """删除会话"""
        
    def exists(self, session_id: str) -> bool:
        """检查会话是否存在"""
```

#### 配置参数

| 参数 | 默认值 | 说明 |
|------|--------|------|
| `max_sessions` | 10000 | 最大会话数 |
| `session_ttl_seconds` | 86400 | 会话 TTL（24小时） |
| `max_messages_per_session` | 100 | 单会话最大消息数 |

---

### 4.3 消息协议 (`agent/protocol.py`)

定义消息封装规范，用于在 Agent 执行过程中传递媒体资源。

#### 关键函数

| 函数 | 描述 |
|------|------|
| `extract_session_id(payload, default)` | 从请求中提取 session_id |
| `extract_user_parts(payload)` | 提取用户输入的 part 列表 |
| `wrap_part_as_tool_message(part, session_id)` | 将媒体 part 封装为伪造的 ToolMessage |
| `extract_tool_media_parts(messages)` | 从 Agent 返回中提取工具产生的媒体 |
| `build_media_history_tool_message(parts, session_id)` | 构建历史媒体汇总的 ToolMessage |
| `file_url_to_data_uri(file_url)` | 将 `file://` URL 转换为 Data URI |

#### 设计说明

```python
# [配置] 开启人工工具构造模式
USE_ARTIFICIAL_TOOL_FOR_MEDIA = True

# 当用户上传媒体时，将其封装为"伪造"的 ToolMessage
# 这样 Agent 可以在上下文中"看到"用户上传的资源
```

---

### 4.4 服务层入口 (`service/integrated.py`)

统一对话接口，处理完整的 Agent 交互流程。

#### handle_integrated_entrance

```python
def handle_integrated_entrance(payload: Any) -> str:
    """
    统一聊天接口（同步）
    
    执行流程：
    1. 请求解析 + 并发控制获取
    2. 调用 process_chat_request 运行 Agent
    3. 提取 AIMessage + ToolMessage 构建响应
    4. 媒体挂载：Tool 产生的媒体挂载到前一个 AIMessage
    5. Fallback：如果 Agent 无输出，直接调用 LLM
    
    返回：符合 llms.txt 规范的 JSON 字符串
    """
```

#### handle_integrated_entrance_stream

```python
def handle_integrated_entrance_stream(payload: Any):
    """
    流式统一聊天接口
    
    Yields：
        每个 yield 是一个完整的 JSON 响应字符串
        包含一个 llm_content entry（AIMessage + 关联的 ToolMessage）
    """
```

---

### 4.5 媒体资源注册表 (`service/media_registry.py`)

统一管理所有媒体资源的 `file_id -> URL` 映射。

#### MediaResourceRegistry

```python
class MediaResourceRegistry:
    """
    核心设计：
    - file_id 是内部流转的唯一标识
    - 所有媒体资源（工具生成/用户上传）都通过 file_id 引用
    - 仅在返回客户端 JSON 或调用上游 API 时解析为真实 URL
    
    主要方法：
    - submit(task_fn, resource_type, session_id, ...) -> file_id
      提交异步任务到线程池，立即返回 file_id
      
    - register_upload(session_id, content_url, resource_type, ...) -> file_id
      注册用户上传的媒体
      
    - resolve(file_id, timeout) -> url
      阻塞等待任务完成，返回真实 URL
      
    - get_session_parts(session_id, resolved_only) -> List[part]
      获取会话的媒体 part 列表
    """
```

#### file_id URL Scheme

```python
# 在工具返回中使用 fileid:// scheme 标记待解析的 URL
FILEID_SCHEME = "fileid://"

# 示例：
# content_url: "fileid://a1b2c3d4e5f6"
# 解析后：  "file:///path/to/local/image.png"
#    或：  "https://cdn.example.com/image.png"
```

---

### 4.6 工具响应适配器 (`tools/response_adapter.py`)

统一工具返回格式，支持 `file_id` 延迟解析。

#### ToolResult 类

```python
class ToolResult:
    """工具内部返回结构"""
    
    def __init__(self, *, parts, metadata, error_code, status_info):
        ...
    
    def resolve(self, timeout=600.0) -> "ToolResult":
        """解析所有 parts 中的 file_id，填充 content_url"""
        
    def to_dict(self, interface_type, session_id, role, auto_resolve) -> Dict:
        """转换为字典对象"""
        
    def to_envelope(self, interface_type, ...) -> str:
        """转换为最终 envelope JSON 字符串"""
```

#### 构建辅助函数

```python
def build_part(
    *,
    content_type: str,           # text/image/video/audio
    content_text: str | None,
    content_url: str | None,     # 已解析的真实 URL
    file_id: str | None,         # 延迟解析（编码为 fileid://）
    url_expire_time: int | None,
    parameter: Dict | None,
) -> Dict[str, Any]:
    """构建单个 part 结构"""

def build_success_result(*, parts, metadata) -> ToolResult:
    """构建成功的工具结果"""

def build_error_result(*, error_message, error_code, metadata) -> ToolResult:
    """构建错误的工具结果"""
```

---

### 4.7 并发控制 (`service/concurrency.py`)

基于 `BoundedSemaphore` 的 per-session 并发限流。

#### SessionConcurrencyManager

```python
class SessionConcurrencyManager:
    """
    特性：
    - 基于 BoundedSemaphore 的 per-session 并发控制
    - 自动清理过期的 session 信号量（与会话 TTL 同步）
    - 线程安全
    - 支持配置化的并发限制
    """
```

#### 使用方式

```python
from Backend.artificial_intelligence.service.concurrency import session_concurrency

with session_concurrency(session_id, cfg) as acquired:
    if not acquired:
        return build_error_response(
            exc=RuntimeError("并发繁忙，请稍后重试")
        )
    # 执行实际操作
```

---

## 5. 配置系统

### 5.1 AIConfig 数据类 (`config/ai_config.py`)

```python
@dataclass(frozen=True)
class AIConfig:
    providers: Dict[str, ProviderConfig]    # AI 服务提供商
    chat: ChatModelConfig                   # 聊天模型配置
    tool_models: Dict[str, ToolModelConfig] # 工具模型配置
    network: NetworkConfig                  # 网络配置
    polling: PollingConfig                  # 异步轮询配置
    session: SessionConfig                  # 会话管理配置
    media: MediaConfig                      # 媒体生成配置
    tts: TTSConfig                          # TTS 配置
    music: MusicConfig                      # 音乐生成配置
```

### 5.2 配置优先级

```
环境变量 > ai_settings.toml > 代码默认值
```

支持的环境变量：

| 环境变量 | 说明 |
|----------|------|
| `CORONA_LLM_MODEL` | 覆盖聊天模型 |
| `CORONA_LLM_PROVIDER` | 覆盖服务提供商 |
| `FILE_REGISTRY_WORKERS` | 媒体注册表线程池大小 |

### 5.3 配置文件结构 (`ai_settings.toml`)

```toml
# ============ Providers ============
[[providers]]
name = "siliconflow"
type = "openai-compatible"
base_url = "https://api.siliconflow.cn/v1"
api_key_env = "SILICONFLOW_API_KEY"

# ============ LLM ============
[llm.chat]
provider = "siliconflow"
model = "Qwen/Qwen2.5-72B-Instruct"
temperature = 0.2
request_timeout = 60

# ============ Media ============
[media.image]
enable = true
provider = "siliconflow"
model = "stabilityai/stable-diffusion-3-5-large"

[media.video]
enable = true
provider = "siliconflow"
model = "Lightricks/LTX-Video"

# ============ Session ============
[session]
ttl_seconds = 86400
max_sessions = 10000
max_messages_per_session = 100
max_concurrent_requests = 5
```

---

## 6. 数据流图

### 6.1 统一对话流程

```mermaid
sequenceDiagram
    participant Client
    participant Server as server.py
    participant Service as integrated.py
    participant Agent as executor.py
    participant Tools as tools/*.py
    participant Registry as media_registry.py
    participant LLM as OpenAI API

    Client->>Server: POST /api/ai/message
    Server->>Service: handle_integrated_entrance(payload)
    
    Service->>Service: session_concurrency 获取并发许可
    Service->>Agent: process_chat_request(payload)
    
    Agent->>Agent: 提取 session_id, 获取历史
    Agent->>Agent: 构建 HumanMessage + 伪造 ToolMessage
    Agent->>Agent: run_agent(pending_history)
    
    loop Agent 推理循环
        Agent->>LLM: 推理请求
        LLM-->>Agent: AIMessage (含 tool_calls)
        
        opt 有工具调用
            Agent->>Tools: 执行工具
            Tools->>Registry: submit(task_fn) 提交异步任务
            Registry-->>Tools: file_id
            Tools-->>Agent: ToolMessage (含 fileid://)
        end
    end
    
    Agent-->>Service: {"messages": [...]}
    
    Service->>Service: 提取 AIMessage + ToolMessage
    Service->>Registry: resolve(file_id) 解析 URL
    Registry-->>Service: 真实 URL
    
    Service-->>Server: JSON 响应
    Server-->>Client: HTTP 200 + JSON
```

### 6.2 file_id 解析流程

```mermaid
flowchart TD
    A[工具执行] --> B[调用 media_registry.submit]
    B --> C[生成 12 位 file_id]
    B --> D[提交任务到线程池]
    C --> E[返回 fileid://xxx]
    
    E --> F[工具返回 ToolResult]
    F --> G{auto_resolve?}
    
    G -->|Yes| H[调用 resolve_parts]
    G -->|No| I[保持 fileid://]
    
    H --> J[遍历 parts]
    J --> K{是 fileid://?}
    K -->|Yes| L[registry.resolve 阻塞等待]
    K -->|No| M[保留原 URL]
    
    L --> N[任务完成，返回 URL]
    N --> O[替换 content_url]
    
    M --> P[最终 parts]
    O --> P
```

---

## 7. API 响应格式

所有 AI 接口返回统一的三层 JSON 结构（详见 `llms.txt`）：

```json
{
    "session_id": "会话ID",
    "error_code": 0,
    "status_info": "ok",
    "llm_content": [
        {
            "role": "assistant",
            "interface_type": "integrated",
            "sent_time_stamp": 1732780800000,
            "part": [
                {
                    "content_type": "text",
                    "content_text": "文本内容"
                },
                {
                    "content_type": "image",
                    "content_url": "https://...",
                    "content_text": "图片描述",
                    "parameter": {
                        "resolution": "1:1"
                    }
                }
            ]
        }
    ],
    "metadata": {}
}
```

---

## 8. 工具注册规范

### 8.1 工具定义

使用 LangChain 的 `StructuredTool` + Pydantic 模型：

```python
from langchain_core.tools import StructuredTool
from pydantic import BaseModel, Field

class ImageGenerationInput(BaseModel):
    prompt: str = Field(..., description="图片生成提示词")
    aspect_ratio: str = Field(default="1:1", description="图片比例")
    image_urls: List[str] = Field(default_factory=list, description="输入图片")

tool = StructuredTool(
    name="generate_image",
    description="根据文本提示词生成图片",
    args_schema=ImageGenerationInput,
    func=_generate_func,
)
```

### 8.2 工具返回规范

工具必须返回符合 `ToolResult` 格式的 JSON 字符串：

```python
from Backend.artificial_intelligence.tools.response_adapter import (
    build_part,
    build_success_result,
    build_error_result,
)

def _generate_func(prompt: str, ...) -> str:
    try:
        file_id = media_registry.submit(task_fn, ...)
        
        part = build_part(
            content_type="image",
            content_text=prompt,
            file_id=file_id,  # 使用 file_id，延迟解析
        )
        
        return build_success_result(parts=[part]).to_envelope(
            interface_type="image"
        )
    except Exception as e:
        return build_error_result(error_message=str(e)).to_envelope(
            interface_type="image"
        )
```

---

## 9. 扩展指南

### 9.1 添加新的媒体生成工具

1. 在 `models/` 下创建客户端（如 `client_xxx.py`）
2. 在 `tools/media/` 下创建工具文件（如 `xxx_tools.py`）
3. 在 `tools/load_tools.py` 中导入并注册
4. 在 `service/` 下创建服务入口（如 `xxx.py`）
5. 在 `config/ai_config.py` 中添加配置类
6. 在 `ai_settings.toml` 中添加配置项

### 9.2 添加新的 MCP 工具

1. 在 `tools/mcp/` 下创建工具文件
2. 定义 Pydantic 输入模型
3. 实现工具函数，使用 `build_part` + `build_success_result`
4. 在 `tools/mcp/registry.py` 中注册

---

## 10. 附录

### 10.1 依赖包

| 包名 | 用途 |
|------|------|
| `langchain` | Agent 框架 |
| `langchain-openai` | OpenAI 兼容客户端 |
| `langchain-core` | 核心消息类型 |
| `pydantic` | 数据验证 |
| `httpx` | HTTP 客户端 |
| `tomli` | TOML 解析 |

### 10.2 相关文档

- [API 契约文档](./api_contract.md)
- [流式 API 指南](./streaming_api_guide.md)
- [工具响应规范](./tool_response_normalization.md)
