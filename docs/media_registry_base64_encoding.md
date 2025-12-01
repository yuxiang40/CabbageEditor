# MediaResourceRegistry Base64 编码功能

## 功能概述

`MediaResourceRegistry` 支持将本地文件 URL（`file://`）转换为 base64 编码的 data URI 格式。这个功能主要用于解决以下问题：

**问题背景**：
- 云端 LLM API（如 OpenAI、通义千问等）无法访问客户端的本地文件路径
- 直接传递 `file:///path/to/image.jpg` 会导致 API 调用失败
- 需要将本地文件内容编码为 base64 格式嵌入到请求中

## 配置方式

### 方式 1: 函数参数控制（推荐）

直接在调用 `resolve()` 时指定是否编码：

```python
from Backend.artificial_intelligence.service.media_registry import get_media_registry

registry = get_media_registry()

# 强制启用 base64 编码
url = registry.resolve(file_id, encode_to_base64=True)
# 返回: "data:image/jpeg;base64,/9j/4AAQSkZJRg..."

# 强制禁用 base64 编码
url = registry.resolve(file_id, encode_to_base64=False)
# 返回: "file:///home/user/image.jpg"

# 使用全局配置（默认）
url = registry.resolve(file_id)  # 或 encode_to_base64=None
```

### 方式 2: 全局配置（后备方案）

在 `ai_settings.py` 的 `session` 配置中设置默认行为：

```python
"session": {
    "ttl_seconds": 86400,
    "max_sessions": 10000,
    "max_messages_per_session": 100,
    # 全局默认是否启用 base64 编码
    "encode_local_files_to_base64": False,  # 默认为 False
}
```

**优先级**：函数参数 > 全局配置

## 工作原理

### 1. URL 解析流程

```python
# encode_to_base64 参数的三种取值：
# - True: 强制转换本地文件为 base64
# - False: 强制不转换，保持原 URL
# - None: 使用全局配置 (默认)

registry.resolve(file_id, encode_to_base64=True)
# file:/// -> data:image/xxx;base64,...

registry.resolve(file_id, encode_to_base64=False)
# file:/// -> file:///...

registry.resolve(file_id)  # encode_to_base64=None
# 根据全局配置决定
```

### 2. 参数传递链路

```python
# 1. resolve() 方法
url = registry.resolve(file_id, encode_to_base64=True)

# 2. resolve_batch() 方法
urls = registry.resolve_batch(file_ids, encode_to_base64=True)

# 3. resolve_parts() 函数
from Backend.artificial_intelligence.tools.response_adapter import resolve_parts
parts = resolve_parts(parts, encode_to_base64=True)

# 4. ToolResult 类
result = ToolResult(parts=parts)
result.resolve(encode_to_base64=True)
# 或
result.to_dict(auto_resolve=True, encode_to_base64=True)
```

### 3. 转换逻辑

内部调用 `_convert_to_base64()` 方法：

```python
def _convert_to_base64(self, file_url: str) -> str:
    """
    将本地 file:// URL 转换为 base64 data URI
    
    内部调用: file_url_to_data_uri() (来自 models/utils.py)
    
    异常处理: 如果文件不存在或无法读取，返回原 URL（容错）
    """
```

## 使用场景

### 场景 1: 调用云端 LLM 的多模态 API

```python
from Backend.artificial_intelligence.tools.response_adapter import resolve_parts

# 工具返回的 parts 包含 fileid:// scheme
parts = [
    {
        "content_type": "image",
        "content_url": "fileid://abc123def456",
        "content_text": "生成的图片"
    }
]

# 解析时强制转换为 base64（用于云端 API）
resolved_parts = resolve_parts(parts, encode_to_base64=True)
# content_url 变为: "data:image/jpeg;base64,..."

# 现在可以安全地传递给云端 LLM API
api_request = {
    "messages": [
        {"role": "user", "content": resolved_parts}
    ]
}
```

### 场景 2: 本地调用保留文件路径

```python
# 本地模型或本地文件系统处理
resolved_parts = resolve_parts(parts, encode_to_base64=False)
# content_url 保持: "file:///home/user/image.jpg"

# 直接传递给本地处理函数
local_process(resolved_parts)
```

### 场景 3: 混合场景（部分转换）

```python
# 批量解析，但只对特定文件启用 base64
for part in parts:
    file_id = extract_file_id(part["content_url"])
    
    # 根据文件来源决定是否编码
    if part.get("source") == "tool":
        # 工具生成的本地文件，转为 base64
        url = registry.resolve(file_id, encode_to_base64=True)
    else:
        # 用户上传的云端 URL，保持原样
        url = registry.resolve(file_id, encode_to_base64=False)
    
    part["content_url"] = url
```

### 场景 4: ToolResult 自动解析

```python
from Backend.artificial_intelligence.tools.response_adapter import (
    ToolResult, build_part
)

# 构建工具返回结果（包含 fileid:// URL）
result = ToolResult(parts=[
    build_part(
        content_type="image",
        file_id="abc123",  # 会自动编码为 fileid://abc123
        content_text="生成的图片"
    )
])

# 方式 1: 手动解析并指定编码
result.resolve(encode_to_base64=True)

# 方式 2: 在转换时自动解析
data = result.to_dict(
    interface_type="integrated",
    auto_resolve=True,
    encode_to_base64=True  # 强制 base64 编码
)
```

## API 参考

### MediaResourceRegistry.resolve()

```python
def resolve(
    self,
    file_id: str,
    timeout: float = 600.0,
    encode_to_base64: bool | None = None
) -> str:
    """
    参数:
    - file_id: 任务 ID
    - timeout: 超时时间（秒），默认 600
    - encode_to_base64: 是否将本地文件转为 base64
      - True: 强制转换
      - False: 强制不转换
      - None: 使用全局配置（默认）
    
    返回: URL 字符串
    """
```

### resolve_parts()

```python
def resolve_parts(
    parts: List[Dict[str, Any]],
    timeout: float = 600.0,
    encode_to_base64: bool | None = None
) -> List[Dict[str, Any]]:
    """
    解析 parts 中的 fileid:// URL
    
    参数:
    - parts: part 列表
    - timeout: 解析超时时间（秒）
    - encode_to_base64: 是否转换为 base64（None 使用全局配置）
    
    返回: 解析后的 parts
    """
```

### ToolResult.resolve()

```python
def resolve(
    self,
    timeout: float = 600.0,
    encode_to_base64: bool | None = None
) -> "ToolResult":
    """
    解析所有 parts 中的 file_id
    
    参数:
    - timeout: 解析超时时间（秒）
    - encode_to_base64: 是否转换为 base64（None 使用全局配置）
    
    返回: self（支持链式调用）
    """
```

## 性能考虑

### 优点
- **灵活控制**：通过参数精确控制每次解析的行为
- **延迟转换**：仅在 `resolve()` 时转换，不影响文件生成性能
- **容错处理**：转换失败时返回原 URL，不会导致整个流程中断
- **按需编码**：可以根据目标 API 类型选择性编码

### 缺点
- **内存开销**：base64 编码会增加约 33% 的数据大小
- **传输开销**：API 请求体积变大，影响网络传输
- **CPU 开销**：每次转换都需要读取文件并编码（未缓存 base64 结果）

### 优化建议

1. **仅在必要时启用**：
   ```python
   # ❌ 不推荐：全局启用
   "encode_local_files_to_base64": True
   
   # ✅ 推荐：按需启用
   url = registry.resolve(file_id, encode_to_base64=True)
   ```

2. **区分 API 类型**：
   ```python
   # 云端 API：启用 base64
   if api_type == "cloud":
       parts = resolve_parts(parts, encode_to_base64=True)
   # 本地 API：保持文件路径
   else:
       parts = resolve_parts(parts, encode_to_base64=False)
   ```

3. **批量处理优化**：
   ```python
   # 使用 resolve_batch 一次性解析多个文件
   urls = registry.resolve_batch(
       file_ids,
       encode_to_base64=True
   )
   ```

## 兼容性说明

### 向后兼容
- 默认 `encode_to_base64=None`，保持现有行为（使用全局配置）
- 全局配置默认 `encode_local_files_to_base64 = False`
- 现有代码无需修改即可继续工作

### 迁移指南

如果之前依赖全局配置：

```python
# 旧代码（全局配置）
"encode_local_files_to_base64": True
url = registry.resolve(file_id)

# 新代码（参数控制，推荐）
url = registry.resolve(file_id, encode_to_base64=True)
```

## 示例配置文件

完整的配置示例（`ai_settings.py`）：

```python
AI_SETTINGS = {
    "session": {
        "ttl_seconds": 86400,
        "max_sessions": 10000,
        "max_messages_per_session": 100,
        # 全局默认：不启用 base64 编码
        # 建议通过函数参数按需控制
        "encode_local_files_to_base64": False,
    },
    # ... 其他配置
}
```

## 日志输出

启用 base64 编码后，可以通过日志观察转换过程：

```
INFO  - MediaResourceRegistry 初始化完成，线程池大小: 8, session_ttl: 86400s, encode_local_to_base64: False
DEBUG - 本地文件已转换为 base64: file:///tmp/image.jpg...
```

如果转换失败：

```
WARNING - base64 转换失败，返回原 URL: [Errno 2] No such file or directory: '/tmp/missing.jpg'
```

## 相关代码

- **配置定义**：`Backend/artificial_intelligence/config/ai_config.py` - `SessionConfig`
- **核心逻辑**：`Backend/artificial_intelligence/service/media_registry.py` - `resolve()`
- **编码工具**：`Backend/artificial_intelligence/models/utils.py` - `file_url_to_data_uri()`
- **解析适配**：`Backend/artificial_intelligence/tools/response_adapter.py` - `resolve_parts()`
