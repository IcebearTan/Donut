"""Zero-token deterministic local data aggregator & prompt builder for 时光简报 (Briefings).

Reads ONLY the current user's isolated vault (`focus.json`, `ledger.db`, `pomodoro.json`,
`MEMORY.md`, and previous briefing issues) so OpenClaw never hallucinates personal stats
and weekly/monthly/yearly reports cleanly synthesize earlier periods.
"""
from __future__ import annotations

import datetime
import json
import re
import sqlite3
from contextlib import closing
from typing import Any

from .config import VAULT_DIR, get_user_vault_root
from .multidb.briefings_bridge import collect_multidb_hq_summary
from .persona import get_agent_workspace
from .source_fetcher import fetch_sources
from .workbench_briefings import (
    MAX_STREAM_CAPSULES,
    TZ_CN,
    get_briefing_issue,
    list_briefing_issues,
)
from .workbench_focus import get_focus_state
from .workbench_pomodoro import get_pomodoro_state

AI_METRICS_COMMENT_RE = re.compile(r"<!--\s*briefing-metrics:\s*(\[[\s\S]*?\])\s*-->", re.IGNORECASE)

TONE_HINTS = {
    "warm": "温柔陪伴、自然克制，像贴心老友在书桌旁轻声汇报，不官僚不夸张",
    "crisp": "极简干练、信息密度高，用清晰的短句和要点直击核心，无废话",
    "editorial": "杂志专栏风、有叙事温度与洞见，适合沉淀回看",
}
LENGTH_HINTS = {
    "concise": "控制在一屏以内（约 250–450 字），每个板块 2–4 条精炼要点",
    "detailed": "结构完整详尽（约 600–1100 字），给出趋势分析与下阶段具体建议",
}


def _date_window_for_cadence(cadence: str, now_dt: datetime.datetime) -> tuple[str, str, str]:
    today = now_dt.date()
    if cadence == "daily":
        yday = today - datetime.timedelta(days=1)
        return yday.isoformat(), today.isoformat(), f"昨日（{yday.isoformat()}）与今日（{today.isoformat()}）"
    if cadence == "weekly":
        start = today - datetime.timedelta(days=6)
        return start.isoformat(), today.isoformat(), f"近 7 天（{start.isoformat()} ~ {today.isoformat()}）"
    if cadence == "monthly":
        start = today - datetime.timedelta(days=30)
        return start.isoformat(), today.isoformat(), f"近 30 天（{start.isoformat()} ~ {today.isoformat()}）"
    if cadence == "yearly":
        start = datetime.date(today.year, 1, 1)
        return start.isoformat(), today.isoformat(), f"{today.year} 年度至今"
    start = today - datetime.timedelta(days=6)
    return start.isoformat(), today.isoformat(), f"近期（{start.isoformat()} ~ {today.isoformat()}）"


def _collect_focus(user_id: str) -> tuple[str, list[dict[str, str]]]:
    try:
        st = get_focus_state(user_id)
    except Exception:
        return "", []
    items = st.get("items") or []
    summary = st.get("summary") or {}
    pending = [x for x in items if not x.get("done")]
    done = [x for x in items if x.get("done")]
    lines = [f"- 当前待办 {len(pending)} 项（紧急 {summary.get('must', 0)} / 近期 {summary.get('soon', 0)}），已完成 {len(done)} 项"]
    for it in pending[:8]:
        cd = f"（{it['countdown']}）" if it.get("countdown") else ""
        prog = f" — {it['progress']}" if it.get("progress") else ""
        lines.append(f"  - [{it.get('urgency', 'plan')}] {it.get('title', '')}{cd}{prog}")
    metric = {"label": "今日焦点", "value": f"{len(pending)} 待办 · {summary.get('must', 0)} 紧急"}
    return "\n".join(lines), [metric]


def _collect_ledger(user_id: str, start_day: str, end_day: str, cadence: str) -> tuple[str, list[dict[str, str]]]:
    db_path = get_user_vault_root(user_id, vault_dir=VAULT_DIR) / "workbench" / "ledger.db"
    if not db_path.is_file():
        return "- 账本暂无记录", []
    try:
        with closing(sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=3)) as conn:
            cols = {r[1] for r in conn.execute("PRAGMA table_info(ledger_entries)")}
            type_col = "entry_type" if "entry_type" in cols else "'expense'"
            rows = conn.execute(
                f"""
                SELECT occurred_date, amount, category, merchant, {type_col}
                FROM ledger_entries
                WHERE occurred_date >= ? AND occurred_date <= ?
                ORDER BY occurred_date DESC
                """,
                (start_day, end_day),
            ).fetchall()
            month_prefix = end_day[:7]
            month_rows = conn.execute(
                f"SELECT amount, {type_col} FROM ledger_entries WHERE month = ?",
                (month_prefix,),
            ).fetchall()
            month_total = round(sum(float(r[0]) for r in month_rows if (r[1] or "expense") != "income"), 2)
            month_income = round(sum(float(r[0]) for r in month_rows if (r[1] or "expense") == "income"), 2)
            budget_row = conn.execute(
                "SELECT value FROM ledger_settings WHERE key = 'monthly_budget'"
            ).fetchone()
            budget = float(budget_row[0]) if (budget_row and str(budget_row[0]).strip()) else 0.0
    except Exception:
        return "", []

    exp_rows = [r for r in rows if (r[4] or "expense") != "income"]
    inc_rows = [r for r in rows if (r[4] or "expense") == "income"]
    window_total = round(sum(float(r[1]) for r in exp_rows), 2)
    window_income = round(sum(float(r[1]) for r in inc_rows), 2)
    cat_totals: dict[str, float] = {}
    for r in exp_rows:
        cat_totals[str(r[2])] = cat_totals.get(str(r[2]), 0.0) + float(r[1])
    top_cats = sorted(cat_totals.items(), key=lambda x: -x[1])[:4]
    cat_str = "、".join(f"{k} ¥{v:.0f}" for k, v in top_cats) if top_cats else "无"
    budget_note = f"，本月预算 ¥{budget:.0f}（剩余 ¥{budget - month_total:.0f}）" if budget > 0 else ""
    label = "昨日/今日消费" if cadence == "daily" else "本周期消费"
    lines = [
        f"- {label}：¥{window_total:.2f}（共 {len(exp_rows)} 笔）；主要分类：{cat_str}",
        f"- 本月累计支出：¥{month_total:.2f}{budget_note}",
    ]
    if window_income > 0 or month_income > 0:
        lines.append(
            f"- 收支情况：本周期收入 +¥{window_income:.2f}（{len(inc_rows)} 笔），本月累计收入 +¥{month_income:.2f}，本月净结余 ¥{month_income - month_total:.2f}"
        )
    metric_label = "近期消费" if cadence == "daily" else "周期消费"
    return "\n".join(lines), [{"label": metric_label, "value": f"¥{window_total:.0f}"}]


def _collect_pomodoro(user_id: str, start_day: str, end_day: str, cadence: str) -> tuple[str, list[dict[str, str]]]:
    try:
        st = get_pomodoro_state(user_id)
    except Exception:
        return "", []
    sessions = [
        s for s in (st.get("recent_sessions") or [])
        if start_day <= str(s.get("date") or "") <= end_day
    ]
    total_min = sum(int(s.get("duration_minutes") or 0) for s in sessions)
    tags: dict[str, int] = {}
    for s in sessions:
        t = str(s.get("tag") or "专注")
        tags[t] = tags.get(t, 0) + 1
    tag_str = "、".join(f"{k}×{c}" for k, c in sorted(tags.items(), key=lambda x: -x[1])[:4]) or "暂无"
    summary = st.get("summary") or {}
    lines = [
        f"- 统计区间收获 {len(sessions)} 颗番茄（共 {total_min} 分钟），标签分布：{tag_str}",
        f"- 当前连续专注 {summary.get('streak_days', 0)} 天，今日目标 {summary.get('daily_goal', 6)} 颗",
    ]
    metric_label = "番茄专注" if cadence != "daily" else "近期番茄"
    return "\n".join(lines), [{"label": metric_label, "value": f"{len(sessions)} 颗 · {total_min}m"}]


def _collect_memory(user_id: str) -> str:
    try:
        mem_path = get_agent_workspace(user_id) / "MEMORY.md"
        if not mem_path.is_file():
            return "- 暂无长期记忆文件"
        text = mem_path.read_text(encoding="utf-8").strip()
        return text[-1800:] if len(text) > 1800 else text
    except Exception:
        return ""


def _collect_prev_briefings(user_id: str, cadence: str) -> tuple[str, int]:
    target_cadence = {"weekly": "daily", "monthly": "weekly", "yearly": "monthly"}.get(cadence)
    limit = {"weekly": 7, "monthly": 5, "yearly": 12}.get(cadence, 5)
    issues = list_briefing_issues(user_id, cadence=target_cadence, limit=limit)
    if not issues and target_cadence:
        issues = list_briefing_issues(user_id, limit=limit)
    if not issues:
        return "- 暂无可汇总的往期简报", 0
    blocks: list[str] = []
    for meta in issues:
        try:
            detail = get_briefing_issue(user_id, meta["id"])
            snippet = (detail.get("content") or meta.get("summary") or "").strip()[:520]
        except Exception:
            snippet = str(meta.get("summary") or "")
        blocks.append(f"### {meta['title']}（{meta['period_label']}）\n{snippet}")
    return "\n\n".join(blocks), len(issues)


def _collect_sources(user_id: str, source_ids: list[str]) -> tuple[str, list[dict[str, Any]], int]:
    clean_ids = [str(s).strip() for s in (source_ids or []) if str(s).strip()]
    if not clean_ids:
        return "- 尚未挂载底层信源", [], 0
    res = fetch_sources(user_id, source_ids=clean_ids, only_new=True, dry_run=True)
    items = res.get("items") or []
    errors = res.get("errors") or []
    if not items:
        err_note = f"（抓取异常 {len(errors)} 项）" if errors else ""
        return f"- 已挂载信源本周期暂无未读新条目{err_note}", [], 0

    lines: list[str] = [f"- 本周期共抓取到 **{len(items)}** 条未读新条目（均已通过去重水位校验）："]
    for idx, it in enumerate(items[:24], start=1):
        authors = ", ".join(it.get("authors") or [])
        author_part = f" | 作者：{authors}" if authors else ""
        pub_part = f" | 发布：{it['published_at']}" if it.get("published_at") else ""
        url_part = f" | 原文：{it['url']}" if it.get("url") else ""
        pdf_part = f" | PDF：{it['pdf_url']}" if it.get("pdf_url") else ""
        summary = (it.get("summary") or "").strip()[:360]
        lines.append(
            f"  {idx}. [{it.get('source_name', it.get('source_id', ''))}] **{it.get('title', '')}**"
            f"{author_part}{pub_part}{url_part}{pdf_part}\n     摘要：{summary}"
        )
    if errors:
        err_names = "、".join(e.get("source_name") or e.get("source_id") or "" for e in errors[:3])
        lines.append(f"- 注：以下信源本次抓取暂时不可达：{err_names}")
    return "\n".join(lines), items, len(items)


def collect_local_briefing_context(
    user_id: str, stream: dict[str, Any], settings: dict[str, Any]
) -> dict[str, Any]:
    now_dt = datetime.datetime.now(TZ_CN)
    cadence = str(stream.get("cadence") or "daily")
    start_day, end_day, window_label = _date_window_for_cadence(cadence, now_dt)
    enabled_secs = [s["id"] for s in (stream.get("sections") or []) if s.get("enabled")]

    blocks: list[str] = []
    local_values: dict[str, str] = {}

    mcfg = stream.get("metrics_config") if isinstance(stream.get("metrics_config"), dict) else {}
    slots = mcfg.get("slots") if isinstance(mcfg.get("slots"), list) else []
    max_count = max(1, min(MAX_STREAM_CAPSULES, int(mcfg.get("max_count") or MAX_STREAM_CAPSULES)))
    needed_local = {str(sl.get("source") or "") for sl in slots if isinstance(sl, dict)}

    if "focus" in enabled_secs or "focus" in needed_local:
        txt, m = _collect_focus(user_id)
        if txt and "focus" in enabled_secs:
            blocks.append(f"## 站内数据 · 今日焦点\n{txt}")
        if m:
            local_values["focus"] = m[0]["value"]
    if "hq_multidb" in enabled_secs or "hq_multidb" in needed_local or "focus" in enabled_secs:
        txt, m = collect_multidb_hq_summary(user_id, start_day, end_day, cadence, vault_dir=VAULT_DIR)
        if txt and ("hq_multidb" in enabled_secs or "focus" in enabled_secs):
            blocks.append(f"## 站内数据 · HQ 多维库\n{txt}")
        if m:
            local_values["hq_multidb"] = m[0]["value"]
    if "ledger" in enabled_secs or "ledger" in needed_local:
        txt, m = _collect_ledger(user_id, start_day, end_day, cadence)
        if txt and "ledger" in enabled_secs:
            blocks.append(f"## 站内数据 · 随手记账\n{txt}")
        if m:
            local_values["ledger"] = m[0]["value"]
    if "pomodoro" in enabled_secs or "pomodoro" in needed_local:
        txt, m = _collect_pomodoro(user_id, start_day, end_day, cadence)
        if txt and "pomodoro" in enabled_secs:
            blocks.append(f"## 站内数据 · 番茄专注\n{txt}")
        if m:
            local_values["pomodoro"] = m[0]["value"]
    if "memory" in enabled_secs:
        txt = _collect_memory(user_id)
        if txt:
            blocks.append(f"## 站内数据 · 近期长期记忆\n{txt}")
    if "prev_briefings" in enabled_secs or "prev_briefings" in needed_local:
        txt, prev_cnt = _collect_prev_briefings(user_id, cadence)
        if txt and "prev_briefings" in enabled_secs:
            blocks.append(f"## 往期简报汇总素材\n{txt}")
        local_values["prev_briefings"] = f"{prev_cnt} 期"

    fetched_source_items: list[dict[str, Any]] = []
    sources_new_count = 0
    stream_source_ids = [str(s).strip() for s in (stream.get("source_ids") or []) if str(s).strip()]
    if ("sources" in enabled_secs or "sources" in needed_local) and stream_source_ids:
        txt, fetched_source_items, sources_new_count = _collect_sources(user_id, stream_source_ids)
        if txt and "sources" in enabled_secs:
            blocks.append(f"## 外部信源 · 最新未读条目（已去重）\n{txt}")
        local_values["sources"] = f"{sources_new_count} 条上新"
    elif "sources" in needed_local:
        local_values["sources"] = "0 条上新"

    should_skip = bool(
        stream.get("skip_if_empty")
        and set(enabled_secs) == {"sources"}
        and sources_new_count == 0
    )

    # Assemble metrics strictly following stream.metrics_config (capped at max_count <= 4)
    metrics: list[dict[str, str]] = []
    ai_metric_slots: list[dict[str, str]] = []
    for sl in slots[:max_count]:
        if not isinstance(sl, dict):
            continue
        src = str(sl.get("source") or "ai")
        lbl = str(sl.get("label") or "").strip()[:16]
        if not lbl:
            continue
        if src == "ai":
            ai_metric_slots.append({"label": lbl, "hint": str(sl.get("hint") or "").strip()[:80]})
        elif src in local_values:
            metrics.append({"label": lbl, "value": local_values[src]})

    city = (stream.get("weather_city") or settings.get("default_city") or "上海").strip()
    return {
        "now_iso": now_dt.strftime("%Y-%m-%d %H:%M"),
        "period_label": end_day if cadence == "daily" else f"{start_day} ~ {end_day}",
        "window_label": window_label,
        "enabled_sections": enabled_secs,
        "weather_city": city,
        "news_topics": stream.get("news_topics") or [],
        "source_ids": stream_source_ids,
        "sources_new_count": sources_new_count,
        "fetched_source_items": fetched_source_items,
        "should_skip": should_skip,
        "metrics": metrics[:max_count],
        "ai_metric_slots": ai_metric_slots,
        "max_metrics": max_count,
        "local_markdown": "\n\n".join(blocks) if blocks else "（本期未启用或暂无站内数据板块）",
    }


def extract_ai_metrics_from_markdown(
    content: str,
    base_metrics: list[dict[str, str]],
    max_count: int = MAX_STREAM_CAPSULES,
) -> tuple[str, list[dict[str, str]]]:
    """Parse optional trailing `<!-- briefing-metrics: [...] -->` emitted by LLM and merge cleanly."""
    cap = max(1, min(MAX_STREAM_CAPSULES, int(max_count or MAX_STREAM_CAPSULES)))
    merged = list(base_metrics)
    seen_labels = {m["label"] for m in merged}
    match = AI_METRICS_COMMENT_RE.search(content or "")
    cleaned = content
    if match:
        cleaned = AI_METRICS_COMMENT_RE.sub("", content).strip()
        try:
            parsed = json.loads(match.group(1))
            if isinstance(parsed, list):
                for item in parsed:
                    if len(merged) >= cap:
                        break
                    if not isinstance(item, dict):
                        continue
                    lbl = str(item.get("label") or "").strip()[:16]
                    val = str(item.get("value") or "").strip()[:28]
                    if lbl and val and lbl not in seen_labels:
                        seen_labels.add(lbl)
                        merged.append({"label": lbl, "value": val})
        except Exception:
            pass
    return cleaned, merged[:cap]


def build_briefing_prompt(stream: dict[str, Any], collected: dict[str, Any]) -> str:
    tone = TONE_HINTS.get(str(stream.get("tone") or "warm"), TONE_HINTS["warm"])
    length = LENGTH_HINTS.get(str(stream.get("length") or "concise"), LENGTH_HINTS["concise"])
    enabled = set(collected["enabled_sections"])

    extra_reqs: list[str] = []
    if "weather" in enabled:
        extra_reqs.append(f"- **天气出行**：请联网查询「{collected['weather_city']}」今日天气、温度与出行/穿衣提醒（若无联网工具则简明说明）。")
    if "calendar_cron" in enabled:
        extra_reqs.append("- **日程提醒**：结合今日/近期重要安排给出贴心提醒。")
    if "news_topics" in enabled:
        topics = collected.get("news_topics") or []
        if topics:
            extra_reqs.append(f"- **关注话题**：围绕「{'、'.join(topics)}」检索并提炼 2–4 条有价值的新动态。")
        else:
            extra_reqs.append("- **关注话题**：提炼 2–3 条值得关注的科技/生活精选动态。")
    if "sources" in enabled:
        extra_reqs.append(
            "- **外部信源精读**：严格基于下方「外部信源 · 最新未读条目」中的真实标题、作者、摘要与链接进行中文精读总结，"
            "按价值提炼核心看点，并在每条保留真实的 Markdown 原文链接；严禁编造未出现的文献或链接。"
        )
    if stream.get("custom_prompt"):
        extra_reqs.append(f"- **用户定制要求**：{stream['custom_prompt']}")

    ai_slots = collected.get("ai_metric_slots") or []
    if ai_slots:
        desc = "；".join(
            f"「{s['label']}」" + (f"（{s['hint']}）" if s.get("hint") else "")
            for s in ai_slots
        )
        extra_reqs.append(
            f"- **速览胶囊提炼**：请在正文最后另起一行输出 HTML 注释 `<!-- briefing-metrics: [{{\"label\":\"...\",\"value\":\"...\"}}] -->`，"
            f"仅填入以下 {len(ai_slots)} 项简短指标（每项 value 不超过 14 字）：{desc}。"
        )

    extra_block = "\n".join(extra_reqs) if extra_reqs else "- 仅基于上方站内真实数据撰写，严禁编造未提供的数字。"
    return (
        f"请为用户撰写本期「{stream['name']}」（时间：{collected['now_iso']}，统计区间：{collected['window_label']}）。\n"
        f"- 写作风格：{tone}\n"
        f"- 篇幅要求：{length}\n"
        f"- 输出格式：直接输出干净的中文 Markdown 正文（首行无需重复大标题，可使用 `##` 分板块，禁止客套开场白与收尾）。\n"
        f"- 数据真实性：站内数据必须严格依据下方真实统计，无数据时如实轻描淡写，绝不捏造。\n\n"
        f"### 额外板块与定制要求\n{extra_block}\n\n"
        f"### 已聚合的站内真实数据\n{collected['local_markdown']}"
    )
