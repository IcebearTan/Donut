"""Stage 3a: Declarative database automations, 30-revision undo snapshots, and dry-run batch helper.

Enables Notion-grade field triggers (e.g., entering `complete` status group automatically
sets `completed_at = $today`; leaving `complete` clears `completed_at`) inside the same
ACID transaction as the record write.
"""
from __future__ import annotations

import json
import sqlite3
import time
import uuid
from typing import Any

from .types import now_cn_iso, today_cn_str

MAX_REVISIONS_PER_RECORD = 30


def _now_ms() -> int:
    return int(time.time() * 1000)


def resolve_dynamic_token(val: Any, *, actor: str = "user") -> Any:
    """Resolve dynamic template/automation placeholders (`$today`, `$now`, `$actor`)."""
    if isinstance(val, str):
        if val == "$today":
            return today_cn_str()
        if val == "$now":
            return now_cn_iso()
        if val == "$actor":
            return actor
    return val


def create_automation(
    conn: sqlite3.Connection,
    ds_id: str,
    *,
    name: str,
    trigger: dict[str, Any],
    actions: list[dict[str, Any]],
    condition: dict[str, Any] | None = None,
    enabled: bool = True,
) -> dict[str, Any]:
    aid = f"auto_{uuid.uuid4().hex[:8]}"
    ts = _now_ms()
    conn.execute(
        """
        INSERT INTO automations(id, data_source_id, name, enabled, trigger_json, condition_json, actions_json, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            aid,
            ds_id,
            (name or "").strip()[:80],
            1 if enabled else 0,
            json.dumps(trigger, ensure_ascii=False),
            json.dumps(condition or {}, ensure_ascii=False),
            json.dumps(actions, ensure_ascii=False),
            ts,
            ts,
        ),
    )
    row = dict(conn.execute("SELECT * FROM automations WHERE id = ?", (aid,)).fetchone())
    row["trigger"] = json.loads(row.pop("trigger_json"))
    row["condition"] = json.loads(row.pop("condition_json"))
    row["actions"] = json.loads(row.pop("actions_json"))
    return row


def _status_group_of(prop_def: dict[str, Any], option_id: Any) -> str | None:
    if not option_id:
        return None
    groups = (prop_def.get("config") or {}).get("groups") or {}
    for g_name, ids in groups.items():
        if option_id in (ids or []):
            return g_name
    return None


def _find_prop(props_by_id: dict[str, dict[str, Any]], token: str) -> dict[str, Any] | None:
    if token in props_by_id:
        return props_by_id[token]
    for p in props_by_id.values():
        if p["key"] == token or p["name"] == token:
            return p
    return None


def evaluate_field_automations(
    conn: sqlite3.Connection,
    ds_id: str,
    props_by_id: dict[str, dict[str, Any]],
    *,
    event_kind: str,
    old_props: dict[str, Any],
    new_props: dict[str, Any],
    actor: str = "user",
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Evaluate enabled automations for `ds_id` and return `(patch_by_prop_id, side_effects)`.

    Supported triggers:
      - `{"on": "record.created"}`
      - `{"on": "prop.changed", "property": "<key|id|name>"}`
      - `{"on": "status.group_entered", "property": "<key|id>", "group": "complete"}`
      - `{"on": "status.group_left", "property": "<key|id>", "group": "complete"}`
    Supported actions:
      - `{"do": "set_prop", "property": "...", "value": "$today", "only_if_empty": true}`
      - `{"do": "clear_prop", "property": "..."}`
      - `{"do": "emit_notify", "title": "...", "level": "info"}`
    """
    rows = conn.execute(
        "SELECT * FROM automations WHERE data_source_id = ? AND enabled = 1 ORDER BY created_at ASC",
        (ds_id,),
    ).fetchall()
    if not rows:
        return {}, []

    patches: dict[str, Any] = {}
    side_effects: list[dict[str, Any]] = []

    for row in rows:
        trig = json.loads(row["trigger_json"] or "{}")
        actions = json.loads(row["actions_json"] or "[]")
        on = str(trig.get("on") or "")
        matched = False

        if on == "record.created" and event_kind == "created":
            matched = True
        elif on == "prop.changed":
            p = _find_prop(props_by_id, str(trig.get("property") or ""))
            if p and old_props.get(p["id"]) != new_props.get(p["id"]):
                matched = True
        elif on in ("status.group_entered", "status.group_left"):
            p = _find_prop(props_by_id, str(trig.get("property") or ""))
            target_group = str(trig.get("group") or "")
            if p and p["type"] == "status":
                old_g = _status_group_of(p, old_props.get(p["id"]))
                new_g = _status_group_of(p, new_props.get(p["id"]))
                if on == "status.group_entered" and old_g != target_group and new_g == target_group:
                    matched = True
                elif on == "status.group_left" and old_g == target_group and new_g != target_group:
                    matched = True

        if not matched:
            continue

        for act in actions:
            do = str(act.get("do") or "")
            if do == "set_prop":
                tp = _find_prop(props_by_id, str(act.get("property") or ""))
                if not tp:
                    continue
                if act.get("only_if_empty") and new_props.get(tp["id"]) not in (None, "", []):
                    continue
                patches[tp["id"]] = resolve_dynamic_token(act.get("value"), actor=actor)
            elif do == "clear_prop":
                tp = _find_prop(props_by_id, str(act.get("property") or ""))
                if tp:
                    patches[tp["id"]] = None
            elif do == "emit_notify":
                side_effects.append({
                    "kind": "emit_notify",
                    "automation_id": row["id"],
                    "title": str(act.get("title") or row["name"]),
                    "level": str(act.get("level") or "info"),
                })

    return patches, side_effects


def save_revision(
    conn: sqlite3.Connection,
    record_row: dict[str, Any],
    *,
    actor: str = "user",
    reason: str = "",
) -> None:
    """Persist a point-in-time record snapshot and trim history to rolling 30 revisions."""
    rec_id = record_row["id"]
    rev = int(record_row["revision"])
    snap = {
        "title": record_row["title"],
        "icon": record_row["icon"],
        "cover": record_row["cover"],
        "parent_record_id": record_row["parent_record_id"],
        "props_json": record_row["props_json"],
        "body_md": record_row["body_md"],
        "lifecycle": record_row["lifecycle"],
        "archive_batch": record_row["archive_batch"],
    }
    conn.execute(
        """
        INSERT OR REPLACE INTO record_revisions(record_id, revision, actor, reason, snapshot_json, created_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (rec_id, rev, actor, reason[:160], json.dumps(snap, ensure_ascii=False), _now_ms()),
    )
    conn.execute(
        """
        DELETE FROM record_revisions
        WHERE record_id = ?
          AND revision NOT IN (
              SELECT revision FROM record_revisions
              WHERE record_id = ?
              ORDER BY revision DESC
              LIMIT ?
          )
        """,
        (rec_id, rec_id, MAX_REVISIONS_PER_RECORD),
    )


def list_revisions(conn: sqlite3.Connection, record_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT record_id, revision, actor, reason, created_at FROM record_revisions WHERE record_id = ? ORDER BY revision DESC",
        (record_id,),
    ).fetchall()
    return [dict(r) for r in rows]


def load_revision_snapshot(conn: sqlite3.Connection, record_id: str, revision: int) -> dict[str, Any] | None:
    row = conn.execute(
        "SELECT snapshot_json FROM record_revisions WHERE record_id = ? AND revision = ?",
        (record_id, revision),
    ).fetchone()
    return json.loads(row["snapshot_json"]) if row else None
