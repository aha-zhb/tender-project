from backend.app.services.workflow.artifacts import (
    ParseStageArtifact,
    FrameworkStageArtifact,
    SlotMaterialStageArtifact,
    FillStageArtifact,
    FormatStageArtifact,
    QualityStageArtifact,
)
from backend.app.services.workflow.types import WorkflowLifecycleState, WorkflowEventType


def test_workflow_lifecycle_states_cover_roadmap_baseline():
    expected = {
        "draft",
        "document_uploaded",
        "parse_running",
        "parse_completed",
        "framework_running",
        "framework_completed",
        "slot_material_running",
        "slot_material_completed",
        "waiting_user_materials",
        "fill_running",
        "fill_completed",
        "format_running",
        "quality_running",
        "completed",
        "failed",
        "need_user_input",
        "retry_pending",
    }
    actual = {state.value for state in WorkflowLifecycleState}
    assert expected <= actual


def test_workflow_event_types_cover_required_events():
    expected = {
        "analysis_started",
        "stage_started",
        "stage_completed",
        "stage_failed",
        "skill_fallback_used",
        "user_material_uploaded",
        "retry_triggered",
    }
    actual = {event.value for event in WorkflowEventType}
    assert expected <= actual


def test_stage_artifacts_expose_meta_contract():
    artifacts = [
        ParseStageArtifact(),
        FrameworkStageArtifact(),
        SlotMaterialStageArtifact(),
        FillStageArtifact(),
        FormatStageArtifact(),
        QualityStageArtifact(),
    ]
    for artifact in artifacts:
        assert artifact.meta.version == "v1"
