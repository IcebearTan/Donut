from __future__ import annotations

import asyncio
import datetime
import fnmatch
import json
import os
import re
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .config import OPENCLAW_GATEWAY_URL, VAULT_DIR, get_user_vault_root, resolve_agent_id
from .cron_service import list_user_cron_jobs
from .db import db_session
from .deepseek_balance import clear_balance_cache, get_deepseek_balance
from .edition import get_edition
from .persona import get_agent_workspace
from .vault import list_user_skills, list_user_vault_files
from .workbench_briefings import list_briefing_issues, load_briefings_config

META_TTL_SEC = 15.0
GATEWAY_TTL_SEC = 15.0
ROUTINES_TTL_SEC = 30.0
ROUTINES_FETCH_TIMEOUT_SEC = 2.2

_META_CACHE: dict[str, tuple[float, tuple[str, bool, bool]]] = {}
_GATEWAY_CACHE: tuple[float, bool] | None = None
_ROUTINES_CACHE: dict[str, tuple[float, list[dict[str, Any]]]] = {}

_WEEKDAY_MAP = {
    "0": "周日",
    "1": "周一",
    "2": "周二",
    "3": "周三",
    "4": "周四",
    "5": "周五",
    "6": "周六",
    "7": "周日",
}
_BRIEFING_STREAM_RE = re.compile(r"stream=([a-z0-9_-]+)")


def clear_status_caches() -> None:
    """Clear in-memory status TTL caches (primarily for tests)."""
    global _GATEWAY_CACHE
    _META_CACHE.clear()
    _GATEWAY_CACHE = None
    _ROUTINES_CACHE.clear()
    clear_balance_cache()


def invalidate_routines_cache(user_id: str | None = None) -> None:
    if user_id is None:
        _ROUTINES_CACHE.clear()
    else:
        _ROUTINES_CACHE.pop(user_id, None)


def _format_model_label(model_spec: str) -> str:
    low = model_spec.lower()
    if "deepseek" in low:
        return "DeepSeek"
    if "gemini" in low:
        return "Gemini"
    if "claude" in low:
        return "Claude"
    if "gpt" in low or "openai" in low:
        return "OpenAI"
    return model_spec.split("/")[-1][:18] or "DeepSeek"


def _agent_allows_notion(data: dict[str, Any], agent_id: str) -> bool:
    mcp_servers = data.get("mcp", {}).get("servers", {})
    if not isinstance(mcp_servers, dict):
        return False
    notion_entries = [
        cfg for name, cfg in mcp_servers.items() if "notion" in str(name).lower()
    ]
    if not notion_entries:
        return False

    allowed_by_server = False
    for cfg in notion_entries:
        if isinstance(cfg, dict):
            scoped = cfg.get("agents")
            if isinstance(scoped, list) and scoped:
                if agent_id in scoped:
                    allowed_by_server = True
            else:
                allowed_by_server = True
        else:
            allowed_by_server = True
    if not allowed_by_server:
        return False

    agent_cfg = data.get("agents", {}).get("entries", {}).get(agent_id, {})
    if isinstance(agent_cfg, dict):
        deny = agent_cfg.get("tools", {}).get("deny", [])
        if isinstance(deny, list):
            for pat in deny:
                p = str(pat).strip().lower()
                if not p:
                    continue
                if (
                    fnmatch.fnmatch("notion-search", p)
                    or fnmatch.fnmatch("mcp:notion", p)
                    or "notion" in p
                ):
                    return False
    return True


def _load_openclaw_meta(agent_id: str = "main") -> tuple[str, bool, bool]:
    """Read per-agent model label, Notion MCP access, and memory status with 15s TTL cache."""
    now = time.monotonic()
    cached = _META_CACHE.get(agent_id)
    if cached and (now - cached[0]) < META_TTL_SEC:
        return cached[1]

    oc_cfg = Path(os.environ.get("OPENCLAW_HOME", str(Path.home()))) / ".openclaw" / "openclaw.json"
    model_label = "DeepSeek"
    has_notion = False
    has_memory = True
    if not oc_cfg.exists():
        result = (model_label, has_notion, has_memory)
        _META_CACHE[agent_id] = (now, result)
        return result
    try:
        raw = oc_cfg.read_text(encoding="utf-8")
        data = json.loads(raw)
        agent_entry = data.get("agents", {}).get("entries", {}).get(agent_id, {})
        agent_model = agent_entry.get("model") if isinstance(agent_entry, dict) else ""
        if isinstance(agent_model, dict):
            agent_model = agent_model.get("primary", "")
        primary = (
            agent_model
            if isinstance(agent_model, str) and agent_model.strip()
            else data.get("agents", {}).get("defaults", {}).get("model", {}).get("primary", "")
        )
        if isinstance(primary, str) and primary.strip():
            model_label = _format_model_label(primary.strip())

        has_notion = _agent_allows_notion(data, agent_id)

        plugins = data.get("plugins", {}).get("entries", {})
        if isinstance(plugins, dict):
            has_active = (
                bool(plugins["active-memory"].get("enabled", True))
                if "active-memory" in plugins
                else True
            )
            has_wiki = (
                bool(plugins["memory-wiki"].get("enabled", False))
                if "memory-wiki" in plugins
                else False
            )
            has_memory = has_active or has_wiki
    except Exception:
        pass
    result = (model_label, has_notion, has_memory)
    _META_CACHE[agent_id] = (now, result)
    return result


async def _check_gateway_online() -> bool:
    global _GATEWAY_CACHE
    now = time.monotonic()
    if _GATEWAY_CACHE and (now - _GATEWAY_CACHE[0]) < GATEWAY_TTL_SEC:
        return _GATEWAY_CACHE[1]

    parsed = urlparse(OPENCLAW_GATEWAY_URL)
    host = parsed.hostname or "127.0.0.1"
    port = parsed.port or (443 if parsed.scheme == "https" else 80)
    online = False
    try:
        _reader, writer = await asyncio.wait_for(
            asyncio.open_connection(host, port), timeout=1.2
        )
        writer.close()
        await writer.wait_closed()
        online = True
    except Exception:
        online = False
    _GATEWAY_CACHE = (now, online)
    return online


def _format_cron_expr(expr: str) -> str:
    parts = (expr or "").strip().split()
    if len(parts) == 5:
        m, h, dom, mon, dow = parts
        if m.isdigit() and h.isdigit():
            hh = h.zfill(2)
            mm = m.zfill(2)
            if dom == "*" and mon == "*":
                if dow == "*":
                    return f"每天 {hh}:{mm}"
                if dow == "1-5":
                    return f"工作日 {hh}:{mm}"
                if dow in ("0,6", "6,0"):
                    return f"周末 {hh}:{mm}"
                if dow in _WEEKDAY_MAP:
                    return f"每{_WEEKDAY_MAP[dow]} {hh}:{mm}"
            if dom.isdigit() and mon == "*" and dow == "*":
                return f"每月 {int(dom)} 日 {hh}:{mm}"
            if dom.isdigit() and mon.isdigit() and dow == "*":
                return f"每年 {int(mon)} 月 {int(dom)} 日 {hh}:{mm}"
    return f"定时 · {expr}" if expr else "自定义计划"


def _format_schedule_label(schedule: dict[str, Any] | None) -> str:
    if not isinstance(schedule, dict):
        return "定时计划"
    kind = str(schedule.get("kind") or "").strip()
    if kind == "cron":
        return _format_cron_expr(str(schedule.get("expr") or ""))
    if kind == "every":
        try:
            every_ms = int(schedule.get("everyMs") or 0)
        except (TypeError, ValueError):
            every_ms = 0
        mins = max(1, round(every_ms / 60_000)) if every_ms > 0 else 0
        if mins <= 0:
            return "周期执行"
        if mins % (60 * 24) == 0:
            return f"每 {mins // (60 * 24)} 天"
        if mins % 60 == 0:
            return f"每 {mins // 60} 小时"
        return f"每 {mins} 分钟"
    if kind == "at":
        raw_at = str(schedule.get("at") or "").strip()
        if raw_at:
            try:
                dt = datetime.datetime.fromisoformat(raw_at.replace("Z", "+00:00"))
                tz = datetime.timezone(datetime.timedelta(hours=8))
                dt_cn = dt.astimezone(tz)
                return f"单次 · {dt_cn.month}月{dt_cn.day}日 {dt_cn.strftime('%H:%M')}"
            except Exception:
                pass
        return "单次提醒"
    return "定时计划"


def _format_file_size(size: int) -> str:
    if size < 1024:
        return f"{max(0, size)} B"
    if size < 1024 * 1024:
        return f"{max(1, round(size / 1024))} KB"
    return f"{size / (1024 * 1024):.1f} MB"


def _format_artifact_subtitle(ext: str, size: int) -> str:
    e = (ext or "").lower()
    labels = {
        ".pdf": "PDF",
        ".xlsx": "表格",
        ".xls": "表格",
        ".csv": "表格",
        ".doc": "文档",
        ".docx": "文档",
        ".ppt": "演示文稿",
        ".pptx": "演示文稿",
        ".md": "文档",
        ".txt": "文本",
        ".png": "图片",
        ".jpg": "图片",
        ".jpeg": "图片",
        ".webp": "图片",
        ".gif": "图片",
        ".zip": "压缩包",
        ".tar": "压缩包",
        ".gz": "压缩包",
        ".json": "数据",
    }
    kind_label = labels.get(e) or (e.lstrip(".").upper()[:8] if e else "文件")
    return f"{kind_label} · {_format_file_size(size)}"


def _clean_briefing_routine_name(name: str) -> str:
    s = (name or "").strip()
    for prefix in ("时光简报 · ", "时光简报·", "时光简报 - "):
        if s.startswith(prefix) and len(s) > len(prefix):
            return s[len(prefix):].strip()
    return s or "未命名任务"


async def _load_user_routines(
    uid: str, gateway_online: bool, *, force_refresh: bool = False
) -> list[dict[str, Any]]:
    now = time.monotonic()
    if not force_refresh:
        cached = _ROUTINES_CACHE.get(uid)
        if cached and (now - cached[0]) < ROUTINES_TTL_SEC:
            return cached[1]

    briefing_streams: list[dict[str, Any]] = []
    vault_root = get_user_vault_root(uid, vault_dir=VAULT_DIR)
    briefings_cfg_path = vault_root / "workbench" / "briefings" / "config.json"
    if briefings_cfg_path.exists():
        try:
            cfg = load_briefings_config(uid)
            briefing_streams = list(cfg.get("streams") or [])
        except Exception:
            briefing_streams = []

    stream_by_job_id = {
        str(s.get("cron_job_id") or ""): s
        for s in briefing_streams
        if s.get("cron_job_id")
    }
    stream_by_id = {str(s.get("id") or ""): s for s in briefing_streams if s.get("id")}

    raw_jobs: list[dict[str, Any]] = []
    if gateway_online:
        try:
            cron_data = await asyncio.wait_for(
                list_user_cron_jobs(uid), timeout=ROUTINES_FETCH_TIMEOUT_SEC
            )
            raw_jobs = list(cron_data.get("jobs") or [])
        except Exception:
            raw_jobs = []

    routines: list[dict[str, Any]] = []
    covered_stream_ids: set[str] = set()

    for job in raw_jobs:
        if job.get("is_system"):
            continue
        jid = str(job.get("id") or "")
        desc = str(job.get("description") or "")
        matched_stream = stream_by_job_id.get(jid)
        if matched_stream is None and "[managed-by=briefings" in desc:
            m = _BRIEFING_STREAM_RE.search(desc)
            if m:
                matched_stream = stream_by_id.get(m.group(1))
        is_briefing = matched_stream is not None or "[managed-by=briefings" in desc
        if matched_stream and matched_stream.get("id"):
            covered_stream_ids.add(str(matched_stream["id"]))

        enabled = bool(job.get("enabled", True))
        last_status = str(job.get("last_status") or "").strip().lower() or None
        consec_err = int(job.get("consecutive_errors") or 0)
        if not enabled:
            state = "paused"
        elif last_status in ("error", "failed") or consec_err > 0:
            state = "error"
        else:
            state = "active"

        display_name = (
            str(matched_stream.get("name") or "")
            if matched_stream
            else str(job.get("name") or "")
        )
        if is_briefing:
            display_name = _clean_briefing_routine_name(display_name)

        routines.append(
            {
                "id": f"cron:{jid}",
                "name": (display_name or "未命名任务")[:60],
                "source": "briefings" if is_briefing else "cron",
                "enabled": enabled,
                "status": state,
                "schedule_label": _format_schedule_label(job.get("schedule")),
                "last_run_at": job.get("last_run_at"),
                "next_run_at": job.get("next_run_at"),
                "last_status": last_status,
                "last_error": job.get("last_error") or None,
                "_sort_updated": int(job.get("updated_at") or 0),
            }
        )

    for stream in briefing_streams:
        sid = str(stream.get("id") or "")
        if not sid or sid in covered_stream_ids:
            continue
        enabled = bool(stream.get("enabled", False))
        routines.append(
            {
                "id": f"briefing-stream:{sid}",
                "name": str(stream.get("name") or sid)[:60],
                "source": "briefings",
                "enabled": enabled,
                "status": "active" if enabled else "paused",
                "schedule_label": _format_cron_expr(str(stream.get("cron_expr") or "")),
                "last_run_at": None,
                "next_run_at": None,
                "last_status": None,
                "last_error": None,
                "_sort_updated": int(stream.get("updated_at") or 0),
            }
        )

    routines.sort(
        key=lambda r: (
            0 if r["enabled"] else 1,
            0 if r["status"] == "error" else 1,
            int(r["next_run_at"] or 9_999_999_999_999) if r["enabled"] else 0,
            -int(r["last_run_at"] or r["_sort_updated"] or 0),
        )
    )
    cleaned = [
        {k: v for k, v in r.items() if not k.startswith("_")}
        for r in routines[:12]
    ]
    _ROUTINES_CACHE[uid] = (now, cleaned)
    return cleaned


def _collect_user_outputs(
    uid: str,
    vault_map: dict[str, Any],
    projects_summary: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    outputs: list[dict[str, Any]] = []

    # 1. Published briefing issues (strictly per-user; backed by MultiDB or legacy index.json)
    vault_root = get_user_vault_root(uid, vault_dir=VAULT_DIR)
    issues_index = vault_root / "workbench" / "briefings" / "index.json"
    multidb_repo = vault_root / "multidb" / "repo.sqlite"
    if issues_index.exists() or multidb_repo.exists():
        try:
            for issue in list_briefing_issues(uid, limit=8):
                outputs.append(
                    {
                        "id": f"briefing:{issue['id']}",
                        "kind": "briefing",
                        "title": str(issue.get("title") or "时光简报"),
                        "subtitle": str(issue.get("stream_name") or "时光简报"),
                        "at": int(issue.get("created_at") or 0),
                        "issue_id": str(issue["id"]),
                    }
                )
        except Exception:
            pass

    # 2. Generated vault artifacts (PDF, Excel, reports, images)
    for f in (vault_map.get("artifacts") or [])[:10]:
        outputs.append(
            {
                "id": f"artifact:{f['path']}",
                "kind": "artifact",
                "title": str(f.get("name") or "未命名文件"),
                "subtitle": _format_artifact_subtitle(
                    str(f.get("ext") or ""), int(f.get("size") or 0)
                ),
                "at": int(f.get("updated_at") or 0),
                "url": str(f.get("url") or ""),
                "ext": str(f.get("ext") or ""),
            }
        )

    # 3. Project memory distillations with real content
    try:
        ws = get_agent_workspace(uid)
        for p in projects_summary[:8]:
            mem_file = ws / "projects" / p["slug"] / "MEMORY.md"
            if mem_file.exists():
                st = mem_file.stat()
                if st.st_size > 0:
                    outputs.append(
                        {
                            "id": f"project-mem:{p['id']}",
                            "kind": "project_memory",
                            "title": f"{p['name']} · 项目记忆",
                            "subtitle": "项目记忆沉淀",
                            "at": int(st.st_mtime * 1000),
                            "project_id": str(p["id"]),
                        }
                    )
    except Exception:
        pass

    outputs.sort(key=lambda x: x["at"], reverse=True)
    return outputs[:12]


def _today_start_ms() -> int:
    # UTC+8 local day boundary for clean Chinese daily counts
    tz = datetime.timezone(datetime.timedelta(hours=8))
    now = datetime.datetime.now(tz)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return int(start.timestamp() * 1000)


async def get_companion_status(
    user: dict[str, Any], *, force_refresh: bool = False
) -> dict[str, Any]:
    uid = user["id"]
    agent_id = resolve_agent_id(uid)
    gateway_online = await _check_gateway_online()
    model_label, has_notion, has_memory = _load_openclaw_meta(agent_id)
    today_ms = _today_start_ms()

    today_turns = 0
    total_sessions = 0
    last_active_at: int | None = None

    with db_session() as conn:
        row_sess = conn.execute(
            "SELECT COUNT(*) AS cnt FROM chat_sessions WHERE user_id = ?", (uid,)
        ).fetchone()
        total_sessions = int(row_sess["cnt"]) if row_sess else 0

        row_today = conn.execute(
            """
            SELECT COUNT(*) AS cnt
            FROM chat_messages m
            JOIN chat_sessions s ON s.id = m.session_id
            WHERE s.user_id = ? AND m.role = 'user' AND m.created_at >= ?
            """,
            (uid, today_ms),
        ).fetchone()
        today_turns = int(row_today["cnt"]) if row_today else 0

        row_last = conn.execute(
            """
            SELECT MAX(m.created_at) AS last_at
            FROM chat_messages m
            JOIN chat_sessions s ON s.id = m.session_id
            WHERE s.user_id = ?
            """,
            (uid,),
        ).fetchone()
        if row_last and row_last["last_at"]:
            last_active_at = int(row_last["last_at"])

        proj_rows = conn.execute(
            """
            SELECT id, slug, name, emoji, summary, updated_at
            FROM projects
            WHERE user_id = ?
            ORDER BY updated_at DESC
            LIMIT 8
            """,
            (uid,),
        ).fetchall()
        projects_summary = [dict(r) for r in proj_rows]

    skills = list_user_skills(uid)
    vault_map = list_user_vault_files(uid)
    vault_total = (
        len(vault_map.get("inbox", []))
        + len(vault_map.get("artifacts", []))
        + len(vault_map.get("archive", []))
    )

    routines = await _load_user_routines(uid, gateway_online, force_refresh=force_refresh)
    outputs = _collect_user_outputs(uid, vault_map, projects_summary)
    api_balance = (
        None
        if get_edition().is_will
        else await get_deepseek_balance(force_refresh=force_refresh)
    )

    # Keep legacy `activities` field free of low-level tool invocation noise
    activities = [
        {
            "id": o["id"],
            "kind": "project" if o["kind"] == "project_memory" else o["kind"],
            "text": o["title"],
            "at": o["at"],
        }
        for o in outputs[:6]
    ]

    connections = [
        {"id": "engine", "label": f"OpenClaw · {model_label}", "online": gateway_online},
    ]
    if has_notion:
        connections.append({"id": "notion", "label": "Notion 已连接", "online": gateway_online})
    if has_memory:
        connections.append({"id": "memory", "label": "长期记忆 · Wiki", "online": gateway_online})

    return {
        "gateway_online": gateway_online,
        "model_label": model_label,
        "connections": connections,
        "stats": {
            "today_turns": today_turns,
            "total_sessions": total_sessions,
            "last_active_at": last_active_at,
            "projects_count": len(projects_summary),
            "skills_count": len(skills),
            "vault_files_count": vault_total,
        },
        "skills": skills[:12],
        "routines": routines,
        "outputs": outputs,
        "activities": activities,
        "api_balance": api_balance,
    }
