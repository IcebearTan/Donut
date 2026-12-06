"""Official Donut 项目驾驶舱 (Project Cockpit) storage & domain logic.

Strictly isolated per user under `VAULT_DIR / <user_id> / workbench / cockpit.json`.
All mutations use atomic `.tmp` + `os.replace()` writes and UTC+8 (`Asia/Shanghai`) calendar dates.
"""
from __future__ import annotations

import datetime
import json
import os
import re
import uuid
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from . import config
from .config import get_user_vault_root
from .db import now_ms

VAULT_DIR = config.VAULT_DIR
_INITIAL_VAULT_DIR = VAULT_DIR


def _effective_vault_dir() -> Path:
    return VAULT_DIR if VAULT_DIR != _INITIAL_VAULT_DIR else config.VAULT_DIR
from .edition import get_edition
from .multidb.cockpit_bridge import (
    load_cockpit_doc_from_multidb,
    sync_cockpit_doc_to_multidb,
)
from .multidb.hq_preset import (
    CANONICAL_PROJECT_DOMAINS,
    normalize_project_domain,
    normalize_project_status,
)

TZ_CN = datetime.timezone(datetime.timedelta(hours=8))
VALID_TASK_STATUSES = ("待办", "进行中", "等待中", "已完成")
VALID_DEADLINE_NATURES = ("已确认硬截止", "个人计划", "待确认")
VALID_PHASE_STATES = ("done", "active", "next")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
SLUG_RE = re.compile(r"[^a-zA-Z0-9\u4e00-\u9fff_-]+")


def today_cn_str() -> str:
    return datetime.datetime.now(TZ_CN).strftime("%Y-%m-%d")


def now_cn_hm() -> str:
    return datetime.datetime.now(TZ_CN).strftime("%H:%M")


def get_cockpit_path(user_id: str) -> Path:
    root = get_user_vault_root(user_id, vault_dir=_effective_vault_dir()) / "workbench"
    root.mkdir(parents=True, exist_ok=True)
    return root / "cockpit.json"


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(str(tmp), str(path))


def _clean_date(raw: Any) -> str:
    val = str(raw or "").strip()[:10]
    if not val or not DATE_RE.fullmatch(val):
        return ""
    try:
        datetime.date.fromisoformat(val)
        return val
    except ValueError:
        return ""


def _days_left(date_str: str, ref_today: str) -> int | None:
    clean = _clean_date(date_str)
    if not clean:
        return None
    try:
        d = datetime.date.fromisoformat(clean)
        t = datetime.date.fromisoformat(ref_today)
        return (d - t).days
    except ValueError:
        return None


def _make_id(prefix: str, raw: Any = "") -> str:
    s = SLUG_RE.sub("-", str(raw or "").strip()).strip("-")[:40]
    return s or f"{prefix}_{uuid.uuid4().hex[:8]}"


def _normalize_phase(raw: Any) -> dict[str, str] | None:
    if not isinstance(raw, dict):
        return None
    name = str(raw.get("name") or "").strip()[:32]
    if not name:
        return None
    state = str(raw.get("state") or "next").strip().lower()
    if state not in VALID_PHASE_STATES:
        state = "next"
    return {"name": name, "state": state}


def _normalize_task(raw: Any, fallback_ts: int) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    title = str(raw.get("title") or "").strip()[:160]
    if not title:
        return None
    status = str(raw.get("status") or "待办").strip()
    if status not in VALID_TASK_STATUSES:
        status = "待办"
    ddl_nature = str(raw.get("deadline_nature") or "待确认").strip()
    if ddl_nature not in VALID_DEADLINE_NATURES:
        ddl_nature = "待确认"
    completed_at = _clean_date(raw.get("completed_at"))
    completed_time = str(raw.get("completed_time") or "").strip()[:8]
    if status != "已完成":
        completed_at = ""
        completed_time = ""
    return {
        "id": _make_id("tsk", raw.get("id")),
        "record_id": str(raw.get("record_id") or "").strip()[:64],
        "group": (str(raw.get("group") or "常规推进").strip()[:32] or "常规推进"),
        "title": title,
        "status": status,
        "deadline": _clean_date(raw.get("deadline")),
        "deadline_nature": ddl_nature,
        "parked": bool(raw.get("parked", False)) and status != "已完成",
        "note": str(raw.get("note") or "").strip()[:300],
        "completed_at": completed_at,
        "completed_time": completed_time,
        "created_at": int(raw.get("created_at") or fallback_ts),
        "updated_at": int(raw.get("updated_at") or fallback_ts),
    }


def _normalize_str_list(raw: Any, limit: int = 12, max_len: int = 200) -> list[str]:
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    for item in raw:
        s = str(item or "").strip()[:max_len]
        if s and s not in out:
            out.append(s)
        if len(out) >= limit:
            break
    return out


def _normalize_history(raw: Any) -> list[dict[str, str]]:
    if not isinstance(raw, list):
        return []
    out: list[dict[str, str]] = []
    for item in raw[:30]:
        if not isinstance(item, dict):
            continue
        date = str(item.get("date") or "").strip()[:16]
        text = str(item.get("text") or "").strip()[:240]
        if text:
            out.append({"date": date or today_cn_str(), "text": text})
    return out


def _normalize_project(raw: Any, fallback_ts: int) -> dict[str, Any] | None:
    if not isinstance(raw, dict):
        return None
    name = str(raw.get("name") or "").strip()[:60]
    if not name:
        return None
    raw_ddl = raw.get("ddl") if isinstance(raw.get("ddl"), dict) else None
    ddl_date = _clean_date(raw_ddl.get("date")) if raw_ddl else ""
    ddl = (
        {"label": str(raw_ddl.get("label") or "硬截止").strip()[:32], "date": ddl_date}
        if ddl_date
        else None
    )
    raw_node = raw.get("next_node") if isinstance(raw.get("next_node"), dict) else None
    next_node = {
        "date": str((raw_node or {}).get("date") or "待排期").strip()[:20] or "待排期",
        "label": str((raw_node or {}).get("label") or "暂无下一步节点").strip()[:120] or "暂无下一步节点",
    }
    phases = [p for p in (_normalize_phase(x) for x in (raw.get("phases") or [])) if p][:8]
    snap = raw.get("snapshot") if isinstance(raw.get("snapshot"), dict) else {}
    tasks: list[dict[str, Any]] = []
    seen_t: set[str] = set()
    for t in (raw.get("tasks") or []):
        norm = _normalize_task(t, fallback_ts)
        if norm and norm["id"] not in seen_t:
            seen_t.add(norm["id"])
            tasks.append(norm)
    archived_wins = max(0, int(raw.get("archived_wins") or 0))
    return {
        "id": _make_id("prj", raw.get("id") or name),
        "name": name,
        "domain": normalize_project_domain(raw.get("domain"), default="造物"),
        "status": normalize_project_status(raw.get("status"), default="推进中"),
        "north_star": str(raw.get("north_star") or "").strip()[:200],
        "ddl": ddl,
        "next_node": next_node,
        "phases": phases,
        "archived_wins": archived_wins,
        "snapshot": {
            "facts": _normalize_str_list(snap.get("facts")),
            "blockers": _normalize_str_list(snap.get("blockers")),
            "decisions": _normalize_str_list(snap.get("decisions")),
        },
        "tasks": tasks,
        "history": _normalize_history(raw.get("history")),
        "sort_order": int(raw.get("sort_order") or 0),
        "created_at": int(raw.get("created_at") or fallback_ts),
        "updated_at": int(raw.get("updated_at") or fallback_ts),
    }


def _load_doc(user_id: str) -> dict[str, Any]:
    vdir = _effective_vault_dir()
    legacy_path = get_user_vault_root(user_id, vault_dir=vdir) / "workbench" / "cockpit.json"
    doc = load_cockpit_doc_from_multidb(user_id, vault_dir=vdir, legacy_path=legacy_path)
    ts = now_ms()
    projects: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in (doc.get("projects") or []):
        norm = _normalize_project(item, ts)
        if norm and norm["id"] not in seen:
            seen.add(norm["id"])
            projects.append(norm)
    return {
        "version": 2,
        "storage": "multidb",
        "updated_at": int(doc.get("updated_at") or ts),
        "projects": projects,
    }


def _save_doc(user_id: str, doc: dict[str, Any], *, delete_missing: bool = False) -> dict[str, Any]:
    doc["version"] = 2
    doc["updated_at"] = now_ms()
    return sync_cockpit_doc_to_multidb(user_id, doc, vault_dir=_effective_vault_dir(), delete_missing=delete_missing)


def _enrich_project(p: dict[str, Any], ref_today: str) -> dict[str, Any]:
    tasks = p.get("tasks") or []
    active_list = [t for t in tasks if not t["parked"] and t["status"] not in ("已完成", "等待中")]
    doing = sum(1 for t in active_list if t["status"] == "进行中")
    waiting = sum(1 for t in tasks if not t["parked"] and t["status"] == "等待中")
    parked = sum(1 for t in tasks if t["parked"] and t["status"] != "已完成")
    done_in_tasks = sum(1 for t in tasks if t["status"] == "已完成")
    ddl_obj = None
    if p.get("ddl") and p["ddl"].get("date"):
        d_left = _days_left(p["ddl"]["date"], ref_today)
        ddl_obj = {**p["ddl"], "days_left": d_left}
    # Preserve group insertion order
    groups_map: dict[str, list[dict[str, Any]]] = {}
    for t in tasks:
        groups_map.setdefault(t["group"], []).append(t)
    groups = [{"name": g, "items": items} for g, items in groups_map.items()]
    return {
        **p,
        "ddl": ddl_obj,
        "groups": groups,
        "counts": {
            "active": len(active_list),
            "doing": doing,
            "waiting": waiting,
            "parked": parked,
            "resolved_total": int(p.get("archived_wins") or 0) + done_in_tasks,
        },
    }


def build_cockpit_response(doc: dict[str, Any], ref_today: str | None = None) -> dict[str, Any]:
    today = ref_today or today_cn_str()
    enriched = [_enrich_project(p, today) for p in doc["projects"]]
    enriched.sort(key=lambda x: (x.get("sort_order", 0), x["created_at"]))

    today_resolved: list[dict[str, Any]] = []
    domains_set: set[str] = set()
    for p in enriched:
        if p.get("status") != "已结项":
            domains_set.add(p["domain"])
        for t in p["tasks"]:
            if t["status"] == "已完成" and t.get("completed_at") == today:
                today_resolved.append({
                    "task_id": t["id"],
                    "project_id": p["id"],
                    "project_name": p["name"],
                    "title": t["title"],
                    "time": t.get("completed_time") or "",
                    "updated_at": t.get("updated_at") or 0,
                })
    today_resolved.sort(key=lambda x: -int(x.get("updated_at") or 0))
    canonical = get_edition().cockpit_domains
    domains = [d for d in canonical if d in domains_set] + sorted(
        d for d in domains_set if d not in canonical
    )

    active_projects = [p for p in enriched if p.get("status") != "已结项"]
    archived_projects = [p for p in enriched if p.get("status") == "已结项"]

    ddls = [p for p in active_projects if p["ddl"] and p["ddl"].get("days_left") is not None]
    ddls.sort(key=lambda p: p["ddl"]["days_left"])
    nearest = None
    if ddls:
        np = ddls[0]
        nearest = {
            "project_id": np["id"],
            "project_name": np["name"],
            "label": np["ddl"]["label"],
            "date": np["ddl"]["date"],
            "days_left": np["ddl"]["days_left"],
        }

    return {
        "today": today,
        "updated_at": doc["updated_at"],
        "domains": domains,
        "summary": {
            "today_resolved_count": len(today_resolved),
            "active_projects_count": len(active_projects),
            "archived_projects_count": len(archived_projects),
            "active_todos_count": sum(p["counts"]["active"] for p in active_projects),
            "nearest_ddl": nearest,
        },
        "today_resolved": today_resolved,
        "projects": enriched,
    }


def get_cockpit_state(user_id: str) -> dict[str, Any]:
    return build_cockpit_response(_load_doc(user_id))


def get_cockpit_project(user_id: str, project_id: str) -> dict[str, Any]:
    state = get_cockpit_state(user_id)
    for p in state["projects"]:
        if p["id"] == project_id:
            return {"today": state["today"], "project": p}
    raise HTTPException(status_code=404, detail="项目不存在")


def upsert_cockpit_project(user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    doc = _load_doc(user_id)
    ts = now_ms()
    target_id = str(payload.get("id") or "").strip()
    existing = next((p for p in doc["projects"] if target_id and p["id"] == target_id), None)
    if existing:
        merged = {**existing, **{k: v for k, v in payload.items() if v is not None}, "updated_at": ts}
        norm = _normalize_project(merged, existing["created_at"])
        if not norm:
            raise HTTPException(status_code=400, detail="项目名称不能为空")
        norm["id"] = existing["id"]
        idx = doc["projects"].index(existing)
        doc["projects"][idx] = norm
        pid = existing["id"]
    else:
        norm = _normalize_project({**payload, "created_at": ts, "updated_at": ts}, ts)
        if not norm:
            raise HTTPException(status_code=400, detail="项目名称不能为空")
        if any(p["id"] == norm["id"] for p in doc["projects"]):
            norm["id"] = f"{norm['id']}-{uuid.uuid4().hex[:4]}"
        doc["projects"].append(norm)
        pid = norm["id"]
    _save_doc(user_id, doc)
    state = build_cockpit_response(doc)
    proj = next(p for p in state["projects"] if p["id"] == pid)
    return {"ok": True, "project": proj, "state": state}


def delete_cockpit_project(user_id: str, project_id: str) -> dict[str, Any]:
    doc = _load_doc(user_id)
    before = len(doc["projects"])
    doc["projects"] = [p for p in doc["projects"] if p["id"] != project_id]
    if len(doc["projects"]) == before:
        raise HTTPException(status_code=404, detail="项目不存在")
    _save_doc(user_id, doc, delete_missing=True)
    return {"ok": True, "deleted": project_id, "state": build_cockpit_response(doc)}


def upsert_cockpit_task(user_id: str, project_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    doc = _load_doc(user_id)
    proj = next((p for p in doc["projects"] if p["id"] == project_id), None)
    if not proj:
        raise HTTPException(status_code=404, detail="项目不存在")
    ts = now_ms()
    tid = str(payload.get("id") or "").strip()
    existing = next((t for t in proj["tasks"] if tid and t["id"] == tid), None)
    if existing:
        merged = {**existing, **{k: v for k, v in payload.items() if v is not None}, "updated_at": ts}
        if merged.get("status") == "已完成" and not _clean_date(merged.get("completed_at")):
            merged["completed_at"] = today_cn_str()
            merged["completed_time"] = now_cn_hm()
        norm = _normalize_task(merged, existing["created_at"])
        if not norm:
            raise HTTPException(status_code=400, detail="事项标题不能为空")
        norm["id"] = existing["id"]
        proj["tasks"][proj["tasks"].index(existing)] = norm
    else:
        raw = {**payload, "created_at": ts, "updated_at": ts}
        if raw.get("status") == "已完成" and not _clean_date(raw.get("completed_at")):
            raw["completed_at"] = today_cn_str()
            raw["completed_time"] = now_cn_hm()
        norm = _normalize_task(raw, ts)
        if not norm:
            raise HTTPException(status_code=400, detail="事项标题不能为空")
        if any(t["id"] == norm["id"] for t in proj["tasks"]):
            norm["id"] = f"{norm['id']}-{uuid.uuid4().hex[:4]}"
        proj["tasks"].append(norm)
    proj["updated_at"] = ts
    linked_context = _save_doc(user_id, doc)
    return {"ok": True, "task": norm, "state": build_cockpit_response(doc), "linked_context": linked_context}


def complete_cockpit_task(
    user_id: str,
    project_id: str,
    task_id: str,
    *,
    note: str | None = None,
    completed_at: str | None = None,
    next_node: dict[str, Any] | None = None,
) -> dict[str, Any]:
    doc = _load_doc(user_id)
    proj = next((p for p in doc["projects"] if p["id"] == project_id), None)
    if not proj:
        raise HTTPException(status_code=404, detail="项目不存在")
    task = next((t for t in proj["tasks"] if t["id"] == task_id), None)
    if not task:
        raise HTTPException(status_code=404, detail="事项不存在")
    ts = now_ms()
    task["status"] = "已完成"
    task["parked"] = False
    task["completed_at"] = _clean_date(completed_at) or today_cn_str()
    task["completed_time"] = now_cn_hm()
    if note is not None and note.strip():
        task["note"] = note.strip()[:300]
    task["updated_at"] = ts
    if isinstance(next_node, dict) and next_node.get("label"):
        proj["next_node"] = {
            "date": str(next_node.get("date") or "待排期").strip()[:20] or "待排期",
            "label": str(next_node.get("label") or "").strip()[:120],
        }
    proj["updated_at"] = ts
    linked_context = _save_doc(user_id, doc)
    return {"ok": True, "task": task, "state": build_cockpit_response(doc), "linked_context": linked_context}


def park_cockpit_task(
    user_id: str, project_id: str, task_id: str, *, parked: bool = True, note: str | None = None
) -> dict[str, Any]:
    doc = _load_doc(user_id)
    proj = next((p for p in doc["projects"] if p["id"] == project_id), None)
    if not proj:
        raise HTTPException(status_code=404, detail="项目不存在")
    task = next((t for t in proj["tasks"] if t["id"] == task_id), None)
    if not task:
        raise HTTPException(status_code=404, detail="事项不存在")
    ts = now_ms()
    if task["status"] != "已完成":
        task["parked"] = bool(parked)
    if note is not None:
        task["note"] = note.strip()[:300]
    task["updated_at"] = ts
    proj["updated_at"] = ts
    linked_context = _save_doc(user_id, doc)
    return {"ok": True, "task": task, "state": build_cockpit_response(doc), "linked_context": linked_context}


def delete_cockpit_task(user_id: str, project_id: str, task_id: str) -> dict[str, Any]:
    doc = _load_doc(user_id)
    proj = next((p for p in doc["projects"] if p["id"] == project_id), None)
    if not proj:
        raise HTTPException(status_code=404, detail="项目不存在")
    before = len(proj["tasks"])
    proj["tasks"] = [t for t in proj["tasks"] if t["id"] != task_id]
    if len(proj["tasks"]) == before:
        raise HTTPException(status_code=404, detail="事项不存在")
    proj["updated_at"] = now_ms()
    linked_context = _save_doc(user_id, doc, delete_missing=True)
    return {"ok": True, "deleted": task_id, "state": build_cockpit_response(doc), "linked_context": linked_context}


def update_cockpit_snapshot(user_id: str, project_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    doc = _load_doc(user_id)
    proj = next((p for p in doc["projects"] if p["id"] == project_id), None)
    if not proj:
        raise HTTPException(status_code=404, detail="项目不存在")
    ts = now_ms()
    if "north_star" in patch and patch["north_star"] is not None:
        proj["north_star"] = str(patch["north_star"]).strip()[:200]
    if "ddl" in patch:
        raw_ddl = patch["ddl"]
        if raw_ddl is None or not _clean_date((raw_ddl or {}).get("date")):
            proj["ddl"] = None
        else:
            proj["ddl"] = {
                "label": str(raw_ddl.get("label") or "硬截止").strip()[:32],
                "date": _clean_date(raw_ddl.get("date")),
            }
    if "next_node" in patch and isinstance(patch["next_node"], dict):
        proj["next_node"] = {
            "date": str(patch["next_node"].get("date") or "待排期").strip()[:20] or "待排期",
            "label": str(patch["next_node"].get("label") or "暂无下一步节点").strip()[:120] or "暂无下一步节点",
        }
    if "phases" in patch and isinstance(patch["phases"], list):
        proj["phases"] = [p for p in (_normalize_phase(x) for x in patch["phases"]) if p][:8]
    snap = proj["snapshot"]
    for key in ("facts", "blockers", "decisions"):
        if key in patch and isinstance(patch[key], list):
            snap[key] = _normalize_str_list(patch[key])
    if patch.get("append_history"):
        text = str(patch["append_history"]).strip()[:240]
        if text:
            proj["history"].insert(0, {"date": today_cn_str(), "text": text})
            proj["history"] = proj["history"][:30]
    if "archived_wins" in patch and patch["archived_wins"] is not None:
        proj["archived_wins"] = max(0, int(patch["archived_wins"]))
    proj["updated_at"] = ts
    _save_doc(user_id, doc)
    state = build_cockpit_response(doc)
    enriched = next(p for p in state["projects"] if p["id"] == project_id)
    return {"ok": True, "project": enriched, "state": state}


def replace_cockpit_state(user_id: str, projects_raw: list[dict[str, Any]]) -> dict[str, Any]:
    ts = now_ms()
    projects: list[dict[str, Any]] = []
    seen: set[str] = set()
    for idx, item in enumerate(projects_raw[:60]):
        norm = _normalize_project({**item, "sort_order": item.get("sort_order", idx)}, ts)
        if norm and norm["id"] not in seen:
            seen.add(norm["id"])
            projects.append(norm)
    doc = {"version": 2, "updated_at": ts, "projects": projects}
    _save_doc(user_id, doc, delete_missing=True)
    return {"ok": True, **build_cockpit_response(doc)}
