from __future__ import annotations
import typing as _t
import logging

# import weakref

# from PySide6.QtCore import Qt
from PySide6.QtWebChannel import QWebChannel
from PySide6.QtWebEngineWidgets import QWebEngineView

logger = logging.getLogger(__name__)


class WebChannelContext:
    def __init__(
        self,
        channel: QWebChannel,
        services: dict | None = None,
        connections: list = None,
    ) -> None:
        self.channel = channel
        self.services = services or {}
        self.connections = connections or []


def setup_webchannel_for_view(
    view: QWebEngineView,
    central_manager,
    *,
    shared_services: dict[str, object] | None = None,
    # 回调函数保持不变
    on_create_route: _t.Callable | None = None,
    on_remove_route: _t.Callable | None = None,
    on_message_to_dock: _t.Callable[[str, str], None] | None = None,
    on_command_to_main: _t.Callable[[str, str], None] | None = None,
    extra_objects: dict[str, object] | None = None,
) -> WebChannelContext:

    # 1. 每个页面必须拥有独立的 QWebChannel (这是 Qt 的要求)
    if view.page().webChannel():
        view.page().setWebChannel(None)

    channel = QWebChannel(view)
    # logger.debug(f"[WebChannel] 为视图 {view} 创建新 Channel")

    # 2. 准备要注册的服务集合
    # 将传入的 共享服务 和 额外对象 合并处理
    final_services = {}
    if shared_services:
        final_services.update(shared_services)
    if extra_objects:
        final_services.update(extra_objects)

    # 3. 批量注册对象到 Channel
    # 注意：同一个 Python 对象可以注册给多个不同的 QWebChannel，这是安全的
    registered_count = 0
    for name, obj in final_services.items():
        if obj:
            try:
                channel.registerObject(name, obj)
                registered_count += 1
            except Exception as e:
                logger.error(f"[WebChannel] 注册对象 '{name}' 失败: {e}")

    logger.info(f"[WebChannel] 已注册 {registered_count} 个服务到当前页面")

    active_connections = []

    # 4. 处理 AppService 的信号绑定 (如果存在)
    if "appService" in final_services:
        app_service = final_services["appService"]

        # 辅助函数：先断开旧的，再连新的
        def safe_reconnect(signal, slot, name):
            if not slot:
                return
            try:
                # 尝试断开 (如果 slot 是 self.method，这里就能成功)
                signal.disconnect(slot)
            except (RuntimeError, TypeError):
                # 之前没连过，或者连的是不同的对象，忽略
                pass

            try:
                # 建立连接
                signal.connect(slot)
                # 记录下来：(信号, 槽)
                active_connections.append((signal, slot))
            except Exception as e:
                logger.error(f"绑定 {name} 失败: {e}")

        # 使用 safe_reconnect（新统一命名信号）
        safe_reconnect(
            app_service.route_creation_requested, on_create_route, "route_creation"
        )
        safe_reconnect(
            app_service.route_removal_requested, on_remove_route, "route_removal"
        )
        safe_reconnect(
            app_service.main_command_execution_requested, on_command_to_main, "main_command_execution"
        )

        # 特殊处理 message_to_dock
        # 如果调用者传了 lambda，这里依然会 warning，但至少能跑
        if on_message_to_dock:
            safe_reconnect(
                app_service.dock_message_send_requested,
                on_message_to_dock,
                "dock_message_send",
            )

    view.page().setWebChannel(channel)
    return WebChannelContext(channel=channel, services=final_services)


def teardown_webchannel_for_view(view: QWebEngineView, ctx: WebChannelContext) -> None:
    """彻底清理，防止 Global Service 引用泄漏和 Expect Troubles 错误"""
    if not ctx:
        return
    # 1. 断开所有信号连接
    for signal, slot in ctx.connections:
        try:
            signal.disconnect(slot)
        except (RuntimeError, TypeError):
            pass  # 已经断开了也没事

    # 2. 清理 Channel
    try:
        if view and view.page():
            view.page().setWebChannel(None)
    except Exception:
        pass

    if ctx.channel:
        try:
            ctx.channel.deregisterObject(ctx.services.get("appService"))
            ctx.channel.deleteLater()
        except Exception:
            pass

    # 注意：不要在这里 disconnect app_service 的信号，
    # 因为 disconnect() 不带参数会断开所有连接（包括其他窗口的连接）。
    # 如果需要精细化断开，需要上层逻辑显式持有 connection 句柄。
