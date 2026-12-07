"""时光简报 (Briefings) runner: OpenClaw Cron bidirectional sync, on-demand generation, and delivery.

Managed cron jobs carry `[managed-by=briefings stream=<id>]` in description so Cron Bridge
lets the Briefings plugin own its Main Chat foldable card + side banner delivery without echoes.
"""
from __future__ import annotations

import asyncio
import datetime
import re
import uuid
from typing import Any, Optional

from fastapi import HTTPException

from .cron_service import (
    create_user_cron_job,
    delete_user_cron_job,
    list_user_cron_jobs,
    update_user_cron_job,
)
from .notifications import push_banner_notification, push_chat_notification
from .openclaw_client import run_openclaw_once
from .source_fetcher import mark_items_seen
from .workbench_briefings import (
    TZ_CN,
    load_briefings_config,
    publish_briefing_issue,
    set_stream_cron_job_id,
)
from .workbench_briefings_collect import (
    build_briefing_prompt,
    collect_local_briefing_context,
    extract_ai_metrics_from_markdown,
)

BRIEFING_DESC_TAG_RE = re.compile(r"\[managed-by=briefings\s+stream=([a-z0-9_-]+)\]", re.IGNORECASE)


def build_stream_cron_description(stream: dict[str, Any]) -> str:
    return f"时光简报自动出刊 · {stream['name']} [managed-by=briefings stream={stream['id']}]"


def build_stream_cron_instruction(stream: dict[str, Any]) -> str:
    sid = stream["id"]
    name = stream["name"]
    enabled_secs = {s["id"] for s in (stream.get("sections") or []) if s.get("enabled")}
    custom_prompt = str(stream.get("custom_prompt") or "").strip()

    steps: list[str] = []
    if stream.get("cadence") == "daily" and "focus" in enabled_secs:
        steps.append(
            "1. 先同步「今日焦点」（若存在 `tools/focus_daily.py`，直接从本地 MultiDB `v_tasks` 管道刷新并保留 `source_record_id`，无需查 Notion）：\n"
            "   `test -f tools/focus_daily.py && python3 tools/multidb_tool.py sql "
            "\"SELECT id, title, status, deadline AS due, progress_note, archived, parked FROM v_tasks "
            "WHERE status != '已完成' AND archived = 0 AND parked = 0 AND deadline IS NOT NULL AND deadline != '' "
            "ORDER BY deadline ASC LIMIT 60\" | python3 tools/focus_daily.py --rows - --json-out || true`"
        )
    step_collect = len(steps) + 1
    steps.append(
        f"{step_collect}. 运行 `python3 tools/briefing_tool.py collect --stream {sid}` 获取当前用户的真实站内聚合数据（含今日焦点、HQ 多维库任务/逾期/撞车/报销等）、外部信源未读条目与写作要求。"
        f"若返回中 `should_skip` 为 `true`（挂载信源无新内容），请直接回复 `NO_REPLY` 结束，不要强行出刊。"
    )
    step_pub = len(steps) + 1
    custom_note = f"\n   - 定制要求：{custom_prompt}" if custom_prompt else ""
    steps.append(
        f"{step_pub}. 根据返回数据撰写本期干净的中文 Markdown 简报（必要时联网查天气或关注话题），然后**必须**运行 "
        f"`python3 tools/briefing_tool.py publish --stream {sid} --title \"<本期标题>\" --summary \"<1-2句精华摘要>\" --content-file <临时md文件>` "
        f"完成 MultiDB 归档、主对话折叠卡片/侧向气泡投递并推进信源去重水位。{custom_note}\n"
        f"   发布成功后**只回复 `NO_REPLY`**（严禁在回复里重复输出简报全文，避免刷屏重复投递）。"
    )
    return (
        f"现在是时光简报「{name}」（stream_id={sid}）的自动出刊时间。\n"
        f"请严格按以下步骤完成并保持高效省额（全程使用本地 Donut MultiDB 与官方 CLI，禁止查询 Notion）：\n"
        + "\n".join(steps)
    )


def mark_briefing_source_items_seen(user_id: str, items: list[dict[str, Any]]) -> int:
    """Group normalized source items by source_id and advance per-user seen.db watermarks."""
    grouped: dict[str, list[dict[str, Any]]] = {}
    for item in items or []:
        if not isinstance(item, dict):
            continue
        sid = str(item.get("source_id") or "").strip()
        if sid and item.get("fingerprint"):
            grouped.setdefault(sid, []).append(item)
    total = 0
    for sid, batch in grouped.items():
        total += mark_items_seen(user_id, sid, batch)
    return total


async def sync_stream_cron_job(user_id: str, stream: dict[str, Any]) -> tuple[bool, Optional[str]]:
    """Create or update the OpenClaw Cron job backing ``stream``. Never fails user save if Gateway is down."""
    try:
        listed = await list_user_cron_jobs(user_id)
        jobs = listed.get("jobs") or []
    except Exception as exc:
        return False, str(exc)

    marker = f"[managed-by=briefings stream={stream['id']}]"
    existing = next(
        (
            j
            for j in jobs
            if (stream.get("cron_job_id") and j["id"] == stream["cron_job_id"])
            or (marker in (j.get("description") or ""))
        ),
        None,
    )
    schedule = {"kind": "cron", "expr": stream["cron_expr"], "tz": "Asia/Shanghai"}
    cron_name = f"时光简报 · {stream['name']}"
    desc = build_stream_cron_description(stream)
    msg = build_stream_cron_instruction(stream)

    try:
        if existing:
            updated = await update_user_cron_job(
                user_id=user_id,
                job_id=existing["id"],
                name=cron_name,
                description=desc,
                message=msg,
                schedule=schedule,
                enabled=bool(stream.get("enabled", True)),
            )
            set_stream_cron_job_id(user_id, stream["id"], updated["id"])
            return True, None
        if not stream.get("enabled", True):
            return True, None
        created = await create_user_cron_job(
            user_id=user_id,
            name=cron_name,
            description=desc,
            message=msg,
            schedule=schedule,
            enabled=True,
        )
        set_stream_cron_job_id(user_id, stream["id"], created["id"])
        return True, None
    except Exception as exc:
        return False, str(exc)


async def remove_stream_cron_job(user_id: str, stream: dict[str, Any]) -> bool:
    try:
        listed = await list_user_cron_jobs(user_id)
        jobs = listed.get("jobs") or []
    except Exception:
        return False
    marker = f"[managed-by=briefings stream={stream['id']}]"
    target = next(
        (
            j
            for j in jobs
            if (stream.get("cron_job_id") and j["id"] == stream["cron_job_id"])
            or (marker in (j.get("description") or ""))
        ),
        None,
    )
    if not target:
        return True
    try:
        await delete_user_cron_job(user_id, target["id"])
        return True
    except Exception:
        return False


def deliver_briefing_issue(
    user_id: str,
    *,
    stream: Optional[dict[str, Any]],
    issue: dict[str, Any],
    content: str,
    deliver_chat_card: Optional[bool] = None,
    deliver_banner: Optional[bool] = None,
) -> dict[str, Any]:
    """Push a compact Briefing Card into Main Chat (Portal SQLite only) and/or a side banner."""
    cfg = load_briefings_config(user_id)
    settings = cfg["settings"]
    want_chat = (
        bool(deliver_chat_card)
        if deliver_chat_card is not None
        else bool((stream or {}).get("deliver_chat_card", settings.get("default_deliver_chat_card", True)))
    )
    want_banner = (
        bool(deliver_banner)
        if deliver_banner is not None
        else bool((stream or {}).get("deliver_banner", settings.get("default_deliver_banner", True)))
    )

    briefing_meta = {
        "issue_id": issue["id"],
        "stream_id": issue["stream_id"],
        "stream_name": issue["stream_name"],
        "cadence": issue["cadence"],
        "title": issue["title"],
        "period_label": issue["period_label"],
        "summary": issue["summary"],
        "metrics": issue.get("metrics") or [],
        "file_rel": issue["file_rel"],
    }
    action_route = f"#briefing/{issue['id']}"
    dedupe = f"briefing:{issue['id']}"
    result: dict[str, Any] = {"chat_delivered": False, "banner_delivered": False}

    if want_chat:
        push_res, created = push_chat_notification(
            user_id=user_id,
            content=content,
            title=issue["title"],
            source="briefings",
            dedupe_key=dedupe,
            also_banner=want_banner,
            banner_preview=issue["summary"],
            usage_extra={"briefing": briefing_meta},
            action_route=action_route,
            action_label="展开阅读",
            banner_meta={"briefing_issue_id": issue["id"], "stream_id": issue["stream_id"]},
        )
        result["chat_delivered"] = created
        result["banner_delivered"] = bool(push_res.get("banner"))
        result["chat_message"] = push_res.get("message")
    elif want_banner:
        banner_item, created = push_banner_notification(
            user_id=user_id,
            title=issue["title"],
            body=issue["summary"],
            level="info",
            source="briefings",
            action_route=action_route,
            action_label="展开阅读",
            meta={"briefing_issue_id": issue["id"], "stream_id": issue["stream_id"]},
            dedupe_key=f"{dedupe}:banner",
        )
        result["banner_delivered"] = created
        result["banner"] = banner_item
    return result


async def generate_briefing_now(user_id: str, stream_id: str) -> dict[str, Any]:
    """Immediately collect 0-token local context, invoke isolated OpenClaw run, archive, and deliver."""
    cfg = load_briefings_config(user_id)
    stream = next((s for s in cfg["streams"] if s["id"] == stream_id), None)
    if not stream:
        raise HTTPException(404, "未找到该简报刊物")

    collected = await asyncio.to_thread(collect_local_briefing_context, user_id, stream, cfg["settings"])
    if collected.get("should_skip"):
        return {
            "ok": True,
            "skipped": True,
            "reason": "挂载信源暂无未读新条目，已按配置跳过本期出刊",
        }
    prompt = build_briefing_prompt(stream, collected)
    try:
        md_content = await run_openclaw_once(
            user_id=user_id,
            session_key_suffix=f"briefing-{stream_id}-{uuid.uuid4().hex[:6]}",
            prompt=prompt,
            instructions=(
                "你是 Donut 的「时光简报」专栏编辑。只输出结构清晰、克制温暖的中文 Markdown 简报正文，"
                "严格基于提供的站内真实数据与外部信源条目（必要时联网查询天气或话题），禁止输出寒暄与套话。"
            ),
            timeout=150.0,
        )
    except Exception as exc:
        raise HTTPException(502, f"生成简报失败：{exc}")

    if not md_content or not md_content.strip():
        raise HTTPException(502, "助手未返回有效简报内容，请稍后重试")

    now_dt = datetime.datetime.now(TZ_CN)
    title = f"{now_dt.month}月{now_dt.day}日 · {stream['name']}"
    clean_md, final_metrics = extract_ai_metrics_from_markdown(
        md_content,
        collected["metrics"],
        max_count=collected.get("max_metrics", 4),
    )
    issue, _ = publish_briefing_issue(
        user_id,
        stream_id=stream_id,
        title=title,
        content=clean_md,
        metrics=final_metrics,
        period_label=collected["period_label"],
    )
    sources_marked = mark_briefing_source_items_seen(user_id, collected.get("fetched_source_items") or [])
    delivery = deliver_briefing_issue(user_id, stream=stream, issue=issue, content=clean_md)
    return {
        "ok": True,
        "issue": {**issue, "content": clean_md},
        "delivery": delivery,
        "sources_marked_seen": sources_marked,
    }
