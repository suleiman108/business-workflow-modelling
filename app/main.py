from fastapi import FastAPI, HTTPException

from .models import (
    CreateProjectRequest,
    Project,
    TransitionRequest,
    WorkflowState,
)

from .workflow import (
    InvalidTransitionError,
    PermissionDeniedError,
    workflow_engine,
)


app = FastAPI(
    title="Project Operations Agent",
    version="1.0.0",
    description="Controlled project workflow with approval gates and restart points.",
)


projects: dict[int, Project] = {}

next_project_id = 1


@app.get("/")
def root():

    return {
        "service": "Project Operations Agent",
        "status": "running",
    }


@app.get("/health")
def health():

    return {
        "status": "ok",
    }


# ------------------------------------------------------
# CREATE PROJECT
# ------------------------------------------------------

@app.post("/projects", response_model=Project)
def create_project(request: CreateProjectRequest):

    global next_project_id

    project = Project(
        id=next_project_id,
        name=request.name,
        description=request.description,
        owner=request.owner,
    )

    projects[next_project_id] = project

    next_project_id += 1

    return project


# ------------------------------------------------------
# LIST PROJECTS
# ------------------------------------------------------

@app.get("/projects")
def list_projects():

    return list(projects.values())


# ------------------------------------------------------
# GET ONE PROJECT
# ------------------------------------------------------

@app.get("/projects/{project_id}", response_model=Project)
def get_project(project_id: int):

    project = projects.get(project_id)

    if not project:
        raise HTTPException(
            status_code=404,
            detail="Project not found.",
        )

    return project


# ------------------------------------------------------
# PERFORM WORKFLOW TRANSITION
# ------------------------------------------------------

@app.post(
    "/projects/{project_id}/transition",
    response_model=Project,
)
def transition_project(
    project_id: int,
    request: TransitionRequest,
):

    project = projects.get(project_id)

    if not project:
        raise HTTPException(
            status_code=404,
            detail="Project not found.",
        )

    try:

        workflow_engine.transition(
            project=project,
            action=request.action,
            performed_by=request.performed_by,
            role=request.role,
            note=request.note,
        )

    except InvalidTransitionError as exc:

        raise HTTPException(
            status_code=409,
            detail=str(exc),
        )

    except PermissionDeniedError as exc:

        raise HTTPException(
            status_code=403,
            detail=str(exc),
        )

    return project


# ------------------------------------------------------
# AVAILABLE ACTIONS
# ------------------------------------------------------

@app.get("/projects/{project_id}/available-actions")
def available_actions(project_id: int):

    project = projects.get(project_id)

    if not project:
        raise HTTPException(
            status_code=404,
            detail="Project not found.",
        )

    return {
        "project_id": project.id,
        "current_state": project.state,
        "available_actions":
            workflow_engine.available_actions(
                project.state
            ),
    }


# ------------------------------------------------------
# WORKFLOW HISTORY
# ------------------------------------------------------

@app.get("/projects/{project_id}/history")
def project_history(project_id: int):

    project = projects.get(project_id)

    if not project:
        raise HTTPException(
            status_code=404,
            detail="Project not found.",
        )

    return {
        "project_id": project.id,
        "current_state": project.state,
        "history": project.history,
    }


# ------------------------------------------------------
# WORKFLOW DEFINITION / APPROVAL MATRIX
# ------------------------------------------------------

@app.get("/workflow")
def workflow_definition():

    return [
        {
            "current_state": rule.current_state.value,
            "action": rule.action.value,
            "next_state": rule.next_state.value,
            "allowed_roles": [
                role.value
                for role in rule.allowed_roles
            ],
            "approver": rule.approver,
            "restart_point": rule.restart_point,
        }
        for rule in workflow_engine.rules
    ]


# ------------------------------------------------------
# RESTART INFORMATION
# ------------------------------------------------------

@app.get("/projects/{project_id}/restart-point")
def restart_point(project_id: int):

    project = projects.get(project_id)

    if not project:
        raise HTTPException(
            status_code=404,
            detail="Project not found.",
        )

    return {
        "project_id": project.id,
        "current_state": project.state,
        "last_safe_restart_point":
            project.last_restart_point,
        "failure_reason":
            project.failure_reason,
    }