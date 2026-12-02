"""FastAPI routes for the official 项目驾驶舱 (Project Cockpit) plugin.

Exposes:
  1) Authenticated user routes under `/portal-api/workbench/cockpit/*`
  2) Loopback OpenClaw Agent Co-pilot routes under `/portal-api/agent/cockpit/*`
"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field

from .auth import get_current_user
from .notify_routes import _resolve_notify_caller_uid
from .workbench_cockpit import (
    complete_cockpit_task,
    delete_cockpit_project,
    delete_cockpit_task,
    get_cockpit_project,
    get_cockpit_state,
    park_cockpit_task,
    replace_cockpit_state,
    update_cockpit_snapshot,
    upsert_cockpit_project,
    upsert_cockpit_task,
)

router = APIRouter(prefix="/cockpit", tags=["cockpit"])
agent_router = APIRouter(prefix="/portal-api/agent/cockpit", tags=["cockpit-agent"])


class CockpitDdlPayload(BaseModel):
    label: str = Field(default="硬截止", max_length=32)
    date: str = Field(..., min_length=10, max_length=10)


class CockpitNextNodePayload(BaseModel):
    date: str = Field(default="待排期", max_length=20)
    label: str = Field(..., min_length=1, max_length=120)


class CockpitPhasePayload(BaseModel):
    name: str = Field(..., min_length=1, max_length=32)
    state: str = Field(default="next", max_length=12)


class CockpitProjectUpsert(BaseModel):
    id: Optional[str] = Field(default=None, max_length=48)
    name: str = Field(..., min_length=1, max_length=60)
    domain: Optional[str] = Field(default=None, max_length=24)
    status: Optional[str] = Field(default=None, max_length=16)
    north_star: Optional[str] = Field(default=None, max_length=200)
    ddl: Optional[CockpitDdlPayload] = None
    next_node: Optional[CockpitNextNodePayload] = None
    phases: Optional[list[CockpitPhasePayload]] = Field(default=None, max_length=8)
    archived_wins: Optional[int] = Field(default=None, ge=0, le=9999)
    sort_order: Optional[int] = None


class CockpitTaskUpsert(BaseModel):
    id: Optional[str] = Field(default=None, max_length=48)
    group: str = Field(default="常规推进", max_length=32)
    title: str = Field(..., min_length=1, max_length=160)
    status: str = Field(default="待办", max_length=16)
    deadline: str = Field(default="", max_length=16)
    deadline_nature: str = Field(default="待确认", max_length=16)
    parked: bool = False
    note: str = Field(default="", max_length=300)
    completed_at: str = Field(default="", max_length=16)


class CockpitTaskComplete(BaseModel):
    note: Optional[str] = Field(default=None, max_length=300)
    completed_at: Optional[str] = Field(default=None, max_length=16)
    next_node: Optional[CockpitNextNodePayload] = None


class CockpitTaskPark(BaseModel):
    parked: bool = True
    note: Optional[str] = Field(default=None, max_length=300)


class CockpitSnapshotPatch(BaseModel):
    north_star: Optional[str] = Field(default=None, max_length=200)
    ddl: Optional[CockpitDdlPayload] = None
    next_node: Optional[CockpitNextNodePayload] = None
    phases: Optional[list[CockpitPhasePayload]] = Field(default=None, max_length=8)
    facts: Optional[list[str]] = Field(default=None, max_length=12)
    blockers: Optional[list[str]] = Field(default=None, max_length=12)
    decisions: Optional[list[str]] = Field(default=None, max_length=12)
    append_history: Optional[str] = Field(default=None, max_length=240)
    archived_wins: Optional[int] = Field(default=None, ge=0, le=9999)


class CockpitReplacePayload(BaseModel):
    projects: list[dict[str, Any]] = Field(default_factory=list, max_length=60)


# ---------- Authenticated User Routes (/portal-api/workbench/cockpit/*) ----------


@router.get("/state")
def api_get_cockpit_state(user: dict = Depends(get_current_user)) -> dict[str, Any]:
    return get_cockpit_state(str(user["id"]))


@router.get("/projects/{project_id}")
def api_get_cockpit_project(
    project_id: str, user: dict = Depends(get_current_user)
) -> dict[str, Any]:
    return get_cockpit_project(str(user["id"]), project_id)


# ---------- Loopback OpenClaw Agent Co-pilot Routes (/portal-api/agent/cockpit/*) ----------


@agent_router.get("/state")
def api_agent_cockpit_state(request: Request) -> dict[str, Any]:
    uid = _resolve_notify_caller_uid(request)
    return {"user_id": uid, **get_cockpit_state(uid)}


@agent_router.get("/projects/{project_id}")
def api_agent_cockpit_project(project_id: str, request: Request) -> dict[str, Any]:
    uid = _resolve_notify_caller_uid(request)
    return {"user_id": uid, **get_cockpit_project(uid, project_id)}


@agent_router.post("/projects")
def api_agent_upsert_project(body: CockpitProjectUpsert, request: Request) -> dict[str, Any]:
    uid = _resolve_notify_caller_uid(request)
    return upsert_cockpit_project(uid, body.model_dump(exclude_unset=True))


@agent_router.delete("/projects/{project_id}")
def api_agent_delete_project(project_id: str, request: Request) -> dict[str, Any]:
    uid = _resolve_notify_caller_uid(request)
    return delete_cockpit_project(uid, project_id)


@agent_router.post("/projects/{project_id}/tasks")
def api_agent_upsert_task(
    project_id: str, body: CockpitTaskUpsert, request: Request
) -> dict[str, Any]:
    uid = _resolve_notify_caller_uid(request)
    return upsert_cockpit_task(uid, project_id, body.model_dump(exclude_unset=True))


@agent_router.post("/projects/{project_id}/tasks/{task_id}/complete")
def api_agent_complete_task(
    project_id: str, task_id: str, body: CockpitTaskComplete, request: Request
) -> dict[str, Any]:
    uid = _resolve_notify_caller_uid(request)
    return complete_cockpit_task(
        uid,
        project_id,
        task_id,
        note=body.note,
        completed_at=body.completed_at,
        next_node=body.next_node.model_dump() if body.next_node else None,
    )


@agent_router.post("/projects/{project_id}/tasks/{task_id}/park")
def api_agent_park_task(
    project_id: str, task_id: str, body: CockpitTaskPark, request: Request
) -> dict[str, Any]:
    uid = _resolve_notify_caller_uid(request)
    return park_cockpit_task(uid, project_id, task_id, parked=body.parked, note=body.note)


@agent_router.delete("/projects/{project_id}/tasks/{task_id}")
def api_agent_delete_task(project_id: str, task_id: str, request: Request) -> dict[str, Any]:
    uid = _resolve_notify_caller_uid(request)
    return delete_cockpit_task(uid, project_id, task_id)


@agent_router.patch("/projects/{project_id}/snapshot")
def api_agent_update_snapshot(
    project_id: str, body: CockpitSnapshotPatch, request: Request
) -> dict[str, Any]:
    uid = _resolve_notify_caller_uid(request)
    return update_cockpit_snapshot(uid, project_id, body.model_dump(exclude_unset=True))


@agent_router.put("/state")
def api_agent_replace_state(body: CockpitReplacePayload, request: Request) -> dict[str, Any]:
    uid = _resolve_notify_caller_uid(request)
    return replace_cockpit_state(uid, body.projects)
