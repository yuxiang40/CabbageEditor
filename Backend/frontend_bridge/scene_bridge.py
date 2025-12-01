from __future__ import annotations
import json
from PySide6.QtCore import QObject, Slot

from Backend.utils import SceneApplicationService, get_scene_service
from config.constants import DEFAULT_SCENE_NAME


class SceneService(QObject):
    """场景服务 - 纯 Promise 模式，所有操作通过返回值传递结果"""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.scene_service: SceneApplicationService = get_scene_service()

    @Slot(str, str, result=str)
    def create_actor(self, scene_name: str, obj_path: str) -> str:
        try:
            payload = self.scene_service.add_actor(scene_name, obj_path)
            return json.dumps({"status": "success", **payload})
        except Exception as exc:
            return json.dumps({"status": "error", "message": str(exc)})

    @Slot(str, result=str)
    def create_scene(self, data: str) -> str:
        try:
            scene_name = json.loads(data).get("sceneName")
            if not scene_name:
                raise ValueError("sceneName is required")
            self.scene_service.create_scene(scene_name)
            return json.dumps({"status": "success", "sceneName": scene_name})
        except Exception as exc:
            return json.dumps({"status": "error", "message": str(exc)})

    @Slot(str, str, result=str)
    def remove_actor(self, scene_name: str, actor_name: str) -> str:
        try:
            self.scene_service.remove_actor(scene_name, actor_name)
            return json.dumps({"status": "success", "scene": scene_name, "actor": actor_name})
        except Exception as exc:
            return json.dumps({"status": "error", "message": str(exc)})

    @Slot(str, result=str)
    def actor_operation(self, data: str) -> str:
        try:
            actor_data = json.loads(data)
            payload = self.scene_service.apply_transform(
                actor_data.get("sceneName", DEFAULT_SCENE_NAME),
                actor_data.get("actorName"),
                actor_data.get("Operation"),
                [
                    float(actor_data.get("x", 0.0)),
                    float(actor_data.get("y", 0.0)),
                    float(actor_data.get("z", 0.0)),
                ],
            )
            return json.dumps({"status": "success", "data": payload})
        except Exception as exc:
            return json.dumps({"status": "error", "message": str(exc)})

    @Slot(str, result=str)
    def camera_move(self, data: str) -> str:
        try:
            move_data = json.loads(data)
            self.scene_service.set_camera(
                move_data.get("sceneName", DEFAULT_SCENE_NAME),
                position=move_data.get("position", [0.0, 5.0, 10.0]),
                forward=move_data.get("forward", [0.0, 1.5, 0.0]),
                up=move_data.get("up", [0.0, -1.0, 0.0]),
                fov=float(move_data.get("fov", 45.0)),
            )
            return json.dumps({"status": "success"})
        except Exception as exc:
            return json.dumps({"status": "error", "message": str(exc)})

    @Slot(str, result=str)
    def sun_direction(self, data: str) -> str:
        try:
            sun_data = json.loads(data)
            self.scene_service.set_sun(
                sun_data.get("sceneName", DEFAULT_SCENE_NAME),
                [
                    float(sun_data.get("px", 1.0)),
                    float(sun_data.get("py", 1.0)),
                    float(sun_data.get("pz", 1.0)),
                ],
            )
            return json.dumps({"status": "success"})
        except Exception as exc:
            return json.dumps({"status": "error", "message": str(exc)})
