"""AI package for the CabbageEditor backend.

Modules should be imported explicitly (e.g. `from Backend.artificial_intelligence import agent`)
to avoid circular-import side effects during startup.

提示词覆盖逻辑集中在 warmup 模块，导入时自动应用（幂等）。
"""

from Backend.artificial_intelligence.service.warmup import warmup_prompts

warmup_prompts()  # 幂等，多次调用无害

__all__ = ["agent", "config", "models", "tools", "service"]
