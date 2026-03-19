"""
Master workflow orchestrator.
"""

from __future__ import annotations

from typing import Any, Awaitable, Callable, Dict

from .engine import WorkflowEngine
from .types import WorkflowStage, WorkflowEventType, WorkflowStatus
from .artifacts import (
    ParseStageArtifact,
    FrameworkStageArtifact,
    SlotMaterialStageArtifact,
    FillStageArtifact,
)


class BidWorkflowOrchestrator:
    """
    Master orchestrator:
    - exposes stage contracts
    - emits workflow events
    - supports retry and future human-in-the-loop hooks
    """

    def __init__(self, project_id: str):
        self.engine = WorkflowEngine(project_id=project_id)

    async def run_parse_stage(
        self,
        stage_handler: Callable[[], Awaitable[Dict[str, Any]]],
    ) -> ParseStageArtifact:
        if self.engine.status == WorkflowStatus.PENDING:
            self.engine.start()
        raw = await self.engine.run_stage(WorkflowStage.PARSE, stage_handler, max_retries=1)
        return ParseStageArtifact.model_validate(raw)

    async def run_framework_stage(
        self,
        stage_handler: Callable[[], Awaitable[Dict[str, Any]]],
    ) -> FrameworkStageArtifact:
        raw = await self.engine.run_stage(WorkflowStage.BUILD_FRAMEWORK, stage_handler, max_retries=1)
        return FrameworkStageArtifact.model_validate(raw)

    async def run_slot_material_stage(
        self,
        stage_handler: Callable[[], Awaitable[Dict[str, Any]]],
    ) -> SlotMaterialStageArtifact:
        raw = await self.engine.run_stage(WorkflowStage.BUILD_SLOTS_MATERIALS, stage_handler, max_retries=1)
        return SlotMaterialStageArtifact.model_validate(raw)

    async def wait_user_materials(self, reason: str = "missing_required_materials") -> None:
        self.engine.emit(
            WorkflowEventType.USER_INTERVENTION_REQUIRED,
            stage=WorkflowStage.WAIT_USER_MATERIALS,
            reason=reason,
        )

    async def run_fill_stage(
        self,
        stage_handler: Callable[[], Awaitable[Dict[str, Any]]],
    ) -> FillStageArtifact:
        raw = await self.engine.run_stage(WorkflowStage.FILL_SLOTS, stage_handler, max_retries=2)
        return FillStageArtifact.model_validate(raw)

    def complete(self) -> None:
        self.engine.complete()

    def get_trace(self) -> dict:
        return {
            "status": self.engine.status.value,
            "current_stage": self.engine.current_stage.value if self.engine.current_stage else None,
            "events": [evt.model_dump(mode="json") for evt in self.engine.events],
        }
