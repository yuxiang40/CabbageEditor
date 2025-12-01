import json

from PySide6.QtCore import Qt, QUrl, Slot
from PySide6.QtGui import QColor
from PySide6.QtWebEngineWidgets import QWebEngineView
from Backend.utils.gui.central_manager import CentralManager
from Backend.frontend_bridge import (
    setup_webchannel_for_view,
    teardown_webchannel_for_view,
)


class BrowserWidget(QWebEngineView):

    def __init__(self, Main_Window, url: QUrl):
        super(BrowserWidget, self).__init__(Main_Window)
        self.Main_Window = Main_Window
        self.central_manager = CentralManager(Main_Window)
        self._webchannel_ctx = None
        self.url = QUrl(url) if isinstance(url, str) else url

        self.setMinimumSize(1, 1)
        self.setStyleSheet("background: transparent;")
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.page().setBackgroundColor(QColor(Qt.GlobalColor.transparent))
        self.load(self.url)
        self.setContentsMargins(0, 0, 0, 0)

        self.setup_web_channel()

    def setup_web_channel(self):
        self._webchannel_ctx = setup_webchannel_for_view(
            self,
            self.central_manager,
            shared_services=self.Main_Window.shared_services,
            on_create_route=self.central_manager.create_dock,
            on_remove_route=self.central_manager.remove_dock,
            on_message_to_dock=self.central_manager.send_json_to_dock,
            on_command_to_main=self.handle_command_to_main,
        )

    @Slot(str, str)
    def handle_command_to_main(self, command_name, command_data):
        if command_name == "go_home":
            self.load(self.url)
            return

        if command_name == "close_object_dock":
            try:
                payload = json.loads(command_data) if isinstance(command_data, str) else command_data
                actor_name = payload.get("actorName") if isinstance(payload, dict) else None
                if actor_name:
                    widget_name = f"Object_{actor_name}"
                    self.central_manager.remove_dock(widget_name)
            except Exception:
                pass
            return

    def closeEvent(self, event):
        if getattr(self, "_webchannel_ctx", None):
            teardown_webchannel_for_view(self, self._webchannel_ctx)
            self._webchannel_ctx = None
        super().closeEvent(event)
