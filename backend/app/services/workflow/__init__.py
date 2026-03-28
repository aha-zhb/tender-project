"""
Workflow orchestration package for bid-generation agent.
"""

from .types import WorkflowStage, WorkflowEventType, WorkflowStatus, WorkflowLifecycleState
from .artifacts import (
    ArtifactMeta,
    ParseStageArtifact,
    FrameworkStageArtifact,
    SlotMaterialStageArtifact,
    FillStageArtifact,
    FormatStageArtifact,
    QualityStageArtifact,
)
from .evaluators import (
    evaluate_parse_stage,
    evaluate_framework_stage,
    evaluate_slot_material_stage,
    evaluate_fill_stage,
    evaluate_format_stage,
    evaluate_quality_stage,
)
from .engine import WorkflowEngine, WorkflowEvent
from .orchestrator import BidWorkflowOrchestrator

__all__ = [
    "WorkflowStage",
    "WorkflowEventType",
    "WorkflowStatus",
    "WorkflowLifecycleState",
    "ArtifactMeta",
    "ParseStageArtifact",
    "FrameworkStageArtifact",
    "SlotMaterialStageArtifact",
    "FillStageArtifact",
    "FormatStageArtifact",
    "QualityStageArtifact",
    "evaluate_parse_stage",
    "evaluate_framework_stage",
    "evaluate_slot_material_stage",
    "evaluate_fill_stage",
    "evaluate_format_stage",
    "evaluate_quality_stage",
    "WorkflowEngine",
    "WorkflowEvent",
    "BidWorkflowOrchestrator",
]
