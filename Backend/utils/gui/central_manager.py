import logging
import traceback

from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QGuiApplication

logger = logging.getLogger(__name__)


def get_dock_area(position, float_position, size):
    position_map = {
        "left": (Qt.DockWidgetArea.LeftDockWidgetArea, False, None),
        "right": (Qt.DockWidgetArea.RightDockWidgetArea, False, None),
        "top": (Qt.DockWidgetArea.TopDockWidgetArea, False, None),
        "bottom": (Qt.DockWidgetArea.BottomDockWidgetArea, False, None),
    }

    if position.lower() == "float":
        screen = QGuiApplication.primaryScreen()
        float_position_map = {
            "top_left": (
                Qt.DockWidgetArea.AllDockWidgetAreas,
                True,
                screen.geometry().topLeft(),
            ),
            "bottom_left": (
                Qt.DockWidgetArea.AllDockWidgetAreas,
                True,
                screen.geometry().bottomLeft() - QPoint(0, 200),
            ),
            "top_right": (
                Qt.DockWidgetArea.AllDockWidgetAreas,
                True,
                screen.geometry().topRight() - QPoint(150, 0),
            ),
            "bottom_right": (
                Qt.DockWidgetArea.AllDockWidgetAreas,
                True,
                screen.geometry().bottomRight() - QPoint(150, 200),
            ),
            "center": (
                Qt.DockWidgetArea.AllDockWidgetAreas,
                True,
                screen.geometry().center()
                - QPoint(
                    int((size or {}).get("width", 600)) // 2,
                    int((size or {}).get("height", 320)) // 2,
                ),
            ),
        }
        return float_position_map.get(
            float_position.lower(),
            (Qt.DockWidgetArea.AllDockWidgetAreas, True, screen.geometry().topLeft()),
        )

    return position_map.get(
        position.lower(), (Qt.DockWidgetArea.LeftDockWidgetArea, False, None)
    )


class CentralManager:
    def __init__(self, main_window=None):
        self.docks = {}
        self.main_window = main_window
        self._cleanup_widgets = []

    def set_main_window(self, main_window):
        """设置主窗口引用"""
        self.main_window = main_window

    def create_dock(
        self, route_name, route_path, position=None, float_position=None, size=None
    ):
        """创建并注册 Dock (复用模式)"""
        if not route_name or not route_path:
            logger.error("route_name 和 route_path 不能为空")
            return None

        # 延迟导入避免循环依赖
        from Backend.window_layout.dock_widget import RouteDockWidget

        # 1. 【核心修改】检查是否已存在
        # 如果存在，直接复用，不要自杀！
        if route_name in self.docks:
            logger.info(f"[CentralManager] Dock {route_name} 已存在，正在激活...")
            existing_dock = self.docks[route_name]

            # 确保它可见且在最上层
            if existing_dock.isHidden():
                existing_dock.show()

            existing_dock.raise_()

            if existing_dock.isFloating():
                existing_dock.activateWindow()

            # 直接返回旧对象，结束函数
            return existing_dock

        # ---------------- 下面是创建新 Dock 的逻辑 (只有不存在时才执行) ----------------
        browser = None
        try:
            # 这里创建 View
            browser = QWebEngineView()
            browser.is_main_browser = False

            # 获取停靠位置
            dock_area, isFloat, pos = get_dock_area(
                position or "left", float_position or "top_left", size
            )

            # 创建 Dock 实例
            # 注意：RouteDockWidget 内部现在应该通过 setup_webchannel_for_view
            # 自动连接到 shared_services (AI服务等)
            dock = RouteDockWidget(
                browser, route_name, route_path, self, self.main_window, isFloat
            )

            # 注册到管理器
            self.register_dock(route_name, dock)

            # 根据是否浮动进行不同处理
            if isFloat:
                if size:
                    w = size.get("width", 600)
                    h = size.get("height", 400)
                    dock.resize(w, h)
                    # browser通常会自动跟随dock大小，这行可能不是必须的，但保留也没事
                    if dock.browser:
                        dock.browser.resize(w, h)

                # 保持浮动窗口置顶 (可选)
                # dock.setWindowFlags(dock.windowFlags() | Qt.WindowType.WindowStaysOnTopHint)

                if pos:
                    dock.move(pos)
                dock.show()
            else:
                if self.main_window:
                    self.main_window.addDockWidget(dock_area, dock)
                    dock.show()

            logger.info(f"[CentralManager] Dock 创建成功: {route_name}")
            return dock

        except Exception as e:
            logger.exception(
                f"[CentralManager] 创建 Dock 失败: {route_name}, 错误: {e}"
            )
            # 如果创建过程中出错，且 browser 已经 new 出来了，要销毁它防止内存泄漏
            if browser is not None:
                browser.deleteLater()
            # 同时也尝试清理可能已经注册的 dock
            if route_name in self.docks:
                del self.docks[route_name]
            return None

    # def create_dock(
    #     self, route_name, route_path, position=None, float_position=None, size=None
    # ):
    #     """创建并注册 Dock"""
    #     if not route_name or not route_path:
    #         logger.error("route_name 和 route_path 不能为空")
    #         return None

    #     # 延迟导入避免循环依赖
    #     from Backend.window_layout.dock_widget import RouteDockWidget

    #     # 如果 Dock 已存在，先删除
    #     if self.docks.get(route_name):
    #         self.remove_dock(route_name)
    #         return None

    #     browser = None
    #     try:
    #         browser = QWebEngineView()
    #         browser.is_main_browser = False
    #         dock_area, isFloat, pos = get_dock_area(
    #             position or "left", float_position or "top_left", size
    #         )

    #         # 创建 Dock
    #         dock = RouteDockWidget(
    #             browser, route_name, route_path, self, self.main_window, isFloat
    #         )

    #         # 注册到管理器
    #         self.register_dock(route_name, dock)

    #         # 根据是否浮动进行不同处理
    #         if isFloat:
    #             if size:
    #                 dock.resize(size.get("width", 600), size.get("height", 400))
    #                 dock.browser.resize(size.get("width", 600), size.get("height", 400))
    #             dock.setWindowFlags(
    #                 dock.windowFlags() | Qt.WindowType.WindowStaysOnTopHint
    #             )
    #             if pos:
    #                 dock.move(pos)
    #             dock.show()
    #         else:
    #             if self.main_window:
    #                 self.main_window.addDockWidget(dock_area, dock)

    #         logger.info(f"[CentralManager] 创建 Dock: {route_name}")
    #         return dock

    #     except Exception as e:
    #         logger.exception(f"[CentralManager] 创建 Dock 失败: {route_name}, 错误: {e}")
    #         if browser is not None:
    #             browser.deleteLater()
    #         return None

    def remove_dock(self, route_name):
        # 1. 打印调用栈，揪出幕后黑手！
        logger.warning(f"🚨 [CSI监控] 正在尝试删除 Dock: {route_name}")
        logger.warning("".join(traceback.format_stack()))

        if route_name not in self.docks:
            logger.warning(f"⚠️ [CSI监控] 删除失败，字典里没这个 Dock: {route_name}")
            return

        logger.info(f"[CentralManager] 删除 Dock: {route_name}")
        dock = self.docks[route_name]
        del self.docks[route_name]

        try:
            dock.close()
        except Exception as e:
            logger.error(f"关闭 Dock 失败: {e}")

        # dock = self.docks.get(route_name)
        # if not dock:
        #     logger.warning(f"[CentralManager] Dock 不存在: {route_name}")
        #     return False

        # try:
        #     # 延迟导入避免循环依赖
        #     from Backend.window_layout.dock_widget import DockCleanupWidget  # noqa

        #     # 从主窗口移除
        #     if self.main_window:
        #         self.main_window.removeDockWidget(dock)

        #     # 获取 browser widget
        #     browser = dock.widget() if hasattr(dock, 'widget') else None

        #     # 创建清理器并保存引用
        #     cleanup = DockCleanupWidget(browser, route_name, self)
        #     self._cleanup_widgets.append(cleanup)

        #     # 200ms 后清理引用（足够完成3步清理）
        #     QTimer.singleShot(200, lambda: self._cleanup_widgets.remove(cleanup) if cleanup in self._cleanup_widgets else None)

        #     logger.info(f"[CentralManager] 删除 Dock: {route_name}")
        #     return True

        # except Exception as e:
        #     logger.exception(f"[CentralManager] 删除 Dock 失败: {route_name}")
        #     return False

    def register_dock(self, route_name, dock):
        """注册 Dock 到管理器"""
        self.docks[route_name] = dock

    def delete_dock(self, route_name):
        """从管理器删除 Dock 引用"""
        if route_name in self.docks:
            del self.docks[route_name]

    def send_json_to_dock(self, route_name, json_data):
        """发送 JSON 数据到指定 Dock"""
        if route_name in self.docks:
            self.docks[route_name].send_message_to_dock(json_data)
        else:
            logger.warning(f"未找到路由 {route_name} 对应的 DockWidget")
