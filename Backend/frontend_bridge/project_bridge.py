from __future__ import annotations
import json
from PySide6.QtCore import QObject, Slot

from Backend.utils import ProjectApplicationService, get_project_service
from Backend.utils import FileHandler


# 文件类型配置表
_FILE_TYPE_CONFIG = {
    "model": ("选择模型文件", "3D模型文件 (*.obj *.fbx *.3ds *.dae *.usd *.usda *.usdz)"),
    "multimedia": ("选择多媒体文件", "多媒体文件 (*.mp4 *.avi *.mov *.mp3 *.wav)"),
    "scene": ("选择场景文件", "场景文件 (*.json)"),
}


class ProjectService(QObject):
    """项目服务 - 纯 Promise 模式，所有操作通过返回值传递结果"""

    def __init__(self, scene_service=None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.project_service: ProjectApplicationService = get_project_service()
        self.file_handler = FileHandler()

    def _import_asset(self, scene_name: str, file_type: str) -> str | None:
        """通用资源导入方法"""
        config = _FILE_TYPE_CONFIG.get(file_type)
        if not config:
            raise ValueError(f"不支持的文件类型: {file_type}")
        
        title, filter_str = config
        
        # 只有场景文件需要读取内容，其他类型（模型/多媒体）通常是二进制文件，只需路径
        read_content = (file_type == "scene")
        content, file_path = self.file_handler.open_file(title, filter_str, read_content=read_content)
        
        if not file_path:
            return None
        
        # 场景文件需要解析内容
        if file_type == "scene":
            if not content:
                return None
            payload = self.project_service.import_scene_file(scene_name, content)
        else:
            # model 和 multimedia 都使用 import_model
            payload = self.project_service.import_model(scene_name, file_path)
        
        return json.loads(payload) if isinstance(payload, str) else payload

    @Slot(str, str, result=str)
    def open_file_dialog(self, scene_name: str, file_type: str = "model") -> str:
        try:
            data = self._import_asset(scene_name, file_type)
            if data is None:
                return json.dumps({"status": "canceled"})
            return json.dumps({"status": "success", **data})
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
