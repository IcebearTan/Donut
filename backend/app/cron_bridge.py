"""Background bridge listening to OpenClaw Gateway WS cron-finished events (with restart
catch-up reconciliation) and delivering every user cron result to BOTH:
  1) Main Chat assistant bubble (full text persisted in Portal SQLite)
  2) macOS-style right-side popup banner (persisted until dismissed)
"""
from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlparse

from .config import OPENCLAW_GATEWAY_URL, USER_AGENT_MAP, load_openclaw_token
from .db import db_session, now_ms
from .notifications import push_chat_notification

_SYSTEM_JOB_NAMES = frozenset({"memory dreaming promotion", "proactive check (main)"})
_WATERMARK_KEY = "cron_bridge_last_ended_ms"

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


def _openclaw_sqlite_path() -> Path:
    oc_home = Path(os.environ.get("OPENCLAW_HOME", str(Path.home())))
    return oc_home / ".openclaw" / "state" / "openclaw.sqlite"


def _get_or_init_watermark() -> int:
    with db_session() as conn:
        row = conn.execute(
            "SELECT value FROM portal_kv WHERE key = ?", (_WATERMARK_KEY,)
        ).fetchone()
        if row and str(row["value"]).isdigit():
            return int(row["value"])
        ts = now_ms()
        conn.execute(
            "INSERT OR REPLACE INTO portal_kv (key, value, updated_at) VALUES (?, ?, ?)",
            (_WATERMARK_KEY, str(ts), ts),
        )
        return ts


def _advance_watermark(ended_ms: int) -> None:
    if ended_ms <= 0:
        return
    with db_session() as conn:
        row = conn.execute(
            "SELECT value FROM portal_kv WHERE key = ?", (_WATERMARK_KEY,)
        ).fetchone()
        prev = int(row["value"]) if (row and str(row["value"]).isdigit()) else 0
        if ended_ms > prev:
            conn.execute(
                "INSERT OR REPLACE INTO portal_kv (key, value, updated_at) VALUES (?, ?, ?)",
                (_WATERMARK_KEY, str(ended_ms), now_ms()),
            )


def _read_summary_from_openclaw_sqlite(job_id: str) -> tuple[str, Optional[int], str]:
    """Read-only fallback for deleteAfterRun jobs whose summary was persisted in OpenClaw task_runs."""
    db_file = _openclaw_sqlite_path()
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


def _read_missed_runs_since(since_ms: int) -> list[dict[str, Any]]:
    """Scan OpenClaw's read-only sqlite for cron runs finished after ``since_ms``."""
    db_file = _openclaw_sqlite_path()
    if not db_file.exists():
        return []
    try:
        conn = sqlite3.connect(f"file:{db_file}?mode=ro", uri=True, timeout=2.0)
        try:
            name_map: dict[str, tuple[str, bool]] = {}
            for jid, jname, decl, desc in conn.execute(
                "SELECT job_id, name, declaration_key, description FROM cron_jobs"
            ).fetchall():
                is_sys = bool(decl) or ("[managed-by=" in str(desc or ""))
                name_map[str(jid)] = (str(jname or "定时任务"), is_sys)

            rows = conn.execute(
                """
                SELECT source_id, agent_id, status, started_at, ended_at, terminal_summary, error, detail_json
                FROM task_runs
                WHERE runtime = 'cron' AND ended_at IS NOT NULL AND ended_at > ?
                ORDER BY ended_at ASC
                LIMIT 30
                """,
                (since_ms,),
            ).fetchall()
            out: list[dict[str, Any]] = []
            for r in rows:
                jid = str(r[0] or "").strip()
                if not jid:
                    continue
                jname, is_sys = name_map.get(jid, ("定时提醒", False))
                if is_sys or jname.lower() in _SYSTEM_JOB_NAMES:
                    continue
                summary = str(r[5] or "").strip()
                err = str(r[6] or "").strip()
                if r[7]:
                    try:
                        detail = json.loads(r[7])
                        summary = summary or str(detail.get("summary") or "").strip()
                        err = err or str(detail.get("error") or "").strip()
                    except Exception:
                        pass
                out.append(
                    {
                        "action": "finished",
                        "jobId": jid,
                        "runAtMs": int(r[3]) if r[3] else int(r[4]),
                        "endedAtMs": int(r[4]),
                        "status": str(r[2] or "ok"),
                        "summary": summary,
                        "error": err,
                        "job": {"id": jid, "name": jname, "agentId": str(r[1] or "main")},
                    }
                )
            return out
        finally:
            conn.close()
    except Exception:
        return []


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
    """Process one OpenClaw `cron` finished event and push to BOTH Main Chat and side banner."""
    if payload.get("action") != "finished":
        return False

    job_id = str(payload.get("jobId") or (payload.get("job") or {}).get("id") or "").strip()
    if not job_id:
        return False

    job_meta = payload.get("job") if isinstance(payload.get("job"), dict) else {}
    job_name = str(job_meta.get("name") or payload.get("jobName") or "定时任务").strip()
    job_desc = str(job_meta.get("description") or payload.get("description") or "")
    if job_name.lower() in _SYSTEM_JOB_NAMES:
        return False

    agent_id = str(job_meta.get("agentId") or payload.get("agentId") or "main").strip()
    user_id = _agent_to_user_id(agent_id)
    if not user_id:
        return False

    status = str(payload.get("status") or job_meta.get("state", {}).get("lastRunStatus") or "ok").lower()
    is_briefing_job = ("[managed-by=briefings" in job_desc) or job_name.startswith("时光简报 ·")
    if is_briefing_job and status not in ("error", "failed"):
        # Briefings plugin delivers its own foldable Main Chat card + side banner via /notify/briefing.
        _advance_watermark(int(payload.get("endedAtMs") or now_ms()))
        return False
    summary = str(payload.get("summary") or "").strip()
    error_text = str(payload.get("error") or "").strip()
    run_at_ms = payload.get("runAtMs") or job_meta.get("state", {}).get("lastRunAtMs")
    ended_ms = int(payload.get("endedAtMs") or now_ms())

    if not summary and not error_text:
        fetched_summary, fetched_ts, fetched_err = await _fetch_latest_run_summary(job_id)
        summary = fetched_summary or summary
        error_text = fetched_err or error_text
        if not run_at_ms and fetched_ts:
            run_at_ms = fetched_ts

    _advance_watermark(ended_ms)

    if status in ("error", "failed") or (error_text and not summary):
        dedupe = f"cron:{job_id}:{run_at_ms or 'err'}"
        err_body = f"定时任务「{job_name}」执行失败：{error_text or '请在工作台定时任务中查看记录。'}"
        _, created = push_chat_notification(
            user_id=user_id,
            content=err_body,
            title=f"定时任务异常 · {job_name}",
            source="cron",
            dedupe_key=dedupe,
            also_banner=True,
            banner_preview=error_text or "执行失败，点击查看详情",
        )
        return created

    if _is_silent_summary(summary):
        return False

    dedupe = f"cron:{job_id}:{run_at_ms or uuid.uuid4().hex[:8]}"
    # Unified dual delivery: full content into Main Chat + informative side banner preview
    preview = summary if len(summary) <= 180 else (summary[:177].rstrip() + "…")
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


async def reconcile_missed_cron_runs() -> int:
    """Catch up any cron runs that completed while Portal was restarting or WS was disconnected."""
    since_ms = _get_or_init_watermark()
    missed = await asyncio.to_thread(_read_missed_runs_since, since_ms)
    delivered = 0
    for ev in missed:
        if await handle_cron_finished_event(ev):
            delivered += 1
    return delivered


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
                # Reconcile any runs missed during restart / reconnect before streaming live events
                asyncio.create_task(reconcile_missed_cron_runs())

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
