"""Blockly 脚本执行器（带文件监听和缓存）。"""
import importlib.util
import os
import logging
from pathlib import Path
from typing import Optional, TYPE_CHECKING

from PySide6.QtCore import QObject, QFileSystemWatcher, Signal, Slot

if TYPE_CHECKING:
    from PySide6.QtCore import QCoreApplication

logger = logging.getLogger(__name__)

# 脚本文件名
SCRIPT_NAME = "runScript.py"


class ScriptRunner(QObject):
    """
    管理 runScript.py 的加载和执行。
    
    优化点：
    1. 使用 QFileSystemWatcher 监听文件和目录变化
    2. 监听目录以检测新文件创建
    3. 缓存模块规格，只在文件变化时重新加载
    4. 继承 QObject 以支持 Qt 信号槽机制
    """

    # 信号：脚本执行完成
    script_executed = Signal(bool)  # 参数：是否成功
    # 信号：检测到脚本文件变化
    script_changed = Signal(str)  # 参数：文件路径

    def __init__(self, app: "QCoreApplication", parent: Optional[QObject] = None):
        super().__init__(parent)
        self.app = app
        
        # 模块缓存
        self._cached_spec = None
        self._cached_mtime: float = 0.0
        self._script_path: Optional[Path] = None
        self._script_dir: Optional[Path] = None
        
        # 文件监听器
        self._watcher = QFileSystemWatcher(self)
        self._watcher.fileChanged.connect(self._on_file_changed)
        self._watcher.directoryChanged.connect(self._on_directory_changed)
        
        # 初始化时尝试定位脚本目录
        self._locate_script_directory()

    def _locate_script_directory(self) -> None:
        """定位脚本目录并添加监听。"""
        # 脚本目录通常是 Backend/ 目录
        backend_dir = Path(__file__).parent.parent.parent  # Backend/
        self._script_dir = backend_dir
        
        # 监听目录（检测新文件创建）
        dir_str = str(self._script_dir)
        if dir_str not in self._watcher.directories():
            self._watcher.addPath(dir_str)
            logger.debug(f"开始监听脚本目录: {dir_str}")
        
        # 尝试定位现有脚本
        self._locate_script()

    def _locate_script(self) -> bool:
        """定位 runScript.py 文件并添加监听。"""
        spec = importlib.util.find_spec("runScript")
        if spec is None or spec.origin is None:
            # 尝试直接查找文件
            if self._script_dir:
                script_path = self._script_dir / SCRIPT_NAME
                if script_path.exists():
                    self._script_path = script_path
                    self._add_file_watch(script_path)
                    return True
            self._script_path = None
            return False
        
        self._script_path = Path(spec.origin)
        self._add_file_watch(self._script_path)
        return True

    def _add_file_watch(self, path: Path) -> None:
        """添加文件监听。"""
        path_str = str(path)
        if path_str not in self._watcher.files():
            self._watcher.addPath(path_str)
            logger.debug(f"开始监听脚本文件: {path_str}")

    @Slot(str)
    def _on_directory_changed(self, path: str) -> None:
        """目录变化回调 - 检测新文件创建。"""
        logger.info(f"[ScriptRunner] 目录变化: {path}")
        
        if self._script_dir is None:
            return
        
        script_path = self._script_dir / SCRIPT_NAME
        
        # 检查脚本文件是否被创建
        if script_path.exists():
            # 添加文件监听
            self._add_file_watch(script_path)
            
            # 检查是否是新文件或已修改
            try:
                current_mtime = script_path.stat().st_mtime
                if current_mtime > self._cached_mtime:
                    logger.info(f"[ScriptRunner] 检测到新/修改脚本: {script_path}")
                    self._script_path = script_path
                    self._cached_mtime = 0.0  # 强制执行
                    self.load_and_run()
                    self.script_changed.emit(str(script_path))
            except OSError as e:
                logger.error(f"[ScriptRunner] 读取脚本状态失败: {e}")

    @Slot(str)
    def _on_file_changed(self, path: str) -> None:
        """文件变化回调 - 立即执行脚本。"""
        logger.info(f"[ScriptRunner] 文件变化: {path}")
        
        # 重新添加监听（某些系统上文件修改后需要重新添加）
        if path not in self._watcher.files():
            if os.path.exists(path):
                self._watcher.addPath(path)
        
        # 清除缓存
        self._cached_spec = None
        self._cached_mtime = 0.0
        
        # 立即执行脚本（不等待 Timer）
        self.load_and_run()
        
        # 发出信号
        self.script_changed.emit(path)

    def _is_script_modified(self) -> bool:
        """检查脚本是否被修改（基于 mtime）。"""
        if self._script_path is None:
            # 尝试查找脚本
            if self._script_dir:
                script_path = self._script_dir / SCRIPT_NAME
                if script_path.exists():
                    self._script_path = script_path
                    return True
            return False
        
        if not self._script_path.exists():
            return False
        
        try:
            current_mtime = self._script_path.stat().st_mtime
            return current_mtime > self._cached_mtime
        except OSError:
            return False

    def check_and_run(self) -> bool:
        """
        检查是否有待执行的脚本，如果有则执行。
        
        此方法作为后备机制被 QTimer 定期调用，
        主要用于处理目录监听可能遗漏的情况。
        
        Returns:
            bool: 执行了脚本返回 True，否则返回 False
        """
        # 检查脚本是否被修改或新创建
        if not self._is_script_modified():
            return False
        
        return self.load_and_run()

    def load_and_run(self) -> bool:
        """
        加载并执行 runScript.py。

        Returns:
            bool: 成功返回 True，无脚本或失败返回 False
        """
        import time
        start_time = time.perf_counter()
        
        # 重新定位脚本（确保 spec 最新）
        spec = importlib.util.find_spec("runScript")
        if spec is None:
            logger.debug("runScript 模块未找到")
            return False

        try:
            # 更新缓存
            if spec.origin:
                self._script_path = Path(spec.origin)
                self._cached_mtime = self._script_path.stat().st_mtime
            
            load_time = time.perf_counter()
            logger.info(f"[ScriptRunner] 开始执行脚本 (定位耗时: {(load_time - start_time)*1000:.1f}ms)")
            
            # 加载并执行模块
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            module.run()
            
            elapsed = (time.perf_counter() - start_time) * 1000
            logger.info(f"[ScriptRunner] 脚本执行完成 (总耗时: {elapsed:.1f}ms)")
            self.script_executed.emit(True)
            return True
            
        except Exception as e:
            elapsed = (time.perf_counter() - start_time) * 1000
            logger.error(f"[ScriptRunner] 脚本执行失败 ({elapsed:.1f}ms): {e}")
            print(f"✗ runScript.run 执行失败: {e}")
            self.script_executed.emit(False)
            return False

    def start_watching(self) -> None:
        """开始监听脚本目录和文件。"""
        self._locate_script_directory()

    def stop_watching(self) -> None:
        """停止监听所有文件和目录。"""
        files = self._watcher.files()
        if files:
            self._watcher.removePaths(files)
        dirs = self._watcher.directories()
        if dirs:
            self._watcher.removePaths(dirs)
        logger.debug("已停止监听所有脚本文件和目录")

    def cleanup(self) -> None:
        """清理资源。"""
        self.stop_watching()
        self._cached_spec = None
        self._cached_mtime = 0.0
        self._script_path = None
        self._script_dir = None
