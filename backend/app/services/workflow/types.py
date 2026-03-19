"""
Workflow state machine enums.
"""

from enum import Enum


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
    WORKFLOW_STARTED = "workflow_started"
    STAGE_STARTED = "stage_started"
    STAGE_COMPLETED = "stage_completed"
    STAGE_FAILED = "stage_failed"
    RETRY_TRIGGERED = "retry_triggered"
    USER_INTERVENTION_REQUIRED = "user_intervention_required"
    WORKFLOW_COMPLETED = "workflow_completed"

