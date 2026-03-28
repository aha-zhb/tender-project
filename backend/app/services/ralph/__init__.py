"""
Ralph loop package.
"""

from .contracts import RalphCompletionDecision, RalphLoopTrace, RalphNextAction
from .policies import RalphLoopPolicy
from .runner import StageLoopRunner
from .stage_hooks import (
    verify_parse_completion,
    verify_framework_completion,
    verify_slot_material_completion,
    verify_fill_completion,
    verify_format_completion,
    verify_quality_completion,
)

__all__ = [
    "RalphCompletionDecision",
    "RalphLoopTrace",
    "RalphNextAction",
    "RalphLoopPolicy",
    "StageLoopRunner",
    "verify_parse_completion",
    "verify_framework_completion",
    "verify_slot_material_completion",
    "verify_fill_completion",
    "verify_format_completion",
    "verify_quality_completion",
]
