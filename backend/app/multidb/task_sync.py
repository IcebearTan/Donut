"""Bidirectional MultiDB `tasks` <-> Official Plugin (`focus`, `cockpit`) synchronization hooks."""
from __future__ import annotations

import sqlite3
from typing import Any

from ..plugin_bus import (
    PluginEvent,
    build_linked_context,
    emit_event,
    is_in_sync_origin,
    register_subscriber,
)
from .records_service import RecordError, get_record, update_record
from .schema_service import get_data_source
from .storage import PRIVATE_SCOPE, get_repo_path, repo_session

_DONE_STATUS = "已完成"
_REOPEN_STATUS = "进行中"


def _build_option_name_map(ds: dict[str, Any]) -> dict[str, str]:
    out: dict[str, str] = {}
    for prop in ds.get("properties") or []:
        for opt in (prop.get("config") or {}).get("options") or []:
            if isinstance(opt, dict) and opt.get("id") and opt.get("name"):
                out[str(opt["id"])] = str(opt["name"])
    return out


def resolve_task_status_name(rec: dict[str, Any], opt_map: dict[str, str]) -> str:
    raw = str((rec.get("props_by_key") or {}).get("status") or "").strip()
    return opt_map.get(raw, raw)


def _date_start(val: Any) -> str:
    if isinstance(val, dict):
        return str(val.get("start") or "")[:10]
    return str(val or "")[:10]


def _extract_cockpit_id(rec: dict[str, Any]) -> str:
    sref = str(rec.get("source_ref") or "")
    if sref.startswith("cockpit:"):
        return sref[len("cockpit:"):]
    return ""


def snapshot_task_state(
    conn: sqlite3.Connection, rec: dict[str, Any], ds: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Capture a lightweight snapshot of a MultiDB `tasks` record for post-commit event emission."""
    if ds is None:
        ds = get_data_source(conn, rec["data_source_id"])
    opt_map = _build_option_name_map(ds)
    p = rec.get("props_by_key") or {}
    return {
        "record_id": str(rec["id"]),
        "cockpit_id": _extract_cockpit_id(rec),
        "ds_slug": str(ds.get("slug") or ""),
        "title": str(rec.get("title") or ""),
        "status": resolve_task_status_name(rec, opt_map),
        "progress_note": str(p.get("progress_note") or ""),
        "deadline": _date_start(p.get("deadline")),
        "archived": bool(p.get("archived", False)),
        "lifecycle": str(rec.get("lifecycle") or "active"),
    }


def emit_task_transition(
    user_id: str,
    old_snap: dict[str, Any] | None,
    new_snap: dict[str, Any],
    *,
    actor: str = "user",
    scope: str = PRIVATE_SCOPE,
) -> dict[str, Any]:
    """Emit the appropriate `task.*` domain event AFTER the SQLite transaction has committed."""
    if scope != PRIVATE_SCOPE or new_snap.get("ds_slug") != "tasks":
        return build_linked_context()

    old_status = (old_snap or {}).get("status", "")
    new_status = new_snap.get("status", "")
    old_archived = bool((old_snap or {}).get("archived", False))
    new_archived = bool(new_snap.get("archived", False))
    new_life = new_snap.get("lifecycle", "active")

    event_name: str | None = None
    if new_life in ("trashed", "deleted") or (new_archived and not old_archived):
        event_name = "task.deleted"
    elif new_status == _DONE_STATUS and old_status != _DONE_STATUS:
        event_name = "task.completed"
    elif old_status == _DONE_STATUS and new_status != _DONE_STATUS:
        event_name = "task.reopened"
    elif old_snap is not None:
        changed = any(
            old_snap.get(k) != new_snap.get(k)
            for k in ("title", "status", "progress_note", "deadline")
        )
        if changed:
            event_name = "task.updated"

    if not event_name:
        return build_linked_context()

    res = emit_event(
        PluginEvent(
            name=event_name,
            user_id=user_id,
            origin="multidb_task",
            actor=actor,
            payload={
                "record_id": new_snap["record_id"],
                "cockpit_id": new_snap.get("cockpit_id", ""),
                "title": new_snap.get("title", ""),
                "status": new_status,
                "done": new_status == _DONE_STATUS,
                "progress_note": new_snap.get("progress_note", ""),
                "deadline": new_snap.get("deadline", ""),
            },
        )
    )
    return build_linked_context(
        auto_synced=res["auto_synced"],
        sync_warnings=res["sync_warnings"] or None,
    )


def emit_task_deleted_event(
    user_id: str,
    record_id: str,
    *,
    cockpit_id: str = "",
    actor: str = "user",
) -> dict[str, Any]:
    res = emit_event(
        PluginEvent(
            name="task.deleted",
            user_id=user_id,
            origin="multidb_task",
            actor=actor,
            payload={"record_id": record_id, "cockpit_id": cockpit_id},
        )
    )
    return build_linked_context(
        auto_synced=res["auto_synced"],
        sync_warnings=res["sync_warnings"] or None,
    )


def sync_task_from_focus_toggle(event: PluginEvent) -> list[dict[str, Any]]:
    """Subscriber for `focus.item_toggled`: write `done` state back to the linked MultiDB task."""
    if is_in_sync_origin("multidb_task"):
        return []
    payload = event.payload or {}
    source_kind = str(payload.get("source_kind") or "").strip().lower()
    record_id = str(payload.get("source_record_id") or "").strip()
    if not record_id or source_kind not in ("", "multidb_task"):
        return []

    db_path = get_repo_path(event.user_id, scope=PRIVATE_SCOPE)
    if not db_path.is_file():
        return []

    done = bool(payload.get("done", False))
    target_status = _DONE_STATUS if done else _REOPEN_STATUS

    with repo_session(event.user_id, scope=PRIVATE_SCOPE) as conn:
        try:
            task_ds = get_data_source(conn, "tasks")
        except Exception:
            return []
        try:
            rec = get_record(conn, record_id)
        except RecordError:
            row = conn.execute(
                """
                SELECT id FROM records
                WHERE data_source_id = ? AND lifecycle = 'active'
                  AND (source_ref = ? OR source_ref = ?)
                LIMIT 1
                """,
                (task_ds["id"], f"cockpit:{record_id}", record_id),
            ).fetchone()
            if not row:
                return []
            rec = get_record(conn, str(row["id"]))

        if rec["data_source_id"] != task_ds["id"] or rec.get("lifecycle") != "active":
            return []

        opt_map = _build_option_name_map(task_ds)
        cur_status = resolve_task_status_name(rec, opt_map)
        if cur_status == target_status:
            return []

        patch_props: dict[str, Any] = {"status": target_status}
        if not done:
            patch_props["completed_at"] = None
            patch_props["completed_time"] = ""
        update_record(
            conn,
            rec["id"],
            props=patch_props,
            actor=event.actor,
            reason="focus_item_toggled",
        )
        return [
            {
                "module": "multidb",
                "entity": "task",
                "action": "completed" if done else "reopened",
                "record_id": rec["id"],
                "status": target_status,
            }
        ]


register_subscriber("focus.item_toggled", "multidb.sync_task_from_focus", sync_task_from_focus_toggle)
