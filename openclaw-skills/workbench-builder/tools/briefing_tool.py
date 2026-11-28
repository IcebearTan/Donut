#!/usr/bin/env python3
"""Official Donut 时光简报 (Briefings) CLI for OpenClaw agents & scheduled jobs.

Stdlib-only, strictly scoped to the caller's own workspace `vault/workbench/briefings/`.
Subcommands:
  - list-streams : list configured briefing streams and sections
  - upsert-stream: create or update a stream (daily/weekly/monthly/yearly/custom) and sync Cron
  - collect      : 0-token local aggregator (focus + ledger + pomodoro + memory + prev issues)
  - publish      : publish an issue via Portal `/portal-api/notify/briefing` (archive + Main Chat card + side banner)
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
VALID_SECTIONS = ("focus", "ledger", "pomodoro", "calendar_cron", "memory", "prev_briefings", "weather", "news_topics")
TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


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


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(str(tmp), str(path))


def _post_portal(path: str, payload: dict[str, Any], *, portal_url: str, agent_id: str) -> dict[str, Any]:
    token = _load_gateway_token()
    if not token:
        raise RuntimeError("Missing OpenClaw Gateway token")
    req = urllib.request.Request(
        f"{portal_url}{path}",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
            "X-OpenClaw-Agent-Id": agent_id,
        },
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _load_config() -> dict[str, Any]:
    cfg_path = _briefings_dir() / "config.json"
    if cfg_path.is_file():
        try:
            data = json.loads(cfg_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    ts = int(datetime.datetime.now(TZ_CN).timestamp() * 1000)
    return {
        "version": 1,
        "updated_at": ts,
        "settings": {"default_city": "上海", "default_deliver_chat_card": True, "default_deliver_banner": True},
        "streams": [
            {
                "id": "daily",
                "name": "每日简报",
                "cadence": "daily",
                "enabled": True,
                "schedule_time": "08:30",
                "weekday": 0,
                "monthday": 1,
                "month": 12,
                "cron_expr": "30 8 * * *",
                "sections": [{"id": s, "enabled": s in ("focus", "ledger", "pomodoro", "weather")} for s in VALID_SECTIONS],
                "weather_city": "",
                "news_topics": [],
                "custom_prompt": "",
                "tone": "warm",
                "length": "concise",
                "deliver_chat_card": True,
                "deliver_banner": True,
                "created_at": ts,
                "updated_at": ts,
            }
        ],
    }


def _collect_local(stream: dict[str, Any], settings: dict[str, Any]) -> dict[str, Any]:
    vault = _resolve_vault()
    now_dt = datetime.datetime.now(TZ_CN)
    today = now_dt.date()
    cadence = str(stream.get("cadence") or "daily")
    days_back = {"daily": 1, "weekly": 6, "monthly": 30, "yearly": 365}.get(cadence, 6)
    start_day = (today - datetime.timedelta(days=days_back)).isoformat() if cadence != "yearly" else f"{today.year}-01-01"
    end_day = today.isoformat()
    enabled = [s["id"] for s in (stream.get("sections") or []) if s.get("enabled")]

    blocks: list[str] = []
    metrics: list[dict[str, str]] = []

    if "focus" in enabled:
        fp = vault / "workbench" / "focus.json"
        if fp.is_file():
            try:
                fd = json.loads(fp.read_text(encoding="utf-8"))
                items = fd.get("items") or []
                pending = [x for x in items if not x.get("done")]
                must = sum(1 for x in pending if x.get("urgency") == "must")
                lines = [f"- 待办 {len(pending)} 项（紧急 {must}），已完成 {len(items) - len(pending)} 项"]
                for x in pending[:8]:
                    lines.append(f"  - [{x.get('urgency', 'plan')}] {x.get('title', '')}")
                blocks.append("## 今日焦点\n" + "\n".join(lines))
                metrics.append({"label": "今日焦点", "value": f"{len(pending)} 待办 · {must} 紧急"})
            except Exception:
                pass

    if "ledger" in enabled:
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
                blocks.append(f"## 随手记账\n- 区间消费 ¥{tot:.2f}（{len(rows)} 笔），本月累计 ¥{month_tot:.2f}")
                metrics.append({"label": "近期消费" if cadence == "daily" else "周期消费", "value": f"¥{tot:.0f}"})
            except Exception:
                pass

    if "pomodoro" in enabled:
        pp = vault / "workbench" / "pomodoro.json"
        if pp.is_file():
            try:
                pd = json.loads(pp.read_text(encoding="utf-8"))
                sess = [s for s in (pd.get("sessions") or []) if start_day <= str(s.get("date") or "") <= end_day]
                mins = sum(int(s.get("duration_minutes") or 0) for s in sess)
                blocks.append(f"## 番茄专注\n- 区间收获 {len(sess)} 颗番茄（{mins} 分钟）")
                metrics.append({"label": "番茄专注", "value": f"{len(sess)} 颗 · {mins}m"})
            except Exception:
                pass

    if "memory" in enabled:
        mp = _workspace_root() / "MEMORY.md"
        if mp.is_file():
            txt = mp.read_text(encoding="utf-8").strip()
            if txt:
                blocks.append("## 近期长期记忆\n" + txt[-1600:])

    if "prev_briefings" in enabled:
        idx_p = _briefings_dir() / "index.json"
        if idx_p.is_file():
            try:
                all_issues = json.loads(idx_p.read_text(encoding="utf-8"))
                target_cad = {"weekly": "daily", "monthly": "weekly", "yearly": "monthly"}.get(cadence)
                picked = [x for x in all_issues if (not target_cad or x.get("cadence") == target_cad)][:7]
                if picked:
                    parts = [f"### {x.get('title')}（{x.get('period_label')}）\n{x.get('summary', '')}" for x in picked]
                    blocks.append("## 往期简报素材\n" + "\n\n".join(parts))
            except Exception:
                pass

    city = (stream.get("weather_city") or settings.get("default_city") or "上海").strip()
    return {
        "stream": stream,
        "now": now_dt.strftime("%Y-%m-%d %H:%M"),
        "period_label": end_day if cadence == "daily" else f"{start_day} ~ {end_day}",
        "enabled_sections": enabled,
        "weather_city": city,
        "news_topics": stream.get("news_topics") or [],
        "metrics": metrics[:4],
        "local_markdown": "\n\n".join(blocks) if blocks else "（暂无站内数据）",
    }


def _build_cron_expr(cadence: str, sched_time: str, weekday: int, monthday: int, month: int, custom: str) -> str:
    if cadence == "custom" and custom:
        return " ".join(custom.split())
    m = TIME_RE.match(sched_time or "08:30")
    hh, mm = (int(m.group(1)), int(m.group(2))) if m else (8, 30)
    if cadence == "weekly":
        return f"{mm} {hh} * * {max(0, min(6, weekday))}"
    if cadence == "monthly":
        return f"{mm} {hh} {max(1, min(28, monthday))} * *"
    if cadence == "yearly":
        return f"{mm} {hh} {max(1, min(31, monthday))} {max(1, min(12, month))} *"
    return f"{mm} {hh} * * *"


def main() -> None:
    parser = argparse.ArgumentParser(description="Donut 时光简报 CLI")
    parser.add_argument("--portal-url", default=DEFAULT_PORTAL_URL)
    parser.add_argument("--agent-id", default=_infer_agent_id())
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list-streams")

    p_up = sub.add_parser("upsert-stream")
    p_up.add_argument("--id", required=True)
    p_up.add_argument("--name", required=True)
    p_up.add_argument("--cadence", choices=("daily", "weekly", "monthly", "yearly", "custom"), default="weekly")
    p_up.add_argument("--time", default="08:30")
    p_up.add_argument("--weekday", type=int, default=0)
    p_up.add_argument("--monthday", type=int, default=1)
    p_up.add_argument("--month", type=int, default=12)
    p_up.add_argument("--cron-expr", default="")
    p_up.add_argument("--sections", default="", help="Comma-separated enabled section ids")
    p_up.add_argument("--weather-city", default="")
    p_up.add_argument("--topics", default="", help="Comma-separated news topics")
    p_up.add_argument("--custom-prompt", default="")
    p_up.add_argument("--tone", choices=("warm", "crisp", "editorial"), default="warm")
    p_up.add_argument("--length", choices=("concise", "detailed"), default="concise")
    p_up.add_argument("--enabled", choices=("true", "false"), default="true")
    p_up.add_argument("--chat-card", choices=("true", "false"), default="true")
    p_up.add_argument("--banner", choices=("true", "false"), default="true")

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

    args = parser.parse_args()
    cfg = _load_config()

    if args.cmd == "list-streams":
        print(json.dumps(cfg, ensure_ascii=False, indent=2))
        return

    if args.cmd == "upsert-stream":
        ts = int(datetime.datetime.now(TZ_CN).timestamp() * 1000)
        streams = list(cfg.get("streams") or [])
        existing = next((s for s in streams if s.get("id") == args.id), None)
        sec_ids = [s.strip() for s in args.sections.split(",") if s.strip() in VALID_SECTIONS]
        if sec_ids:
            sections = [{"id": sid, "enabled": sid in sec_ids} for sid in VALID_SECTIONS]
        elif existing:
            sections = existing.get("sections") or []
        else:
            default_on = {"focus", "ledger", "pomodoro", "weather"} if args.cadence == "daily" else {"prev_briefings", "focus", "ledger", "pomodoro"}
            sections = [{"id": sid, "enabled": sid in default_on} for sid in VALID_SECTIONS]
        topics = [t.strip() for t in re.split(r"[,，、]+", args.topics) if t.strip()][:8] if args.topics else (existing.get("news_topics") if existing else [])
        stream = {
            **(existing or {}),
            "id": args.id,
            "name": args.name,
            "cadence": args.cadence,
            "enabled": args.enabled == "true",
            "schedule_time": args.time,
            "weekday": args.weekday,
            "monthday": args.monthday,
            "month": args.month,
            "cron_expr": _build_cron_expr(args.cadence, args.time, args.weekday, args.monthday, args.month, args.cron_expr),
            "sections": sections,
            "weather_city": args.weather_city or (existing.get("weather_city", "") if existing else ""),
            "news_topics": topics,
            "custom_prompt": args.custom_prompt or (existing.get("custom_prompt", "") if existing else ""),
            "tone": args.tone,
            "length": args.length,
            "deliver_chat_card": args.chat_card == "true",
            "deliver_banner": args.banner == "true",
            "created_at": int((existing or {}).get("created_at") or ts),
            "updated_at": ts,
        }
        streams = [stream if s.get("id") == args.id else s for s in streams] if existing else [*streams, stream]
        cfg["streams"] = streams
        cfg["updated_at"] = ts
        _atomic_write_json(_briefings_dir() / "config.json", cfg)
        sync_res: dict[str, Any] = {"cron_synced": False}
        try:
            sync_res = _post_portal(
                "/portal-api/notify/briefing/sync-cron",
                {"stream_id": args.id},
                portal_url=args.portal_url.rstrip("/"),
                agent_id=args.agent_id,
            )
        except Exception as exc:
            sync_res["warning"] = str(exc)
        print(json.dumps({"ok": True, "stream": stream, **sync_res}, ensure_ascii=False))
        return

    if args.cmd == "collect":
        stream = next((s for s in (cfg.get("streams") or []) if s.get("id") == args.stream), None)
        if not stream:
            raise SystemExit(f"Stream not found: {args.stream}")
        print(json.dumps(_collect_local(stream, cfg.get("settings") or {}), ensure_ascii=False, indent=2))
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
        metrics: list[dict[str, str]] = []
        if args.metrics_json:
            try:
                parsed = json.loads(args.metrics_json)
                if isinstance(parsed, list):
                    metrics = parsed
            except Exception:
                pass
        else:
            stream = next((s for s in (cfg.get("streams") or []) if s.get("id") == args.stream), None)
            if stream:
                metrics = _collect_local(stream, cfg.get("settings") or {}).get("metrics") or []
        payload = {
            "stream_id": args.stream,
            "title": args.title,
            "summary": args.summary,
            "content": content,
            "metrics": metrics,
            "period_label": args.period_label,
            "dedupe_key": args.dedupe_key or f"cli:{args.stream}:{datetime.datetime.now(TZ_CN).strftime('%Y-%m-%d')}:{uuid.uuid4().hex[:6]}",
        }
        res = _post_portal(
            "/portal-api/notify/briefing",
            payload,
            portal_url=args.portal_url.rstrip("/"),
            agent_id=args.agent_id,
        )
        print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
