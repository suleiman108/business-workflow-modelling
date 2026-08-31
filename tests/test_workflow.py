import pytest

from app.models import (
    Project,
    UserRole,
    WorkflowAction,
    WorkflowState,
)

from app.workflow import (
    InvalidTransitionError,
    PermissionDeniedError,
    WorkflowEngine,
)


@pytest.fixture
def engine():
    return WorkflowEngine()


@pytest.fixture
def project():

    return Project(
        id=1,
        name="Website Launch",
        description="Launch company website",
        owner="Joseph",
    )


def test_project_starts_in_draft(project):

    assert project.state == WorkflowState.DRAFT


def test_submit_project(engine, project):

    engine.transition(
        project=project,
        action=WorkflowAction.SUBMIT,
        performed_by="Joseph",
        role=UserRole.REQUESTER,
    )

    assert project.state == WorkflowState.VALIDATING


def test_validation_moves_to_approval(engine, project):

    engine.transition(
        project,
        WorkflowAction.SUBMIT,
        "Joseph",
        UserRole.REQUESTER,
    )

    engine.transition(
        project,
        WorkflowAction.VALIDATE,
        "System",
        UserRole.SYSTEM,
    )

    assert (
        project.state
        == WorkflowState.AWAITING_APPROVAL
    )


def test_manager_can_approve(engine, project):

    engine.transition(
        project,
        WorkflowAction.SUBMIT,
        "Joseph",
        UserRole.REQUESTER,
    )

    engine.transition(
        project,
        WorkflowAction.VALIDATE,
        "System",
        UserRole.SYSTEM,
    )

    engine.transition(
        project,
        WorkflowAction.APPROVE,
        "Manager",
        UserRole.PROJECT_MANAGER,
    )

    assert project.state == WorkflowState.APPROVED


def test_requester_cannot_approve(engine, project):

    engine.transition(
        project,
        WorkflowAction.SUBMIT,
        "Joseph",
        UserRole.REQUESTER,
    )

    engine.transition(
        project,
        WorkflowAction.VALIDATE,
        "System",
        UserRole.SYSTEM,
    )

    with pytest.raises(PermissionDeniedError):

        engine.transition(
            project,
            WorkflowAction.APPROVE,
            "Joseph",
            UserRole.REQUESTER,
        )


def test_cannot_complete_from_draft(engine, project):

    with pytest.raises(InvalidTransitionError):

        engine.transition(
            project,
            WorkflowAction.COMPLETE,
            "Reviewer",
            UserRole.REVIEWER,
        )


def test_creation_failure_and_retry(engine, project):

    engine.transition(
        project,
        WorkflowAction.SUBMIT,
        "Joseph",
        UserRole.REQUESTER,
    )

    engine.transition(
        project,
        WorkflowAction.VALIDATE,
        "System",
        UserRole.SYSTEM,
    )

    engine.transition(
        project,
        WorkflowAction.APPROVE,
        "Manager",
        UserRole.PROJECT_MANAGER,
    )

    engine.transition(
        project,
        WorkflowAction.START_CREATION,
        "System",
        UserRole.SYSTEM,
    )

    engine.transition(
        project,
        WorkflowAction.CREATION_FAILED,
        "System",
        UserRole.SYSTEM,
        "Database unavailable",
    )

    assert project.state == WorkflowState.FAILED

    assert (
        project.failure_reason
        == "Database unavailable"
    )

    engine.transition(
        project,
        WorkflowAction.RETRY,
        "Manager",
        UserRole.PROJECT_MANAGER,
    )

    assert project.state == WorkflowState.CREATING


def test_complete_full_workflow(engine, project):

    transitions = [

        (
            WorkflowAction.SUBMIT,
            "Joseph",
            UserRole.REQUESTER,
        ),

        (
            WorkflowAction.VALIDATE,
            "System",
            UserRole.SYSTEM,
        ),

        (
            WorkflowAction.APPROVE,
            "Manager",
            UserRole.PROJECT_MANAGER,
        ),

        (
            WorkflowAction.START_CREATION,
            "System",
            UserRole.SYSTEM,
        ),

        (
            WorkflowAction.CREATION_SUCCESS,
            "System",
            UserRole.SYSTEM,
        ),

        (
            WorkflowAction.SEND_TO_REVIEW,
            "Manager",
            UserRole.PROJECT_MANAGER,
        ),

        (
            WorkflowAction.COMPLETE,
            "Reviewer",
            UserRole.REVIEWER,
        ),
    ]

    for action, username, role in transitions:

        engine.transition(
            project,
            action,
            username,
            role,
        )

    assert project.state == WorkflowState.COMPLETED

    assert len(project.history) == 7