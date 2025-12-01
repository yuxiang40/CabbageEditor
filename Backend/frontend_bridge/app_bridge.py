from __future__ import annotations
import os
import json
import base64
import logging
import mimetypes
from pathlib import Path
from PySide6.QtCore import QObject, Signal, Slot
from PySide6.QtWidgets import QApplication
import weakref

logger = logging.getLogger(__name__)


class AppService(QObject):
    # 统一命名信号
    route_creation_requested = Signal(str, str, str, str, object)
    route_removal_requested = Signal(str)
    dock_message_send_requested = Signal(str, str)
    main_command_execution_requested = Signal(str, str)

    @Slot(str, str, str, str, str, result=str)
    def add_dock_widget(self, routename: str, routepath: str, position: str = "left", floatposition: str = "None",
                        size: str | None = None) -> str:
        try:
            size_obj = json.loads(size) if isinstance(size, str) and size else None
        except json.JSONDecodeError:
            size_obj = None
        self.route_creation_requested.emit(routename, routepath, position, floatposition, size_obj)
        return json.dumps({"status": "success", "action": "add_dock_widget", "routename": routename})

    # Provide a convenience alias method name
    add_dock = add_dock_widget

    @Slot(str, result=str)
    def remove_dock_widget(self, routename: str) -> str:
        self.route_removal_requested.emit(routename)
        return json.dumps({"status": "success", "action": "remove_dock_widget", "routename": routename})

    # alias
    remove_dock = remove_dock_widget

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        # 弱引用字典：routename -> QObject
        self._listeners = weakref.WeakValueDictionary()

    @Slot(str, str, result=str)
    def send_message_to_dock(self, routename: str, json_data: str) -> str:
        """优先使用定向 listener 调用，若找不到 listener 再广播旧信号以兼容老前端。"""
        try:
            listener = self._listeners.get(routename)
            if listener is not None:
                # 如果 listener 有 receive_message 方法，直接调用以避免广播
                try:
                    func = getattr(listener, 'receive_message', None)
                    if callable(func):
                        func(json_data)
                        return json.dumps({"status": "success", "routename": routename, "delivered": True})
                except Exception:
                    logger.debug("receive_message call failed for %s", routename, exc_info=True)

            # 回退到广播模式（向后兼容）
            self.dock_message_send_requested.emit(routename, json_data)
            return json.dumps({"status": "success", "action": "send_message_to_dock", "delivered": False})
        except Exception as e:
            return json.dumps({"status": "error", "message": str(e)})

    def register_listener(self, routename: str, listener: QObject) -> None:
        """在后端为某个 routename 注册 Python 端 listener（通常由 RouteDockWidget 调用）。"""
        try:
            if routename:
                # WeakValueDictionary 只接受 objects as values — 存储弱引用
                self._listeners[routename] = listener
        except Exception:
            logger.debug("register_listener failed for %s", routename, exc_info=True)

    def unregister_listener(self, routename: str) -> None:
        try:
            if routename in self._listeners:
                del self._listeners[routename]
        except Exception:
            logger.debug("unregister_listener failed for %s", routename, exc_info=True)

    @Slot(str, str, result=str)
    def send_command_to_main(self, command_name: str, command_data: str) -> str:
        self.main_command_execution_requested.emit(command_name, command_data)
        return json.dumps({"status": "success", "action": "send_command_to_main"})

    @Slot()
    def close_process(self) -> None:
        QApplication.quit()
        os._exit(0)

    @Slot(str, str, result=str)
    def send_message_to_main(self, command_name: str, command_data: str) -> str:
        self.main_command_execution_requested.emit(command_name, command_data)
        return json.dumps({"status": "success", "action": "send_message_to_main"})

    # alias for clarity
    send_command = send_message_to_main
    send_message = send_message_to_main

    @Slot(str, result=str)
    def read_local_file_as_base64(self, file_url: str) -> str:
        """
        读取本地文件并返回 data URL (base64编码)
        
        参数:
            file_url: file:// 格式的本地文件URL
        
        返回:
            data URL 格式的字符串，例如 'data:video/mp4;base64,...'
            如果出错返回空字符串
        """
        try:
            # 移除 file:// 前缀
            if file_url.startswith('file://'):
                file_path = file_url[7:]
            else:
                file_path = file_url
            
            # 检查文件是否存在
            path = Path(file_path)
            if not path.exists() or not path.is_file():
                print(f"文件不存在: {file_path}")
                return ""
            
            # 读取文件内容
            with open(path, 'rb') as f:
                file_data = f.read()
            
            # 获取MIME类型
            mime_type, _ = mimetypes.guess_type(str(path))
            if not mime_type:
                # 根据扩展名推断
                ext = path.suffix.lower()
                if ext in ['.mp4', '.webm', '.ogg']:
                    mime_type = f'video/{ext[1:]}'
                elif ext in ['.mp3', '.wav', '.m4a']:
                    mime_type = f'audio/{ext[1:]}'
                else:
                    mime_type = 'application/octet-stream'
            
            # 编码为base64
            base64_data = base64.b64encode(file_data).decode('utf-8')
            
            # 返回data URL
            return f"data:{mime_type};base64,{base64_data}"
        
        except Exception as e:
            print(f"读取文件失败: {e}")
            return ""
