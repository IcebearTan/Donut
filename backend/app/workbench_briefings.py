"""时光简报 (Briefings) core storage: per-user streams config, presets, and Markdown issues archive.

Physical isolation: all data lives under `VAULT_DIR/<user_id>/workbench/briefings/`.
All JSON/Markdown writes use atomic `.tmp` + `os.replace()`.
"""
from __future__ import annotations

import datetime
import json
import os
import re
import uuid
from pathlib import Path
from typing import Any, Optional

from fastapi import HTTPException

from .config import VAULT_DIR
from .db import now_ms

TZ_CN = datetime.timezone(datetime.timedelta(hours=8))
STREAM_ID_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,31}$")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")
MAX_STREAMS = 16
MAX_STORED_ISSUES = 1000
MAX_STREAM_CAPSULES = 4
MAX_STREAM_SOURCES = 6

VALID_CADENCES = ("daily", "weekly", "monthly", "yearly", "custom")
VALID_TONES = ("warm", "crisp", "editorial")
VALID_LENGTHS = ("concise", "detailed")
VALID_CAPSULE_SOURCES = ("focus", "ledger", "pomodoro", "prev_briefings", "sources", "ai")

CAPSULE_SOURCE_LABELS = {
    "focus": "今日焦点",
    "ledger": "近期消费",
    "pomodoro": "番茄专注",
    "prev_briefings": "汇总期数",
    "sources": "信源上新",
    "ai": "AI 提炼",
}

SECTION_CATALOG: list[dict[str, Any]] = [
    {"id": "focus", "label": "今日焦点", "desc": "待办优先级、倒计时与近期完成进展", "kind": "local"},
    {"id": "ledger", "label": "随手记账", "desc": "昨日/周期消费速览、预算进度与小额高频提醒", "kind": "local"},
    {"id": "pomodoro", "label": "番茄专注", "desc": "收获番茄数、专注时长与学习/工作标签分布", "kind": "local"},
    {"id": "calendar_cron", "label": "日程提醒", "desc": "今天或本周期即将触发的定时提醒与安排", "kind": "local"},
    {"id": "memory", "label": "记忆沉淀", "desc": "近期长期记忆要点与关键里程碑回顾", "kind": "local"},
    {"id": "prev_briefings", "label": "往期汇总", "desc": "周报汇总近7期日报、月报汇总周报、年报汇总月报", "kind": "local"},
    {"id": "weather", "label": "天气出行", "desc": "所选城市天气温度、降水与穿衣/带伞建议", "kind": "external"},
    {"id": "news_topics", "label": "关注话题", "desc": "围绕自定义关键词提炼最新行业或兴趣动态", "kind": "external"},
    {"id": "sources", "label": "外部信源", "desc": "已挂载的 arXiv / RSS 真实最新条目，自动去重", "kind": "external"},
]
VALID_SECTION_IDS = frozenset(s["id"] for s in SECTION_CATALOG)

DEFAULT_SETTINGS: dict[str, Any] = {
    "default_city": "上海",
    "default_deliver_chat_card": True,
    "default_deliver_banner": True,
}


def _make_sections(enabled_ids: set[str]) -> list[dict[str, Any]]:
    return [{"id": s["id"], "enabled": s["id"] in enabled_ids} for s in SECTION_CATALOG]


STREAM_TEMPLATES: list[dict[str, Any]] = [
    {
        "id": "daily",
        "name": "每日简报",
        "description": "每天早上精炼回顾焦点、消费、专注与天气",
        "cadence": "daily",
        "schedule_time": "08:30",
        "weekday": 0,
        "monthday": 1,
        "month": 12,
        "sections": _make_sections({"focus", "ledger", "pomodoro", "weather"}),
        "tone": "warm",
        "length": "concise",
        "metrics_config": {
            "max_count": 4,
            "slots": [
                {"id": "focus", "label": "今日焦点", "source": "focus", "hint": ""},
                {"id": "ledger", "label": "近期消费", "source": "ledger", "hint": ""},
                {"id": "pomodoro", "label": "番茄专注", "source": "pomodoro", "hint": ""},
                {"id": "weather", "label": "天气出行", "source": "ai", "hint": "简短天气与温度，如 晴 11~18°C"},
            ],
        },
        "deliver_chat_card": True,
        "deliver_banner": True,
    },
    {
        "id": "weekly",
        "name": "每周复盘",
        "description": "每周日晚汇总近 7 期日报、消费走势与番茄收获",
        "cadence": "weekly",
        "schedule_time": "21:00",
        "weekday": 0,
        "monthday": 1,
        "month": 12,
        "sections": _make_sections({"prev_briefings", "focus", "ledger", "pomodoro"}),
        "tone": "editorial",
        "length": "detailed",
        "metrics_config": {
            "max_count": 4,
            "slots": [
                {"id": "ledger", "label": "本周消费", "source": "ledger", "hint": ""},
                {"id": "pomodoro", "label": "本周番茄", "source": "pomodoro", "hint": ""},
                {"id": "prev", "label": "汇总日报", "source": "prev_briefings", "hint": ""},
                {"id": "keyword", "label": "本周关键词", "source": "ai", "hint": "提炼 1 个 2~6 字的本周核心主题"},
            ],
        },
        "deliver_chat_card": True,
        "deliver_banner": True,
    },
    {
        "id": "monthly",
        "name": "月度总览",
        "description": "每月初汇总上月简报、财务预算与长期记忆沉淀",
        "cadence": "monthly",
        "schedule_time": "09:00",
        "weekday": 0,
        "monthday": 1,
        "month": 12,
        "sections": _make_sections({"prev_briefings", "ledger", "pomodoro", "memory"}),
        "tone": "editorial",
        "length": "detailed",
        "metrics_config": {
            "max_count": 4,
            "slots": [
                {"id": "ledger", "label": "月度消费", "source": "ledger", "hint": ""},
                {"id": "pomodoro", "label": "月度专注", "source": "pomodoro", "hint": ""},
                {"id": "prev", "label": "汇总简报", "source": "prev_briefings", "hint": ""},
                {"id": "highlight", "label": "本月高光", "source": "ai", "hint": "用 4~8 字概括本月最值得记住的进展"},
            ],
        },
        "deliver_chat_card": True,
        "deliver_banner": True,
    },
    {
        "id": "yearly",
        "name": "年度回望",
        "description": "年末沉淀全年 12 期月报、年度记忆与成长足迹",
        "cadence": "yearly",
        "schedule_time": "20:00",
        "weekday": 0,
        "monthday": 31,
        "month": 12,
        "sections": _make_sections({"prev_briefings", "ledger", "pomodoro", "memory"}),
        "tone": "editorial",
        "length": "detailed",
        "metrics_config": {
            "max_count": 4,
            "slots": [
                {"id": "ledger", "label": "年度消费", "source": "ledger", "hint": ""},
                {"id": "pomodoro", "label": "年度专注", "source": "pomodoro", "hint": ""},
                {"id": "prev", "label": "年度刊数", "source": "prev_briefings", "hint": ""},
                {"id": "word", "label": "年度关键词", "source": "ai", "hint": "提炼 1 个代表全年的关键词"},
            ],
        },
        "deliver_chat_card": True,
        "deliver_banner": True,
    },
]


def briefings_root(user_id: str) -> Path:
    root = VAULT_DIR / user_id / "workbench" / "briefings"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _atomic_write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(str(tmp), str(path))


def _atomic_write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(str(tmp), str(path))


def build_cron_expr(
    cadence: str,
    schedule_time: str,
    weekday: int = 0,
    monthday: int = 1,
    month: int = 12,
    custom_expr: str = "",
) -> str:
    if cadence == "custom":
        clean = " ".join((custom_expr or "").split())
        if len(clean.split()) not in (5, 6):
            raise HTTPException(400, "自定义周期需填写合法的 5 段 Cron 表达式（如 0 18 * * 5）")
        return clean
    m = TIME_RE.match((schedule_time or "08:30").strip())
    hh, mm = (int(m.group(1)), int(m.group(2))) if m else (8, 30)
    if cadence == "daily":
        return f"{mm} {hh} * * *"
    if cadence == "weekly":
        wd = max(0, min(6, int(weekday)))
        return f"{mm} {hh} * * {wd}"
    if cadence == "monthly":
        md = max(1, min(28, int(monthday)))
        return f"{mm} {hh} {md} * *"
    if cadence == "yearly":
        mo = max(1, min(12, int(month)))
        md = max(1, min(31, int(monthday)))
        return f"{mm} {hh} {md} {mo} *"
    return f"{mm} {hh} * * *"


def _normalize_sections(raw: Any, fallback_ids: set[str]) -> list[dict[str, Any]]:
    seen: dict[str, bool] = {}
    ordered: list[dict[str, Any]] = []
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict):
                sid = str(item.get("id") or "").strip()
                if sid in VALID_SECTION_IDS and sid not in seen:
                    seen[sid] = bool(item.get("enabled", True))
                    ordered.append({"id": sid, "enabled": seen[sid]})
            elif isinstance(item, str) and item in VALID_SECTION_IDS and item not in seen:
                seen[item] = True
                ordered.append({"id": item, "enabled": True})
    for meta in SECTION_CATALOG:
        sid = meta["id"]
        if sid not in seen:
            ordered.append({"id": sid, "enabled": sid in fallback_ids if not seen else False})
    return ordered


def _default_metrics_config(sections: list[dict[str, Any]], cadence: str) -> dict[str, Any]:
    enabled = {s["id"] for s in sections if s.get("enabled")}
    slots: list[dict[str, str]] = []
    if "focus" in enabled:
        slots.append({"id": "focus", "label": "今日焦点", "source": "focus", "hint": ""})
    if "ledger" in enabled:
        lbl = "近期消费" if cadence == "daily" else "周期消费"
        slots.append({"id": "ledger", "label": lbl, "source": "ledger", "hint": ""})
    if "pomodoro" in enabled:
        slots.append({"id": "pomodoro", "label": "番茄专注", "source": "pomodoro", "hint": ""})
    if "prev_briefings" in enabled and len(slots) < MAX_STREAM_CAPSULES:
        slots.append({"id": "prev", "label": "汇总期数", "source": "prev_briefings", "hint": ""})
    if "weather" in enabled and len(slots) < MAX_STREAM_CAPSULES:
        slots.append({"id": "weather", "label": "天气出行", "source": "ai", "hint": "简短天气与温度，如 晴 11~18°C"})
    return {"max_count": MAX_STREAM_CAPSULES, "slots": slots[:MAX_STREAM_CAPSULES]}


def _normalize_metrics_config(
    raw: Any,
    sections: list[dict[str, Any]],
    cadence: str,
    *,
    strict: bool = False,
) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return _default_metrics_config(sections, cadence)
    raw_slots = raw.get("slots")
    if not isinstance(raw_slots, list):
        return _default_metrics_config(sections, cadence)
    if strict and len(raw_slots) > MAX_STREAM_CAPSULES:
        raise HTTPException(400, f"每份刊物最多配置 {MAX_STREAM_CAPSULES} 颗速览胶囊，保持卡片清爽")
    try:
        max_count = int(raw.get("max_count", MAX_STREAM_CAPSULES))
    except (TypeError, ValueError):
        max_count = MAX_STREAM_CAPSULES
    max_count = max(1, min(MAX_STREAM_CAPSULES, max_count))

    slots: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    for idx, item in enumerate(raw_slots[:MAX_STREAM_CAPSULES]):
        if not isinstance(item, dict):
            continue
        source = str(item.get("source") or "ai").strip().lower()
        if source not in VALID_CAPSULE_SOURCES:
            source = "ai"
        label = str(item.get("label") or CAPSULE_SOURCE_LABELS.get(source, "速览")).strip()[:16]
        if not label:
            continue
        sid = re.sub(r"[^a-z0-9_-]+", "", str(item.get("id") or f"{source}-{idx + 1}").strip().lower())[:24]
        if not sid or sid in seen_ids:
            sid = f"{source}-{idx + 1}"
        seen_ids.add(sid)
        hint = str(item.get("hint") or "").strip()[:80]
        slots.append({"id": sid, "label": label, "source": source, "hint": hint})
    return {"max_count": max_count, "slots": slots[:max_count]}


def _normalize_stream(
    raw: dict[str, Any], ts: int, base: Optional[dict[str, Any]] = None, *, strict: bool = False
) -> dict[str, Any]:
    cur = dict(base or {})
    sid = str(raw.get("id") or cur.get("id") or "").strip().lower()
    if not sid:
        sid = f"stream-{uuid.uuid4().hex[:6]}"
    if not STREAM_ID_RE.fullmatch(sid):
        raise HTTPException(400, "刊物 ID 仅限小写字母、数字、短横线或下划线")

    name = str(raw.get("name", cur.get("name", "新刊物")) or "").strip()[:32]
    if not name:
        raise HTTPException(400, "刊物名称不能为空")

    cadence = str(raw.get("cadence", cur.get("cadence", "daily")) or "daily").strip().lower()
    if cadence not in VALID_CADENCES:
        cadence = "daily"

    sched_time = str(raw.get("schedule_time", cur.get("schedule_time", "08:30")) or "08:30").strip()
    if not TIME_RE.match(sched_time):
        sched_time = "08:30"

    weekday = max(0, min(6, int(raw.get("weekday", cur.get("weekday", 0)) or 0)))
    monthday = max(1, min(31, int(raw.get("monthday", cur.get("monthday", 1)) or 1)))
    month = max(1, min(12, int(raw.get("month", cur.get("month", 12)) or 12)))
    custom_expr = str(raw.get("cron_expr", cur.get("cron_expr", "")) or "").strip()
    cron_expr = build_cron_expr(cadence, sched_time, weekday, monthday, month, custom_expr)

    tone = str(raw.get("tone", cur.get("tone", "warm")) or "warm").strip().lower()
    if tone not in VALID_TONES:
        tone = "warm"
    length = str(raw.get("length", cur.get("length", "concise")) or "concise").strip().lower()
    if length not in VALID_LENGTHS:
        length = "concise"

    topics_raw = raw.get("news_topics", cur.get("news_topics", []))
    if isinstance(topics_raw, str):
        topics = [t.strip()[:24] for t in re.split(r"[,，、\n]+", topics_raw) if t.strip()][:8]
    elif isinstance(topics_raw, list):
        topics = [str(t).strip()[:24] for t in topics_raw if str(t).strip()][:8]
    else:
        topics = []

    raw_sids = raw.get("source_ids", cur.get("source_ids", []))
    source_ids: list[str] = []
    if isinstance(raw_sids, str):
        cand_sids = [s.strip() for s in re.split(r"[,，\s]+", raw_sids) if s.strip()]
    elif isinstance(raw_sids, list):
        cand_sids = [str(s).strip() for s in raw_sids if str(s).strip()]
    else:
        cand_sids = []
    for s in cand_sids:
        clean_sid = re.sub(r"[^a-z0-9_-]+", "", s.lower())[:40]
        if clean_sid and clean_sid not in source_ids:
            source_ids.append(clean_sid)
        if len(source_ids) >= MAX_STREAM_SOURCES:
            break
    if strict and len(cand_sids) > MAX_STREAM_SOURCES:
        raise HTTPException(400, f"每份刊物最多挂载 {MAX_STREAM_SOURCES} 个底层信源")

    fallback_secs = {"focus", "ledger", "pomodoro", "weather"} if cadence == "daily" else {"prev_briefings", "focus", "ledger", "pomodoro"}
    sections = _normalize_sections(raw.get("sections", cur.get("sections")), fallback_secs)
    metrics_config = _normalize_metrics_config(
        raw.get("metrics_config", cur.get("metrics_config")),
        sections,
        cadence,
        strict=strict,
    )

    return {
        "id": sid,
        "name": name,
        "cadence": cadence,
        "enabled": bool(raw.get("enabled", cur.get("enabled", True))),
        "schedule_time": sched_time,
        "weekday": weekday,
        "monthday": monthday,
        "month": month,
        "cron_expr": cron_expr,
        "cron_job_id": str(raw.get("cron_job_id", cur.get("cron_job_id", "")) or "").strip()[:64],
        "sections": sections,
        "metrics_config": metrics_config,
        "source_ids": source_ids,
        "skip_if_empty": bool(raw.get("skip_if_empty", cur.get("skip_if_empty", False))),
        "weather_city": str(raw.get("weather_city", cur.get("weather_city", "")) or "").strip()[:24],
        "news_topics": topics,
        "custom_prompt": str(raw.get("custom_prompt", cur.get("custom_prompt", "")) or "").strip()[:600],
        "tone": tone,
        "length": length,
        "deliver_chat_card": bool(raw.get("deliver_chat_card", cur.get("deliver_chat_card", True))),
        "deliver_banner": bool(raw.get("deliver_banner", cur.get("deliver_banner", True))),
        "created_at": int(cur.get("created_at") or ts),
        "updated_at": ts,
    }


def load_briefings_config(user_id: str) -> dict[str, Any]:
    path = briefings_root(user_id) / "config.json"
    ts = now_ms()
    if not path.exists():
        default_daily = _normalize_stream(dict(STREAM_TEMPLATES[0]), ts)
        cfg = {
            "version": 1,
            "updated_at": ts,
            "settings": dict(DEFAULT_SETTINGS),
            "streams": [default_daily],
        }
        _atomic_write_json(path, cfg)
        return cfg
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Invalid briefings config")
    except Exception:
        data = {}

    raw_settings = data.get("settings") if isinstance(data.get("settings"), dict) else {}
    settings = {
        "default_city": str(raw_settings.get("default_city") or "上海").strip()[:24] or "上海",
        "default_deliver_chat_card": bool(raw_settings.get("default_deliver_chat_card", True)),
        "default_deliver_banner": bool(raw_settings.get("default_deliver_banner", True)),
    }
    raw_streams = data.get("streams") if isinstance(data.get("streams"), list) else []
    streams: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in raw_streams:
        if not isinstance(item, dict):
            continue
        try:
            norm = _normalize_stream(item, int(item.get("updated_at") or ts), base=item)
        except HTTPException:
            continue
        if norm["id"] not in seen:
            seen.add(norm["id"])
            streams.append(norm)
    return {
        "version": 1,
        "updated_at": int(data.get("updated_at") or ts),
        "settings": settings,
        "streams": streams,
    }


def save_briefings_config(user_id: str, cfg: dict[str, Any]) -> dict[str, Any]:
    cfg["updated_at"] = now_ms()
    _atomic_write_json(briefings_root(user_id) / "config.json", cfg)
    return cfg


def update_briefings_settings(user_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    cfg = load_briefings_config(user_id)
    s = dict(cfg["settings"])
    if "default_city" in patch and patch["default_city"] is not None:
        s["default_city"] = str(patch["default_city"]).strip()[:24] or "上海"
    if "default_deliver_chat_card" in patch and patch["default_deliver_chat_card"] is not None:
        s["default_deliver_chat_card"] = bool(patch["default_deliver_chat_card"])
    if "default_deliver_banner" in patch and patch["default_deliver_banner"] is not None:
        s["default_deliver_banner"] = bool(patch["default_deliver_banner"])
    cfg["settings"] = s
    save_briefings_config(user_id, cfg)
    return s


def upsert_briefing_stream(
    user_id: str, payload: dict[str, Any], stream_id: Optional[str] = None
) -> tuple[dict[str, Any], bool]:
    cfg = load_briefings_config(user_id)
    streams = list(cfg["streams"])
    ts = now_ms()
    target_id = (stream_id or payload.get("id") or "").strip().lower()
    existing_idx = next((i for i, s in enumerate(streams) if s["id"] == target_id), -1) if target_id else -1

    if existing_idx >= 0:
        merged = _normalize_stream(
            {**payload, "id": streams[existing_idx]["id"]},
            ts,
            base=streams[existing_idx],
            strict=True,
        )
        streams[existing_idx] = merged
        cfg["streams"] = streams
        save_briefings_config(user_id, cfg)
        return merged, False

    if len(streams) >= MAX_STREAMS:
        raise HTTPException(400, f"最多支持创建 {MAX_STREAMS} 个简报刊物")
    created = _normalize_stream(
        {**payload, **({"id": target_id} if target_id else {})},
        ts,
        strict=True,
    )
    if any(s["id"] == created["id"] for s in streams):
        created["id"] = f"{created['id'][:24]}-{uuid.uuid4().hex[:4]}"
    streams.append(created)
    cfg["streams"] = streams
    save_briefings_config(user_id, cfg)
    return created, True


def set_stream_cron_job_id(user_id: str, stream_id: str, cron_job_id: str) -> None:
    cfg = load_briefings_config(user_id)
    changed = False
    for s in cfg["streams"]:
        if s["id"] == stream_id and s.get("cron_job_id") != cron_job_id:
            s["cron_job_id"] = cron_job_id
            changed = True
    if changed:
        save_briefings_config(user_id, cfg)


def delete_briefing_stream(user_id: str, stream_id: str) -> dict[str, Any]:
    cfg = load_briefings_config(user_id)
    target = next((s for s in cfg["streams"] if s["id"] == stream_id), None)
    if not target:
        raise HTTPException(404, "未找到该简报刊物")
    cfg["streams"] = [s for s in cfg["streams"] if s["id"] != stream_id]
    save_briefings_config(user_id, cfg)
    return target


def _load_issues_index(user_id: str) -> list[dict[str, Any]]:
    path = briefings_root(user_id) / "index.json"
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def _save_issues_index(user_id: str, items: list[dict[str, Any]]) -> None:
    _atomic_write_json(briefings_root(user_id) / "index.json", items[:MAX_STORED_ISSUES])


def _extract_summary(content: str, provided: str = "") -> str:
    clean = (provided or "").strip()
    if clean:
        return clean[:240]
    lines = []
    for ln in content.splitlines():
        s = re.sub(r"^[#>*\-\d.\s`]+", "", ln).strip()
        s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
        s = re.sub(r"[*_`~]+", "", s).strip()
        if s and not s.startswith("---"):
            lines.append(s)
        if len(" ".join(lines)) >= 140:
            break
    joined = " ".join(lines).strip()
    return (joined[:177].rstrip() + "…") if len(joined) > 180 else joined


def publish_briefing_issue(
    user_id: str,
    *,
    stream_id: str,
    title: str,
    content: str,
    summary: str = "",
    metrics: Optional[list[dict[str, str]]] = None,
    period_label: str = "",
    dedupe_key: Optional[str] = None,
) -> tuple[dict[str, Any], bool]:
    clean_content = (content or "").strip()
    if not clean_content:
        raise HTTPException(400, "简报正文不能为空")
    cfg = load_briefings_config(user_id)
    stream = next((s for s in cfg["streams"] if s["id"] == stream_id), None)
    stream_name = stream["name"] if stream else stream_id
    cadence = stream["cadence"] if stream else "custom"

    items = _load_issues_index(user_id)
    if dedupe_key:
        hit = next((x for x in items if x.get("dedupe_key") == dedupe_key), None)
        if hit:
            return hit, False

    now_dt = datetime.datetime.now(TZ_CN)
    ts = now_ms()
    date_part = now_dt.strftime("%Y-%m-%d")
    year_part = now_dt.strftime("%Y")
    issue_id = f"{date_part}_{stream_id}_{uuid.uuid4().hex[:6]}"
    file_rel = f"issues/{year_part}/{issue_id}.md"
    full_path = briefings_root(user_id) / file_rel
    _atomic_write_text(full_path, clean_content + "\n")

    max_cap = int(((stream or {}).get("metrics_config") or {}).get("max_count") or MAX_STREAM_CAPSULES)
    max_cap = max(1, min(MAX_STREAM_CAPSULES, max_cap))
    norm_metrics = [
        {"label": str(m.get("label") or "")[:16], "value": str(m.get("value") or "")[:28]}
        for m in (metrics or [])[:max_cap]
        if isinstance(m, dict) and m.get("label") and m.get("value")
    ]
    entry: dict[str, Any] = {
        "id": issue_id,
        "stream_id": stream_id,
        "stream_name": stream_name,
        "cadence": cadence,
        "title": (title or f"{now_dt.month}月{now_dt.day}日 · {stream_name}").strip()[:100],
        "period_label": (period_label or date_part).strip()[:32],
        "summary": _extract_summary(clean_content, summary),
        "metrics": norm_metrics,
        "file_rel": file_rel,
        "starred": False,
        "dedupe_key": (dedupe_key or "").strip()[:180] or None,
        "created_at": ts,
    }
    items.insert(0, entry)
    _save_issues_index(user_id, items)
    return entry, True


def list_briefing_issues(
    user_id: str,
    *,
    stream_id: Optional[str] = None,
    cadence: Optional[str] = None,
    starred: Optional[bool] = None,
    q: str = "",
    limit: int = 50,
) -> list[dict[str, Any]]:
    items = _load_issues_index(user_id)
    ql = (q or "").strip().lower()
    out: list[dict[str, Any]] = []
    for item in items:
        if stream_id and item.get("stream_id") != stream_id:
            continue
        if cadence and item.get("cadence") != cadence:
            continue
        if starred is True and not item.get("starred"):
            continue
        if ql:
            hay = f"{item.get('title', '')} {item.get('summary', '')} {item.get('stream_name', '')}".lower()
            if ql not in hay:
                continue
        out.append(item)
        if len(out) >= max(1, min(200, int(limit))):
            break
    return out


def get_briefing_issue(user_id: str, issue_id: str) -> dict[str, Any]:
    items = _load_issues_index(user_id)
    meta = next((x for x in items if x.get("id") == issue_id), None)
    if not meta:
        raise HTTPException(404, "未找到该期简报")
    root = briefings_root(user_id).resolve()
    target = (root / str(meta.get("file_rel") or "")).resolve()
    if root not in target.parents or not target.is_file():
        content = meta.get("summary") or ""
    else:
        content = target.read_text(encoding="utf-8")
    return {**meta, "content": content}


def patch_briefing_issue(user_id: str, issue_id: str, *, starred: Optional[bool] = None) -> dict[str, Any]:
    items = _load_issues_index(user_id)
    for item in items:
        if item.get("id") == issue_id:
            if starred is not None:
                item["starred"] = bool(starred)
            _save_issues_index(user_id, items)
            return item
    raise HTTPException(404, "未找到该期简报")


def delete_briefing_issue(user_id: str, issue_id: str) -> bool:
    items = _load_issues_index(user_id)
    target = next((x for x in items if x.get("id") == issue_id), None)
    if not target:
        raise HTTPException(404, "未找到该期简报")
    root = briefings_root(user_id).resolve()
    md_path = (root / str(target.get("file_rel") or "")).resolve()
    if root in md_path.parents and md_path.is_file():
        md_path.unlink(missing_ok=True)
    _save_issues_index(user_id, [x for x in items if x.get("id") != issue_id])
    return True


def get_briefings_state(user_id: str) -> dict[str, Any]:
    cfg = load_briefings_config(user_id)
    issues = list_briefing_issues(user_id, limit=60)
    return {
        "updated_at": cfg["updated_at"],
        "settings": cfg["settings"],
        "streams": cfg["streams"],
        "issues": issues,
        "section_catalog": SECTION_CATALOG,
        "templates": STREAM_TEMPLATES,
        "max_stream_capsules": MAX_STREAM_CAPSULES,
        "max_stream_sources": MAX_STREAM_SOURCES,
    }
