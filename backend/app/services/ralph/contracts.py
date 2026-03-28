"""
Contracts for Ralph-style completion verification.
"""

from __future__ import annotations

from typing import Any, Optional

from pydantic import BaseModel, Field


class RalphNextAction(BaseModel):
    action_type: str = Field(..., description="动作类型")
    description: str = Field(..., description="动作说明")
    payload: dict[str, Any] = Field(default_factory=dict, description="动作负载")


class RalphCompletionDecision(BaseModel):
    complete: bool = Field(..., description="是否完成")
    reason: str = Field(default="", description="完成/未完成原因")
    score: float = Field(default=0.0, description="验收得分")
    blocking_items: list[str] = Field(default_factory=list, description="阻塞项")
    next_actions: list[RalphNextAction] = Field(default_factory=list, description="建议下一步动作")
    metadata: dict[str, Any] = Field(default_factory=dict, description="附加元数据")


class RalphLoopAttempt(BaseModel):
    iteration: int
    complete: bool
    reason: str = ""
    score: float = 0.0
    blocking_items: list[str] = Field(default_factory=list)
    next_actions: list[dict[str, Any]] = Field(default_factory=list)
    artifact_summary: dict[str, Any] = Field(default_factory=dict)


class RalphLoopTrace(BaseModel):
    stage_name: str
    iterations: int = 0
    max_iterations: int = 1
    completed: bool = False
    stopped_by: str = "unknown"
    last_reason: str = ""
    attempts: list[RalphLoopAttempt] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


VerifierFn = Any
StageHandlerFn = Any
