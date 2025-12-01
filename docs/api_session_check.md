# 会话缓存检查 API 文档

## 概述

新增两个 API 接口用于检查会话 ID 是否在 AI 模块中有缓存，帮助前端判断会话状态。

---

## API 接口

### 1. 检查会话是否存在（简单检查）

**接口地址：** `GET /api/ai/session/<session_id>/exists`

**功能说明：** 快速检查指定会话 ID 是否存在于 AI 模块的缓存中

**请求示例：**
```bash
curl http://localhost:20100/api/ai/session/user-123/exists
```

**成功响应示例：**
```json
{
  "session_id": "user-123",
  "exists": true,
  "code": 0,
  "msg": "ok"
}
```

**失败响应示例（AI服务未加载）：**
```json
{
  "code": 503,
  "msg": "AI 服务未加载",
  "exists": false
}
```

**响应字段说明：**
| 字段       | 类型    | 说明                       |
| ---------- | ------- | -------------------------- |
| session_id | string  | 会话 ID                    |
| exists     | boolean | 会话是否存在               |
| code       | integer | 状态码（0=成功，非0=失败） |
| msg        | string  | 状态信息                   |

---

### 2. 获取会话详细信息

**接口地址：** `GET /api/ai/session/<session_id>/info`

**功能说明：** 获取会话的详细信息，包括消息数量等统计数据

**请求示例：**
```bash
curl http://localhost:20100/api/ai/session/user-123/info
```

**成功响应示例：**
```json
{
  "session_id": "user-123",
  "exists": true,
  "message_count": 15,
  "has_messages": true,
  "code": 0,
  "msg": "ok"
}
```

**会话不存在时的响应：**
```json
{
  "session_id": "test-999",
  "exists": false,
  "message_count": 0,
  "has_messages": false,
  "code": 0,
  "msg": "ok"
}
```

**响应字段说明：**
| 字段          | 类型    | 说明                       |
| ------------- | ------- | -------------------------- |
| session_id    | string  | 会话 ID                    |
| exists        | boolean | 会话是否存在               |
| message_count | integer | 会话中的消息数量           |
| has_messages  | boolean | 是否有消息记录             |
| code          | integer | 状态码（0=成功，非0=失败） |
| msg           | string  | 状态信息                   |

---

## 使用场景

### 场景 1：前端恢复会话前检查
```javascript
// 用户重新打开应用时，检查上次的会话是否还在
async function restoreSession(sessionId) {
  const response = await fetch(`/api/ai/session/${sessionId}/exists`);
  const data = await response.json();
  
  if (data.exists) {
    console.log('会话存在，恢复上次对话');
    // 继续使用该 session_id
  } else {
    console.log('会话已过期，创建新会话');
    // 生成新的 session_id
  }
}
```

### 场景 2：显示会话统计信息
```javascript
// 在 UI 中显示会话的消息数量
async function showSessionStats(sessionId) {
  const response = await fetch(`/api/ai/session/${sessionId}/info`);
  const data = await response.json();
  
  if (data.has_messages) {
    console.log(`当前会话有 ${data.message_count} 条历史消息`);
    // 更新 UI 显示
  }
}
```

### 场景 3：批量检查多个会话
```javascript
// 检查多个会话的状态
async function checkMultipleSessions(sessionIds) {
  const results = await Promise.all(
    sessionIds.map(id => 
      fetch(`/api/ai/session/${id}/exists`)
        .then(res => res.json())
    )
  );
  
  const activeSessions = results
    .filter(r => r.exists)
    .map(r => r.session_id);
  
  console.log('活跃会话:', activeSessions);
}
```

---

## 技术实现

### 后端函数（common.py）

```python
def has_session_cache(session_id: str) -> bool:
    """检查会话ID是否在AI模块中有缓存"""
    from Backend.artificial_intelligence.agent.conversation_store import (
        get_conversation_store,
    )
    return get_conversation_store().exists(session_id)

def get_session_cache_info(session_id: str) -> Dict[str, Any]:
    """获取会话缓存的详细信息"""
    from Backend.artificial_intelligence.agent.conversation_store import (
        get_conversation_store,
    )
    
    store = get_conversation_store()
    if not store.exists(session_id):
        return {
            "exists": False,
            "message_count": 0,
            "has_messages": False,
        }
    
    history = store.snapshot(session_id)
    return {
        "exists": True,
        "message_count": len(history),
        "has_messages": len(history) > 0,
    }
```

### 特性说明

1. **线程安全**：基于 `ThreadSafeConversationStore` 实现，支持多用户并发访问
2. **高性能**：O(1) 时间复杂度的字典查找
3. **会话过期**：会话默认 24 小时 TTL，过期后自动清理
4. **最大会话数**：默认最多保存 10000 个会话，超出后删除最旧的

---

## 状态码说明

| HTTP状态码 | code | 说明           |
| ---------- | ---- | -------------- |
| 200        | 0    | 成功           |
| 500        | 500  | 服务器内部错误 |
| 503        | 503  | AI 服务未加载  |

---

## 注意事项

1. **会话过期**：会话在最后访问后 24 小时未使用会自动过期清理
2. **仅检查对话历史**：该 API 仅检查内存中的对话历史，不检查 `autosave/` 目录中的媒体资源
3. **GET 请求**：两个接口均为 GET 请求，无需请求体
4. **session_id 格式**：支持任意字符串格式的 session_id（UUID、用户ID等）

---

## 测试示例

### 使用 curl 测试

```bash
# 测试会话存在性
curl http://localhost:20100/api/ai/session/user-123/exists

# 获取会话详细信息
curl http://localhost:20100/api/ai/session/user-123/info

# 测试不存在的会话
curl http://localhost:20100/api/ai/session/non-existent/exists
```

### 使用 Python 测试

```python
import requests

# 检查会话是否存在
response = requests.get('http://localhost:20100/api/ai/session/user-123/exists')
print(response.json())

# 获取会话详细信息
response = requests.get('http://localhost:20100/api/ai/session/user-123/info')
data = response.json()
if data['exists']:
    print(f"会话存在，有 {data['message_count']} 条消息")
else:
    print("会话不存在")
```

---

## 更新日志

**2025-11-26**
- 新增 `GET /api/ai/session/<session_id>/exists` 接口
- 新增 `GET /api/ai/session/<session_id>/info` 接口
- 在 `common.py` 中添加 `has_session_cache()` 和 `get_session_cache_info()` 函数
