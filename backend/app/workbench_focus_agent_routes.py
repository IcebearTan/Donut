"""Loopback OpenClaw Agent routes for Today's Focus (`/portal-api/agent/focus/*`).

Ensures Agent CLIs (`focus_sync.py`) and scheduled jobs (`focus_daily.py`) write through
the unified Portal Domain Service + `plugin_bus` rather than mutating `focus.json` directly.
"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Request
from pydantic import BaseModel, Field

from .notify_routes import _resolve_notify_caller_uid
from .workbench_focus import (
    add_focus_item,
    clear_done_focus_items,
    delete_focus_item,
    get_focus_state,
    replace_focus_state,
    update_focus_item,
    update_focus_links,
)

agent_router = APIRouter(prefix="/portal-api/agent/focus", tags=["focus-agent"])


class AgentFocusExternalLinkPayload(BaseModel):
    id: Optional[str] = Field(default=None, max_length=48)
    label: str = Field(..., min_length=1, max_length=40)
    url: str = Field(..., min_length=1, max_length=500)


class AgentFocusItemPayload(BaseModel):
    id: Optional[str] = Field(default=None, max_length=64)
    title: str = Field(..., min_length=1, max_length=200)
    urgency: str = Field(default="plan", max_length=16)
    tag: str = Field(default="", max_length=32)
    tag_color: str = Field(default="slate", max_length=16)
    countdown: str = Field(default="", max_length=48)
    progress: str = Field(default="", max_length=200)
    source_url: str = Field(default="", max_length=500)
    source_kind: str = Field(default="", max_length=32)
    source_record_id: str = Field(default="", max_length=64)
    done: bool = False


class AgentFocusItemPatchPayload(BaseModel):
    title: Optional[str] = Field(default=None, max_length=200)
    urgency: Optional[str] = Field(default=None, max_length=16)
    tag: Optional[str] = Field(default=None, max_length=32)
    tag_color: Optional[str] = Field(default=None, max_length=16)
    countdown: Optional[str] = Field(default=None, max_length=48)
    progress: Optional[str] = Field(default=None, max_length=200)
    source_url: Optional[str] = Field(default=None, max_length=500)
    source_kind: Optional[str] = Field(default=None, max_length=32)
    source_record_id: Optional[str] = Field(default=None, max_length=64)
    done: Optional[bool] = None


class AgentFocusReplacePayload(BaseModel):
    items: list[dict[str, Any]] = Field(default_factory=list, max_length=200)
    external_links: Optional[list[dict[str, Any]]] = None
    keep_done: bool = False


class AgentFocusLinksPayload(BaseModel):
    external_links: list[AgentFocusExternalLinkPayload] = Field(default_factory=list, max_length=8)


def _agent_actor(request: Request) -> tuple[str, str]:
    uid = _resolve_notify_caller_uid(request)
    agent_id = (request.headers.get("x-openclaw-agent-id") or "main").strip()
    return uid, f"agent:{agent_id}"


@agent_router.get("")
def api_agent_get_focus(request: Request) -> dict[str, Any]:
    uid, _ = _agent_actor(request)
    return {"user_id": uid, **get_focus_state(uid)}


@agent_router.put("")
def api_agent_replace_focus(
    body: AgentFocusReplacePayload, request: Request
) -> dict[str, Any]:
    uid, _ = _agent_actor(request)
    state = replace_focus_state(
        uid,
        items=body.items,
        external_links=body.external_links,
        keep_done=body.keep_done,
    )
    return {"ok": True, "user_id": uid, **state}


@agent_router.post("/items")
def api_agent_add_focus_item(
    body: AgentFocusItemPayload, request: Request
) -> dict[str, Any]:
    uid, _ = _agent_actor(request)
    return add_focus_item(uid, body.model_dump())


@agent_router.patch("/items/{item_id}")
def api_agent_update_focus_item(
    item_id: str, body: AgentFocusItemPatchPayload, request: Request
) -> dict[str, Any]:
    uid, actor = _agent_actor(request)
    return update_focus_item(
        uid, item_id, body.model_dump(exclude_unset=True), actor=actor
    )


@agent_router.delete("/items/{item_id}")
def api_agent_delete_focus_item(item_id: str, request: Request) -> dict[str, Any]:
    uid, _ = _agent_actor(request)
    return delete_focus_item(uid, item_id)


@agent_router.post("/clear-done")
def api_agent_clear_done_focus(request: Request) -> dict[str, Any]:
    uid, _ = _agent_actor(request)
    return clear_done_focus_items(uid)


@agent_router.put("/links")
def api_agent_update_focus_links(
    body: AgentFocusLinksPayload, request: Request
) -> dict[str, Any]:
    uid, _ = _agent_actor(request)
    return update_focus_links(uid, [x.model_dump() for x in body.external_links])
