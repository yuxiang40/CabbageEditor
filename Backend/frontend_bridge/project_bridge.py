from __future__ import annotations
import json
from PySide6.QtCore import QObject, Slot

from Backend.utils import ProjectApplicationService, get_project_service
from Backend.utils import FileHandler


class ProjectService(QObject):
    """项目服务 - 纯 Promise 模式，所有操作通过返回值传递结果"""

    def __init__(self, scene_service=None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.project_service: ProjectApplicationService = get_project_service()
        self.file_handler = FileHandler()

    @Slot(str, str, result=str)
    def open_file_dialog(self, scene_name: str, file_type: str = "model") -> str:
        try:
            if file_type == "model":
                _, file_path = self.file_handler.open_file("选择模型文件", "3D模型文件 (*.obj *.fbx *.dae)")
                if file_path:
                    payload = self.project_service.import_model(scene_name, file_path)
                    data = json.loads(payload) if isinstance(payload, str) else payload
                    return json.dumps({"status": "success", **data})
                    
            elif file_type == "scene":
                content, file_path = self.file_handler.open_file("选择场景文件", "场景文件 (*.json)")
                if file_path and content:
                    payload = self.project_service.import_scene_file(scene_name, content)
                    data = json.loads(payload) if isinstance(payload, str) else payload
                    return json.dumps({"status": "success", **data})
                    
            elif file_type == "multimedia":
                _, file_path = self.file_handler.open_file("选择多媒体文件", "多媒体文件 (*.mp4 *.avi *.mov *.mp3 *.wav)")
                if file_path:
                    payload = self.project_service.import_model(scene_name, file_path)
                    data = json.loads(payload) if isinstance(payload, str) else payload
                    return json.dumps({"status": "success", **data})
                    
            return json.dumps({"status": "canceled"})
        except Exception as exc:
            return json.dumps({"status": "error", "message": str(exc)})

    @Slot(str, result=str)
    def scene_save(self, data: str) -> str:
        try:
            payload = json.loads(data)
            content = json.dumps(payload, indent=2)
            save_path = self.file_handler.save_file(content, "保存场景文件", "场景文件 (*.json)")
            if save_path:
                return json.dumps({"status": "success", "filepath": save_path})
            return json.dumps({"status": "canceled"})
        except Exception as exc:
            return json.dumps({"status": "error", "message": str(exc)})
