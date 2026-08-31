from datetime import datetime, timezone
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class WorkflowState(str, Enum):
    DRAFT = "draft"
    VALIDATING = "validating"
    AWAITING_APPROVAL = "awaiting_approval"
    APPROVED = "approved"
    CREATING = "creating"
    ACTIVE = "active"
    BLOCKED = "blocked"
    REVIEW = "review"
    COMPLETED = "completed"
    FAILED = "failed"
    REJECTED = "rejected"


class WorkflowAction(str, Enum):
    SUBMIT = "submit"
    VALIDATE = "validate"
    APPROVE = "approve"
    REJECT = "reject"
    START_CREATION = "start_creation"
    CREATION_SUCCESS = "creation_success"
    CREATION_FAILED = "creation_failed"
    BLOCK = "block"
    UNBLOCK = "unblock"
    SEND_TO_REVIEW = "send_to_review"
    COMPLETE = "complete"
    REVIEW_REJECTED = "review_rejected"
    RETRY = "retry"


class UserRole(str, Enum):
    REQUESTER = "requester"
    PROJECT_MANAGER = "project_manager"
    SYSTEM = "system"
    TASK_OWNER = "task_owner"
    REVIEWER = "reviewer"


class WorkflowHistoryEntry(BaseModel):
    previous_state: WorkflowState
    action: WorkflowAction
    new_state: WorkflowState

    performed_by: str
    role: UserRole

    note: Optional[str] = None
    timestamp: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )


class Project(BaseModel):
    id: int
    name: str
    description: str

    owner: str

    state: WorkflowState = WorkflowState.DRAFT

    current_approver: Optional[str] = None

    last_restart_point: Optional[WorkflowState] = None

    failure_reason: Optional[str] = None

    history: list[WorkflowHistoryEntry] = Field(default_factory=list)


class TransitionRequest(BaseModel):
    action: WorkflowAction

    performed_by: str

    role: UserRole

    note: Optional[str] = None


class CreateProjectRequest(BaseModel):
    name: str = Field(min_length=3)
    description: str = Field(min_length=5)
    owner: str = Field(min_length=2)