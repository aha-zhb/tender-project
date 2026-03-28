"""
Workflow state machine enums.
"""

from enum import Enum


class WorkflowLifecycleState(str, Enum):
    DRAFT = "draft"
    DOCUMENT_UPLOADED = "document_uploaded"
    PARSE_RUNNING = "parse_running"
    PARSE_COMPLETED = "parse_completed"
    FRAMEWORK_RUNNING = "framework_running"
    FRAMEWORK_COMPLETED = "framework_completed"
    SLOT_MATERIAL_RUNNING = "slot_material_running"
    SLOT_MATERIAL_COMPLETED = "slot_material_completed"
    WAITING_USER_MATERIALS = "waiting_user_materials"
    FILL_RUNNING = "fill_running"
    FILL_COMPLETED = "fill_completed"
    FORMAT_RUNNING = "format_running"
    QUALITY_RUNNING = "quality_running"
    COMPLETED = "completed"
    FAILED = "failed"
    NEED_USER_INPUT = "need_user_input"
    RETRY_PENDING = "retry_pending"


class WorkflowStage(str, Enum):
    PARSE = "parse_tender"
    BUILD_FRAMEWORK = "build_framework"
    BUILD_SLOTS_MATERIALS = "build_slots_materials"
    WAIT_USER_MATERIALS = "wait_user_materials"
    FILL_SLOTS = "fill_slots"
    FORMAT_ENFORCE = "format_enforce"
    QUALITY_CHECK = "quality_check"
    EXPORT = "export"


class WorkflowStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class WorkflowEventType(str, Enum):
    ANALYSIS_STARTED = "analysis_started"
    WORKFLOW_STARTED = "workflow_started"
    STAGE_STARTED = "stage_started"
    STAGE_COMPLETED = "stage_completed"
    STAGE_FAILED = "stage_failed"
    SKILL_FALLBACK_USED = "skill_fallback_used"
    USER_MATERIAL_UPLOADED = "user_material_uploaded"
    RETRY_TRIGGERED = "retry_triggered"
    USER_INTERVENTION_REQUIRED = "user_intervention_required"
    WORKFLOW_COMPLETED = "workflow_completed"
