import logging

from PySide6.QtWebEngineWidgets import QWebEngineView
from PySide6.QtCore import Qt, QPoint, QObject, Slot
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


class CentralManager(QObject):
    def __init__(self, main_window=None):
        super().__init__()
        self.docks = {}
        self.main_window = main_window

    def set_main_window(self, main_window):
        """设置主窗口引用"""
        self.main_window = main_window

    @Slot(str, str, str, str, object)
    def create_dock(
        self, route_name, route_path, position=None, float_position=None, size=None
    ):
        """创建并注册 Dock (复用模式)"""
        if not route_name or not route_path:
            logger.error("route_name 和 route_path 不能为空")
            return None

        from Backend.window_layout.dock_widget import RouteDockWidget

        # 检查是否已存在，如果存在则激活并返回
        if route_name in self.docks:
            logger.info(f"[CentralManager] Dock {route_name} 已存在，正在激活...")
            existing_dock = self.docks[route_name]
            if existing_dock.isHidden():
                existing_dock.show()
            existing_dock.raise_()
            if existing_dock.isFloating():
                existing_dock.activateWindow()
            return existing_dock

        # 创建新 Dock
        browser = None
        try:
            browser = QWebEngineView()
            browser.is_main_browser = False

            dock_area, isFloat, pos = get_dock_area(
                position or "left", float_position or "top_left", size
            )

            dock = RouteDockWidget(
                browser, route_name, route_path, self, self.main_window, isFloat
            )
            self.register_dock(route_name, dock)

            if isFloat:
                if size:
                    w = size.get("width", 600)
                    h = size.get("height", 400)
                    dock.resize(w, h)
                    if dock.browser:
                        dock.browser.resize(w, h)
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
            logger.exception(f"[CentralManager] 创建 Dock 失败: {route_name}, 错误: {e}")
            if browser is not None:
                browser.deleteLater()
            if route_name in self.docks:
                del self.docks[route_name]
            return None

    @Slot(str)
    def remove_dock(self, route_name):
        if route_name not in self.docks:
            logger.debug(f"Dock 不存在或已删除: {route_name}")
            return

        logger.info(f"[CentralManager] 删除 Dock: {route_name}")
        dock = self.docks[route_name]
        del self.docks[route_name]

        try:
            dock.close()
        except Exception as e:
            logger.error(f"关闭 Dock 失败: {e}")

    def register_dock(self, route_name, dock):
        """注册 Dock 到管理器"""
        self.docks[route_name] = dock

    def delete_dock(self, route_name):
        """从管理器删除 Dock 引用"""
        if route_name in self.docks:
            del self.docks[route_name]

    @Slot(str, str)
    def send_json_to_dock(self, route_name, json_data):
        """发送 JSON 数据到指定 Dock"""
        if route_name in self.docks:
            self.docks[route_name].send_message_to_dock(json_data)
        else:
            logger.warning(f"未找到路由 {route_name} 对应的 DockWidget")
