#!/usr/bin/env python3
"""Official Donut 项目驾驶舱 (Project Cockpit) CLI for OpenClaw agents.

Stdlib-only. Calls Donut Portal's loopback `/portal-api/agent/cockpit/*` endpoints
authenticated with the local Gateway Bearer token + `X-OpenClaw-Agent-Id` so
per-user isolation and schema normalization stay 100% consistent with the Workbench UI.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_PORTAL_URL = os.environ.get("PORTAL_LOCAL_URL", "http://127.0.0.1:8081").rstrip("/")


def _workspace_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _infer_agent_id() -> str:
    env_id = (os.environ.get("OPENCLAW_AGENT_ID") or "").strip()
    if env_id:
        return env_id
    name = _workspace_root().name.lower()
    if name.startswith("workspace-"):
        return name.split("workspace-", 1)[1]
    if name.startswith("u_"):
        return name
    return "main"


def _load_gateway_token() -> str:
    env_tok = (os.environ.get("OPENCLAW_GATEWAY_TOKEN") or "").strip()
    if env_tok:
        return env_tok
    oc_home = Path(os.environ.get("OPENCLAW_HOME", str(Path.home())))
    cfg = oc_home / ".openclaw" / "openclaw.json"
    if cfg.is_file():
        try:
            tok = json.loads(cfg.read_text(encoding="utf-8")).get("gateway", {}).get("auth", {}).get("token", "")
            if tok:
                return str(tok).strip()
        except Exception:
            pass
    return ""


def _call_portal(method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    token = _load_gateway_token()
    if not token:
        raise SystemExit("Missing OPENCLAW_GATEWAY_TOKEN (and not found in ~/.openclaw/openclaw.json)")
    url = f"{DEFAULT_PORTAL_URL}{path}"
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    headers = {
        "Authorization": f"Bearer {token}",
        "X-OpenClaw-Agent-Id": _infer_agent_id(),
        "Accept": "application/json",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"Cannot reach Donut Portal at {url}: {exc}") from exc


def _q(segment: str) -> str:
    return urllib.parse.quote(segment, safe="")


def _parse_json_opt(raw: str | None) -> Any:
    if raw is None:
        return None
    return json.loads(raw)


def _str_bool(val: str) -> bool:
    return val.strip().lower() in ("1", "true", "yes", "y", "on")


def main() -> int:
    parser = argparse.ArgumentParser(description="Donut Project Cockpit CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("overview", help="Get full cockpit overview, today resolved, and all projects")

    p_proj = sub.add_parser("project", help="Get one project's full tasks and snapshot")
    p_proj.add_argument("--id", required=True)

    p_up = sub.add_parser("upsert-project", help="Create or update a project")
    p_up.add_argument("--id")
    p_up.add_argument("--name", required=True)
    p_up.add_argument("--domain", help="科研 | 学业 | 造物 | 辅导员 | 恋爱 | 生活")
    p_up.add_argument("--status", help="推进中 | 持续领域 | 暂缓 | 已结项")
    p_up.add_argument("--north-star")
    p_up.add_argument("--ddl-date")
    p_up.add_argument("--ddl-label", default="硬截止")
    p_up.add_argument("--next-date")
    p_up.add_argument("--next-label")
    p_up.add_argument("--phases-json")
    p_up.add_argument("--archived-wins", type=int)

    p_del_p = sub.add_parser("delete-project", help="Delete a project")
    p_del_p.add_argument("--id", required=True)

    p_ut = sub.add_parser("upsert-task", help="Create or update a task in a project")
    p_ut.add_argument("--project", required=True)
    p_ut.add_argument("--id")
    p_ut.add_argument("--group", default="常规推进")
    p_ut.add_argument("--title", required=True)
    p_ut.add_argument("--status", default="待办")
    p_ut.add_argument("--deadline", default="")
    p_ut.add_argument("--deadline-nature", default="待确认")
    p_ut.add_argument("--parked", default="false")
    p_ut.add_argument("--note", default="")

    p_done = sub.add_parser("complete-task", help="Mark a task completed (UTC+8 date + today resolved)")
    p_done.add_argument("--project", required=True)
    p_done.add_argument("--task", required=True)
    p_done.add_argument("--note")
    p_done.add_argument("--completed-at")
    p_done.add_argument("--next-date")
    p_done.add_argument("--next-label")

    p_park = sub.add_parser("park-task", help="Park or unpark a task without faking completion")
    p_park.add_argument("--project", required=True)
    p_park.add_argument("--task", required=True)
    p_park.add_argument("--parked", default="true")
    p_park.add_argument("--note")

    p_del_t = sub.add_parser("delete-task", help="Delete a task")
    p_del_t.add_argument("--project", required=True)
    p_del_t.add_argument("--task", required=True)

    p_snap = sub.add_parser("update-snapshot", help="Update project live snapshot, phases, DDL, or history")
    p_snap.add_argument("--project", required=True)
    p_snap.add_argument("--north-star")
    p_snap.add_argument("--ddl-date")
    p_snap.add_argument("--ddl-label", default="硬截止")
    p_snap.add_argument("--clear-ddl", action="store_true")
    p_snap.add_argument("--next-date")
    p_snap.add_argument("--next-label")
    p_snap.add_argument("--phases-json")
    p_snap.add_argument("--facts-json")
    p_snap.add_argument("--blockers-json")
    p_snap.add_argument("--decisions-json")
    p_snap.add_argument("--append-history")
    p_snap.add_argument("--archived-wins", type=int)

    p_sync = sub.add_parser("sync-json", help="Bulk replace cockpit projects from JSON file or inline string")
    p_sync.add_argument("--file")
    p_sync.add_argument("--json")

    args = parser.parse_args()

    if args.cmd == "overview":
        out = _call_portal("GET", "/portal-api/agent/cockpit/state")
    elif args.cmd == "project":
        out = _call_portal("GET", f"/portal-api/agent/cockpit/projects/{_q(args.id)}")
    elif args.cmd == "upsert-project":
        payload: dict[str, Any] = {"name": args.name}
        if args.domain is not None:
            payload["domain"] = args.domain
        if args.status is not None:
            payload["status"] = args.status
        if args.north_star is not None:
            payload["north_star"] = args.north_star
        if args.id:
            payload["id"] = args.id
        if args.ddl_date:
            payload["ddl"] = {"date": args.ddl_date, "label": args.ddl_label}
        if args.next_label:
            payload["next_node"] = {"date": args.next_date or "待排期", "label": args.next_label}
        if args.phases_json:
            payload["phases"] = _parse_json_opt(args.phases_json)
        if args.archived_wins is not None:
            payload["archived_wins"] = args.archived_wins
        out = _call_portal("POST", "/portal-api/agent/cockpit/projects", payload)
    elif args.cmd == "delete-project":
        out = _call_portal("DELETE", f"/portal-api/agent/cockpit/projects/{_q(args.id)}")
    elif args.cmd == "upsert-task":
        payload = {
            "group": args.group,
            "title": args.title,
            "status": args.status,
            "deadline": args.deadline,
            "deadline_nature": args.deadline_nature,
            "parked": _str_bool(args.parked),
            "note": args.note,
        }
        if args.id:
            payload["id"] = args.id
        out = _call_portal("POST", f"/portal-api/agent/cockpit/projects/{_q(args.project)}/tasks", payload)
    elif args.cmd == "complete-task":
        payload = {}
        if args.note is not None:
            payload["note"] = args.note
        if args.completed_at:
            payload["completed_at"] = args.completed_at
        if args.next_label:
            payload["next_node"] = {"date": args.next_date or "待排期", "label": args.next_label}
        out = _call_portal(
            "POST",
            f"/portal-api/agent/cockpit/projects/{_q(args.project)}/tasks/{_q(args.task)}/complete",
            payload,
        )
    elif args.cmd == "park-task":
        payload = {"parked": _str_bool(args.parked)}
        if args.note is not None:
            payload["note"] = args.note
        out = _call_portal(
            "POST",
            f"/portal-api/agent/cockpit/projects/{_q(args.project)}/tasks/{_q(args.task)}/park",
            payload,
        )
    elif args.cmd == "delete-task":
        out = _call_portal(
            "DELETE",
            f"/portal-api/agent/cockpit/projects/{_q(args.project)}/tasks/{_q(args.task)}",
        )
    elif args.cmd == "update-snapshot":
        payload = {}
        if args.north_star is not None:
            payload["north_star"] = args.north_star
        if args.clear_ddl:
            payload["ddl"] = None
        elif args.ddl_date:
            payload["ddl"] = {"date": args.ddl_date, "label": args.ddl_label}
        if args.next_label:
            payload["next_node"] = {"date": args.next_date or "待排期", "label": args.next_label}
        if args.phases_json:
            payload["phases"] = _parse_json_opt(args.phases_json)
        if args.facts_json:
            payload["facts"] = _parse_json_opt(args.facts_json)
        if args.blockers_json:
            payload["blockers"] = _parse_json_opt(args.blockers_json)
        if args.decisions_json:
            payload["decisions"] = _parse_json_opt(args.decisions_json)
        if args.append_history:
            payload["append_history"] = args.append_history
        if args.archived_wins is not None:
            payload["archived_wins"] = args.archived_wins
        out = _call_portal("PATCH", f"/portal-api/agent/cockpit/projects/{_q(args.project)}/snapshot", payload)
    elif args.cmd == "sync-json":
        if args.file == "-":
            raw_text = sys.stdin.read()
        elif args.file:
            raw_text = Path(args.file).read_text(encoding="utf-8")
        else:
            raw_text = args.json or "[]"
        parsed = json.loads(raw_text)
        projects = parsed["projects"] if isinstance(parsed, dict) and "projects" in parsed else parsed
        res = _call_portal("PUT", "/portal-api/agent/cockpit/state", {"projects": projects})
        st = res.get("state") or {}
        out = {
            "ok": bool(res.get("ok", True)),
            "project_count": len(st.get("projects") or []),
            "project_ids": [p.get("id") for p in (st.get("projects") or [])],
            "summary": st.get("summary") or {},
        }
    else:
        raise SystemExit(f"Unknown command: {args.cmd}")

    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
