import json
import logging

from PySide6.QtCore import Qt, QTimer, QObject, Slot, QPoint
from PySide6.QtGui import QColor, QCursor, QGuiApplication
from PySide6.QtWidgets import QDockWidget, QWidget
from PySide6.QtWebEngineCore import (
    QWebEngineProfile,
    QWebEnginePage,
    QWebEngineSettings,
)
from Backend.frontend_bridge import (
    setup_webchannel_for_view,
    teardown_webchannel_for_view,
)

logger = logging.getLogger(__name__)


class DockDragBridge(QObject):
    """Expose minimal drag hooks for H5 to control float/move and trigger docking preview."""

    def __init__(self, dock_widget, main_window, parent=None):
        super(DockDragBridge, self).__init__(parent)
        self._dock = dock_widget
        self._main = main_window
        self._drag_start_global = None
        self._orig_dock_global = None
        # resize state
        self._resize_dir = None
        self._resize_start_mouse = None
        self._resize_start_geom = None
        self._NO_DOCK = getattr(Qt, "NoDockWidgetArea", 0)

    @Slot(int, int)
    def start_drag(self, x, y):
        try:
            if not self._dock.isFloating():
                self._dock.setFloating(True)
                self._dock.raise_()
            # 显示/隐藏检测区域（当前实现始终隐藏，但调用不影响）
            if hasattr(self._main, "show_detection_zones"):
                self._main.show_detection_zones(True)
            # 标记正在拖拽的 dock，供延迟停靠使用
            if hasattr(self._main, "set_dragging_dock"):
                try:
                    self._main.set_dragging_dock(self._dock)
                except Exception:
                    logger.debug("set_dragging_dock failed in start_drag", exc_info=True)
            web = self._dock.widget()
            web_global = (
                web.mapToGlobal(QPoint(0, 0))
                if web
                else self._dock.mapToGlobal(QPoint(0, 0))
            )
            self._drag_start_global = web_global + QPoint(int(x), int(y))
            self._orig_dock_global = self._dock.mapToGlobal(QPoint(0, 0))
        except Exception:
            logger.exception("start_drag failed")

    @Slot(int, int)
    def drag_move(self, x, y):
        # 若已不再浮动（可能已在计时器触发时自动停靠），停止移动
        if not self._dock.isFloating():
            return
        if self._drag_start_global is None or self._orig_dock_global is None:
            return
        try:
            current_global = QCursor.pos()
            # 更新预览/计时（延迟停靠）
            area = self._NO_DOCK
            if hasattr(self._main, "update_dock_preview"):
                area = self._main.update_dock_preview(current_global)
            # 无占位预览时，窗口跟随鼠标移动
            if area == self._NO_DOCK:
                delta = current_global - self._drag_start_global
                new_global = self._orig_dock_global + delta
                self._dock.move(new_global)
        except Exception:
            logger.debug("drag_move failed", exc_info=True)

    @Slot()
    def end_drag(self):
        try:
            # 释放时不再强制停靠（除非开启 _dock_on_release），仅做清理
            if (
                hasattr(self._main, "try_dock_widget")
                and self._drag_start_global is not None
            ):
                try:
                    self._main.try_dock_widget(QCursor.pos(), self._dock)
                except TypeError:
                    self._main.try_dock_widget(QCursor.pos())
        except Exception:
            logger.debug("end_drag try_dock_widget failed", exc_info=True)
        finally:
            if hasattr(self._main, "show_detection_zones"):
                self._main.show_detection_zones(False)
            if hasattr(self._main, "set_dragging_dock"):
                try:
                    self._main.set_dragging_dock(None)
                except Exception:
                    logger.debug("set_dragging_dock(None) failed", exc_info=True)
            self._drag_start_global = None
            self._orig_dock_global = None

    # ---- Resize path via bridge ----
    @Slot(str, int, int)
    def start_resize(self, direction, x, y):
        try:
            if not self._dock.isFloating():
                self._dock.setFloating(True)
                self._dock.raise_()
            self._resize_dir = (direction or "").lower()
            self._resize_start_mouse = QCursor.pos()
            self._resize_start_geom = self._dock.frameGeometry()
        except Exception:
            logger.debug("start_resize failed", exc_info=True)
            self._resize_dir = None
            self._resize_start_mouse = None
            self._resize_start_geom = None

    @Slot(int, int)
    def resize_move(self, x, y):
        if (
            not self._resize_dir
            or self._resize_start_mouse is None
            or self._resize_start_geom is None
        ):
            return
        try:
            current = QCursor.pos()
            dx = current.x() - self._resize_start_mouse.x()
            dy = current.y() - self._resize_start_mouse.y()

            # starting geometry
            gx = self._resize_start_geom.x()
            gy = self._resize_start_geom.y()
            gw = self._resize_start_geom.width()
            gh = self._resize_start_geom.height()

            new_x, new_y, new_w, new_h = gx, gy, gw, gh
            d = self._resize_dir
            if "n" in d:
                new_y = gy + dy
                new_h = gh - dy
            if "s" in d:
                new_h = gh + dy
            if "w" in d:
                new_x = gx + dx
                new_w = gw - dx
            if "e" in d:
                new_w = gw + dx

            # min constraints
            min_w, min_h = 200, 160
            if new_w < min_w:
                if "w" in d:
                    # adjust x so right edge stays
                    new_x = new_x - (min_w - new_w)
                new_w = min_w
            if new_h < min_h:
                if "n" in d:
                    new_y = new_y - (min_h - new_h)
                new_h = min_h

            # clamp to primary screen (basic)
            screen = QGuiApplication.primaryScreen().availableGeometry()
            # right/bottom clamp by shrinking if necessary
            if new_x < screen.left():
                if "w" in d:
                    overflow = screen.left() - new_x
                    new_x = screen.left()
                    new_w = max(min_w, new_w - overflow)
                else:
                    new_x = screen.left()
            if new_y < screen.top():
                if "n" in d:
                    overflow = screen.top() - new_y
                    new_y = screen.top()
                    new_h = max(min_h, new_h - overflow)
                else:
                    new_y = screen.top()
            if new_x + new_w > screen.right():
                # shrink width
                new_w = max(min_w, screen.right() - new_x)
            if new_y + new_h > screen.bottom():
                new_h = max(min_h, screen.bottom() - new_y)

            self._dock.setGeometry(new_x, new_y, new_w, new_h)
        except Exception:
            logger.debug("resize_move failed", exc_info=True)

    @Slot()
    def end_resize(self):
        self._resize_dir = None
        self._resize_start_mouse = None
        self._resize_start_geom = None


class RouteDockWidget(QDockWidget):
    def __init__(self, browser, name, path, CentralManager, Main_Window, isFloat):
        super(RouteDockWidget, self).__init__(name, Main_Window)
        self.round_corner_stylesheet = None
        self.page = None
        self.Main_Window = Main_Window
        self.max_width = int(Main_Window.width() * 0.3)
        self.min_height = int(Main_Window.height() * 0.5)
        self.browser = browser
        self.isFloat = isFloat
        self.central_manager = CentralManager
        self.name = name
        self.worker_threads = []
        self.profile = None
        self._webchannel_ctx = None
        self.services = {}

        from PySide6.QtCore import QUrl
        from Backend.utils import url as base_url

        self.url = QUrl(base_url.toString())
        self.url.setFragment(path)

        self.setup_ui()
        self.setup_web_channel()
        self.connect_signals()

        if isFloat:
            self.setFloating(True)
            self.show()

    def setup_ui(self):
        self.setMinimumSize(1, 1)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.update_stylesheet()
        self.setMaximumWidth(self.max_width)
        self.setMinimumHeight(self.min_height)
        self.setTitleBarWidget(QWidget())
        self.setContentsMargins(0, 0, 0, 0)

        self.browser.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.browser.setStyleSheet("background: transparent;")
        self.browser.page().setBackgroundColor(QColor(Qt.GlobalColor.transparent))
        self.browser.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)

        try:
            self.profile = QWebEngineProfile(self)

            try:

                if hasattr(self.profile, "setOffTheRecord"):
                    self.profile.setOffTheRecord(True)
                self.profile.setHttpCacheType(
                    QWebEngineProfile.HttpCacheType.MemoryHttpCache
                )
                self.profile.setHttpCacheMaximumSize(0)
                self.profile.setPersistentCookiesPolicy(
                    QWebEngineProfile.PersistentCookiesPolicy.NoPersistentCookies
                )

                try:
                    settings = self.profile.settings()
                    settings.setAttribute(
                        QWebEngineSettings.WebAttribute.ShowScrollBars, False
                    )
                except Exception:
                    logger.debug("Failed to set ShowScrollBars", exc_info=True)
            except Exception:
                logger.debug("Profile configuration failed", exc_info=True)
            self.page = QWebEnginePage(self.profile, self.browser)
            self.browser.setPage(self.page)

            try:
                self.page.setBackgroundColor(QColor(Qt.GlobalColor.transparent))
            except Exception:
                logger.debug("setBackgroundColor failed", exc_info=True)
        except Exception:
            logger.debug("WebEngineProfile/Page creation failed", exc_info=True)
            self.profile = None

        self.setWidget(self.browser)

    def update_stylesheet(self):
        self.round_corner_stylesheet = """
            QDockWidget {
                background: rgba(0, 0, 0, 0);
                border: 8px solid rgba(100, 100, 100, 150);
                border-radius: 5px;
                padding: 4px;
            }
            QDockWidget[floating="true"] {
                border: 8px solid rgba(120, 120, 120, 200);
                padding: 4px;
            }
            QDockWidget::title {
                height: 0px;
            }
        """
        self.setStyleSheet(self.round_corner_stylesheet)

    @Slot(str, str)
    def _on_msg_to_dock(self, route_name, json_data):
        if route_name == self.name:
            self.send_message_to_dock(json_data)

    def setup_web_channel(self):

        host_window = getattr(self.Main_Window, "osd", self.Main_Window)
        drag_bridge = DockDragBridge(self, host_window, self)

        self._webchannel_ctx = setup_webchannel_for_view(
            self.browser,
            self.central_manager,
            shared_services=self.Main_Window.shared_services,
            on_message_to_dock=self._on_msg_to_dock,
            extra_objects={"dockBridge": drag_bridge},
        )
        self.services = getattr(self._webchannel_ctx, "services", {}) or {}

        # 向 AppService 注册定向监听器
        try:
            app_service = self.services.get("appService")
            if app_service is not None:
                app_service.register_listener(self.name, self)
        except Exception:
            logger.debug("Failed to register listener for %s", self.name, exc_info=True)

        # 设置 WebChannel 之后再加载页面
        try:
            self.browser.loadFinished.connect(
                lambda ok, name=self.name: self.browser.page().runJavaScript(
                    "window.__dockRouteName = {};".format(json.dumps(name))
                ),
                Qt.ConnectionType.SingleShotConnection,
            )
        except Exception:
            logger.exception("Failed to connect loadFinished")
        self.browser.load(self.url)

        self.central_manager.register_dock(self.name, self)

    def closeEvent(self, event):
        """关闭事件 - 清理所有资源，切断连接，防止后续信号回调崩溃"""
        logger.info(f"[Dock关闭] 开始清理: {self.name}")

        # 1. 拆除 WebChannel
        if getattr(self, "_webchannel_ctx", None):
            try:
                teardown_webchannel_for_view(self.browser, self._webchannel_ctx)
                self._webchannel_ctx = None
            except Exception as e:
                logger.error(f"WebChannel 清理失败: {e}")

        # 2. 注销 AppService listener
        try:
            app_service = getattr(self, 'services', {}).get('appService')
            if app_service is not None:
                app_service.unregister_listener(self.name)
        except Exception:
            pass

        # 3. 断开信号连接
        self._disconnect_signals()

        # 4. 停止工作线程
        self._stop_worker_threads()

        # 5. 清理 WebEngine 资源
        if self.browser:
            try:
                if self.browser.page():
                    self.browser.page().setWebChannel(None)
                self.browser.stop()
                self.browser.setPage(None)
            except Exception:
                logger.debug("WebEngine cleanup failed for %s", self.name, exc_info=True)

        # 6. 从管理器注销
        if hasattr(self, "central_manager") and self.central_manager:
            try:
                self.central_manager.delete_dock(self.name)
            except Exception:
                logger.debug("central_manager.delete_dock failed for %s", self.name, exc_info=True)

        logger.info(f"[Dock关闭] 清理完成: {self.name}")
        super(RouteDockWidget, self).closeEvent(event)

    def _stop_worker_threads(self):
        """停止所有工作线程"""
        if not hasattr(self, "worker_threads") or not self.worker_threads:
            return

        logger.info("[Dock关闭] 停止 %d 个工作线程", len(self.worker_threads))

        for thread in self.worker_threads:
            try:
                thread.quit()
                thread.wait()
            except Exception as e:
                logger.exception(f"[Dock关闭] 线程停止失败，错误: {e}")

        self.worker_threads.clear()

    def connect_signals(self):
        ai_service = self.services.get("aiService")
        if ai_service is not None:
            try:
                ai_service.ai_inference_completed.connect(self.send_ai_message_to_js)
            except Exception:
                logger.exception("Failed to connect ai_service response")

        self.topLevelChanged.connect(self.handle_top_level_change)

    def dock_event(self, event_type, event_data):
        try:
            data_obj = (
                json.loads(event_data)
                if isinstance(event_data, str)
                else (event_data or {})
            )
            inner_event = data_obj.get("event")
            if inner_event:
                event_type = inner_event
            target = data_obj.get("routename")
            if target is not None and target != self.name:
                return
        except Exception:
            logger.debug("dock_event parse failed", exc_info=True)
            return
        if event_type == "drag" and self.isFloating():
            try:
                data = data_obj if isinstance(data_obj, dict) else {}
                current_pos = self.pos()
                new_x = current_pos.x() + int(data.get("deltaX", 0))
                new_y = current_pos.y() + int(data.get("deltaY", 0))
                self.move(new_x, new_y)
            except Exception as e:
                logger.exception(f"处理拖拽事件失败: {e}")
        elif event_type == "close":
            self.close()
        elif event_type == "float":
            try:
                data = data_obj if isinstance(data_obj, dict) else {}
                self.setFloating(bool(data.get("isFloating", False)))
                self.raise_()
            except Exception as e:
                logger.exception(f"处理float事件失败: {e}")
        elif event_type == "resize":
            try:
                data = data_obj if isinstance(data_obj, dict) else {}
                x = int(data.get("x"))
                y = int(data.get("y"))
                width = int(data.get("width"))
                height = int(data.get("height"))

                self.move(x, y)
                self.resize(max(200, width), max(200, height))

            except Exception as e:
                logger.exception(f"处理resize事件失败: {e}")

    def handle_top_level_change(self):
        if self.isFloating():
            self.setStyleSheet(self.round_corner_stylesheet)
            features = self.features()
            features |= QDockWidget.DockWidgetFeature.DockWidgetFloatable
            features |= QDockWidget.DockWidgetFeature.DockWidgetMovable
            features |= QDockWidget.DockWidgetFeature.DockWidgetClosable
            self.setFeatures(features)
            self.setMaximumWidth(16777215)
            self.setMinimumHeight(1)
        else:
            self.setStyleSheet(self.round_corner_stylesheet)
            self.setMaximumWidth(self.max_width)
            self.setMinimumHeight(self.min_height)
            if hasattr(self, "browser"):
                self.browser.update()

    def send_message_to_dock(self, json_data):
        self.dock_event("dockData", json_data)

    @Slot(str)
    def receive_message(self, json_data: str) -> None:
        """由 AppService 的定向调用触发，直接把数据发送到 JS 端（等价于收到广播但不需要过滤）。"""
        try:
            self.send_message_to_dock(json_data)
        except Exception:
            logger.exception("receive_message failed")

    def send_ai_message_to_js(self, message):
        try:
            if not isinstance(message, str):
                message = str(message)
            try:
                json.loads(message)
                js_code = "window.receiveAIMessage({})".format(message)
            except Exception:
                js_code = "window.receiveAIMessage({})".format(
                    json.dumps({"content": message})
                )

            QTimer.singleShot(0, lambda: self.browser.page().runJavaScript(js_code))
        except Exception as e:
            logger.exception(f"发送消息到JS失败，错误: {e}")

    def _disconnect_signals(self):
        """断开所有信号连接，防止清理过程中的回调"""
        try:
            ai_service = getattr(self, 'services', {}).get('aiService')
            if ai_service is not None:
                try:
                    ai_service.ai_inference_completed.disconnect(self.send_ai_message_to_js)
                except (RuntimeError, TypeError):
                    pass
        except Exception:
            logger.debug("disconnect aiService failed", exc_info=True)

        try:
            self.topLevelChanged.disconnect(self.handle_top_level_change)
        except (RuntimeError, TypeError):
            pass
