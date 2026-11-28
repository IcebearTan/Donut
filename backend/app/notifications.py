"""Per-user web notifications (macOS-style side banners + main-chat push) and realtime SSE fanout."""
from __future__ import annotations

import asyncio
import json
import sqlite3
import uuid
from typing import Any, Optional

from .db import db_session, now_ms

VALID_LEVELS = frozenset({"info", "success", "warning"})
VALID_NOTIFY_MODES = frozenset({"auto", "banner", "chat", "both", "silent"})

# Per-user live SSE subscriber queues (strictly scoped by user_id)
_USER_SUBSCRIBERS: dict[str, list[asyncio.Queue[dict[str, Any]]]] = {}


def subscribe_user_events(user_id: str) -> asyncio.Queue[dict[str, Any]]:
    q: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=64)
    _USER_SUBSCRIBERS.setdefault(user_id, []).append(q)
    return q


def unsubscribe_user_events(user_id: str, q: asyncio.Queue[dict[str, Any]]) -> None:
    subs = _USER_SUBSCRIBERS.get(user_id)
    if not subs:
        return
    try:
        subs.remove(q)
    except ValueError:
        pass
    if not subs:
        _USER_SUBSCRIBERS.pop(user_id, None)


def publish_user_event(user_id: str, event: dict[str, Any]) -> int:
    """Broadcast a JSON-serializable event to every open browser tab of ``user_id``."""
    subs = list(_USER_SUBSCRIBERS.get(user_id) or ())
    delivered = 0
    for q in subs:
        try:
            q.put_nowait(event)
            delivered += 1
        except asyncio.QueueFull:
            # Drop oldest item so fresh notifications are never blocked by a stalled tab
            try:
                q.get_nowait()
                q.put_nowait(event)
                delivered += 1
            except Exception:
                pass
        except Exception:
            pass
    return delivered


def _serialize_notification(row: Any) -> dict[str, Any]:
    meta_raw = row["meta_json"] if "meta_json" in row.keys() else "{}"
    try:
        meta = json.loads(meta_raw or "{}")
    except Exception:
        meta = {}
    return {
        "id": row["id"],
        "kind": row["kind"],
        "title": row["title"],
        "body": row["body"],
        "level": row["level"],
        "source": row["source"],
        "action_route": row["action_route"] or "",
        "action_label": row["action_label"] or "",
        "meta": meta if isinstance(meta, dict) else {},
        "dismissed_at": row["dismissed_at"],
        "created_at": row["created_at"],
    }


def _ensure_main_session_id(conn: sqlite3.Connection, user_id: str) -> str:
    row = conn.execute(
        "SELECT id FROM chat_sessions WHERE user_id = ? AND is_main = 1 ORDER BY created_at ASC LIMIT 1",
        (user_id,),
    ).fetchone()
    if row:
        return str(row["id"])
    sid = f"main-{user_id}"
    ts = now_ms()
    conn.execute(
        """
        INSERT INTO chat_sessions (id, user_id, space_type, title, project_id, is_main, created_at, updated_at)
        VALUES (?, ?, 'personal', '主对话', NULL, 1, ?, ?)
        """,
        (sid, user_id, ts, ts),
    )
    return sid


def push_banner_notification(
    *,
    user_id: str,
    title: str,
    body: str = "",
    level: str = "info",
    source: str = "system",
    action_route: str = "",
    action_label: str = "",
    meta: Optional[dict[str, Any]] = None,
    dedupe_key: Optional[str] = None,
) -> tuple[dict[str, Any], bool]:
    """Persist a side-sliding banner notification and fan it out over SSE.
    Returns ``(notification, created)`` where ``created`` is False on dedupe hit."""
    clean_title = (title or "").strip()[:120] or "Donut 提醒"
    clean_body = (body or "").strip()[:1200]
    clean_level = level if level in VALID_LEVELS else "info"
    clean_source = (source or "system").strip()[:32] or "system"
    clean_route = (action_route or "").strip()[:120]
    clean_label = (action_label or "").strip()[:40]
    clean_dedupe = (dedupe_key or "").strip()[:180] or None
    meta_json = json.dumps(meta or {}, ensure_ascii=False)
    nid = f"ntf_{uuid.uuid4().hex[:14]}"
    ts = now_ms()

    with db_session() as conn:
        if clean_dedupe:
            existing = conn.execute(
                "SELECT * FROM user_notifications WHERE user_id = ? AND dedupe_key = ? LIMIT 1",
                (user_id, clean_dedupe),
            ).fetchone()
            if existing:
                return _serialize_notification(existing), False
        try:
            conn.execute(
                """
                INSERT INTO user_notifications
                  (id, user_id, kind, title, body, level, source, action_route, action_label, meta_json, dedupe_key, created_at)
                VALUES (?, ?, 'banner', ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    nid,
                    user_id,
                    clean_title,
                    clean_body,
                    clean_level,
                    clean_source,
                    clean_route,
                    clean_label,
                    meta_json,
                    clean_dedupe,
                    ts,
                ),
            )
        except sqlite3.IntegrityError:
            if clean_dedupe:
                existing = conn.execute(
                    "SELECT * FROM user_notifications WHERE user_id = ? AND dedupe_key = ? LIMIT 1",
                    (user_id, clean_dedupe),
                ).fetchone()
                if existing:
                    return _serialize_notification(existing), False
            raise
        row = conn.execute("SELECT * FROM user_notifications WHERE id = ?", (nid,)).fetchone()

    item = _serialize_notification(row)
    publish_user_event(user_id, {"type": "banner", "notification": item})
    return item, True


def push_chat_notification(
    *,
    user_id: str,
    content: str,
    title: str = "",
    source: str = "cron",
    dedupe_key: Optional[str] = None,
    also_banner: bool = True,
    banner_preview: str = "",
    usage_extra: Optional[dict[str, Any]] = None,
    action_route: str = "#chat",
    action_label: str = "去主对话查看",
    banner_meta: Optional[dict[str, Any]] = None,
) -> tuple[dict[str, Any], bool]:
    """Append an assistant bubble into the user's Main Chat (Portal SQLite only, zero OpenClaw LLM context bloat)
    and stream it live to open tabs. Optionally emits a compact side banner pointing to Main Chat."""
    clean_content = (content or "").strip()
    if not clean_content:
        raise ValueError("通知正文不能为空")
    clean_title = (title or "").strip()[:100]
    clean_source = (source or "cron").strip()[:32] or "cron"
    clean_dedupe = (dedupe_key or "").strip()[:180] or None
    ts = now_ms()

    usage_meta: dict[str, Any] = {"source": clean_source}
    if clean_title:
        usage_meta["notify_title"] = clean_title
    if clean_dedupe:
        usage_meta["dedupe_key"] = clean_dedupe
    if isinstance(usage_extra, dict):
        for k, v in usage_extra.items():
            if k not in ("source", "dedupe_key"):
                usage_meta[k] = v

    msg_id = f"cron_{uuid.uuid4().hex[:14]}"
    with db_session() as conn:
        sid = _ensure_main_session_id(conn, user_id)
        if clean_dedupe:
            # Check recent messages in main session for exact dedupe_key match
            recent = conn.execute(
                """
                SELECT id, role, content, thinking, tools_json, images_json, usage_json, created_at
                FROM chat_messages
                WHERE session_id = ? AND role = 'assistant'
                ORDER BY created_at DESC
                LIMIT 40
                """,
                (sid,),
            ).fetchall()
            for r in recent:
                try:
                    u = json.loads(r["usage_json"] or "{}")
                except Exception:
                    u = {}
                if u.get("dedupe_key") == clean_dedupe:
                    return {
                        "session_id": sid,
                        "message": {
                            "id": r["id"],
                            "role": r["role"],
                            "content": r["content"],
                            "thinking": r["thinking"],
                            "tools": json.loads(r["tools_json"] or "[]"),
                            "images": json.loads(r["images_json"] or "[]"),
                            "usage": u,
                            "created_at": r["created_at"],
                        },
                    }, False

        conn.execute(
            """
            INSERT INTO chat_messages
              (id, session_id, role, content, thinking, tools_json, images_json, usage_json, created_at)
            VALUES (?, ?, 'assistant', ?, '', '[]', '[]', ?, ?)
            """,
            (msg_id, sid, clean_content, json.dumps(usage_meta, ensure_ascii=False), ts),
        )
        conn.execute(
            "UPDATE chat_sessions SET updated_at = ? WHERE id = ?",
            (ts, sid),
        )

    message_obj = {
        "id": msg_id,
        "role": "assistant",
        "content": clean_content,
        "thinking": "",
        "tools": [],
        "images": [],
        "usage": usage_meta,
        "created_at": ts,
    }
    publish_user_event(
        user_id,
        {
            "type": "chat_message",
            "session_id": sid,
            "message": message_obj,
            "title": clean_title,
        },
    )

    banner_item: Optional[dict[str, Any]] = None
    if also_banner:
        preview = (banner_preview or "").strip()
        if not preview:
            first_line = next((ln.strip() for ln in clean_content.splitlines() if ln.strip()), "")
            preview = (first_line[:120] + "…") if len(first_line) > 120 else first_line
        banner_title = clean_title or "Donut 定时提醒"
        banner_dedupe = f"{clean_dedupe}:hint" if clean_dedupe else None
        banner_item, _ = push_banner_notification(
            user_id=user_id,
            title=banner_title,
            body=preview,
            level="warning" if "异常" in banner_title else "info",
            source=clean_source,
            action_route=action_route or "#chat",
            action_label=action_label or "去主对话查看",
            meta={"session_id": sid, "message_id": msg_id, **(banner_meta or {})},
            dedupe_key=banner_dedupe,
        )

    return {"session_id": sid, "message": message_obj, "banner": banner_item}, True


def list_active_notifications(user_id: str, limit: int = 12) -> list[dict[str, Any]]:
    safe_limit = max(1, min(30, int(limit)))
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT * FROM user_notifications
            WHERE user_id = ? AND dismissed_at IS NULL
            ORDER BY created_at DESC
            LIMIT ?
            """,
            (user_id, safe_limit),
        ).fetchall()
    return [_serialize_notification(r) for r in rows]


def dismiss_notification(user_id: str, notification_id: str) -> bool:
    ts = now_ms()
    with db_session() as conn:
        cur = conn.execute(
            """
            UPDATE user_notifications
            SET dismissed_at = ?
            WHERE id = ? AND user_id = ? AND dismissed_at IS NULL
            """,
            (ts, notification_id, user_id),
        )
        changed = cur.rowcount > 0
    if changed:
        publish_user_event(user_id, {"type": "banner_dismissed", "id": notification_id})
    return changed


def dismiss_all_notifications(user_id: str) -> int:
    ts = now_ms()
    with db_session() as conn:
        cur = conn.execute(
            """
            UPDATE user_notifications
            SET dismissed_at = ?
            WHERE user_id = ? AND dismissed_at IS NULL
            """,
            (ts, user_id),
        )
        count = cur.rowcount
    if count > 0:
        publish_user_event(user_id, {"type": "banner_dismissed_all"})
    return count


def list_cron_notify_modes(user_id: str) -> dict[str, str]:
    with db_session() as conn:
        rows = conn.execute(
            "SELECT job_id, notify_mode FROM cron_notify_prefs WHERE user_id = ?",
            (user_id,),
        ).fetchall()
    return {str(r["job_id"]): str(r["notify_mode"]) for r in rows}


def get_cron_notify_mode(user_id: str, job_id: str) -> str:
    with db_session() as conn:
        row = conn.execute(
            "SELECT notify_mode FROM cron_notify_prefs WHERE user_id = ? AND job_id = ?",
            (user_id, job_id),
        ).fetchone()
    if row and row["notify_mode"] in VALID_NOTIFY_MODES:
        return str(row["notify_mode"])
    return "auto"


def set_cron_notify_mode(user_id: str, job_id: str, mode: str) -> str:
    clean = (mode or "auto").strip().lower()
    if clean not in VALID_NOTIFY_MODES:
        clean = "auto"
    ts = now_ms()
    with db_session() as conn:
        conn.execute(
            """
            INSERT INTO cron_notify_prefs (user_id, job_id, notify_mode, updated_at)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id, job_id) DO UPDATE SET notify_mode = excluded.notify_mode, updated_at = excluded.updated_at
            """,
            (user_id, job_id, clean, ts),
        )
    return clean


def delete_cron_notify_mode(user_id: str, job_id: str) -> None:
    with db_session() as conn:
        conn.execute(
            "DELETE FROM cron_notify_prefs WHERE user_id = ? AND job_id = ?",
            (user_id, job_id),
        )
