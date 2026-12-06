"""Controlled Official-Plugin Capability Bridge for sandboxed User Micro-Apps.

Micro-apps default to 100% isolated private storage (`permissions: []`).
Only when a micro-app explicitly declares least-privilege permissions in its
`manifest.json` can it invoke the allowlisted Official Plugin domain services
through Portal's host proxy (`/portal-api/workbench/apps/{app_id}/capabilities/{action}`).
"""
from __future__ import annotations

from typing import Any

from fastapi import HTTPException

from .workbench_cockpit import get_cockpit_state
from .workbench_focus import add_focus_item, get_focus_state, update_focus_item
from .workbench_ledger import get_budget_tag_summary, get_ledger_overview
from .workbench_pomodoro import get_pomodoro_period_summary

VALID_PERMISSIONS: tuple[str, ...] = (
    "focus:read",
    "focus:write",
    "projects:read",
    "pomodoro:read",
    "ledger:read",
)
VALID_PERMISSION_SET = frozenset(VALID_PERMISSIONS)

ACTION_REQUIRED_PERMISSION: dict[str, str] = {
    "focus.list": "focus:read",
    "focus.add": "focus:write",
    "focus.toggle": "focus:write",
    "projects.list": "projects:read",
    "pomodoro.summary": "pomodoro:read",
    "ledger.summary": "ledger:read",
    "ledger.budget_tags": "ledger:read",
}


def sanitize_manifest_permissions(raw: Any) -> list[str]:
    if not isinstance(raw, list):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for item in raw:
        perm = str(item or "").strip().lower()
        if perm in VALID_PERMISSION_SET and perm not in seen:
            seen.add(perm)
            out.append(perm)
    return out


def invoke_app_capability(
    user_id: str,
    app_id: str,
    manifest: dict[str, Any],
    action: str,
    params: dict[str, Any] | None = None,
) -> dict[str, Any]:
    clean_action = str(action or "").strip().lower()
    req_perm = ACTION_REQUIRED_PERMISSION.get(clean_action)
    if not req_perm:
        raise HTTPException(status_code=400, detail=f"不支持的官方能力调用：{action}")

    granted = set(sanitize_manifest_permissions(manifest.get("permissions")))
    if req_perm not in granted:
        raise HTTPException(
            status_code=403,
            detail=f"微应用 {app_id} 未声明权限 {req_perm}，拒绝访问官方插件能力",
        )

    args = params if isinstance(params, dict) else {}

    if clean_action == "focus.list":
        return {"ok": True, "data": get_focus_state(user_id)}

    if clean_action == "focus.add":
        payload = {
            "title": str(args.get("title") or "").strip()[:200],
            "urgency": str(args.get("urgency") or "plan"),
            "tag": str(args.get("tag") or manifest.get("name") or app_id)[:32],
            "tag_color": str(args.get("tag_color") or "slate"),
            "countdown": str(args.get("countdown") or "")[:48],
            "progress": str(args.get("progress") or "")[:200],
            "source_kind": "manual",
        }
        return {"ok": True, "data": add_focus_item(user_id, payload)}

    if clean_action == "focus.toggle":
        item_id = str(args.get("id") or "").strip()
        if not item_id:
            raise HTTPException(status_code=400, detail="缺少焦点事项 id")
        done = bool(args.get("done", True))
        return {
            "ok": True,
            "data": update_focus_item(
                user_id, item_id, {"done": done}, actor=f"microapp:{app_id}"
            ),
        }

    if clean_action == "projects.list":
        state = get_cockpit_state(user_id)
        projects = [
            {
                "id": p["id"],
                "record_id": p.get("record_id", ""),
                "name": p["name"],
                "domain": p["domain"],
                "status": p["status"],
                "ddl": p.get("ddl"),
                "counts": p.get("counts"),
            }
            for p in (state.get("projects") or [])
        ]
        return {
            "ok": True,
            "data": {
                "today": state.get("today"),
                "summary": state.get("summary"),
                "projects": projects,
            },
        }

    if clean_action == "pomodoro.summary":
        start_day = str(args.get("start_day") or "")[:10]
        end_day = str(args.get("end_day") or "")[:10]
        return {"ok": True, "data": get_pomodoro_period_summary(user_id, start_day, end_day)}

    if clean_action == "ledger.summary":
        month = str(args.get("month") or "").strip() or None
        ov = get_ledger_overview(user_id, month)
        return {
            "ok": True,
            "data": {
                "month": ov["month"],
                "summary": ov["summary"],
                "categories": ov["categories"],
            },
        }

    if clean_action == "ledger.budget_tags":
        month = str(args.get("month") or "").strip() or None
        budget_tag = str(args.get("budget_tag") or "").strip() or None
        project_id = str(args.get("project_id") or "").strip() or None
        return {
            "ok": True,
            "data": get_budget_tag_summary(
                user_id, month=month, budget_tag=budget_tag, project_id=project_id
            ),
        }

    raise HTTPException(status_code=400, detail=f"未实现的能力：{action}")
