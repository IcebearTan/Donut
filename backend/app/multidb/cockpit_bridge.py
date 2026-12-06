"""Bridge backing 项目驾驶舱 (Project Cockpit) directly on Donut MultiDB (`projects` & `tasks`).

Guarantees Single Source of Truth:
- Projects & tasks created via Cockpit or MultiDB share the exact same SQLite records.
- Automatically migrates legacy `VAULT_DIR/<uid>/workbench/cockpit.json` once if present.
- Preserves 100% backward compatibility with existing Cockpit REST & Agent APIs.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

from .. import config
from ..plugin_bus import build_linked_context, merge_bus_results
from .hq_preset import (
    CANONICAL_PROJECT_DOMAINS,
    ensure_hq_preset,
    normalize_project_domain,
    normalize_project_status,
)
from .records_service import create_record, get_record, update_record
from .schema_service import get_data_source
from .storage import PRIVATE_SCOPE, repo_session
from .task_sync import emit_task_deleted_event, emit_task_transition, snapshot_task_state

_ALLOWED_DOMAINS = frozenset(CANONICAL_PROJECT_DOMAINS)
_ALLOWED_DDL_NATURES = frozenset({"已确认硬截止", "个人计划", "待确认"})
_ALLOWED_TASK_STATUSES = frozenset({"待整理", "待办", "进行中", "等待中", "已完成"})


def _sync_vault_dir(vault_dir: Path | None) -> Path:
    prev = config.VAULT_DIR
    if vault_dir is not None and vault_dir != config.VAULT_DIR:
        config.VAULT_DIR = vault_dir
    return prev


def _date_str(val: Any) -> str:
    if isinstance(val, dict):
        return str(val.get("start") or "")[:10]
    return str(val or "")[:10]


def _parse_meta(raw: Any) -> dict[str, Any]:
    if not raw or not isinstance(raw, str):
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _find_record_by_cockpit_id(conn: sqlite3.Connection, ds_id: str, cid: str) -> str | None:
    if not cid:
        return None
    row = conn.execute(
        """
        SELECT id FROM records
        WHERE data_source_id = ? AND lifecycle != 'trashed'
          AND (id = ? OR source_ref = ? OR source_ref = ?)
        LIMIT 1
        """,
        (ds_id, cid, f"cockpit:{cid}", cid),
    ).fetchone()
    return row["id"] if row else None


def _cockpit_id_of(rec: dict[str, Any]) -> str:
    sref = str(rec.get("source_ref") or "")
    if sref.startswith("cockpit:"):
        return sref[len("cockpit:"):]
    return str(rec["id"])


def _build_opt_map(ds: dict[str, Any]) -> dict[str, str]:
    out: dict[str, str] = {}
    for prop in ds.get("properties") or []:
        for opt in (prop.get("config") or {}).get("options") or []:
            if isinstance(opt, dict) and opt.get("id") and opt.get("name"):
                out[str(opt["id"])] = str(opt["name"])
    return out


def _opt_name(val: Any, opt_map: dict[str, str], default: str = "") -> str:
    s = str(val or "")
    return opt_map.get(s, s) or default


def _project_record_to_cockpit(
    rec: dict[str, Any], tasks: list[dict[str, Any]], opt_map: dict[str, str]
) -> dict[str, Any]:
    p = rec.get("props_by_key") or {}
    meta = _parse_meta(p.get("cockpit_meta"))
    ddl_date = _date_str(p.get("ddl_date"))
    ddl = {"label": str(p.get("ddl_label") or "硬截止"), "date": ddl_date} if ddl_date else None
    snap = meta.get("snapshot") if isinstance(meta.get("snapshot"), dict) else {}
    return {
        "id": _cockpit_id_of(rec),
        "record_id": rec["id"],
        "name": rec["title"],
        "domain": normalize_project_domain(_opt_name(p.get("domain"), opt_map, "造物")),
        "status": normalize_project_status(_opt_name(p.get("status"), opt_map, "推进中")),
        "north_star": str(p.get("north_star") or ""),
        "ddl": ddl,
        "next_node": {
            "date": str(p.get("next_node_date") or "待排期") or "待排期",
            "label": str(p.get("next_node_label") or "暂无下一步节点") or "暂无下一步节点",
        },
        "phases": list(meta.get("phases") or []),
        "archived_wins": int(p.get("archived_wins") or 0),
        "snapshot": {
            "facts": list(snap.get("facts") or []),
            "blockers": list(snap.get("blockers") or []),
            "decisions": list(snap.get("decisions") or []),
        },
        "tasks": tasks,
        "history": list(meta.get("history") or []),
        "sort_order": int(meta.get("sort_order") or 0),
        "created_at": int(rec.get("created_at") or 0),
        "updated_at": int(rec.get("updated_at") or 0),
    }


def _task_record_to_cockpit(rec: dict[str, Any], opt_map: dict[str, str]) -> dict[str, Any]:
    p = rec.get("props_by_key") or {}
    status = _opt_name(p.get("status"), opt_map, "待办")
    if status == "待整理":
        status = "待办"
    completed_at = _date_str(p.get("completed_at")) if status == "已完成" else ""
    completed_time = str(p.get("completed_time") or "") if status == "已完成" else ""
    return {
        "id": _cockpit_id_of(rec),
        "record_id": rec["id"],
        "group": str(p.get("group_name") or "常规推进") or "常规推进",
        "title": rec["title"],
        "status": status,
        "deadline": _date_str(p.get("deadline")),
        "deadline_nature": _opt_name(p.get("deadline_nature"), opt_map, "待确认"),
        "parked": bool(p.get("parked", False)) and status != "已完成",
        "note": str(p.get("progress_note") or ""),
        "completed_at": completed_at,
        "completed_time": completed_time,
        "created_at": int(rec.get("created_at") or 0),
        "updated_at": int(rec.get("updated_at") or 0),
    }


def _render_snapshot_md(proj: dict[str, Any]) -> str:
    snap = proj.get("snapshot") or {}
    parts: list[str] = []
    for title, key in (("已确认事实", "facts"), ("当前卡点", "blockers"), ("关键决策", "decisions")):
        items = [str(x).strip() for x in (snap.get(key) or []) if str(x).strip()]
        if items:
            parts.append(f"## {title}\n" + "\n".join(f"- {x}" for x in items))
    return "\n\n".join(parts)


def _upsert_project_in_conn(conn: sqlite3.Connection, proj: dict[str, Any], *, actor: str) -> str:
    proj_ds = get_data_source(conn, "projects")
    safe_domain = normalize_project_domain(proj.get("domain"), default="造物")
    safe_status = normalize_project_status(proj.get("status"), default="推进中")
    meta = {
        "phases": proj.get("phases") or [],
        "snapshot": proj.get("snapshot") or {"facts": [], "blockers": [], "decisions": []},
        "history": proj.get("history") or [],
        "sort_order": int(proj.get("sort_order") or 0),
    }
    ddl = proj.get("ddl") if isinstance(proj.get("ddl"), dict) else None
    nn = proj.get("next_node") if isinstance(proj.get("next_node"), dict) else {}
    props: dict[str, Any] = {
        "domain": safe_domain,
        "status": safe_status,
        "north_star": str(proj.get("north_star") or ""),
        "ddl_date": {"start": ddl["date"]} if (ddl and ddl.get("date")) else None,
        "ddl_label": str(ddl.get("label") or "") if (ddl and ddl.get("date")) else "",
        "next_node_date": str(nn.get("date") or "待排期"),
        "next_node_label": str(nn.get("label") or "暂无下一步节点"),
        "archived_wins": int(proj.get("archived_wins") or 0),
        "cockpit_meta": json.dumps(meta, ensure_ascii=False),
    }
    existing_id = _find_record_by_cockpit_id(conn, proj_ds["id"], str(proj.get("id") or ""))
    body_md = _render_snapshot_md(proj)
    if existing_id:
        cur = get_record(conn, existing_id)
        keep_body = body_md if body_md else str(cur.get("body_md") or "")
        update_record(conn, existing_id, title=proj["name"], props=props, body_md=keep_body, actor=actor)
        return existing_id
    rec = create_record(
        conn, proj_ds["id"], title=proj["name"], props=props, body_md=body_md,
        source_ref=f"cockpit:{proj['id']}", actor=actor,
    )
    return rec["id"]


def _upsert_task_in_conn(
    conn: sqlite3.Connection,
    proj_rec_id: str,
    task: dict[str, Any],
    *,
    actor: str,
    transitions: list[tuple[dict[str, Any] | None, dict[str, Any]]] | None = None,
) -> str:
    task_ds = get_data_source(conn, "tasks")
    status = str(task.get("status") or "待办")
    if status not in _ALLOWED_TASK_STATUSES:
        status = "待办"
    nat = str(task.get("deadline_nature") or "待确认")
    if nat not in _ALLOWED_DDL_NATURES:
        nat = "待确认"
    props: dict[str, Any] = {
        "group_name": str(task.get("group") or "常规推进"),
        "status": status,
        "deadline": {"start": task["deadline"]} if task.get("deadline") else None,
        "deadline_nature": nat,
        "parked": bool(task.get("parked", False)) and status != "已完成",
        "archived": False,
        "progress_note": str(task.get("note") or ""),
        "completed_at": {"start": task["completed_at"]} if (status == "已完成" and task.get("completed_at")) else None,
        "completed_time": str(task.get("completed_time") or "") if status == "已完成" else "",
        "project": [proj_rec_id],
    }
    existing_id = _find_record_by_cockpit_id(
        conn, task_ds["id"], str(task.get("record_id") or task.get("id") or "")
    )
    if existing_id:
        old_snap = snapshot_task_state(conn, get_record(conn, existing_id), task_ds) if transitions is not None else None
        updated = update_record(conn, existing_id, title=task["title"], props=props, actor=actor)
        task["record_id"] = existing_id
        if transitions is not None:
            transitions.append((old_snap, snapshot_task_state(conn, updated, task_ds)))
        return existing_id
    rec = create_record(
        conn, task_ds["id"], title=task["title"], props=props,
        source_ref=f"cockpit:{task['id']}", actor=actor,
    )
    task["record_id"] = rec["id"]
    if transitions is not None:
        transitions.append((None, snapshot_task_state(conn, rec, task_ds)))
    return rec["id"]


def _maybe_migrate_legacy_json(conn: sqlite3.Connection, user_id: str, legacy_path: Path | None) -> None:
    if not legacy_path or not legacy_path.is_file():
        return
    proj_ds = get_data_source(conn, "projects")
    cnt = conn.execute(
        "SELECT COUNT(*) FROM records WHERE data_source_id = ? AND lifecycle != 'trashed'",
        (proj_ds["id"],),
    ).fetchone()[0]
    if cnt > 0:
        return
    try:
        raw = json.loads(legacy_path.read_text(encoding="utf-8"))
    except Exception:
        return
    for item in (raw.get("projects") or []):
        if not isinstance(item, dict) or not item.get("name"):
            continue
        pid = _upsert_project_in_conn(conn, item, actor=user_id)
        for t in (item.get("tasks") or []):
            if isinstance(t, dict) and t.get("title"):
                _upsert_task_in_conn(conn, pid, t, actor=user_id)


def load_cockpit_doc_from_multidb(
    user_id: str, *, vault_dir: Path | None = None, legacy_path: Path | None = None
) -> dict[str, Any]:
    prev = _sync_vault_dir(vault_dir)
    try:
        with repo_session(user_id, scope=PRIVATE_SCOPE) as conn:
            ensure_hq_preset(conn, actor=user_id)
            _maybe_migrate_legacy_json(conn, user_id, legacy_path)
            proj_ds = get_data_source(conn, "projects")
            task_ds = get_data_source(conn, "tasks")
            proj_opts = _build_opt_map(proj_ds)
            task_opts = _build_opt_map(task_ds)

            proj_rows = conn.execute(
                "SELECT id FROM records WHERE data_source_id = ? AND lifecycle = 'active' ORDER BY sort_key, created_at",
                (proj_ds["id"],),
            ).fetchall()
            task_rows = conn.execute(
                "SELECT id FROM records WHERE data_source_id = ? AND lifecycle = 'active' ORDER BY sort_key, created_at",
                (task_ds["id"],),
            ).fetchall()

            tasks_by_proj: dict[str, list[dict[str, Any]]] = {}
            max_ts = 0
            for tr in task_rows:
                trec = get_record(conn, tr["id"])
                p = trec.get("props_by_key") or {}
                if bool(p.get("archived")):
                    continue
                max_ts = max(max_ts, int(trec.get("updated_at") or 0))
                ctask = _task_record_to_cockpit(trec, task_opts)
                for pid in (p.get("project") or []):
                    tasks_by_proj.setdefault(str(pid), []).append(ctask)

            projects: list[dict[str, Any]] = []
            for pr in proj_rows:
                prec = get_record(conn, pr["id"])
                max_ts = max(max_ts, int(prec.get("updated_at") or 0))
                projects.append(_project_record_to_cockpit(prec, tasks_by_proj.get(prec["id"], []), proj_opts))

            return {"version": 2, "storage": "multidb", "updated_at": max_ts, "projects": projects}
    finally:
        config.VAULT_DIR = prev


def sync_cockpit_doc_to_multidb(
    user_id: str,
    doc: dict[str, Any],
    *,
    vault_dir: Path | None = None,
    delete_missing: bool = False,
) -> dict[str, Any]:
    """Persist normalized Cockpit doc into MultiDB `projects` & `tasks` records and emit domain events."""
    prev = _sync_vault_dir(vault_dir)
    transitions: list[tuple[dict[str, Any] | None, dict[str, Any]]] = []
    deleted_tasks: list[tuple[str, str]] = []
    try:
        with repo_session(user_id, scope=PRIVATE_SCOPE) as conn:
            ensure_hq_preset(conn, actor=user_id)
            proj_ds = get_data_source(conn, "projects")
            task_ds = get_data_source(conn, "tasks")

            kept_proj_ids: set[str] = set()
            kept_task_ids: set[str] = set()
            for proj in (doc.get("projects") or []):
                prec_id = _upsert_project_in_conn(conn, proj, actor=user_id)
                proj["record_id"] = prec_id
                kept_proj_ids.add(prec_id)
                for task in (proj.get("tasks") or []):
                    trec_id = _upsert_task_in_conn(
                        conn, prec_id, task, actor=user_id, transitions=transitions
                    )
                    kept_task_ids.add(trec_id)

            if delete_missing:
                for pr in conn.execute(
                    "SELECT id FROM records WHERE data_source_id = ? AND lifecycle = 'active'",
                    (proj_ds["id"],),
                ).fetchall():
                    if pr["id"] not in kept_proj_ids:
                        conn.execute("UPDATE records SET lifecycle = 'trashed' WHERE id = ?", (pr["id"],))
                for tr in conn.execute(
                    "SELECT id FROM records WHERE data_source_id = ? AND lifecycle = 'active'",
                    (task_ds["id"],),
                ).fetchall():
                    if tr["id"] not in kept_task_ids:
                        trec = get_record(conn, tr["id"])
                        if not bool((trec.get("props_by_key") or {}).get("archived")):
                            conn.execute("UPDATE records SET lifecycle = 'trashed' WHERE id = ?", (tr["id"],))
                            deleted_tasks.append((str(tr["id"]), _cockpit_id_of(trec)))
        # Emit post-commit events while VAULT_DIR is still synced for focus.json resolution
        ctx_list = [
            emit_task_transition(user_id, old_s, new_s, actor=user_id, scope=PRIVATE_SCOPE)
            for old_s, new_s in transitions
        ]
        for rid, cid in deleted_tasks:
            ctx_list.append(emit_task_deleted_event(user_id, rid, cockpit_id=cid, actor=user_id))
        return merge_bus_results(ctx_list) if ctx_list else build_linked_context()
    finally:
        config.VAULT_DIR = prev
