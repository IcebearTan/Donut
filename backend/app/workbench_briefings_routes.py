"""FastAPI routes for the official 时光简报 (Briefings) plugin (`/portal-api/workbench/briefings`)."""
from __future__ import annotations

from typing import Any, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from .auth import get_current_user
from .workbench_briefings import (
    delete_briefing_issue,
    delete_briefing_stream,
    get_briefing_issue,
    get_briefings_state,
    list_briefing_issues,
    patch_briefing_issue,
    update_briefings_settings,
    upsert_briefing_stream,
)
from .workbench_briefings_runner import (
    generate_briefing_now,
    remove_stream_cron_job,
    sync_stream_cron_job,
)

router = APIRouter(prefix="/briefings", tags=["briefings"])


class BriefingsSettingsPayload(BaseModel):
    default_city: Optional[str] = Field(default=None, max_length=24)
    default_deliver_chat_card: Optional[bool] = None
    default_deliver_banner: Optional[bool] = None


class BriefingSectionToggle(BaseModel):
    id: str = Field(..., min_length=1, max_length=32)
    enabled: bool = True


class BriefingCapsuleSlot(BaseModel):
    id: str = Field(default="", max_length=24)
    label: str = Field(..., min_length=1, max_length=16)
    source: str = Field(default="ai", max_length=24)
    hint: str = Field(default="", max_length=80)


class BriefingMetricsConfigPayload(BaseModel):
    max_count: int = Field(default=4, ge=1, le=4)
    slots: list[BriefingCapsuleSlot] = Field(default_factory=list, max_length=4)


class BriefingStreamPayload(BaseModel):
    id: Optional[str] = Field(default=None, max_length=32)
    name: str = Field(..., min_length=1, max_length=32)
    cadence: str = Field(default="daily", max_length=16)
    enabled: bool = True
    schedule_time: str = Field(default="08:30", max_length=8)
    weekday: int = Field(default=0, ge=0, le=6)
    monthday: int = Field(default=1, ge=1, le=31)
    month: int = Field(default=12, ge=1, le=12)
    cron_expr: str = Field(default="", max_length=64)
    sections: list[BriefingSectionToggle] = Field(default_factory=list, max_length=20)
    metrics_config: Optional[BriefingMetricsConfigPayload] = None
    source_ids: list[str] = Field(default_factory=list, max_length=6)
    skip_if_empty: bool = False
    weather_city: str = Field(default="", max_length=24)
    news_topics: list[str] = Field(default_factory=list, max_length=8)
    custom_prompt: str = Field(default="", max_length=600)
    tone: str = Field(default="warm", max_length=16)
    length: str = Field(default="concise", max_length=16)
    deliver_chat_card: bool = True
    deliver_banner: bool = True


class BriefingIssuePatchPayload(BaseModel):
    starred: Optional[bool] = None


@router.get("/state")
def api_briefings_state(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    return get_briefings_state(user["id"])


@router.put("/settings")
def api_update_briefings_settings(
    body: BriefingsSettingsPayload, user: dict[str, Any] = Depends(get_current_user)
) -> dict[str, Any]:
    settings = update_briefings_settings(user["id"], body.model_dump(exclude_unset=True))
    return {"ok": True, "settings": settings}


@router.post("/streams")
async def api_create_briefing_stream(
    body: BriefingStreamPayload, user: dict[str, Any] = Depends(get_current_user)
) -> dict[str, Any]:
    stream, created = upsert_briefing_stream(user["id"], body.model_dump())
    synced, sync_err = await sync_stream_cron_job(user["id"], stream)
    return {
        "ok": True,
        "created": created,
        "stream": stream,
        "cron_synced": synced,
        "cron_warning": sync_err,
        "state": get_briefings_state(user["id"]),
    }


@router.put("/streams/{stream_id}")
async def api_update_briefing_stream(
    stream_id: str,
    body: BriefingStreamPayload,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    stream, _ = upsert_briefing_stream(user["id"], body.model_dump(), stream_id=stream_id)
    synced, sync_err = await sync_stream_cron_job(user["id"], stream)
    return {
        "ok": True,
        "stream": stream,
        "cron_synced": synced,
        "cron_warning": sync_err,
        "state": get_briefings_state(user["id"]),
    }


@router.delete("/streams/{stream_id}")
async def api_delete_briefing_stream(
    stream_id: str, user: dict[str, Any] = Depends(get_current_user)
) -> dict[str, Any]:
    removed = delete_briefing_stream(user["id"], stream_id)
    cron_removed = await remove_stream_cron_job(user["id"], removed)
    return {"ok": True, "cron_removed": cron_removed, "state": get_briefings_state(user["id"])}


@router.post("/streams/{stream_id}/generate")
async def api_generate_briefing_now(
    stream_id: str, user: dict[str, Any] = Depends(get_current_user)
) -> dict[str, Any]:
    return await generate_briefing_now(user["id"], stream_id)


@router.get("/issues")
def api_list_briefing_issues(
    stream_id: Optional[str] = None,
    cadence: Optional[str] = None,
    starred: Optional[bool] = None,
    q: str = "",
    limit: int = 50,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    return {
        "issues": list_briefing_issues(
            user["id"],
            stream_id=stream_id,
            cadence=cadence,
            starred=starred,
            q=q,
            limit=limit,
        )
    }


@router.get("/issues/{issue_id}")
def api_get_briefing_issue(
    issue_id: str, user: dict[str, Any] = Depends(get_current_user)
) -> dict[str, Any]:
    return {"issue": get_briefing_issue(user["id"], issue_id)}


@router.patch("/issues/{issue_id}")
def api_patch_briefing_issue(
    issue_id: str,
    body: BriefingIssuePatchPayload,
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    issue = patch_briefing_issue(user["id"], issue_id, starred=body.starred)
    return {"ok": True, "issue": issue}


@router.delete("/issues/{issue_id}")
def api_delete_briefing_issue(
    issue_id: str, user: dict[str, Any] = Depends(get_current_user)
) -> dict[str, Any]:
    delete_briefing_issue(user["id"], issue_id)
    return {"ok": True}
