from __future__ import annotations
import json

# import time
import asyncio
from concurrent.futures import ThreadPoolExecutor
from PySide6.QtCore import QObject, Signal, Slot, QTimer

from Backend.artificial_intelligence.service import (
    handle_integrated_entrance,
    handle_integrated_entrance_stream,
    warmup_all,
)
from Backend.artificial_intelligence.service.common import build_error_response

from Backend.local_storage import payload_processor

from Backend.utils import get_logger

logger = get_logger(__name__)


def _format_exception(exc: BaseException) -> str:
    if isinstance(exc, BaseExceptionGroup):
        parts = [_format_exception(sub) for sub in exc.exceptions]
        return "; ".join(filter(None, parts))
    return str(exc) or exc.__class__.__name__


class AIService(QObject):
    # 统一命名信号
    ai_inference_completed = Signal(str)
    ai_inference_delta = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        # LangChain agent 在后台线程里运行，避免阻塞 UI 事件循环
        self._executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="AI_")
        # 创建一个新的事件循环用于协程
        self._loop = asyncio.new_event_loop()
        # 跟踪活动的任务
        self._active_tasks: set[asyncio.Task] = set()

        # 使用 QTimer 定期处理事件循环，确保协程能运行
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._process_event_loop)
        self._timer.start(10)  # 每 10ms 处理一次事件循环

        # 预热系统组件（配置、存储、HTTP 客户端、Agent）
        self._executor.submit(warmup_all)

    def _process_event_loop(self) -> None:
        """处理 asyncio 事件循环（由 QTimer 定期调用）"""
        try:
            # 运行所有准备好的回调，但不阻塞
            self._loop.call_soon(self._loop.stop)
            self._loop.run_forever()
        except Exception as e:
            logger.exception(f"事件循环处理错误：{e}")

    @Slot(str)
    def send_message_to_ai(self, ai_message: str) -> None:
        """
        发送消息到 AI（使用协程异步处理）
        前端需发送符合 llms.txt 定义的标准 JSON 结构 (包含 llm_content)
        """
        task = self._loop.create_task(self._process_ai_message(ai_message))
        self._active_tasks.add(task)
        task.add_done_callback(self._active_tasks.discard)

    @Slot(str)
    def send_message_to_ai_stream(self, ai_message: str) -> None:
        """
        发送消息到 AI（流式输出）
        前端需发送符合 llms.txt 定义的标准 JSON 结构 (包含 llm_content)
        通过 ai_response_chunk 信号逐步返回结果
        """
        task = self._loop.create_task(self._process_ai_message_stream(ai_message))
        self._active_tasks.add(task)
        task.add_done_callback(self._active_tasks.discard)

    async def _process_ai_message(self, ai_message: str) -> None:
        """协程：处理 AI 消息"""
        msg_data: dict | None = None
        token = None
        try:
            msg_data = json.loads(ai_message)
            payload = msg_data if isinstance(msg_data, dict) else {"message": msg_data}

            # 取出 token，确保不进入下游 API 结构
            if isinstance(payload, dict):
                token = payload.pop("token", None) or token
                meta_in = payload.get("metadata")
                if isinstance(meta_in, dict) and "token" in meta_in:
                    token = meta_in.pop("token") or token

            # 异步处理输入 payload
            payload = payload_processor.process_input_payload(payload)

            # 在线程池中执行阻塞的 AI 调用
            result = await self._loop.run_in_executor(
                self._executor, handle_integrated_entrance, payload
            )

            # 若有 token,仅在回传给前端时复用,用于本地匹配,不进入实际 AI 请求/响应格式
            try:
                result_obj = json.loads(result)
                # 提取关键信息用于日志
                session_id = result_obj.get("session_id", "N/A")
                interface_type = result_obj.get("interface_type", "N/A")
                has_content = "llm_content" in result_obj
                logger.info(
                    f"[AI Bridge] AI 返回结果 [session={session_id}, type={interface_type}, has_content={has_content}]"
                )
                # 同步处理输出 payload(下载云端媒体资源)
                result_obj = payload_processor.process_output_payload(result_obj)
                logger.info(f"[AI Bridge] 后处理完成 [session={session_id}]")
            except Exception as e:
                logger.exception(f"[AI Bridge] 后处理错误:{e}")
                raise ValueError(f"后处理错误:{e}") from e
            metadata = result_obj.get("metadata")
            if not isinstance(metadata, dict):
                metadata = {}
                result_obj["metadata"] = metadata
            if token:
                metadata["token"] = token
            result = json.dumps(result_obj, ensure_ascii=False)

            # 发送响应信号
            self.ai_inference_completed.emit(result)

        except BaseException as exc:
            # 提取 metadata 以便透传
            metadata = {}
            if isinstance(msg_data, dict):
                meta_in = msg_data.get("metadata", {})
                metadata = meta_in if isinstance(meta_in, dict) else {}

            if token:
                metadata["token"] = token

            error_payload = build_error_response(
                interface_type="integrated",
                session_id=(
                    msg_data.get("session_id") if isinstance(msg_data, dict) else None
                ),
                exc=exc,
                metadata=metadata,
            )
            self.ai_inference_completed.emit(error_payload)

    async def _process_ai_message_stream(self, ai_message: str) -> None:
        """协程：流式处理 AI 消息"""
        msg_data: dict | None = None
        token = None
        try:
            msg_data = json.loads(ai_message)
            payload = msg_data if isinstance(msg_data, dict) else {"message": msg_data}

            # 取出 token，确保不进入下游 API 结构
            if isinstance(payload, dict):
                token = payload.pop("token", None) or token
                meta_in = payload.get("metadata")
                if isinstance(meta_in, dict) and "token" in meta_in:
                    token = meta_in.pop("token") or token

            # 异步处理输入 payload
            payload = payload_processor.process_input_payload(payload)

            # 在线程池中执行流式 AI 调用，实时处理每个 chunk
            import queue
            chunk_queue = queue.Queue()
            stream_done = False
            stream_error = None

            def stream_worker():
                """在线程池中执行流式处理，将 chunk 放入队列"""
                nonlocal stream_done, stream_error
                try:
                    for chunk in handle_integrated_entrance_stream(payload):
                        chunk_queue.put(("chunk", chunk))
                except Exception as e:
                    stream_error = e
                    chunk_queue.put(("error", e))
                finally:
                    stream_done = True
                    chunk_queue.put(("done", None))

            # 在线程池中启动流式处理
            self._executor.submit(stream_worker)

            # 实时从队列中获取并发送 chunk
            while True:
                # 非阻塞等待，定期检查队列
                try:
                    msg_type, data = await self._loop.run_in_executor(
                        None, chunk_queue.get, True, 0.1
                    )
                except queue.Empty:
                    # 队列为空，继续等待
                    await asyncio.sleep(0.01)
                    continue
                except Exception as e:
                    logger.error(f"[AI Bridge Stream] 队列获取错误: {e}")
                    await asyncio.sleep(0.01)
                    continue

                if msg_type == "done":
                    break
                elif msg_type == "error":
                    raise data
                elif msg_type == "chunk":
                    try:
                        chunk = data
                        result_obj = json.loads(chunk)
                        # 提取关键信息用于日志
                        session_id = result_obj.get("session_id", "N/A")
                        chunk_type = result_obj.get("chunk_type", "N/A")
                        logger.debug(
                            f"[AI Bridge Stream] 收到流式块 [session={session_id}, type={chunk_type}]"
                        )
                        # 同步处理输出 payload(下载云端媒体资源)
                        result_obj = payload_processor.process_output_payload(result_obj)

                        metadata = result_obj.get("metadata")
                        if not isinstance(metadata, dict):
                            metadata = {}
                            result_obj["metadata"] = metadata
                        if token:
                            metadata["token"] = token

                        result = json.dumps(result_obj, ensure_ascii=False)

                        # 发送流式响应信号
                        self.ai_inference_delta.emit(result)

                    except Exception as e:
                        logger.exception(f"[AI Bridge Stream] 处理流式块错误：{e}")
                        continue

        except BaseException as exc:
            # 提取 metadata 以便透传
            metadata = {}
            if isinstance(msg_data, dict):
                meta_in = msg_data.get("metadata", {})
                metadata = meta_in if isinstance(meta_in, dict) else {}

            if token:
                metadata["token"] = token

            error_payload = build_error_response(
                interface_type="integrated",
                session_id=(
                    msg_data.get("session_id") if isinstance(msg_data, dict) else None
                ),
                exc=exc,
                metadata=metadata,
            )
            self.ai_inference_delta.emit(error_payload)

    def cleanup(self):
        """清理资源（在 service 销毁前调用）"""
        # 停止定时器
        if self._timer.isActive():
            self._timer.stop()

        # 取消所有活动的任务
        for task in list(self._active_tasks):
            if not task.done():
                task.cancel()

        # 等待所有任务完成或取消
        if self._active_tasks:
            try:
                self._loop.run_until_complete(
                    asyncio.gather(*self._active_tasks, return_exceptions=True)
                )
            except Exception:
                pass

        self._active_tasks.clear()

        # 关闭线程池
        self._executor.shutdown(wait=True, cancel_futures=True)

        # 关闭事件循环
        try:
            self._loop.close()
        except Exception:
            pass
