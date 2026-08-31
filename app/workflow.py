from dataclasses import dataclass
from typing import Optional

from .models import (
    Project,
    UserRole,
    WorkflowAction,
    WorkflowHistoryEntry,
    WorkflowState,
)


class WorkflowError(Exception):
    pass


class InvalidTransitionError(WorkflowError):
    pass


class PermissionDeniedError(WorkflowError):
    pass


@dataclass(frozen=True)
class TransitionRule:
    current_state: WorkflowState
    action: WorkflowAction
    next_state: WorkflowState

    allowed_roles: tuple[UserRole, ...]

    approver: Optional[str] = None

    restart_point: bool = False


WORKFLOW_RULES = [

    # ------------------------------------------------
    # INTAKE
    # ------------------------------------------------

    TransitionRule(
        current_state=WorkflowState.DRAFT,
        action=WorkflowAction.SUBMIT,
        next_state=WorkflowState.VALIDATING,
        allowed_roles=(
            UserRole.REQUESTER,
            UserRole.PROJECT_MANAGER,
        ),
        restart_point=True,
    ),

    # ------------------------------------------------
    # VALIDATION
    # ------------------------------------------------

    TransitionRule(
        current_state=WorkflowState.VALIDATING,
        action=WorkflowAction.VALIDATE,
        next_state=WorkflowState.AWAITING_APPROVAL,
        allowed_roles=(
            UserRole.SYSTEM,
            UserRole.PROJECT_MANAGER,
        ),
        approver="project_manager",
        restart_point=True,
    ),

    # ------------------------------------------------
    # APPROVAL
    # ------------------------------------------------

    TransitionRule(
        current_state=WorkflowState.AWAITING_APPROVAL,
        action=WorkflowAction.APPROVE,
        next_state=WorkflowState.APPROVED,
        allowed_roles=(
            UserRole.PROJECT_MANAGER,
        ),
        restart_point=True,
    ),

    TransitionRule(
        current_state=WorkflowState.AWAITING_APPROVAL,
        action=WorkflowAction.REJECT,
        next_state=WorkflowState.REJECTED,
        allowed_roles=(
            UserRole.PROJECT_MANAGER,
        ),
    ),

    # ------------------------------------------------
    # PROJECT CREATION
    # ------------------------------------------------

    TransitionRule(
        current_state=WorkflowState.APPROVED,
        action=WorkflowAction.START_CREATION,
        next_state=WorkflowState.CREATING,
        allowed_roles=(
            UserRole.SYSTEM,
            UserRole.PROJECT_MANAGER,
        ),
        restart_point=True,
    ),

    TransitionRule(
        current_state=WorkflowState.CREATING,
        action=WorkflowAction.CREATION_SUCCESS,
        next_state=WorkflowState.ACTIVE,
        allowed_roles=(
            UserRole.SYSTEM,
        ),
        restart_point=True,
    ),

    TransitionRule(
        current_state=WorkflowState.CREATING,
        action=WorkflowAction.CREATION_FAILED,
        next_state=WorkflowState.FAILED,
        allowed_roles=(
            UserRole.SYSTEM,
        ),
    ),

    # ------------------------------------------------
    # FAILURE RECOVERY
    # ------------------------------------------------

    TransitionRule(
        current_state=WorkflowState.FAILED,
        action=WorkflowAction.RETRY,
        next_state=WorkflowState.CREATING,
        allowed_roles=(
            UserRole.SYSTEM,
            UserRole.PROJECT_MANAGER,
        ),
    ),

    # ------------------------------------------------
    # ACTIVE PROJECT
    # ------------------------------------------------

    TransitionRule(
        current_state=WorkflowState.ACTIVE,
        action=WorkflowAction.BLOCK,
        next_state=WorkflowState.BLOCKED,
        allowed_roles=(
            UserRole.TASK_OWNER,
            UserRole.PROJECT_MANAGER,
        ),
        restart_point=True,
    ),

    TransitionRule(
        current_state=WorkflowState.BLOCKED,
        action=WorkflowAction.UNBLOCK,
        next_state=WorkflowState.ACTIVE,
        allowed_roles=(
            UserRole.TASK_OWNER,
            UserRole.PROJECT_MANAGER,
        ),
        restart_point=True,
    ),

    # ------------------------------------------------
    # FINAL REVIEW
    # ------------------------------------------------

    TransitionRule(
        current_state=WorkflowState.ACTIVE,
        action=WorkflowAction.SEND_TO_REVIEW,
        next_state=WorkflowState.REVIEW,
        allowed_roles=(
            UserRole.PROJECT_MANAGER,
        ),
        approver="reviewer",
        restart_point=True,
    ),

    TransitionRule(
        current_state=WorkflowState.REVIEW,
        action=WorkflowAction.COMPLETE,
        next_state=WorkflowState.COMPLETED,
        allowed_roles=(
            UserRole.REVIEWER,
        ),
        restart_point=True,
    ),

    TransitionRule(
        current_state=WorkflowState.REVIEW,
        action=WorkflowAction.REVIEW_REJECTED,
        next_state=WorkflowState.ACTIVE,
        allowed_roles=(
            UserRole.REVIEWER,
        ),
        restart_point=True,
    ),
]


class WorkflowEngine:

    def __init__(self):
        self.rules = WORKFLOW_RULES

    def find_rule(
        self,
        current_state: WorkflowState,
        action: WorkflowAction,
    ) -> TransitionRule:

        for rule in self.rules:
            if (
                rule.current_state == current_state
                and rule.action == action
            ):
                return rule

        raise InvalidTransitionError(
            f"Action '{action.value}' is not allowed "
            f"while project is in '{current_state.value}'."
        )

    def validate_role(
        self,
        rule: TransitionRule,
        role: UserRole,
    ):

        if role not in rule.allowed_roles:

            allowed = ", ".join(
                allowed_role.value
                for allowed_role in rule.allowed_roles
            )

            raise PermissionDeniedError(
                f"Role '{role.value}' cannot perform this action. "
                f"Allowed roles: {allowed}."
            )

    def transition(
        self,
        project: Project,
        action: WorkflowAction,
        performed_by: str,
        role: UserRole,
        note: Optional[str] = None,
    ) -> Project:

        previous_state = project.state

        rule = self.find_rule(
            current_state=project.state,
            action=action,
        )

        self.validate_role(
            rule=rule,
            role=role,
        )

        project.state = rule.next_state

        # Set approval ownership
        if rule.approver:
            project.current_approver = rule.approver
        else:
            project.current_approver = None

        # Save safe restart point
        if rule.restart_point:
            project.last_restart_point = rule.next_state

        # Save failure reason
        if rule.next_state == WorkflowState.FAILED:
            project.failure_reason = note or "Unknown workflow failure."

        # Clear old failure after retry
        if (
            previous_state == WorkflowState.FAILED
            and action == WorkflowAction.RETRY
        ):
            project.failure_reason = None

        history_entry = WorkflowHistoryEntry(
            previous_state=previous_state,
            action=action,
            new_state=rule.next_state,
            performed_by=performed_by,
            role=role,
            note=note,
        )

        project.history.append(history_entry)

        return project

    def available_actions(
        self,
        state: WorkflowState,
    ) -> list[dict]:

        actions = []

        for rule in self.rules:

            if rule.current_state == state:

                actions.append(
                    {
                        "action": rule.action.value,
                        "next_state": rule.next_state.value,
                        "allowed_roles": [
                            role.value
                            for role in rule.allowed_roles
                        ],
                    }
                )

        return actions


workflow_engine = WorkflowEngine()