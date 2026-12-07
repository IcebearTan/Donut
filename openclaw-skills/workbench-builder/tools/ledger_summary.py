#!/usr/bin/env python3
"""
Donut Workbench Ledger Summary CLI (read-only)
Default mode calls Donut Portal's loopback `/portal-api/agent/ledger` & `/budget-tags` endpoints.
Pass `--vault-dir` only for offline SQLite fallback / unit tests.
"""
from __future__ import annotations

import argparse
import calendar
import json
import os
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any

DEFAULT_PORTAL_URL = os.environ.get("PORTAL_LOCAL_URL", "http://127.0.0.1:8081").rstrip("/")
LEAK_MIN_COUNT, LEAK_MAX_AVG, DEFAULT_TOP = 3, 60.0, 5


def _infer_agent_id() -> str:
    env_id = (os.environ.get("OPENCLAW_AGENT_ID") or "").strip()
    if env_id:
        return env_id
    name = Path(__file__).resolve().parent.parent.name.lower()
    if name.startswith("workspace-"):
        return name.split("workspace-", 1)[1]
    if name.startswith("u_"):
        return name
    return "main"


def _load_gateway_token() -> str:
    env_tok = (os.environ.get("OPENCLAW_GATEWAY_TOKEN") or "").strip()
    if env_tok:
        return env_tok
    cfg = Path(os.environ.get("OPENCLAW_HOME", str(Path.home()))) / ".openclaw" / "openclaw.json"
    if cfg.is_file():
        try:
            tok = json.loads(cfg.read_text(encoding="utf-8")).get("gateway", {}).get("auth", {}).get("token", "")
            if tok:
                return str(tok).strip()
        except Exception:
            pass
    return ""


def _call_portal(path: str) -> dict[str, Any]:
    token = _load_gateway_token()
    if not token:
        raise SystemExit("Missing OPENCLAW_GATEWAY_TOKEN (and not found in ~/.openclaw/openclaw.json)")
    url = f"{DEFAULT_PORTAL_URL}{path}"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "X-OpenClaw-Agent-Id": _infer_agent_id(),
            "Accept": "application/json",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"HTTP {exc.code}: {exc.read().decode('utf-8', errors='replace')}") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"Cannot reach Donut Portal at {url}: {exc}") from exc


def _run_api_mode(args: argparse.Namespace) -> int:
    if args.budget_tag or args.project_id:
        qs: dict[str, str] = {}
        if args.month:
            qs["month"] = args.month
        if args.budget_tag:
            qs["budget_tag"] = args.budget_tag
        if args.project_id:
            qs["project_id"] = args.project_id
        suffix = f"?{urllib.parse.urlencode(qs)}" if qs else ""
        res = _call_portal(f"/portal-api/agent/ledger/budget-tags{suffix}")
        print(json.dumps(res, ensure_ascii=False, separators=(",", ":")))
        return 0

    suffix = f"?month={urllib.parse.quote(args.month, safe='')}" if args.month else ""
    ov = _call_portal(f"/portal-api/agent/ledger{suffix}")
    s = ov.get("summary") or {}
    top = max(1, min(args.top, 20))
    out = {
        "ok": True,
        "month": ov.get("month"),
        "available_months": ov.get("available_months") or [],
        "total": s.get("month_total", 0.0),
        "income_total": s.get("month_income", 0.0),
        "net_balance": s.get("net_balance", 0.0),
        "count": s.get("count", 0),
        "expense_count": s.get("expense_count", 0),
        "income_count": s.get("income_count", 0),
        "daily_avg": s.get("daily_avg", 0.0),
        "budget": s.get("budget", 0.0),
        "budget_remaining": s.get("budget_remaining", 0.0),
        "categories": ov.get("categories") or [],
        "income_categories": ov.get("income_categories") or [],
        "hidden_leaks": ov.get("hidden_leaks") or [],
        "top_expenses": (ov.get("top_expenses") or [])[:top],
        "top_incomes": (ov.get("top_incomes") or [])[:top],
    }
    print(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    return 0


def _bucket_totals(rows: list[tuple[str, float]], total: float) -> list[dict[str, Any]]:
    buckets: dict[str, dict[str, Any]] = {}
    for name, amount in rows:
        slot = buckets.setdefault(name, {"name": name, "total": 0.0, "count": 0})
        slot["total"] += amount
        slot["count"] += 1
    return sorted(
        ({**b, "total": round(b["total"], 2), "pct": round(b["total"] / total * 100, 1) if total else 0.0}
         for b in buckets.values()),
        key=lambda b: -b["total"],
    )


def _resolve_local_vault(vault_dir: str | None) -> Path | None:
    if vault_dir:
        return Path(vault_dir).expanduser().resolve()
    script_vault = Path(__file__).resolve().parent.parent / "vault"
    cwd_vault = Path.cwd() / "vault"
    if script_vault.exists():
        return script_vault
    if cwd_vault.exists():
        return cwd_vault
    return None


def _run_offline_sqlite_mode(args: argparse.Namespace) -> int:
    vault = _resolve_local_vault(args.vault_dir)
    if vault is None:
        raise SystemExit("Cannot locate workspace vault directory; pass --vault-dir explicitly")
    db_path = vault / "workbench" / "ledger.db"
    if not db_path.exists():
        print(json.dumps({"ok": False, "error": "账本尚未创建（还没有任何记账数据）"}, ensure_ascii=False))
        return 0
    conn = sqlite3.connect(f"{db_path.as_uri()}?mode=ro", uri=True, timeout=3)
    try:
        months = [r[0] for r in conn.execute("SELECT DISTINCT month FROM ledger_entries ORDER BY month DESC")]
        month = args.month or (months[0] if months else date.today().strftime("%Y-%m"))
        cols = {r[1] for r in conn.execute("PRAGMA table_info(ledger_entries)")}
        type_col = "entry_type" if "entry_type" in cols else "'expense'"
        rows = conn.execute(
            f"SELECT occurred_date, amount, category, merchant, note, {type_col} FROM ledger_entries WHERE month = ?",
            (month,),
        ).fetchall()
    finally:
        conn.close()
    exp_rows = [r for r in rows if (r[5] or "expense") != "income"]
    inc_rows = [r for r in rows if (r[5] or "expense") == "income"]
    total = round(sum(r[1] for r in exp_rows), 2)
    income_total = round(sum(r[1] for r in inc_rows), 2)
    print(json.dumps({
        "ok": True, "month": month, "available_months": months,
        "total": total, "income_total": income_total, "net_balance": round(income_total - total, 2),
        "count": len(rows), "categories": _bucket_totals([(r[2], r[1]) for r in exp_rows], total),
    }, ensure_ascii=False, separators=(",", ":")))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Read-only monthly summary of the Workbench ledger (随手记账)")
    parser.add_argument("--month", help="Month to summarize as YYYY-MM (default: latest month with entries)")
    parser.add_argument("--top", type=int, default=DEFAULT_TOP, help="Number of top items to include (default 5)")
    parser.add_argument("--budget-tag", default="", help="Summarize a specific budget_tag")
    parser.add_argument("--project-id", default="", help="Summarize a specific project_id")
    parser.add_argument("--vault-dir", help="Offline test fallback: directly read vault/workbench/ledger.db")
    args = parser.parse_args()
    if args.vault_dir:
        return _run_offline_sqlite_mode(args)
    if _load_gateway_token():
        try:
            return _run_api_mode(args)
        except SystemExit:
            if _resolve_local_vault(None) is not None and not args.budget_tag and not args.project_id:
                return _run_offline_sqlite_mode(args)
            raise
    if _resolve_local_vault(None) is not None:
        return _run_offline_sqlite_mode(args)
    return _run_api_mode(args)


if __name__ == "__main__":
    raise SystemExit(main())
