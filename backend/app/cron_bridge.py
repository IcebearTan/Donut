"""Background bridge listening to OpenClaw Gateway WS cron-finished events and routing
results to Donut's two web notification channels (side banner vs. main-chat bubble)."""
from __future__ import annotations

import asyncio
import json
import os
import re
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

from .config import OPENCLAW_GATEWAY_URL, USER_AGENT_MAP, load_openclaw_token
from .notifications import (
    get_cron_notify_mode,
    push_banner_notification,
    push_chat_notification,
)

_LONG_FORM_TITLE_RE = re.compile(
    r"(日报|早报|晚报|周报|月报|简报|汇总|总结|复盘|报告|digest|report|summary|brief)",
    re.IGNORECASE,
)
_SYSTEM_JOB_NAMES = frozenset({"memory dreaming promotion", "proactive check (main)"})

_bridge_task: Optional[asyncio.Task[None]] = None


def _gateway_ws_url() -> str:
    parsed = urlparse(OPENCLAW_GATEWAY_URL)
    scheme = "wss" if parsed.scheme == "https" else "ws"
    netloc = parsed.netloc or "127.0.0.1:18789"
    return f"{scheme}://{netloc}"


def _agent_to_user_id(agent_id: str) -> Optional[str]:
    clean = (agent_id or "").strip()
    if not clean:
        return None
    for uid, mapped in USER_AGENT_MAP.items():
        if mapped == clean:
            return uid
    return None


def _is_silent_summary(summary: str) -> bool:
    clean = (summary or "").strip()
    if not clean:
        return True
    upper = clean.upper()
    return upper in ("NO_REPLY", "HEARTBEAT_OK") or upper.startswith("NO_REPLY\n")


def decide_cron_delivery_mode(
    *,
    configured_mode: str,
    job_name: str,
    summary: str,
) -> str:
    """Resolve effective delivery mode: ``banner`` | ``chat`` | ``both`` | ``silent``."""
    mode = (configured_mode or "auto").strip().lower()
    if mode in ("banner", "chat", "both", "silent"):
        return mode
    # Auto heuristic: reports/digests or multi-line long text -> Main Chat bubble; short alerts -> side banner
    clean = (summary or "").strip()
    non_empty_lines = [ln for ln in clean.splitlines() if ln.strip()]
    if _LONG_FORM_TITLE_RE.search(job_name or ""):
        return "chat"
    if len(clean) > 140 or len(non_empty_lines) >= 4:
        return "chat"
    return "banner"


def _read_summary_from_openclaw_sqlite(job_id: str) -> tuple[str, Optional[int], str]:
    """Read-only fallback for deleteAfterRun jobs whose summary was persisted in OpenClaw task_runs."""
    oc_home = Path(os.environ.get("OPENCLAW_HOME", str(Path.home())))
    db_file = oc_home / ".openclaw" / "state" / "openclaw.sqlite"
    if not db_file.exists():
        return "", None, ""
    try:
        conn = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True, timeout=2.0)
        try:
            row = conn.execute(
                """
                SELECT terminal_summary, started_at, detail_json
                FROM task_runs
                WHERE runtime = 'cron' AND source_id = ?
                ORDER BY created_at DESC
                LIMIT 1
                """,
                (job_id,),
            ).fetchone()
            if not row:
                return "", None, ""
            summary = str(row[0] or "").strip()
            run_at = int(row[1]) if row[1] is not None else None
            err = ""
            if row[2]:
                try:
                    detail = json.loads(row[2])
                    if not summary:
                        summary = str(detail.get("summary") or "").strip()
                    err = str(detail.get("error") or "").strip()
                except Exception:
                    pass
            return summary, run_at, err
        finally:
            conn.close()
    except Exception:
        return "", None, ""


async def _fetch_latest_run_summary(job_id: str) -> tuple[str, Optional[int], str]:
    """Fetch latest cron run summary via Gateway RPC `cron.runs`, with read-only sqlite fallback."""
    try:
        from .cron_service import _gateway_rpc_batch

        (res,) = await _gateway_rpc_batch([("cron.runs", {"id": job_id, "limit": 1})], timeout=8.0)
        entries = res.get("entries") or []
        if entries:
            e = entries[0]
            summary = str(e.get("summary") or "").strip()
            run_at = e.get("runAtMs") or e.get("ts")
            err = str(e.get("error") or "").strip()
            if summary or err:
                return summary, int(run_at) if run_at else None, err
    except Exception:
        pass
    return await asyncio.to_thread(_read_summary_from_openclaw_sqlite, job_id)


async def handle_cron_finished_event(payload: dict[str, Any]) -> bool:
    """Process one OpenClaw Gateway `cron` event with `action == 'finished'`.
    Returns True if a user-visible Portal notification was created."""
    if payload.get("action") != "finished":
        return False

    job_id = str(payload.get("jobId") or (payload.get("job") or {}).get("id") or "").strip()
    if not job_id:
        return False

    job_meta = payload.get("job") if isinstance(payload.get("job"), dict) else {}
    job_name = str(job_meta.get("name") or payload.get("jobName") or "定时任务").strip()
    if job_name.lower() in _SYSTEM_JOB_NAMES:
        return False

    agent_id = str(job_meta.get("agentId") or payload.get("agentId") or "main").strip()
    user_id = _agent_to_user_id(agent_id)
    if not user_id:
        return False

    configured = get_cron_notify_mode(user_id, job_id)
    if configured == "silent":
        return False

    status = str(payload.get("status") or job_meta.get("state", {}).get("lastRunStatus") or "ok").lower()
    summary = str(payload.get("summary") or "").strip()
    error_text = str(payload.get("error") or "").strip()
    run_at_ms = payload.get("runAtMs") or job_meta.get("state", {}).get("lastRunAtMs")

    if not summary and not error_text:
        fetched_summary, fetched_ts, fetched_err = await _fetch_latest_run_summary(job_id)
        summary = fetched_summary or summary
        error_text = fetched_err or error_text
        if not run_at_ms and fetched_ts:
            run_at_ms = fetched_ts

    if status in ("error", "failed") or (error_text and not summary):
        dedupe = f"cron:{job_id}:{run_at_ms or 'err'}"
        _, created = push_banner_notification(
            user_id=user_id,
            title=f"定时任务异常 · {job_name}",
            body=error_text or "执行失败，请在工作台定时任务中查看记录。",
            level="warning",
            source="cron",
            action_route="#workbench/cron",
            action_label="查看记录",
            meta={"job_id": job_id},
            dedupe_key=dedupe,
        )
        return created

    if _is_silent_summary(summary):
        return False

    mode = decide_cron_delivery_mode(
        configured_mode=configured,
        job_name=job_name,
        summary=summary,
    )
    if mode == "silent":
        return False

    dedupe = f"cron:{job_id}:{run_at_ms or uuid.uuid4().hex[:8]}"
    if mode == "banner":
        _, created = push_banner_notification(
            user_id=user_id,
            title=job_name,
            body=summary,
            level="info",
            source="cron",
            action_route="#workbench/cron",
            action_label="查看任务",
            meta={"job_id": job_id},
            dedupe_key=dedupe,
        )
        return created

    # chat or both -> write full long-form text to Main Chat bubble + side banner
    preview = summary[:160] + ("…" if len(summary) > 160 else "") if mode == "both" else ""
    _, created = push_chat_notification(
        user_id=user_id,
        content=summary,
        title=job_name,
        source="cron",
        dedupe_key=dedupe,
        also_banner=True,
        banner_preview=preview,
    )
    return created


async def _cron_bridge_loop() -> None:
    try:
        import websockets  # type: ignore
    except Exception:
        return

    backoff = 2.0
    while True:
        token = load_openclaw_token()
        if not token:
            await asyncio.sleep(15.0)
            continue
        ws_url = _gateway_ws_url()
        try:
            async with websockets.connect(
                ws_url, open_timeout=5.0, close_timeout=2.0, ping_interval=25
            ) as ws:
                await asyncio.wait_for(ws.recv(), timeout=5.0)
                await ws.send(
                    json.dumps(
                        {
                            "type": "req",
                            "id": f"portal-bridge-{uuid.uuid4().hex[:8]}",
                            "method": "connect",
                            "params": {
                                "minProtocol": 4,
                                "maxProtocol": 4,
                                "client": {
                                    "id": "gateway-client",
                                    "displayName": "Donut Portal Cron Bridge",
                                    "version": "1.0.0",
                                    "platform": "linux",
                                    "mode": "backend",
                                },
                                "role": "operator",
                                "scopes": ["operator.read"],
                                "auth": {"token": token},
                            },
                        }
                    )
                )
                hello = json.loads(await asyncio.wait_for(ws.recv(), timeout=5.0))
                if not hello.get("ok"):
                    await asyncio.sleep(min(30.0, backoff))
                    backoff = min(30.0, backoff * 1.8)
                    continue

                backoff = 2.0
                async for raw in ws:
                    try:
                        frame = json.loads(raw)
                    except Exception:
                        continue
                    if frame.get("type") != "event" or frame.get("event") != "cron":
                        continue
                    payload = frame.get("payload")
                    if isinstance(payload, dict) and payload.get("action") == "finished":
                        asyncio.create_task(handle_cron_finished_event(payload))
        except asyncio.CancelledError:
            raise
        except Exception:
            await asyncio.sleep(backoff)
            backoff = min(30.0, backoff * 1.6)


def start_cron_bridge() -> None:
    global _bridge_task
    if os.environ.get("PORTAL_DISABLE_CRON_BRIDGE", "0") == "1":
        return
    if _bridge_task and not _bridge_task.done():
        return
    _bridge_task = asyncio.create_task(_cron_bridge_loop())


async def stop_cron_bridge() -> None:
    global _bridge_task
    if _bridge_task and not _bridge_task.done():
        _bridge_task.cancel()
        try:
            await _bridge_task
        except asyncio.CancelledError:
            pass
    _bridge_task = None
