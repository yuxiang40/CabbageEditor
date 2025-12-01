from __future__ import annotations
import os
import json
import base64
import mimetypes
from pathlib import Path
from PySide6.QtCore import QObject, Signal, Slot
from PySide6.QtWidgets import QApplication


class AppService(QObject):
    # 统一命名信号
    route_creation_requested = Signal(str, str, str, str, object)
    route_removal_requested = Signal(str)
    dock_message_send_requested = Signal(str, str)
    main_command_execution_requested = Signal(str, str)

    @Slot(str, str, str, str, str)
    def add_dock_widget(self, routename: str, routepath: str, position: str = "left", floatposition: str = "None",
                        size: str | None = None) -> None:
        try:
            size_obj = json.loads(size) if isinstance(size, str) and size else None
        except json.JSONDecodeError:
            size_obj = None
        self.route_creation_requested.emit(routename, routepath, position, floatposition, size_obj)

    # Provide a convenience alias method name
    add_dock = add_dock_widget

    @Slot(str)
    def remove_dock_widget(self, routename: str) -> None:
        self.route_removal_requested.emit(routename)

    # alias
    remove_dock = remove_dock_widget

    @Slot(str, str)
    def send_message_to_dock(self, routename: str, json_data: str) -> None:
        self.dock_message_send_requested.emit(routename, json_data)

    @Slot(str, str)
    def send_command_to_main(self, command_name: str, command_data: str) -> None:
        self.main_command_execution_requested.emit(command_name, command_data)

    @Slot()
    def close_process(self) -> None:
        QApplication.quit()
        os._exit(0)

    @Slot(str, str)
    def send_message_to_main(self, command_name: str, command_data: str) -> None:
        self.main_command_execution_requested.emit(command_name, command_data)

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
