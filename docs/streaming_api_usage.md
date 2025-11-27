# Agent 流式响应 API 使用说明

## 概述

系统现在支持两种响应模式：
1. **标准模式**：等待 Agent 完成所有推理后返回完整结果
2. **流式模式**：每完成一个推理步骤（AIMessage + ToolMessage 组合）就立即返回

**重要**：所有 API 遵循 `llms.txt` 定义的标准 JSON 格式，使用 `session_id` 作为会话标识。

## 标准 JSON API 格式

```json
{
    "session_id": "String",           // 会话ID（必需）
    "error_code": 0,                  // 0表示成功，非0表示错误
    "status_info": "success",         // 状态信息
    "llm_content": [                  // 内容数组
        {
            "role": "assistant",      // 角色：user/assistant/system/tools
            "interface_type": "integrated",
            "sent_time_stamp": 1234567890,
            "part": [
                {
                    "content_type": "text",
                    "content_text": "响应内容",
                    "content_url": "",
                    "parameter": {}
                }
            ]
        }
    ],
    "metadata": {}
}
```

## API 端点

### 标准模式（保持向后兼容）
```
POST /api/ai/message
Content-Type: application/json
```

### 流式模式（新增）
```
POST /api/ai/message/stream
Content-Type: application/json
```

## 流式响应格式

使用 **Server-Sent Events (SSE)** 格式，每个事件都是完整的标准 JSON 响应：

```
Content-Type: text/event-stream

data: {"session_id":"abc123","error_code":0,"status_info":"success","llm_content":[{"role":"assistant",...}],"metadata":{}}

data: {"session_id":"abc123","error_code":0,"status_info":"success","llm_content":[{"role":"assistant",...}],"metadata":{}}

data: {"session_id":"abc123","error_code":0,"status_info":"success","llm_content":[{"role":"assistant",...}],"metadata":{}}
```

**关键点：**
- 每个 `data:` 事件包含一个完整的标准 JSON 响应
- `session_id` 在每个响应中保持一致
- `error_code` 为 0 表示成功
- `llm_content` 包含一个 entry（AIMessage + ToolMessage 的组合）

## 流式工作原理

### 标准 Agent 执行流程
```
用户输入 → Agent 推理 → 调用工具1 → 继续推理 → 调用工具2 → 最终回复 → 返回所有内容
                                                              ↑
                                                    等待全部完成后返回
```

### 流式 Agent 执行流程
```
用户输入 → Agent 推理 → 调用工具1 → [立即返回第1步] → 继续推理 → 调用工具2 → [立即返回第2步] → 最终回复 → [立即返回第3步]
                           ↓                        ↓                       ↓
                      返回事件1                  返回事件2                返回事件3
```

## 前端集成示例

### JavaScript (使用 EventSource API)

```javascript
const eventSource = new EventSource('/api/ai/message/stream', {
  method: 'POST',
  headers: {
    'Content-Type': 'application/json',
  },
  body: JSON.stringify({
    session_id: 'your-session-id',
    llm_content: [
      {
        role: 'user',
        interface_type: 'integrated',
        sent_time_stamp: Date.now(),
        part: [
          {
            content_type: 'text',
            content_text: '生成一张猫的图片，然后描述它',
            content_url: '',
            parameter: {}
          }
        ]
      }
    ]
  })
});

eventSource.onmessage = (event) => {
  const response = JSON.parse(event.data);
  console.log('收到流式响应:', response);
  
  // 处理每个 llm_content entry
  response.llm_content.forEach(entry => {
    entry.part.forEach(part => {
      if (part.content_type === 'text') {
        console.log('文本:', part.content_text);
      } else if (part.content_type === 'image') {
        console.log('图片:', part.content_url);
      }
    });
  });
};

eventSource.onerror = (error) => {
  console.error('流式响应错误:', error);
  eventSource.close();
};
```

### JavaScript (使用 fetch + ReadableStream)

```javascript
async function streamChat(payload) {
  const response = await fetch('/api/ai/message/stream', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify(payload)
  });

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;

    buffer += decoder.decode(value, { stream: true });
    
    // 按行分割（SSE 格式）
    const lines = buffer.split('\n');
    buffer = lines.pop(); // 保留最后一个不完整的行

    for (const line of lines) {
      if (line.startsWith('data: ')) {
        const data = JSON.parse(line.substring(6));
        console.log('收到流式数据:', data);
        
        // 更新 UI
        updateChatUI(data);
      }
    }
  }
}
```

### Python 客户端示例

```python
import requests
import json

def stream_chat(payload):
    """
    流式聊天客户端
    
    Args:
        payload: 符合 llms.txt 标准的请求体，必须包含 session_id
    """
    # 确保有 session_id
    if 'session_id' not in payload:
        import uuid
        payload['session_id'] = str(uuid.uuid4())
    
    response = requests.post(
        'http://localhost:20100/api/ai/message/stream',
        json=payload,
        stream=True,
        headers={'Content-Type': 'application/json'}
    )
    
    for line in response.iter_lines():
        if line:
            line_str = line.decode('utf-8')
            if line_str.startswith('data: '):
                data = json.loads(line_str[6:])
                
                # 标准字段检查
                session_id = data.get('session_id')
                error_code = data.get('error_code', -1)
                
                if error_code == 0:
                    # 成功响应
                    print(f'[{session_id}] 收到流式响应')
                    yield data
                else:
                    # 错误响应
                    print(f'[{session_id}] 错误: {data.get("status_info")}')
                    yield data

# 使用示例 - 符合 llms.txt 标准格式
payload = {
    "session_id": "test-session-123",  # 必需！会话标识
    "llm_content": [
        {
            "role": "user",
            "interface_type": "integrated",
            "sent_time_stamp": 1234567890,
            "part": [
                {
                    "content_type": "text",
                    "content_text": "生成一张猫的图片",
                    "content_url": "",
                    "parameter": {}
                }
            ]
        }
    ],
    "metadata": {}
}

for response in stream_chat(payload):
    # 处理每个流式响应
    if response['error_code'] == 0:
        for entry in response['llm_content']:
            for part in entry['part']:
                if part['content_type'] == 'text':
                    print(f"文本: {part['content_text']}")
                elif part['content_type'] == 'image':
                    print(f"图片: {part['content_url']}")
```

## 响应示例

### 示例场景
用户请求："生成一张猫的图片，然后用诗歌描述它"

### 流式响应序列

**事件1（Agent 决定调用图片生成工具）：**
```json
{
  "session_id": "abc123",
  "error_code": 0,
  "status_info": "success",
  "llm_content": [
    {
      "role": "assistant",
      "interface_type": "integrated",
      "sent_time_stamp": 1701234567,
      "part": [
        {
          "content_type": "text",
          "content_text": "我将为您生成一张猫的图片",
          "content_url": "",
          "parameter": {}
        },
        {
          "content_type": "image",
          "content_url": "file:///path/to/generated/cat.png",
          "content_text": "",
          "parameter": {"width": 512, "height": 512}
        }
      ]
    }
  ]
}
```

**事件2（Agent 基于图片生成诗歌）：**
```json
{
  "session_id": "abc123",
  "error_code": 0,
  "status_info": "success",
  "llm_content": [
    {
      "role": "assistant",
      "interface_type": "integrated",
      "sent_time_stamp": 1701234570,
      "part": [
        {
          "content_type": "text",
          "content_text": "看这只优雅的猫咪：\n\n毛茸茸的身躯轻盈跃动，\n琥珀色的双眸闪烁智慧...",
          "content_url": "",
          "parameter": {}
        }
      ]
    }
  ]
}
```

## 技术实现细节

### 后端架构
```
用户请求
  ↓
server.py: /api/ai/message/stream
  ↓
integrated.py: handle_integrated_entrance_stream()
  ↓
executor.py: stream_agent() [使用 agent.stream(stream_mode="updates")]
  ↓
每个 Agent 步骤完成时 yield 响应
  ↓
SSE 格式发送给前端
```

### 关键技术点
1. **基于 LangChain 官方推荐**：使用 `agent.stream(stream_mode="updates")`
2. **组合发送**：AIMessage + 后续的 ToolMessage 作为一个单元
3. **SSE 协议**：使用标准的 Server-Sent Events 格式
4. **向后兼容**：保留原有的非流式端点

## 优势

1. **实时反馈**：用户无需等待整个推理链完成
2. **更好的 UX**：可以显示"正在思考..."、"正在生成图片..."等状态
3. **长时间任务友好**：对于需要多次工具调用的复杂任务，用户可以看到进度
4. **降低超时风险**：避免因整体响应时间过长导致的超时

## 注意事项

1. **session_id 是必需的**：
   - 所有请求必须包含 `session_id` 字段
   - session_id 用于区分不同的会话和用户
   - 如果未提供，服务器会自动生成一个 UUID
   - 同一会话的所有请求应使用相同的 session_id

2. **标准 JSON API 格式**：
   - 所有响应遵循 `llms.txt` 定义的标准格式
   - `error_code`: 0 表示成功，非 0 表示错误
   - `status_info`: 状态描述信息
   - `llm_content`: 内容数组

3. **网络连接**：SSE 需要保持连接，确保网络稳定

4. **错误处理**：中途出错时会发送带 `error_code` 非 0 的标准响应

5. **会话历史**：流式完成后统一更新会话历史

6. **Nginx 配置**：如使用 Nginx 反向代理，需要禁用缓冲：
   ```nginx
   proxy_buffering off;
   proxy_cache off;
   proxy_read_timeout 300s;
   ```
