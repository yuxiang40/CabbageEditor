from __future__ import annotations
import typing as _t
import logging

from PySide6.QtCore import Qt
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
    on_create_route: _t.Callable | None = None,
    on_remove_route: _t.Callable | None = None,
    on_message_to_dock: _t.Callable[[str, str], None] | None = None,
    on_command_to_main: _t.Callable[[str, str], None] | None = None,
    extra_objects: dict[str, object] | None = None,
) -> WebChannelContext:
    """为 WebEngineView 设置 WebChannel 并注册服务"""
    
    if view.page().webChannel():
        view.page().setWebChannel(None)

    channel = QWebChannel(view)

    # 合并服务和额外对象
    final_services = {}
    if shared_services:
        final_services.update(shared_services)
    if extra_objects:
        final_services.update(extra_objects)

    # 注册对象到 Channel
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

    # 处理 AppService 的信号绑定
    if "appService" in final_services:
        app_service = final_services["appService"]

        def safe_reconnect(signal, slot, name):
            """使用 UniqueConnection 防止重复连接"""
            if not slot:
                return
            try:
                signal.connect(slot, Qt.UniqueConnection)
                active_connections.append((signal, slot))
            except RuntimeError:
                pass
            except Exception as e:
                logger.error(f"绑定 {name} 失败: {e}")

        safe_reconnect(app_service.route_creation_requested, on_create_route, "route_creation")
        safe_reconnect(app_service.route_removal_requested, on_remove_route, "route_removal")
        safe_reconnect(app_service.main_command_execution_requested, on_command_to_main, "main_command_execution")

        if on_message_to_dock:
            safe_reconnect(app_service.dock_message_send_requested, on_message_to_dock, "dock_message_send")

    view.page().setWebChannel(channel)
    return WebChannelContext(channel=channel, services=final_services, connections=active_connections)


def teardown_webchannel_for_view(view: QWebEngineView, ctx: WebChannelContext) -> None:
    """清理 WebChannel，断开信号连接"""
    if not ctx:
        return

    # 断开所有信号连接
    for signal, slot in ctx.connections:
        try:
            signal.disconnect(slot)
        except (RuntimeError, TypeError):
            # Expected during cleanup when objects are already destroyed
            pass

    # 清理 Channel
    try:
        if view and view.page():
            view.page().setWebChannel(None)
    except Exception:
        logger.debug("Failed to clear webChannel from page", exc_info=True)

    if ctx.channel:
        try:
            ctx.channel.deregisterObject(ctx.services.get("appService"))
            ctx.channel.deleteLater()
        except Exception:
            logger.debug("Failed to deregister/deleteLater channel", exc_info=True)
