#!/usr/bin/env python3
"""
Donut Workbench Official Ledger CLI (`随手记账`)
Default mode calls Donut Portal's loopback `/portal-api/agent/ledger/*` API
(supports `project_id`, `budget_tag`, and `convert-reimb` cross-plugin conversion).

Pass `--vault-dir` only for offline SQLite fallback / unit tests.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

DEFAULT_PORTAL_URL = os.environ.get("PORTAL_LOCAL_URL", "http://127.0.0.1:8081").rstrip("/")
CST = timezone(timedelta(hours=8))
ENTRY_TYPES = ("expense", "income")
EXPENSE_CATEGORIES = ("餐饮", "饮品零食", "交通", "购物", "日用", "娱乐", "学习", "订阅", "医疗", "居住", "人情", "其他")
INCOME_CATEGORIES = ("工资", "奖金", "兼职", "报销", "红包转账", "退款返现", "理财收益", "二手闲置", "其他收入")
ALL_CATEGORIES = EXPENSE_CATEGORIES + INCOME_CATEGORIES
PAYMENT_METHODS = ("微信", "支付宝", "银行卡", "现金", "其他")
SCHEMA = """
CREATE TABLE IF NOT EXISTS ledger_entries (
    id TEXT PRIMARY KEY, occurred_date TEXT NOT NULL, month TEXT NOT NULL,
    entry_type TEXT NOT NULL DEFAULT 'expense', amount REAL NOT NULL,
    category TEXT NOT NULL, merchant TEXT NOT NULL DEFAULT '', payment_method TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '', source TEXT NOT NULL DEFAULT 'manual', fingerprint TEXT NOT NULL DEFAULT '',
    project_id TEXT NOT NULL DEFAULT '', budget_tag TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS idx_ledger_month ON ledger_entries(month, occurred_date);
CREATE INDEX IF NOT EXISTS idx_ledger_fp ON ledger_entries(fingerprint);
CREATE TABLE IF NOT EXISTS ledger_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
"""


def now_ms() -> int:
    return int(datetime.now(CST).timestamp() * 1000)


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


def _resolve_local_vault(vault_dir: str | None) -> Path | None:
    if vault_dir:
        return Path(vault_dir).expanduser().resolve()
    script_vault = Path(__file__).resolve().parent.parent / "vault"
    if script_vault.exists():
        return script_vault
    cwd_vault = Path.cwd() / "vault"
    if cwd_vault.exists():
        return cwd_vault
    return None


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
        raise SystemExit(f"HTTP {exc.code}: {exc.read().decode('utf-8', errors='replace')}") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"Cannot reach Donut Portal at {url}: {exc}") from exc


def norm_date(raw: str | None) -> str:
    if not raw:
        return datetime.now(CST).date().isoformat()
    s = raw.strip()
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%m-%d", "%m/%d"):
        try:
            dt = datetime.strptime(s, fmt)
            if fmt in ("%m-%d", "%m/%d"):
                dt = dt.replace(year=datetime.now(CST).year)
            return dt.date().isoformat()
        except ValueError:
            continue
    raise SystemExit(f"Invalid date: {raw} (use YYYY-MM-DD)")


def norm_category(category: str | None, entry_type: str) -> str:
    if entry_type == "income":
        return category if category in INCOME_CATEGORIES else "其他收入"
    return category if category in EXPENSE_CATEGORIES else "其他"


def make_fp(day: str, amount: float, category: str, merchant: str, entry_type: str = "expense") -> str:
    prefix = "income|" if entry_type == "income" else ""
    return hashlib.sha1(f"{prefix}{day}|{amount:.2f}|{category.strip()}|{merchant.strip()}".encode("utf-8")).hexdigest()[:16]


def emit(obj: dict[str, Any], pretty: bool = False) -> int:
    print(json.dumps(obj, ensure_ascii=False, indent=2 if pretty else None, separators=None if pretty else (",", ":")))
    return 0


def _run_api_mode(args: argparse.Namespace) -> int:
    q = lambda s: urllib.parse.quote(s, safe="")
    if args.cmd == "list":
        suffix = f"?month={q(args.month)}" if args.month else ""
        ov = _call_portal("GET", f"/portal-api/agent/ledger{suffix}")
        items = ov.get("entries") or []
        if args.entry_type:
            items = [x for x in items if (x.get("entry_type") or "expense") == args.entry_type]
        items = items[: max(1, min(args.limit, 200))]
        return emit({"ok": True, "month": ov.get("month"), "count": len(items), "items": items}, args.pretty)
    if args.cmd == "add":
        etype = "income" if args.category in INCOME_CATEGORIES else args.entry_type
        cat = norm_category(args.category, etype)
        day = norm_date(args.date)
        item: dict[str, Any] = {
            "occurred_date": day,
            "entry_type": etype,
            "amount": round(float(args.amount), 2),
            "category": cat,
            "merchant": args.merchant.strip()[:40],
            "payment_method": args.method,
            "note": args.note.strip()[:200],
            "project_id": args.project_id.strip()[:64],
            "budget_tag": args.budget_tag.strip()[:40],
            "fingerprint": "" if args.force else make_fp(day, round(float(args.amount), 2), cat, args.merchant.strip()[:40], etype),
        }
        return emit(_call_portal("POST", "/portal-api/agent/ledger/entries", {"items": [item]}), args.pretty)
    if args.cmd == "update":
        patch: dict[str, Any] = {}
        for attr, key in (("entry_type", "entry_type"), ("category", "category"), ("merchant", "merchant"), ("method", "payment_method"), ("note", "note"), ("project_id", "project_id"), ("budget_tag", "budget_tag")):
            val = getattr(args, attr)
            if val is not None:
                patch[key] = val
        if args.date is not None:
            patch["occurred_date"] = norm_date(args.date)
        if args.amount is not None:
            patch["amount"] = round(float(args.amount), 2)
        return emit(_call_portal("PATCH", f"/portal-api/agent/ledger/entries/{q(args.id)}", patch), args.pretty)
    if args.cmd == "delete":
        return emit(_call_portal("DELETE", f"/portal-api/agent/ledger/entries/{q(args.id)}"), args.pretty)
    if args.cmd == "set-budget":
        return emit(_call_portal("PUT", "/portal-api/agent/ledger/settings", {"monthly_budget": round(max(0.0, float(args.amount)), 2)}), args.pretty)
    if args.cmd == "convert-reimb":
        body: dict[str, Any] = {}
        if args.title:
            body["title"] = args.title.strip()
        if args.project_id:
            body["project_id"] = args.project_id.strip()
        if args.task_ids:
            body["task_ids"] = [x.strip() for x in args.task_ids.split(",") if x.strip()]
        return emit(_call_portal("POST", f"/portal-api/agent/ledger/entries/{q(args.id)}/convert-to-reimbursement", body), args.pretty)
    return 1


def _run_offline_sqlite_mode(args: argparse.Namespace, vault_root: Path | None = None) -> int:
    resolved_vault = vault_root or _resolve_local_vault(args.vault_dir)
    if resolved_vault is None:
        raise SystemExit("Cannot locate workspace vault directory; pass --vault-dir explicitly")
    db_path = resolved_vault / "workbench" / "ledger.db"
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path), timeout=5)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    cols = {r[1] for r in conn.execute("PRAGMA table_info(ledger_entries)")}
    for col in ("entry_type", "project_id", "budget_tag"):
        if col not in cols:
            default_val = "'expense'" if col == "entry_type" else "''"
            conn.execute(f"ALTER TABLE ledger_entries ADD COLUMN {col} TEXT NOT NULL DEFAULT {default_val}")
    try:
        if args.cmd == "list":
            clauses: list[str] = []
            params: list[Any] = []
            if args.month:
                clauses.append("month = ?")
                params.append(args.month)
            if args.entry_type:
                clauses.append("entry_type = ?")
                params.append(args.entry_type)
            where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
            params.append(max(1, min(args.limit, 200)))
            rows = conn.execute(
                f"SELECT * FROM ledger_entries{where} ORDER BY occurred_date DESC, created_at DESC LIMIT ?",
                tuple(params),
            ).fetchall()
            return emit({"ok": True, "count": len(rows), "items": [dict(r) for r in rows]}, args.pretty)
        if args.cmd == "add":
            amt = round(float(args.amount), 2)
            etype = "income" if args.category in INCOME_CATEGORIES else args.entry_type
            cat = norm_category(args.category, etype)
            day = norm_date(args.date)
            eid, ts = f"le_{uuid.uuid4().hex[:12]}", now_ms()
            fp = "" if args.force else make_fp(day, amt, cat, args.merchant.strip()[:40], etype)
            with conn:
                conn.execute(
                    "INSERT INTO ledger_entries (id, occurred_date, month, entry_type, amount, category, merchant, payment_method, note, source, fingerprint, project_id, budget_tag, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'manual', ?, ?, ?, ?, ?)",
                    (eid, day, day[:7], etype, amt, cat, args.merchant.strip()[:40], args.method, args.note.strip()[:200], fp, args.project_id.strip()[:64], args.budget_tag.strip()[:40], ts, ts),
                )
            return emit({"ok": True, "entry": dict(conn.execute("SELECT * FROM ledger_entries WHERE id = ?", (eid,)).fetchone())}, args.pretty)
        if args.cmd == "update":
            row = conn.execute("SELECT * FROM ledger_entries WHERE id = ?", (args.id,)).fetchone()
            if not row:
                raise SystemExit(f"Ledger entry not found: {args.id}")
            cur = dict(row)
            etype = args.entry_type or cur.get("entry_type") or "expense"
            if args.category in INCOME_CATEGORIES:
                etype = "income"
            cat = norm_category(args.category, etype) if args.category is not None else cur["category"]
            day = norm_date(args.date) if args.date is not None else cur["occurred_date"]
            amt = round(float(args.amount), 2) if args.amount is not None else float(cur["amount"])
            merchant = args.merchant.strip()[:40] if args.merchant is not None else cur["merchant"]
            method = args.method if args.method is not None else cur["payment_method"]
            note = args.note.strip()[:200] if args.note is not None else cur["note"]
            project_id = args.project_id.strip()[:64] if args.project_id is not None else cur.get("project_id", "")
            budget_tag = args.budget_tag.strip()[:40] if args.budget_tag is not None else cur.get("budget_tag", "")
            ts = now_ms()
            with conn:
                conn.execute(
                    """UPDATE ledger_entries
                       SET occurred_date=?, month=?, entry_type=?, amount=?, category=?, merchant=?,
                           payment_method=?, note=?, project_id=?, budget_tag=?, updated_at=?
                       WHERE id=?""",
                    (day, day[:7], etype, amt, cat, merchant, method, note, project_id, budget_tag, ts, args.id),
                )
            return emit({"ok": True, "item": dict(conn.execute("SELECT * FROM ledger_entries WHERE id = ?", (args.id,)).fetchone())}, args.pretty)
        if args.cmd == "delete":
            with conn:
                cur = conn.execute("DELETE FROM ledger_entries WHERE id = ?", (args.id,))
            return emit({"ok": cur.rowcount > 0, "deleted": args.id}, args.pretty)
        if args.cmd == "set-budget":
            amt = round(max(0.0, float(args.amount)), 2)
            with conn:
                conn.execute("INSERT OR REPLACE INTO ledger_settings (key, value) VALUES ('monthly_budget', ?)", (str(amt),))
            return emit({"ok": True, "monthly_budget": amt}, args.pretty)
        if args.cmd == "convert-reimb":
            raise SystemExit("convert-reimb requires Portal API mode with reimbursements enabled")
    finally:
        conn.close()
    return 1


def main() -> int:
    p = argparse.ArgumentParser(description="Donut Workbench Ledger CLI (via Portal API)")
    p.add_argument("--vault-dir", help="Offline test fallback: directly operate on ledger.db")
    p.add_argument("--pretty", action="store_true")
    sub = p.add_subparsers(dest="cmd", required=True)

    p_add = sub.add_parser("add", help="Add an expense or income entry")
    p_add.add_argument("--type", dest="entry_type", default="expense", choices=ENTRY_TYPES)
    p_add.add_argument("--amount", type=float, required=True)
    p_add.add_argument("--category", default=None, choices=ALL_CATEGORIES)
    p_add.add_argument("--date", default=None)
    p_add.add_argument("--merchant", default="")
    p_add.add_argument("--method", default="", choices=("",) + PAYMENT_METHODS)
    p_add.add_argument("--note", default="")
    p_add.add_argument("--project-id", default="", help="Optional MultiDB project record_id")
    p_add.add_argument("--budget-tag", default="", help="Optional special budget tag (e.g. 恋爱专项)")
    p_add.add_argument("--force", action="store_true", help="Allow duplicate fingerprint")

    p_ls = sub.add_parser("list", help="List recent entries")
    p_ls.add_argument("--month", default=None, help="Filter by YYYY-MM")
    p_ls.add_argument("--type", dest="entry_type", default=None, choices=ENTRY_TYPES)
    p_ls.add_argument("--limit", type=int, default=30)

    p_upd = sub.add_parser("update", help="Update an entry by id")
    p_upd.add_argument("--id", required=True)
    p_upd.add_argument("--type", dest="entry_type", choices=ENTRY_TYPES)
    p_upd.add_argument("--amount", type=float)
    p_upd.add_argument("--category", choices=ALL_CATEGORIES)
    p_upd.add_argument("--date")
    p_upd.add_argument("--merchant")
    p_upd.add_argument("--method", choices=("",) + PAYMENT_METHODS)
    p_upd.add_argument("--note")
    p_upd.add_argument("--project-id")
    p_upd.add_argument("--budget-tag")

    p_del = sub.add_parser("delete", help="Delete an entry by id")
    p_del.add_argument("--id", required=True)

    p_b = sub.add_parser("set-budget", help="Set monthly spending budget (0 to clear)")
    p_b.add_argument("--amount", type=float, required=True)

    p_cv = sub.add_parser("convert-reimb", help="Convert a personal expense into an official Reimbursement")
    p_cv.add_argument("--id", required=True)
    p_cv.add_argument("--title", default="")
    p_cv.add_argument("--project-id", default="")
    p_cv.add_argument("--task-ids", default="")

    args = p.parse_args()
    if args.vault_dir:
        return _run_offline_sqlite_mode(args)
    if _load_gateway_token():
        return _run_api_mode(args)
    local_vault = _resolve_local_vault(None)
    if local_vault is not None and args.cmd != "convert-reimb":
        return _run_offline_sqlite_mode(args, local_vault)
    return _run_api_mode(args)


if __name__ == "__main__":
    raise SystemExit(main())
