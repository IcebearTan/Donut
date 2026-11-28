"""FastAPI routes for Donut's two web notification channels (side banner + main chat) & SSE stream."""
from __future__ import annotations

import asyncio
import hmac
import json
from typing import Any, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from .auth import get_current_user
from .config import COOKIE_NAME, USER_AGENT_MAP, load_openclaw_token
from .notifications import (
    dismiss_all_notifications,
    dismiss_notification,
    list_active_notifications,
    push_banner_notification,
    push_chat_notification,
    subscribe_user_events,
    unsubscribe_user_events,
)

router = APIRouter(prefix="/portal-api", tags=["notifications"])

_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "::1", "localhost", "testclient"})


def _resolve_agent_user(agent_id: str) -> Optional[str]:
    clean = (agent_id or "").strip()
    if not clean:
        return None
    for uid, mapped in USER_AGENT_MAP.items():
        if mapped == clean:
            return uid
    return None


def _resolve_notify_caller_uid(request: Request) -> str:
    """Allow either:
    1) Authenticated Portal user cookie (strictly scoped to self), OR
    2) Local loopback OpenClaw Agent/CLI presenting valid Gateway Bearer token + X-OpenClaw-Agent-Id.
    """
    auth_header = (request.headers.get("authorization") or "").strip()
    if auth_header.lower().startswith("bearer "):
        client_host = (request.client.host if request.client else "").strip().lower()
        if client_host not in _LOOPBACK_HOSTS:
            raise HTTPException(status_code=403, detail="Agent 通知接口仅允许本机回环调用")
        provided = auth_header[7:].strip()
        expected = load_openclaw_token()
        if not expected or not hmac.compare_digest(provided, expected):
            raise HTTPException(status_code=401, detail="无效的 OpenClaw Gateway Token")
        agent_id = (request.headers.get("x-openclaw-agent-id") or "").strip()
        uid = _resolve_agent_user(agent_id)
        if not uid:
            raise HTTPException(status_code=400, detail="未识别的 X-OpenClaw-Agent-Id")
        return uid

    user = get_current_user(request.cookies.get(COOKIE_NAME))
    return str(user["id"])


class BannerNotifyRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)
    body: str = Field(default="", max_length=1200)
    level: Literal["info", "success", "warning"] = "info"
    source: str = Field(default="agent", max_length=32)
    action_route: str = Field(default="", max_length=120)
    action_label: str = Field(default="", max_length=40)
    dedupe_key: Optional[str] = Field(default=None, max_length=180)
    meta: dict[str, Any] = Field(default_factory=dict)


class ChatNotifyRequest(BaseModel):
    content: str = Field(..., min_length=1, max_length=24000)
    title: str = Field(default="", max_length=100)
    source: str = Field(default="agent", max_length=32)
    dedupe_key: Optional[str] = Field(default=None, max_length=180)
    also_banner: bool = True
    banner_preview: str = Field(default="", max_length=240)


class BriefingPublishNotifyRequest(BaseModel):
    stream_id: str = Field(default="daily", min_length=1, max_length=32)
    title: str = Field(default="", max_length=100)
    summary: str = Field(default="", max_length=240)
    content: str = Field(..., min_length=1, max_length=32000)
    metrics: list[dict[str, str]] = Field(default_factory=list, max_length=6)
    period_label: str = Field(default="", max_length=32)
    dedupe_key: Optional[str] = Field(default=None, max_length=180)
    deliver_chat_card: Optional[bool] = None
    deliver_banner: Optional[bool] = None


class BriefingSyncCronRequest(BaseModel):
    stream_id: str = Field(..., min_length=1, max_length=32)


@router.post("/notify/banner")
def api_notify_banner(body: BannerNotifyRequest, request: Request) -> dict[str, Any]:
    """Web Notification Interface #1: macOS-style right-side sliding banner popup."""
    uid = _resolve_notify_caller_uid(request)
    item, created = push_banner_notification(
        user_id=uid,
        title=body.title,
        body=body.body,
        level=body.level,
        source=body.source,
        action_route=body.action_route,
        action_label=body.action_label,
        meta=body.meta,
        dedupe_key=body.dedupe_key,
    )
    return {"ok": True, "created": created, "notification": item}


@router.post("/notify/chat")
def api_notify_chat(body: ChatNotifyRequest, request: Request) -> dict[str, Any]:
    """Web Notification Interface #2: push a long-form assistant bubble into Main Chat."""
    uid = _resolve_notify_caller_uid(request)
    try:
        result, created = push_chat_notification(
            user_id=uid,
            content=body.content,
            title=body.title,
            source=body.source,
            dedupe_key=body.dedupe_key,
            also_banner=body.also_banner,
            banner_preview=body.banner_preview,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"ok": True, "created": created, **result}


@router.post("/notify/briefing")
def api_notify_briefing(
    body: BriefingPublishNotifyRequest, request: Request
) -> dict[str, Any]:
    """Archive a 时光简报 issue for the caller's user and deliver Main Chat card + side banner."""
    from .workbench_briefings import load_briefings_config, publish_briefing_issue
    from .workbench_briefings_runner import deliver_briefing_issue

    uid = _resolve_notify_caller_uid(request)
    cfg = load_briefings_config(uid)
    stream = next((s for s in cfg["streams"] if s["id"] == body.stream_id), None)
    issue, created = publish_briefing_issue(
        uid,
        stream_id=body.stream_id,
        title=body.title,
        content=body.content,
        summary=body.summary,
        metrics=body.metrics,
        period_label=body.period_label,
        dedupe_key=body.dedupe_key,
    )
    delivery = (
        deliver_briefing_issue(
            uid,
            stream=stream,
            issue=issue,
            content=body.content,
            deliver_chat_card=body.deliver_chat_card,
            deliver_banner=body.deliver_banner,
        )
        if created
        else {"chat_delivered": False, "banner_delivered": False}
    )
    return {"ok": True, "created": created, "issue": issue, "delivery": delivery}


@router.post("/notify/briefing/sync-cron")
async def api_notify_briefing_sync_cron(
    body: BriefingSyncCronRequest, request: Request
) -> dict[str, Any]:
    """Allow local OpenClaw CLI to trigger immediate Cron sync after editing a briefing stream."""
    from .workbench_briefings import load_briefings_config
    from .workbench_briefings_runner import sync_stream_cron_job

    uid = _resolve_notify_caller_uid(request)
    cfg = load_briefings_config(uid)
    stream = next((s for s in cfg["streams"] if s["id"] == body.stream_id), None)
    if not stream:
        raise HTTPException(status_code=404, detail="未找到该简报刊物")
    synced, err = await sync_stream_cron_job(uid, stream)
    return {"ok": True, "cron_synced": synced, "cron_warning": err}


@router.get("/notifications")
def api_list_notifications(
    limit: int = 12, user: dict[str, Any] = Depends(get_current_user)
) -> dict[str, Any]:
    return {"notifications": list_active_notifications(user["id"], limit=limit)}


@router.post("/notifications/{notification_id}/dismiss")
def api_dismiss_notification(
    notification_id: str, user: dict[str, Any] = Depends(get_current_user)
) -> dict[str, Any]:
    changed = dismiss_notification(user["id"], notification_id)
    return {"ok": True, "dismissed": changed}


@router.post("/notifications/dismiss-all")
def api_dismiss_all_notifications(
    user: dict[str, Any] = Depends(get_current_user),
) -> dict[str, Any]:
    count = dismiss_all_notifications(user["id"])
    return {"ok": True, "count": count}


@router.get("/events")
async def api_user_events_stream(
    request: Request, user: dict[str, Any] = Depends(get_current_user)
) -> StreamingResponse:
    """Per-user realtime SSE channel for side banners and main-chat push messages."""
    uid = str(user["id"])
    q = subscribe_user_events(uid)

    async def event_generator():
        try:
            yield f"data: {json.dumps({'type': 'connected'}, ensure_ascii=False)}\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    ev = await asyncio.wait_for(q.get(), timeout=20.0)
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
                    continue
                yield f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
        finally:
            unsubscribe_user_events(uid, q)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
