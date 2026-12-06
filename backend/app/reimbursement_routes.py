"""FastAPI routes for the official 报销台账 (Reimbursements) plugin.

Exposes:
  1) Authenticated user routes under `/portal-api/workbench/reimbursements/*`
  2) Loopback OpenClaw Agent routes under `/portal-api/agent/reimbursements/*`
Both routers enforce `get_edition().enable_reimbursements` (404 on Will edition).
"""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from .auth import get_current_user
from .edition import get_edition
from .notify_routes import _resolve_notify_caller_uid
from .reimbursement import (
    build_reimbursement_export_zip,
    create_reimbursement,
    delete_reimbursement,
    list_reimbursements,
    update_reimbursement,
)


def _require_reimbursements_enabled() -> None:
    if not get_edition().enable_reimbursements:
        raise HTTPException(status_code=404, detail="Module not available in this edition")


router = APIRouter(dependencies=[Depends(_require_reimbursements_enabled)])
agent_router = APIRouter(
    prefix="/portal-api/agent/reimbursements",
    tags=["reimbursements-agent"],
    dependencies=[Depends(_require_reimbursements_enabled)],
)


class ReimbursementPayload(BaseModel):
    spend_date: str = Field(default="", max_length=32)
    title: str = Field(..., min_length=1, max_length=160)
    platform: str = Field(default="", max_length=64)
    amount: float = 0.0
    has_invoice: str = Field(default="有", max_length=32)
    has_order: str = Field(default="有", max_length=32)
    has_payment: str = Field(default="有", max_length=32)
    material_status: str = Field(default="齐全", max_length=32)
    claim_status: str = Field(default="已整理-未报销", max_length=32)
    note: str = Field(default="", max_length=500)
    attachment_path: str = Field(default="", max_length=400)
    project_id: Optional[str] = Field(default=None, max_length=64)
    project_ids: Optional[list[str]] = Field(default=None, max_length=16)
    task_ids: Optional[list[str]] = Field(default=None, max_length=32)


class ReimbursementPatchPayload(BaseModel):
    expected_fingerprint: Optional[str] = None
    spend_date: Optional[str] = Field(default=None, max_length=32)
    title: Optional[str] = Field(default=None, max_length=160)
    platform: Optional[str] = Field(default=None, max_length=64)
    amount: Optional[float] = None
    has_invoice: Optional[str] = Field(default=None, max_length=32)
    has_order: Optional[str] = Field(default=None, max_length=32)
    has_payment: Optional[str] = Field(default=None, max_length=32)
    material_status: Optional[str] = Field(default=None, max_length=32)
    claim_status: Optional[str] = Field(default=None, max_length=32)
    note: Optional[str] = Field(default=None, max_length=500)
    attachment_path: Optional[str] = Field(default=None, max_length=400)
    project_id: Optional[str] = Field(default=None, max_length=64)
    project_ids: Optional[list[str]] = Field(default=None, max_length=16)
    task_ids: Optional[list[str]] = Field(default=None, max_length=32)


class ReimbursementExportRequest(BaseModel):
    row_indices: list[int] = Field(default_factory=list)
    record_ids: list[str] = Field(default_factory=list)


def _agent_actor(request: Request) -> tuple[str, str]:
    uid = _resolve_notify_caller_uid(request)
    agent_id = (request.headers.get("x-openclaw-agent-id") or "main").strip()
    return uid, f"agent:{agent_id}"


# ---------- Authenticated User Routes (/portal-api/workbench/reimbursements/*) ----------


@router.get("/reimbursements")
def api_list_reimbursements(
    month: Optional[str] = None,
    status: Optional[str] = None,
    user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    return list_reimbursements(user["id"], month=month, status=status)


@router.post("/reimbursements")
def api_create_reimbursement(
    body: ReimbursementPayload, user: dict = Depends(get_current_user)
) -> dict[str, Any]:
    return create_reimbursement(user["id"], body.model_dump(), actor=user["id"])


@router.patch("/reimbursements/{row_ref}")
def api_update_reimbursement(
    row_ref: str,
    body: ReimbursementPatchPayload,
    user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    return update_reimbursement(
        user["id"], row_ref, body.model_dump(exclude_unset=True), actor=user["id"]
    )


@router.delete("/reimbursements/{row_ref}")
def api_delete_reimbursement(
    row_ref: str,
    fp: Optional[str] = None,
    user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    return delete_reimbursement(
        user["id"], row_ref, expected_fingerprint=fp, actor=user["id"]
    )


@router.post("/reimbursements/export-zip")
def api_export_reimbursements_zip(
    body: ReimbursementExportRequest, user: dict = Depends(get_current_user)
) -> Response:
    raw_zip = build_reimbursement_export_zip(
        user["id"],
        row_indices=body.row_indices if body.row_indices else None,
        record_ids=body.record_ids if body.record_ids else None,
    )
    return Response(
        content=raw_zip,
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="reimbursement_bundle.zip"'},
    )


# ---------- Loopback OpenClaw Agent Routes (/portal-api/agent/reimbursements/*) ----------


@agent_router.get("")
def api_agent_list_reimbursements(
    request: Request,
    month: Optional[str] = None,
    status: Optional[str] = None,
) -> dict[str, Any]:
    uid, _ = _agent_actor(request)
    return {"user_id": uid, **list_reimbursements(uid, month=month, status=status)}


@agent_router.post("")
def api_agent_create_reimbursement(
    body: ReimbursementPayload, request: Request
) -> dict[str, Any]:
    uid, actor = _agent_actor(request)
    return create_reimbursement(uid, body.model_dump(), actor=actor)


@agent_router.patch("/{row_ref}")
def api_agent_update_reimbursement(
    row_ref: str, body: ReimbursementPatchPayload, request: Request
) -> dict[str, Any]:
    uid, actor = _agent_actor(request)
    return update_reimbursement(
        uid, row_ref, body.model_dump(exclude_unset=True), actor=actor
    )


@agent_router.delete("/{row_ref}")
def api_agent_delete_reimbursement(
    row_ref: str, request: Request, fp: Optional[str] = None
) -> dict[str, Any]:
    uid, actor = _agent_actor(request)
    return delete_reimbursement(uid, row_ref, expected_fingerprint=fp, actor=actor)
