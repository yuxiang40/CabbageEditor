"""AI package for the CabbageEditor backend.

Modules should be imported explicitly (e.g. `from Backend.artificial_intelligence import agent`)
to avoid circular-import side effects during startup.
"""

# 在模块加载时检测并应用提示词覆盖
from pathlib import Path

_PROMPTS_DIR = Path(__file__).parent.parent.parent / "InnerAgentWorkflow" / "prompts"

if _PROMPTS_DIR.exists():
    try:
        import sys
        # 确保 InnerAgentWorkflow 在 sys.path 中
        _inner_workflow_path = str(_PROMPTS_DIR.parent.parent)
        if _inner_workflow_path not in sys.path:
            sys.path.insert(0, _inner_workflow_path)
        
        from InnerAgentWorkflow.prompts import apply_overrides
        apply_overrides()
    except Exception as e:
        print(f"⚠ 提示词覆盖失败,使用默认值: {e}")

__all__ = ["agent", "config", "models", "tools", "service"]
