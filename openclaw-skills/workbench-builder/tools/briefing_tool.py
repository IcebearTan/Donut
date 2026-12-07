#!/usr/bin/env python3
"""Official Donut 时光简报 (Briefings) CLI for OpenClaw agents & scheduled jobs.

Stdlib-only, strictly scoped to the caller's own agent workspace (`vault/workbench/briefings/`).
Calls Donut Portal's loopback `/portal-api/agent/briefings/*` & `/portal-api/notify/briefing`
endpoints so schema validation (including the strict <=4 capsule cap) and OpenClaw Cron sync
stay 100% consistent with the Workbench UI.

Subcommands:
  - list-streams : inspect current user's streams, sections, and capsule slots
  - set-settings : update default city / delivery defaults
  - upsert-stream: create or patch any stream (cadence, schedule, sections, <=4 capsules, prompt)
  - delete-stream: delete a stream and its managed Cron job
  - collect      : 0-token local aggregator (focus + ledger + pomodoro + memory + prev issues)
  - publish      : publish an issue (archive + Main Chat card + side banner)
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
import sqlite3
import sys
import urllib.error
import urllib.request
import uuid
from contextlib import closing
from pathlib import Path
from typing import Any

TZ_CN = datetime.timezone(datetime.timedelta(hours=8))
DEFAULT_PORTAL_URL = os.environ.get("PORTAL_LOCAL_URL", "http://127.0.0.1:8081").rstrip("/")
VALID_SECTIONS = ("focus", "hq_multidb", "ledger", "pomodoro", "calendar_cron", "memory", "prev_briefings", "weather", "news_topics", "sources")
VALID_CAPSULE_SOURCES = ("focus", "hq_multidb", "ledger", "pomodoro", "prev_briefings", "sources", "ai")
MAX_CAPSULES = 4
MAX_SOURCES = 6
AI_METRICS_RE = re.compile(r"<!--\s*briefing-metrics:\s*(\[[\s\S]*?\])\s*-->", re.IGNORECASE)


def _workspace_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _resolve_vault() -> Path:
    ws_vault = _workspace_root() / "vault"
    if ws_vault.exists():
        return ws_vault
    cwd_vault = Path.cwd() / "vault"
    if cwd_vault.exists():
        return cwd_vault
    ws_vault.mkdir(parents=True, exist_ok=True)
    return ws_vault


def _briefings_dir() -> Path:
    root = _resolve_vault() / "workbench" / "briefings"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _infer_agent_id() -> str:
    env_id = (os.environ.get("OPENCLAW_AGENT_ID") or "").strip()
    if env_id:
        return env_id
    name = _workspace_root().name.lower()
    if name.startswith("workspace-"):
        return name.split("workspace-", 1)[1]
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


def _call_portal(
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    *,
    portal_url: str,
    agent_id: str,
) -> dict[str, Any]:
    token = _load_gateway_token()
    if not token:
        raise SystemExit("Missing OpenClaw Gateway token (OPENCLAW_GATEWAY_TOKEN or ~/.openclaw/openclaw.json)")
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        f"{portal_url}{path}",
        data=data,
        method=method,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
            "X-OpenClaw-Agent-Id": agent_id,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:400]
        raise SystemExit(f"Portal API HTTP {exc.code}: {detail}")
    except Exception as exc:
        raise SystemExit(f"Portal API call failed: {exc}")


def _load_local_config() -> dict[str, Any]:
    cfg_path = _briefings_dir() / "config.json"
    if cfg_path.is_file():
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {"settings": {"default_city": "上海"}, "streams": []}


def _parse_capsules_arg(raw_json: str, raw_short: str, max_count: int) -> dict[str, Any] | None:
    slots: list[dict[str, str]] = []
    if raw_json:
        parsed = json.loads(raw_json)
        if not isinstance(parsed, list):
            raise SystemExit("--capsules-json must be a JSON array")
        if len(parsed) > MAX_CAPSULES:
            raise SystemExit(f"At most {MAX_CAPSULES} capsules are allowed per stream")
        for idx, item in enumerate(parsed):
            if not isinstance(item, dict):
                continue
            src = str(item.get("source") or "ai").strip().lower()
            if src not in VALID_CAPSULE_SOURCES:
                src = "ai"
            lbl = str(item.get("label") or "").strip()[:16]
            if not lbl:
                continue
            slots.append(
                {
                    "id": str(item.get("id") or f"{src}-{idx + 1}")[:24],
                    "label": lbl,
                    "source": src,
                    "hint": str(item.get("hint") or "").strip()[:80],
                }
            )
    elif raw_short:
        # Shorthand format: "focus:今日焦点,ledger:昨日消费,ai:上海天气:晴 11~18°C"
        parts = [p.strip() for p in raw_short.split(",") if p.strip()]
        if len(parts) > MAX_CAPSULES:
            raise SystemExit(f"At most {MAX_CAPSULES} capsules are allowed per stream")
        for idx, part in enumerate(parts):
            segs = [s.strip() for s in part.split(":", 2)]
            src = segs[0].lower() if segs[0].lower() in VALID_CAPSULE_SOURCES else "ai"
            lbl = segs[1] if len(segs) >= 2 and segs[1] else (segs[0] if src == "ai" else src)
            hint = segs[2] if len(segs) >= 3 else ""
            slots.append({"id": f"{src}-{idx + 1}", "label": lbl[:16], "source": src, "hint": hint[:80]})
    else:
        return None
    cap = max(1, min(MAX_CAPSULES, int(max_count or MAX_CAPSULES)))
    return {"max_count": cap, "slots": slots[:cap]}


def _pending_seen_file(stream_id: str) -> Path:
    safe_id = re.sub(r"[^a-z0-9_-]+", "", (stream_id or "daily").lower())[:32] or "daily"
    return _briefings_dir() / f".pending_seen_{safe_id}.json"


def _collect_local(
    stream: dict[str, Any],
    settings: dict[str, Any],
    *,
    portal_url: str = "",
    agent_id: str = "",
    include_sources: bool = True,
) -> dict[str, Any]:
    vault = _resolve_vault()
    now_dt = datetime.datetime.now(TZ_CN)
    today = now_dt.date()
    cadence = str(stream.get("cadence") or "daily")
    days_back = {"daily": 1, "weekly": 6, "monthly": 30, "yearly": 365}.get(cadence, 6)
    start_day = (today - datetime.timedelta(days=days_back)).isoformat() if cadence != "yearly" else f"{today.year}-01-01"
    end_day = today.isoformat()
    enabled = [s["id"] for s in (stream.get("sections") or []) if s.get("enabled")]
    mcfg = stream.get("metrics_config") if isinstance(stream.get("metrics_config"), dict) else {}
    slots = mcfg.get("slots") if isinstance(mcfg.get("slots"), list) else []
    max_cap = max(1, min(MAX_CAPSULES, int(mcfg.get("max_count") or MAX_CAPSULES)))
    needed_local = {str(sl.get("source") or "") for sl in slots if isinstance(sl, dict)}

    blocks: list[str] = []
    local_values: dict[str, str] = {}

    if "focus" in enabled or "focus" in needed_local:
        fp = vault / "workbench" / "focus.json"
        if fp.is_file():
            try:
                fd = json.loads(fp.read_text(encoding="utf-8"))
                items = fd.get("items") or []
                pending = [x for x in items if not x.get("done")]
                must = sum(1 for x in pending if x.get("urgency") == "must")
                if "focus" in enabled:
                    lines = [f"- 待办 {len(pending)} 项（紧急 {must}），已完成 {len(items) - len(pending)} 项"]
                    for x in pending[:8]:
                        lines.append(f"  - [{x.get('urgency', 'plan')}] {x.get('title', '')}")
                    blocks.append("## 今日焦点\n" + "\n".join(lines))
                local_values["focus"] = f"{len(pending)} 待办 · {must} 紧急"
            except Exception:
                pass

    if "ledger" in enabled or "ledger" in needed_local:
        lp = vault / "workbench" / "ledger.db"
        if lp.is_file():
            try:
                with closing(sqlite3.connect(f"file:{lp}?mode=ro", uri=True, timeout=3)) as conn:
                    rows = conn.execute(
                        "SELECT amount, category FROM ledger_entries WHERE occurred_date >= ? AND occurred_date <= ?",
                        (start_day, end_day),
                    ).fetchall()
                    month_tot = float(
                        conn.execute(
                            "SELECT COALESCE(SUM(amount), 0) FROM ledger_entries WHERE month = ?",
                            (end_day[:7],),
                        ).fetchone()[0]
                        or 0.0
                    )
                tot = round(sum(float(r[0]) for r in rows), 2)
                if "ledger" in enabled:
                    blocks.append(f"## 随手记账\n- 区间消费 ¥{tot:.2f}（{len(rows)} 笔），本月累计 ¥{month_tot:.2f}")
                local_values["ledger"] = f"¥{tot:.0f}"
            except Exception:
                pass

    if "pomodoro" in enabled or "pomodoro" in needed_local:
        pp = vault / "workbench" / "pomodoro.json"
        if pp.is_file():
            try:
                pd = json.loads(pp.read_text(encoding="utf-8"))
                sess = [s for s in (pd.get("sessions") or []) if start_day <= str(s.get("date") or "") <= end_day]
                mins = sum(int(s.get("duration_minutes") or 0) for s in sess)
                if "pomodoro" in enabled:
                    blocks.append(f"## 番茄专注\n- 区间收获 {len(sess)} 颗番茄（{mins} 分钟）")
                local_values["pomodoro"] = f"{len(sess)} 颗 · {mins}m"
            except Exception:
                pass

    if "memory" in enabled:
        mp = _workspace_root() / "MEMORY.md"
        if mp.is_file():
            txt = mp.read_text(encoding="utf-8").strip()
            if txt:
                blocks.append("## 近期长期记忆\n" + txt[-1600:])

    if "prev_briefings" in enabled or "prev_briefings" in needed_local:
        idx_p = _briefings_dir() / "index.json"
        prev_cnt = 0
        if idx_p.is_file():
            try:
                all_issues = json.loads(idx_p.read_text(encoding="utf-8"))
                target_cad = {"weekly": "daily", "monthly": "weekly", "yearly": "monthly"}.get(cadence)
                picked = [x for x in all_issues if (not target_cad or x.get("cadence") == target_cad)][:7]
                prev_cnt = len(picked)
                if picked and "prev_briefings" in enabled:
                    parts = [f"### {x.get('title')}（{x.get('period_label')}）\n{x.get('summary', '')}" for x in picked]
                    blocks.append("## 往期简报素材\n" + "\n\n".join(parts))
            except Exception:
                pass
        local_values["prev_briefings"] = f"{prev_cnt} 期"

    fetched_source_items: list[dict[str, Any]] = []
    sources_new_count = 0
    stream_source_ids = [str(s).strip() for s in (stream.get("source_ids") or []) if str(s).strip()]
    if include_sources and ("sources" in enabled or "sources" in needed_local) and stream_source_ids and portal_url and agent_id:
        try:
            sres = _call_portal(
                "POST",
                "/portal-api/agent/sources/fetch",
                {"source_ids": stream_source_ids, "only_new": True, "dry_run": True},
                portal_url=portal_url,
                agent_id=agent_id,
            )
            fetched_source_items = sres.get("items") or []
            sources_new_count = len(fetched_source_items)
            if "sources" in enabled:
                if fetched_source_items:
                    lines = [f"- 本周期共抓取到 **{sources_new_count}** 条未读新条目（已去重）："]
                    for idx, it in enumerate(fetched_source_items[:24], start=1):
                        authors = ", ".join(it.get("authors") or [])
                        ap = f" | 作者：{authors}" if authors else ""
                        up = f" | 原文：{it['url']}" if it.get("url") else ""
                        pp = f" | PDF：{it['pdf_url']}" if it.get("pdf_url") else ""
                        lines.append(
                            f"  {idx}. [{it.get('source_name', it.get('source_id', ''))}] **{it.get('title', '')}**{ap}{up}{pp}\n"
                            f"     摘要：{str(it.get('summary') or '')[:360]}"
                        )
                    blocks.append("## 外部信源 · 最新未读条目\n" + "\n".join(lines))
                else:
                    blocks.append("## 外部信源 · 最新未读条目\n- 已挂载信源本周期暂无未读新条目")
            local_values["sources"] = f"{sources_new_count} 条上新"
        except SystemExit:
            local_values["sources"] = "抓取异常"
    elif "sources" in needed_local:
        local_values["sources"] = "0 条上新"

    should_skip = bool(
        stream.get("skip_if_empty")
        and set(enabled) == {"sources"}
        and sources_new_count == 0
    )

    metrics: list[dict[str, str]] = []
    ai_slots: list[dict[str, str]] = []
    for sl in slots[:max_cap]:
        if not isinstance(sl, dict):
            continue
        src = str(sl.get("source") or "ai")
        lbl = str(sl.get("label") or "").strip()[:16]
        if not lbl:
            continue
        if src == "ai":
            ai_slots.append({"label": lbl, "hint": str(sl.get("hint") or "").strip()[:80]})
        elif src in local_values:
            metrics.append({"label": lbl, "value": local_values[src]})

    city = (stream.get("weather_city") or settings.get("default_city") or "上海").strip()
    return {
        "stream": stream,
        "now": now_dt.strftime("%Y-%m-%d %H:%M"),
        "period_label": end_day if cadence == "daily" else f"{start_day} ~ {end_day}",
        "enabled_sections": enabled,
        "weather_city": city,
        "news_topics": stream.get("news_topics") or [],
        "source_ids": stream_source_ids,
        "sources_new_count": sources_new_count,
        "fetched_source_items": fetched_source_items,
        "should_skip": should_skip,
        "metrics": metrics[:max_cap],
        "ai_metric_slots": ai_slots,
        "max_metrics": max_cap,
        "local_markdown": "\n\n".join(blocks) if blocks else "（暂无站内数据）",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Donut 时光简报 Official Agent CLI")
    parser.add_argument("--portal-url", default=DEFAULT_PORTAL_URL)
    parser.add_argument("--agent-id", default=_infer_agent_id())
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list-streams")

    p_set = sub.add_parser("set-settings")
    p_set.add_argument("--default-city", default=None)
    p_set.add_argument("--chat-card", choices=("true", "false"), default=None)
    p_set.add_argument("--banner", choices=("true", "false"), default=None)

    p_up = sub.add_parser("upsert-stream")
    p_up.add_argument("--id", required=True)
    p_up.add_argument("--name", default=None)
    p_up.add_argument("--cadence", choices=("daily", "weekly", "monthly", "yearly", "custom"), default=None)
    p_up.add_argument("--time", default=None)
    p_up.add_argument("--weekday", type=int, default=None)
    p_up.add_argument("--monthday", type=int, default=None)
    p_up.add_argument("--month", type=int, default=None)
    p_up.add_argument("--cron-expr", default=None)
    p_up.add_argument("--sections", default="", help="Comma-separated enabled section ids")
    p_up.add_argument("--source-ids", default=None, help="Comma-separated underlying source IDs (max 6)")
    p_up.add_argument("--skip-if-empty", choices=("true", "false"), default=None)
    p_up.add_argument("--capsules-json", default="", help="JSON array of up to 4 capsule slots")
    p_up.add_argument("--capsules", default="", help="Shorthand: source:label[:hint],... (max 4)")
    p_up.add_argument("--max-capsules", type=int, default=MAX_CAPSULES)
    p_up.add_argument("--weather-city", default=None)
    p_up.add_argument("--topics", default=None, help="Comma-separated news topics")
    p_up.add_argument("--custom-prompt", default=None)
    p_up.add_argument("--tone", choices=("warm", "crisp", "editorial"), default=None)
    p_up.add_argument("--length", choices=("concise", "detailed"), default=None)
    p_up.add_argument("--enabled", choices=("true", "false"), default=None)
    p_up.add_argument("--chat-card", choices=("true", "false"), default=None)
    p_up.add_argument("--banner", choices=("true", "false"), default=None)

    p_del = sub.add_parser("delete-stream")
    p_del.add_argument("--id", required=True)

    p_col = sub.add_parser("collect")
    p_col.add_argument("--stream", default="daily")

    p_pub = sub.add_parser("publish")
    p_pub.add_argument("--stream", default="daily")
    p_pub.add_argument("--title", default="")
    p_pub.add_argument("--summary", default="")
    p_pub.add_argument("--period-label", default="")
    p_pub.add_argument("--content", default="")
    p_pub.add_argument("--content-file", default="")
    p_pub.add_argument("--metrics-json", default="")
    p_pub.add_argument("--dedupe-key", default=None)
    p_pub.add_argument("--created-at-ms", type=int, default=None)
    p_pub.add_argument("--chat-card", choices=("true", "false"), default=None)
    p_pub.add_argument("--banner", choices=("true", "false"), default=None)

    args = parser.parse_args()
    portal_url = args.portal_url.rstrip("/")
    agent_id = args.agent_id

    if args.cmd == "list-streams":
        res = _call_portal("GET", "/portal-api/agent/briefings/state", portal_url=portal_url, agent_id=agent_id)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return

    if args.cmd == "set-settings":
        payload: dict[str, Any] = {}
        if args.default_city is not None:
            payload["default_city"] = args.default_city
        if args.chat_card is not None:
            payload["default_deliver_chat_card"] = args.chat_card == "true"
        if args.banner is not None:
            payload["default_deliver_banner"] = args.banner == "true"
        res = _call_portal("PUT", "/portal-api/agent/briefings/settings", payload, portal_url=portal_url, agent_id=agent_id)
        print(json.dumps(res, ensure_ascii=False))
        return

    if args.cmd == "delete-stream":
        res = _call_portal("DELETE", f"/portal-api/agent/briefings/streams/{args.id}", portal_url=portal_url, agent_id=agent_id)
        print(json.dumps(res, ensure_ascii=False))
        return

    if args.cmd == "upsert-stream":
        payload = {"id": args.id}
        if args.name is not None:
            payload["name"] = args.name
        if args.cadence is not None:
            payload["cadence"] = args.cadence
        if args.time is not None:
            payload["schedule_time"] = args.time
        if args.weekday is not None:
            payload["weekday"] = args.weekday
        if args.monthday is not None:
            payload["monthday"] = args.monthday
        if args.month is not None:
            payload["month"] = args.month
        if args.cron_expr is not None:
            payload["cron_expr"] = args.cron_expr
        if args.sections:
            sec_ids = [s.strip() for s in args.sections.split(",") if s.strip() in VALID_SECTIONS]
            payload["sections"] = [{"id": sid, "enabled": sid in sec_ids} for sid in VALID_SECTIONS]
        if args.source_ids is not None:
            payload["source_ids"] = [s.strip() for s in re.split(r"[,，\s]+", args.source_ids) if s.strip()][:MAX_SOURCES]
        if args.skip_if_empty is not None:
            payload["skip_if_empty"] = args.skip_if_empty == "true"
        mcfg = _parse_capsules_arg(args.capsules_json, args.capsules, args.max_capsules)
        if mcfg is not None:
            payload["metrics_config"] = mcfg
        if args.weather_city is not None:
            payload["weather_city"] = args.weather_city
        if args.topics is not None:
            payload["news_topics"] = [t.strip() for t in re.split(r"[,，、]+", args.topics) if t.strip()][:8]
        if args.custom_prompt is not None:
            payload["custom_prompt"] = args.custom_prompt
        if args.tone is not None:
            payload["tone"] = args.tone
        if args.length is not None:
            payload["length"] = args.length
        if args.enabled is not None:
            payload["enabled"] = args.enabled == "true"
        if args.chat_card is not None:
            payload["deliver_chat_card"] = args.chat_card == "true"
        if args.banner is not None:
            payload["deliver_banner"] = args.banner == "true"
        res = _call_portal("POST", "/portal-api/agent/briefings/streams", payload, portal_url=portal_url, agent_id=agent_id)
        print(json.dumps(res, ensure_ascii=False))
        return

    if args.cmd == "collect":
        try:
            collected = _call_portal(
                "POST",
                "/portal-api/agent/briefings/collect",
                {"stream_id": args.stream},
                portal_url=portal_url,
                agent_id=agent_id,
            )
        except SystemExit:
            cfg = _load_local_config()
            stream = next((s for s in (cfg.get("streams") or []) if s.get("id") == args.stream), None)
            if not stream:
                raise SystemExit(f"Stream not found: {args.stream}")
            collected = _collect_local(
                stream,
                cfg.get("settings") or {},
                portal_url=portal_url,
                agent_id=agent_id,
                include_sources=True,
            )
        pending_path = _pending_seen_file(args.stream)
        pending_payload = {
            "items": collected.get("fetched_source_items") or [],
            "metrics": collected.get("metrics") or [],
            "period_label": collected.get("period_label") or "",
        }
        pending_path.write_text(
            json.dumps(pending_payload, ensure_ascii=False),
            encoding="utf-8",
        )
        print(json.dumps(collected, ensure_ascii=False, indent=2))
        return

    if args.cmd == "publish":
        content = args.content
        if args.content_file:
            content = Path(args.content_file).read_text(encoding="utf-8")
        elif not content and not sys.stdin.isatty():
            content = sys.stdin.read()
        content = content.strip()
        if not content:
            raise SystemExit("Empty briefing content")

        cfg = _load_local_config()
        stream = next((s for s in (cfg.get("streams") or []) if s.get("id") == args.stream), None)
        max_cap = int(((stream or {}).get("metrics_config") or {}).get("max_count") or MAX_CAPSULES)
        max_cap = max(1, min(MAX_CAPSULES, max_cap))

        pending_path = _pending_seen_file(args.stream)
        mark_seen_items: list[dict[str, Any]] = []
        cached_metrics: list[dict[str, str]] = []
        cached_period = ""
        if pending_path.is_file():
            try:
                raw_seen = json.loads(pending_path.read_text(encoding="utf-8"))
                if isinstance(raw_seen, list):
                    mark_seen_items = [x for x in raw_seen if isinstance(x, dict)]
                elif isinstance(raw_seen, dict):
                    mark_seen_items = [x for x in (raw_seen.get("items") or []) if isinstance(x, dict)]
                    cached_metrics = [x for x in (raw_seen.get("metrics") or []) if isinstance(x, dict)]
                    cached_period = str(raw_seen.get("period_label") or "")
            except Exception:
                pass

        metrics: list[dict[str, str]] = []
        if args.metrics_json:
            parsed = json.loads(args.metrics_json)
            if isinstance(parsed, list):
                metrics = parsed
        elif cached_metrics:
            metrics = cached_metrics
        else:
            try:
                cres = _call_portal(
                    "POST",
                    "/portal-api/agent/briefings/collect",
                    {"stream_id": args.stream},
                    portal_url=portal_url,
                    agent_id=agent_id,
                )
                metrics = cres.get("metrics") or []
                cached_period = cached_period or str(cres.get("period_label") or "")
            except SystemExit:
                if stream:
                    metrics = _collect_local(stream, cfg.get("settings") or {}, include_sources=False).get("metrics") or []

        # Also harvest any trailing `<!-- briefing-metrics: [...] -->` from markdown and strip it
        m_ai = AI_METRICS_RE.search(content)
        if m_ai:
            content = AI_METRICS_RE.sub("", content).strip()
            try:
                extra = json.loads(m_ai.group(1))
                seen = {str(x.get("label") or "") for x in metrics if isinstance(x, dict)}
                if isinstance(extra, list):
                    for item in extra:
                        if isinstance(item, dict) and item.get("label") and item.get("value"):
                            lbl = str(item["label"]).strip()
                            if lbl not in seen:
                                seen.add(lbl)
                                metrics.append({"label": lbl[:16], "value": str(item["value"]).strip()[:28]})
            except Exception:
                pass

        payload = {
            "stream_id": args.stream,
            "title": args.title,
            "summary": args.summary,
            "content": content,
            "metrics": metrics[:max_cap],
            "period_label": args.period_label or cached_period,
            "dedupe_key": args.dedupe_key or f"cli:{args.stream}:{datetime.datetime.now(TZ_CN).strftime('%Y-%m-%d')}:{uuid.uuid4().hex[:6]}",
            "mark_seen_items": mark_seen_items,
        }
        if args.created_at_ms is not None:
            payload["created_at_ms"] = args.created_at_ms
        if args.chat_card is not None:
            payload["deliver_chat_card"] = args.chat_card == "true"
        if args.banner is not None:
            payload["deliver_banner"] = args.banner == "true"
        res = _call_portal("POST", "/portal-api/notify/briefing", payload, portal_url=portal_url, agent_id=agent_id)
        if pending_path.exists():
            pending_path.unlink(missing_ok=True)
        print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
