"""
State-machine + event-driven workflow engine.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any, Dict, Callable, Awaitable, List, Optional
from pydantic import BaseModel, Field

from .types import WorkflowStage, WorkflowStatus, WorkflowEventType


class WorkflowEvent(BaseModel):
    event_type: WorkflowEventType
    stage: Optional[WorkflowStage] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    payload: Dict[str, Any] = Field(default_factory=dict)


class WorkflowEngine:
    """
    Lightweight workflow runtime:
    - explicit stages
    - event emission
    - retry-aware step execution
    """

    def __init__(self, project_id: str):
        self.project_id = project_id
        self.status = WorkflowStatus.PENDING
        self.current_stage: Optional[WorkflowStage] = None
        self.events: List[WorkflowEvent] = []

        self.allowed_transitions: Dict[WorkflowStage, List[WorkflowStage]] = {
            WorkflowStage.PARSE: [WorkflowStage.BUILD_FRAMEWORK],
            WorkflowStage.BUILD_FRAMEWORK: [WorkflowStage.BUILD_SLOTS_MATERIALS],
            WorkflowStage.BUILD_SLOTS_MATERIALS: [WorkflowStage.WAIT_USER_MATERIALS, WorkflowStage.FILL_SLOTS],
            WorkflowStage.WAIT_USER_MATERIALS: [WorkflowStage.FILL_SLOTS],
            WorkflowStage.FILL_SLOTS: [WorkflowStage.FORMAT_ENFORCE],
            WorkflowStage.FORMAT_ENFORCE: [WorkflowStage.QUALITY_CHECK],
            WorkflowStage.QUALITY_CHECK: [WorkflowStage.EXPORT, WorkflowStage.FILL_SLOTS],
            WorkflowStage.EXPORT: [],
        }

    def emit(self, event_type: WorkflowEventType, stage: Optional[WorkflowStage] = None, **payload: Any) -> None:
        self.events.append(
            WorkflowEvent(
                event_type=event_type,
                stage=stage,
                payload=payload,
            )
        )

    def start(self) -> None:
        self.status = WorkflowStatus.RUNNING
        self.emit(WorkflowEventType.WORKFLOW_STARTED, project_id=self.project_id)

    def complete(self) -> None:
        self.status = WorkflowStatus.COMPLETED
        self.emit(WorkflowEventType.WORKFLOW_COMPLETED, project_id=self.project_id)

    def fail(self, stage: Optional[WorkflowStage], error_message: str) -> None:
        self.status = WorkflowStatus.FAILED
        self.emit(
            WorkflowEventType.STAGE_FAILED,
            stage=stage,
            error_message=error_message,
            project_id=self.project_id,
        )

    def can_transition(self, from_stage: WorkflowStage, to_stage: WorkflowStage) -> bool:
        return to_stage in self.allowed_transitions.get(from_stage, [])

    async def run_stage(
        self,
        stage: WorkflowStage,
        handler: Callable[[], Awaitable[dict]],
        max_retries: int = 1,
    ) -> dict:
        self.current_stage = stage
        self.emit(WorkflowEventType.STAGE_STARTED, stage=stage, retries=max_retries)
        attempt = 0
        last_error: Optional[Exception] = None

        while attempt <= max_retries:
            try:
                result = await handler()
                self.emit(WorkflowEventType.STAGE_COMPLETED, stage=stage, attempt=attempt + 1)
                return result
            except Exception as exc:  # noqa: BLE001
                last_error = exc
                if attempt < max_retries:
                    self.emit(
                        WorkflowEventType.RETRY_TRIGGERED,
                        stage=stage,
                        attempt=attempt + 1,
                        error_message=str(exc),
                    )
                    await asyncio.sleep(0.2 * (attempt + 1))
                attempt += 1

        assert last_error is not None
        self.fail(stage, str(last_error))
        raise last_error

