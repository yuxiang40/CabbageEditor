import os
import sys
import json
import uuid
import logging
import threading
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

from flask import Flask, request, jsonify, Response
from flask_cors import CORS

# 确保可以导入项目内模块（将项目根目录加入 sys.path）
PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# 尝试导入现有 AI 服务函数（如果失败，仍可使用本文件的 stub 接口）
AI_AVAILABLE = True
try:
    from Backend.artificial_intelligence.service import (
        handle_integrated_entrance,
        handle_image_generation,
        handle_video_generation,
        handle_text_generation,
        handle_speech_generation,
        handle_music_generation,
    )
    from Backend.artificial_intelligence.service.integrated import (
        handle_integrated_entrance_stream,
    )
except Exception as e:  # noqa: BLE001
    AI_AVAILABLE = False
    logging.warning("AI service not available: %s", e)

# Flask 应用与 CORS 配置
app = Flask(__name__)
CORS(app, resources={r"/api/*": {"origins": "*"}})

# 日志配置
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - [%(thread)d] %(message)s",
    handlers=[logging.FileHandler("app.log"), logging.StreamHandler()],
)

# 静态文件（用于本文件的图片生成 stub）
STATIC_IMAGE_DIR = os.path.join(PROJECT_ROOT, "static", "images")
os.makedirs(STATIC_IMAGE_DIR, exist_ok=True)

# 线程池用于处理 AI 请求（限制并发数，避免资源耗尽）
AI_EXECUTOR = ThreadPoolExecutor(
    max_workers=int(os.getenv("AI_MAX_WORKERS", "10")), thread_name_prefix="ai_worker"
)

# 请求统计（线程安全）
_stats_lock = threading.Lock()
_request_stats = {
    "total_requests": 0,
    "active_requests": 0,
    "failed_requests": 0,
}


# ========================
# 请求验证和日志中间件
# ========================


@app.before_request
def before_request_middleware():
    """请求前验证和日志记录"""
    # 记录请求基本信息
    logging.info(
        f"[请求] {request.method} {request.path} | "
        f"来源IP: {request.remote_addr} | "
        f"Content-Type: {request.headers.get('Content-Type', 'N/A')} | "
        f"User-Agent: {request.headers.get('User-Agent', 'N/A')[:50]}"
    )

    # 跳过健康检查端点的验证
    if request.path == "/healthz":
        return None

    # 对于 POST 请求，验证 Content-Type
    if request.method == "POST" and request.path.startswith("/api/"):
        content_type = request.headers.get("Content-Type", "")

        # 验证 Content-Type 必须包含 application/json
        if "application/json" not in content_type:
            logging.warning(
                f"[请求被拒绝] 无效的 Content-Type: '{content_type}' | "
                f"路径: {request.path} | 来源: {request.remote_addr} | "
                f"期望: application/json"
            )
            return (
                jsonify(
                    {
                        "code": 400,
                        "msg": "Invalid Content-Type",
                        "detail": "Content-Type must be 'application/json'",
                        "received": content_type,
                    }
                ),
                400,
            )

        # 记录请求体大小
        content_length = request.headers.get("Content-Length", "0")
        logging.info(f"[请求体] 大小: {content_length} bytes")

        # 可选：限制请求体大小（例如 10MB）
        max_size = 10 * 1024 * 1024  # 10MB
        try:
            if int(content_length) > max_size:
                logging.warning(
                    f"[请求被拒绝] 请求体过大: {content_length} bytes | "
                    f"最大允许: {max_size} bytes | 路径: {request.path}"
                )
                return (
                    jsonify(
                        {
                            "code": 413,
                            "msg": "Payload Too Large",
                            "detail": f"Request body exceeds maximum size of {max_size} bytes",
                            "size": int(content_length),
                        }
                    ),
                    413,
                )
        except ValueError:
            pass  # Content-Length 不是有效数字，忽略


@app.after_request
def after_request_middleware(response):
    """响应后日志记录"""
    # 计算响应大小
    response_size = response.content_length or 0
    if response_size == 0 and hasattr(response, "get_data"):
        try:
            response_size = len(response.get_data())
        except Exception:
            response_size = 0

    logging.info(
        f"[响应] {request.method} {request.path} | "
        f"状态码: {response.status_code} | "
        f"响应大小: {response_size} bytes"
    )
    return response


def _public_ip_from_request() -> str:
    # 优先使用环境变量（容器/云环境建议配置）
    public_ip = os.getenv("PUBLIC_IP")
    if public_ip:
        return public_ip
    # 回退：从请求 Host 解析（开发/内网调试可用）
    host = request.host.split(":")[0]
    return host or "127.0.0.1"


@app.get("/healthz")
def healthz():
    with _stats_lock:
        stats = dict(_request_stats)
    return jsonify(
        {
            "status": "ok",
            "time": datetime.utcnow().isoformat() + "Z",
            "ai_available": AI_AVAILABLE,
            "stats": stats,
        }
    )


def _track_request_start():
    """记录请求开始"""
    with _stats_lock:
        _request_stats["total_requests"] += 1
        _request_stats["active_requests"] += 1


def _track_request_end(failed: bool = False):
    """记录请求结束"""
    with _stats_lock:
        _request_stats["active_requests"] -= 1
        if failed:
            _request_stats["failed_requests"] += 1


# ========================
# 2) 基于现有 AI 服务的 HTTP 封装（如果可用）
# ========================


@app.post("/api/ai/message")
def api_ai_message():
    if not AI_AVAILABLE:
        logging.error("[API: message] AI 服务未加载")
        return jsonify({"code": 503, "msg": "AI 服务未加载，无法处理 message"}), 503

    _track_request_start()
    try:
        payload = request.get_json(silent=True) or {}

        # 确保每个请求有唯一的 session_id（如果未提供）
        if not payload.get("session_id"):
            payload["session_id"] = str(uuid.uuid4())

        # 使用统一的 handle_chat 接口（返回的是 JSON 字符串）
        logging.debug("[API: message] 调用 handle_integrated_entrance...")
        result_str = handle_integrated_entrance(payload)
        _track_request_end()
        return Response(result_str, status=200, mimetype="application/json")
    except Exception as e:  # noqa: BLE001
        _track_request_end(failed=True)
        logging.exception("/api/ai/message 失败: %s", e)
        return jsonify({"code": 500, "msg": f"服务器错误：{e}"}), 500


@app.post("/api/ai/message/stream")
def api_ai_message_stream():
    """
    流式聊天接口
    使用 Server-Sent Events (SSE) 格式返回流式响应
    每个事件包含一个完整的 AIMessage + ToolMessage 组合

    符合标准 JSON API 格式（llms.txt）：
    - session_id: 会话标识（必需）
    - error_code: 错误码（0表示成功）
    - status_info: 状态信息
    - llm_content: 内容数组
    """
    if not AI_AVAILABLE:
        logging.error("[API: message/stream] AI 服务未加载")
        return jsonify({"code": 503, "msg": "AI 服务未加载，无法处理 message"}), 503

    _track_request_start()

    # 提前获取 payload 和 session_id 用于错误处理
    payload = request.get_json(silent=True) or {}
    if not payload.get("session_id"):
        payload["session_id"] = str(uuid.uuid4())

    session_id = payload.get("session_id")

    def generate_stream():
        """生成 SSE 格式的流式响应"""
        try:
            logging.debug(
                f"[API: message/stream] session_id: {session_id} | "
                f"调用 handle_integrated_entrance_stream..."
            )

            # 流式处理 - handle_integrated_entrance_stream 返回标准 JSON 字符串
            for response_json in handle_integrated_entrance_stream(payload):
                # SSE 格式: data: {json}\n\n
                yield f"data: {response_json}\n\n"

            _track_request_end()
            logging.info(
                f"[API: message/stream] session_id: {session_id} | 流式响应完成"
            )

        except Exception as e:  # noqa: BLE001
            _track_request_end(failed=True)
            logging.exception(
                f"[API: message/stream] session_id: {session_id} | 失败: %s", e
            )
            # 发送符合标准格式的错误响应
            error_response = {
                "session_id": session_id,
                "error_code": 500,
                "status_info": f"服务器错误：{str(e)}",
                "llm_content": [],
                "metadata": payload.get("metadata", {}),
            }
            yield f"data: {json.dumps(error_response, ensure_ascii=False)}\n\n"

    return Response(
        generate_stream(),
        status=200,
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",  # 禁用 Nginx 缓冲
            "Connection": "keep-alive",
        },
    )


@app.post("/api/ai/generate-image")
def api_ai_generate_image():
    if not AI_AVAILABLE:
        logging.error("[API: generate-image] AI 服务未加载")
        return jsonify({"code": 503, "msg": "AI 服务未加载，无法生成图片"}), 503

    _track_request_start()
    try:
        payload = request.get_json(silent=True) or {}
        if not payload.get("session_id"):
            payload["session_id"] = str(uuid.uuid4())
        result_str = handle_image_generation(payload)
        _track_request_end()
        return Response(result_str, status=200, mimetype="application/json")
    except Exception as e:  # noqa: BLE001
        _track_request_end(failed=True)
        logging.exception("/api/ai/generate-image 失败: %s", e)
        return jsonify({"code": 500, "msg": f"服务器错误：{e}"}), 500

        # logging.info(
        #     f"[API: generate-image] session_id: {session_id} | "
        #     f"llm_content 条数: {len(llm_content)}"
        # )


@app.post("/api/ai/upload-image")
def api_ai_upload_image():
    if not AI_AVAILABLE:
        return jsonify({"code": 503, "msg": "AI 服务未加载，无法上传图片"}), 503

    _track_request_start()
    try:
        if "file" not in request.files:
            _track_request_end(failed=True)
            return (
                jsonify(
                    {"code": 400, "msg": "缺少文件字段 'file' (multipart/form-data)"}
                ),
                400,
            )
        f = request.files["file"]
        import base64

        data = base64.b64encode(f.read()).decode("utf-8")
        category = request.form.get("category") or "product"
        message = request.form.get("message") or ""
        session_id = request.form.get("session_id") or str(uuid.uuid4())

        # 使用统一的 handle_integrated_entrance 接口格式
        payload = {
            "session_id": session_id,
            "message": message,
            "images": [
                {"name": f.filename or "upload.bin", "type": category, "data": data}
            ],
        }

        result_str = handle_integrated_entrance(payload)
        _track_request_end()
        return Response(result_str, status=200, mimetype="application/json")
    except Exception as e:  # noqa: BLE001
        _track_request_end(failed=True)
        logging.exception("/api/ai/upload-image 失败: %s", e)
        return jsonify({"code": 500, "msg": f"服务器错误：{e}"}), 500


@app.post("/api/ai/generate-video")
def api_ai_generate_video():
    """图生视频 API"""
    if not AI_AVAILABLE:
        logging.error("[API: generate-video] AI 服务未加载")
        return jsonify({"code": 503, "msg": "AI 服务未加载，无法生成视频"}), 503

    _track_request_start()
    try:
        payload = request.get_json(silent=True) or {}
        if not payload.get("session_id"):
            payload["session_id"] = str(uuid.uuid4())
        result_str = handle_video_generation(payload)
        _track_request_end()
        return Response(result_str, status=200, mimetype="application/json")
    except Exception as e:  # noqa: BLE001
        _track_request_end(failed=True)
        logging.exception("/api/ai/generate-video 失败: %s", e)
        return jsonify({"code": 500, "msg": f"服务器错误：{e}"}), 500


@app.post("/api/ai/generate-text")
def api_ai_generate_text():
    """文案生成 API（产品/营销/创意文案）"""
    if not AI_AVAILABLE:
        logging.error("[API: generate-text] AI 服务未加载")
        return jsonify({"code": 503, "msg": "AI 服务未加载，无法生成文案"}), 503

    _track_request_start()
    try:
        payload = request.get_json(silent=True) or {}
        if not payload.get("session_id"):
            payload["session_id"] = str(uuid.uuid4())
        result_str = handle_text_generation(payload)
        _track_request_end()
        return Response(result_str, status=200, mimetype="application/json")
    except Exception as e:  # noqa: BLE001
        _track_request_end(failed=True)
        logging.exception("/api/ai/generate-text 失败: %s", e)
        return jsonify({"code": 500, "msg": f"服务器错误：{e}"}), 500


@app.post("/api/ai/generate-speech")
def api_ai_generate_speech():
    """TTS 语音合成 API"""
    if not AI_AVAILABLE:
        logging.error("[API: generate-speech] AI 服务未加载")
        return jsonify({"code": 503, "msg": "AI 服务未加载，无法生成语音"}), 503

    _track_request_start()
    try:
        payload = request.get_json(silent=True) or {}
        if not payload.get("session_id"):
            payload["session_id"] = str(uuid.uuid4())
        result_str = handle_speech_generation(payload)
        _track_request_end()
        return Response(result_str, status=200, mimetype="application/json")
    except Exception as e:  # noqa: BLE001
        _track_request_end(failed=True)
        logging.exception("/api/ai/generate-speech 失败: %s", e)
        return jsonify({"code": 500, "msg": f"服务器错误：{e}"}), 500


@app.post("/api/ai/generate-music")
def api_ai_generate_music():
    """BGM 音乐生成 API"""
    if not AI_AVAILABLE:
        logging.error("[API: generate-music] AI 服务未加载")
        return jsonify({"code": 503, "msg": "AI 服务未加载，无法生成音乐"}), 503

    _track_request_start()
    try:
        payload = request.get_json(silent=True) or {}
        if not payload.get("session_id"):
            payload["session_id"] = str(uuid.uuid4())
        result_str = handle_music_generation(payload)
        _track_request_end()
        return Response(result_str, status=200, mimetype="application/json")
    except Exception as e:  # noqa: BLE001
        _track_request_end(failed=True)
        logging.exception("/api/ai/generate-music 失败: %s", e)
        return jsonify({"code": 500, "msg": f"服务器错误：{e}"}), 500


@app.get("/api/stats")
def api_stats():
    """获取服务器统计信息"""
    with _stats_lock:
        stats = dict(_request_stats)

    # 获取会话存储统计
    session_count = 0
    try:
        from Backend.artificial_intelligence.agent.conversation_store import (
            get_conversation_store,
        )

        session_count = get_conversation_store().get_session_count()
    except Exception:
        pass

    return jsonify(
        {
            "requests": stats,
            "sessions": {
                "active_count": session_count,
            },
            "ai_available": AI_AVAILABLE,
        }
    )


@app.get("/api/ai/session/<session_id>/exists")
def api_check_session_exists(session_id: str):
    """检查会话是否存在（简单布尔值检查）

    GET /api/ai/session/{session_id}/exists

    响应示例:
    {
        "session_id": "user-123",
        "exists": true,
        "code": 0,
        "msg": "ok"
    }
    """
    if not AI_AVAILABLE:
        return jsonify({"code": 503, "msg": "AI 服务未加载", "exists": False}), 503

    try:
        from Backend.artificial_intelligence.service.common import has_session_cache

        exists = has_session_cache(session_id)

        logging.info(
            f"[API: session/exists] session_id: {session_id} | exists: {exists}"
        )

        return jsonify(
            {"session_id": session_id, "exists": exists, "code": 0, "msg": "ok"}
        )
    except Exception as e:  # noqa: BLE001
        logging.exception(f"/api/ai/session/{session_id}/exists 失败: %s", e)
        return jsonify({"code": 500, "msg": f"服务器错误：{e}", "exists": False}), 500


@app.get("/api/ai/session/<session_id>/info")
def api_get_session_info(session_id: str):
    """获取会话详细信息（包含消息数量等）

    GET /api/ai/session/{session_id}/info

    响应示例:
    {
        "session_id": "user-123",
        "exists": true,
        "message_count": 15,
        "has_messages": true,
        "code": 0,
        "msg": "ok"
    }
    """
    if not AI_AVAILABLE:
        return (
            jsonify(
                {
                    "code": 503,
                    "msg": "AI 服务未加载",
                    "exists": False,
                    "message_count": 0,
                    "has_messages": False,
                }
            ),
            503,
        )

    try:
        from Backend.artificial_intelligence.service.common import (
            get_session_cache_info,
        )

        info = get_session_cache_info(session_id)

        logging.info(
            f"[API: session/info] session_id: {session_id} | "
            f"exists: {info['exists']} | message_count: {info['message_count']}"
        )

        return jsonify({"session_id": session_id, **info, "code": 0, "msg": "ok"})
    except Exception as e:  # noqa: BLE001
        logging.exception(f"/api/ai/session/{session_id}/info 失败: %s", e)
        return (
            jsonify(
                {
                    "code": 500,
                    "msg": f"服务器错误：{e}",
                    "exists": False,
                    "message_count": 0,
                    "has_messages": False,
                }
            ),
            500,
        )


if __name__ == "__main__":
    # 监听所有网卡，端口可通过环境变量 PORT 覆盖（默认5000）
    port = int(os.getenv("PORT", "20100"))
    app.run(host="0.0.0.0", port=port, debug=False)
