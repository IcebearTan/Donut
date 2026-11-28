"""FastAPI routes for Donut's underlying Source Fetcher Service (user + loopback Agent)."""
from __future__ import annotations

import asyncio
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .auth import get_current_user
from .notify_routes import _resolve_notify_caller_uid
from .source_adapters import SourceFetchError
from .source_fetcher import (
    delete_source,
    fetch_sources,
    get_source,
    list_sources,
    mark_items_seen,
    test_source_draft,
    upsert_source,
)

router = APIRouter(prefix="/portal-api", tags=["sources"])


class SourceUpsertRequest(BaseModel):
    id: Optional[str] = Field(default=None, max_length=40)
    name: str = Field(..., min_length=1, max_length=60)
    adapter: Literal["arxiv", "rss"]
    enabled: Optional[bool] = True
    config: dict[str, Any] = Field(default_factory=dict)
    max_items_per_fetch: Optional[int] = Field(default=8, ge=1, le=20)


class SourceDraftTestRequest(BaseModel):
    name: str = Field(default="试抓预览", max_length=60)
    adapter: Literal["arxiv", "rss"]
    config: dict[str, Any] = Field(default_factory=dict)
    limit: int = Field(default=3, ge=1, le=10)


class SourceFetchRequest(BaseModel):
    source_ids: Optional[list[str]] = Field(default=None, max_length=32)
    only_new: bool = True
    dry_run: bool = True
    limit_per_source: Optional[int] = Field(default=None, ge=1, le=20)


class SourceMarkSeenRequest(BaseModel):
    source_id: str = Field(..., min_length=1, max_length=40)
    fingerprints: list[str] = Field(default_factory=list, max_length=100)
    items: list[dict[str, Any]] = Field(default_factory=list, max_length=100)


# ---------- Authenticated User Routes ----------


@router.get("/sources")
async def api_list_sources(user: dict = Depends(get_current_user)):
    return {"sources": list_sources(str(user["id"]))}


@router.post("/sources")
async def api_create_or_upsert_source(
    payload: SourceUpsertRequest,
    user: dict = Depends(get_current_user),
):
    try:
        src = upsert_source(str(user["id"]), payload.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"source": src}


@router.put("/sources/{source_id}")
async def api_update_source(
    source_id: str,
    payload: SourceUpsertRequest,
    user: dict = Depends(get_current_user),
):
    data = payload.model_dump(exclude_none=True)
    data["id"] = source_id
    try:
        src = upsert_source(str(user["id"]), data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"source": src}


@router.delete("/sources/{source_id}")
async def api_delete_source(
    source_id: str,
    user: dict = Depends(get_current_user),
):
    deleted = delete_source(str(user["id"]), source_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="信源不存在")
    return {"ok": True, "deleted": source_id}


@router.post("/sources/test-draft")
async def api_test_source_draft(
    payload: SourceDraftTestRequest,
    _user: dict = Depends(get_current_user),
):
    try:
        items = await asyncio.to_thread(
            test_source_draft,
            payload.model_dump(),
            limit=payload.limit,
        )
    except (ValueError, SourceFetchError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "count": len(items), "items": items}


@router.post("/sources/{source_id}/test")
async def api_test_saved_source(
    source_id: str,
    limit: int = 3,
    user: dict = Depends(get_current_user),
):
    src = get_source(str(user["id"]), source_id)
    if not src:
        raise HTTPException(status_code=404, detail="信源不存在")
    safe_limit = max(1, min(10, int(limit)))
    try:
        items = await asyncio.to_thread(test_source_draft, src, limit=safe_limit)
    except (ValueError, SourceFetchError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "source_id": source_id, "count": len(items), "items": items}


@router.post("/sources/fetch")
async def api_user_fetch_sources(
    payload: SourceFetchRequest,
    user: dict = Depends(get_current_user),
):
    result = await asyncio.to_thread(
        fetch_sources,
        str(user["id"]),
        source_ids=payload.source_ids,
        only_new=payload.only_new,
        dry_run=payload.dry_run,
        limit_per_source=payload.limit_per_source,
    )
    return result


# ---------- Local Loopback Agent Routes (Gateway Token + X-OpenClaw-Agent-Id) ----------


@router.get("/agent/sources")
async def api_agent_list_sources(request: Request):
    uid = _resolve_notify_caller_uid(request)
    return {"user_id": uid, "sources": list_sources(uid)}


@router.post("/agent/sources")
async def api_agent_upsert_source(payload: SourceUpsertRequest, request: Request):
    uid = _resolve_notify_caller_uid(request)
    try:
        src = upsert_source(uid, payload.model_dump(exclude_none=True))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"ok": True, "user_id": uid, "source": src}


@router.delete("/agent/sources/{source_id}")
async def api_agent_delete_source(source_id: str, request: Request):
    uid = _resolve_notify_caller_uid(request)
    deleted = delete_source(uid, source_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="信源不存在")
    return {"ok": True, "user_id": uid, "deleted": source_id}


@router.post("/agent/sources/fetch")
async def api_agent_fetch_sources(payload: SourceFetchRequest, request: Request):
    uid = _resolve_notify_caller_uid(request)
    result = await asyncio.to_thread(
        fetch_sources,
        uid,
        source_ids=payload.source_ids,
        only_new=payload.only_new,
        dry_run=payload.dry_run,
        limit_per_source=payload.limit_per_source,
    )
    result["user_id"] = uid
    return result


@router.post("/agent/sources/mark-seen")
async def api_agent_mark_seen(payload: SourceMarkSeenRequest, request: Request):
    uid = _resolve_notify_caller_uid(request)
    entries: list[Any] = list(payload.items) + list(payload.fingerprints)
    marked = mark_items_seen(uid, payload.source_id, entries)
    return {"ok": True, "user_id": uid, "source_id": payload.source_id, "marked_count": marked}
