"""
Policy controls for Ralph-style looping.
"""

from __future__ import annotations

from pydantic import BaseModel, Field


class RalphLoopPolicy(BaseModel):
    max_iterations: int = Field(default=2, ge=1)
    max_stage_duration_seconds: int = Field(default=180, ge=10)
    stop_on_score: float = Field(default=0.9, ge=0.0, le=1.0)
    allow_incomplete_return: bool = Field(default=True)
    breaker_on_repeated_reason: int = Field(default=2, ge=1)
