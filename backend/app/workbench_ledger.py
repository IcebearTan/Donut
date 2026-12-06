"""随手记账 core service: per-user isolated SQLite, CRUD, analytics, CSV export, wipe.

Physical isolation: each user owns `VAULT_DIR/<user_id>/workbench/ledger.db` (chmod 0600).
Nothing here makes network calls; `strict_offline` is ON by default.
"""
from __future__ import annotations

import calendar
import csv
import io
import math
import os
import re
import sqlite3
import uuid
from contextlib import closing
from datetime import date
from pathlib import Path
from typing import Any, Optional

from fastapi import HTTPException

from . import config
from .config import get_user_vault_root
from .db import now_ms
from .edition import get_edition
from .plugin_bus import PluginEvent, build_linked_context, emit_event
from .workbench_ledger_rules import ENTRY_TYPES, PAYMENT_METHODS, normalize_category, strip_pii

VAULT_DIR = config.VAULT_DIR
_INITIAL_VAULT_DIR = VAULT_DIR


def _effective_vault_dir() -> Path:
    return VAULT_DIR if VAULT_DIR != _INITIAL_VAULT_DIR else config.VAULT_DIR

SOURCES = ("quick", "ocr", "wechat_import", "alipay_import", "manual")
LEAK_MIN_COUNT, LEAK_MAX_AVG = 3, 60.0  # "拿铁因子": frequent (>= 3x) small (avg <= ¥60) spends
RIDE_RE = re.compile(r"滴滴|打车|出租|的士|网约|高德|出行|单车")
MONTH_RE = re.compile(r"^\d{4}-(0[1-9]|1[0-2])$")
DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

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
ENTRY_FIELDS = (
    "id", "occurred_date", "month", "entry_type", "amount", "category", "merchant",
    "payment_method", "note", "source", "fingerprint", "project_id", "budget_tag",
    "created_at", "updated_at",
)
EXPORT_COLUMNS = ("日期", "月份", "收支", "金额", "分类", "商户", "支付方式", "备注", "来源", "记录时间")

def _db_path(user_id: str) -> Path:
    root = get_user_vault_root(user_id, vault_dir=_effective_vault_dir()) / "workbench"
    root.mkdir(parents=True, exist_ok=True)
    return root / "ledger.db"

def _ensure_migrations(conn: sqlite3.Connection) -> None:
    cols = {r[1] for r in conn.execute("PRAGMA table_info(ledger_entries)")}
    if "entry_type" not in cols:
        conn.execute("ALTER TABLE ledger_entries ADD COLUMN entry_type TEXT NOT NULL DEFAULT 'expense'")
    if "project_id" not in cols:
        conn.execute("ALTER TABLE ledger_entries ADD COLUMN project_id TEXT NOT NULL DEFAULT ''")
    if "budget_tag" not in cols:
        conn.execute("ALTER TABLE ledger_entries ADD COLUMN budget_tag TEXT NOT NULL DEFAULT ''")

def _connect(user_id: str) -> sqlite3.Connection:
    path = _db_path(user_id)
    conn = sqlite3.connect(str(path), timeout=5)
    conn.row_factory = sqlite3.Row
    try:
        os.chmod(str(path), 0o600)  # best effort (no-op semantics on non-POSIX)
    except OSError:
        pass
    conn.executescript(SCHEMA)
    _ensure_migrations(conn)
    return conn

def _validate_month(month: Optional[str]) -> None:
    if month and not MONTH_RE.match(month):
        raise HTTPException(400, "月份格式应为 YYYY-MM")

def _normalize(raw: Any, base: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    cur = dict(base or {})
    if not isinstance(raw, dict):
        raise HTTPException(400, "账目格式不正确")
    day = str(raw.get("occurred_date", cur.get("occurred_date")) or date.today().isoformat()).strip()
    try:
        parsed = date.fromisoformat(day)
    except ValueError:
        parsed = None
    if not parsed or not DAY_RE.match(day):
        raise HTTPException(400, f"日期格式不正确：{day[:10]}")
    try:
        amount = round(float(raw.get("amount", cur.get("amount")) or 0), 2)
    except (TypeError, ValueError):
        amount = -1.0
    if not math.isfinite(amount) or amount <= 0:
        raise HTTPException(400, "金额必须大于 0")
    entry_type = str(raw.get("entry_type", cur.get("entry_type") or "expense") or "expense").strip().lower()
    if entry_type not in ENTRY_TYPES:
        entry_type = "expense"
    source = str(raw.get("source", cur.get("source") or "manual") or "manual")
    default_cat = "其他收入" if entry_type == "income" else "其他"
    category = str(raw.get("category", cur.get("category") or default_cat) or default_cat)
    method = str(raw.get("payment_method", cur.get("payment_method") or "") or "")
    fingerprint = str(raw.get("fingerprint", cur.get("fingerprint") or "") or "")
    return {
        "occurred_date": day, "month": day[:7], "entry_type": entry_type, "amount": amount,
        "category": normalize_category(category, entry_type),
        "payment_method": method if method in PAYMENT_METHODS else "",
        "merchant": strip_pii(raw.get("merchant", cur.get("merchant") or ""))[:40].replace("\n", " ").strip(),
        "note": strip_pii(raw.get("note", cur.get("note") or ""))[:200].replace("\n", " ").strip(),
        "source": source if source in SOURCES else "manual",
        "fingerprint": fingerprint if re.fullmatch(r"[0-9a-f]{8,32}", fingerprint) else "",
        "project_id": str(raw.get("project_id", cur.get("project_id") or "") or "").strip()[:64],
        "budget_tag": str(raw.get("budget_tag", cur.get("budget_tag") or "") or "").strip()[:40],
    }

def _existing_fingerprints(conn: sqlite3.Connection, fingerprints: list[str]) -> set[str]:
    found: set[str] = set()
    wanted = sorted({f for f in fingerprints if f})
    for start in range(0, len(wanted), 500):
        chunk = wanted[start:start + 500]
        marks = ",".join("?" * len(chunk))
        found.update(r[0] for r in conn.execute(
            f"SELECT fingerprint FROM ledger_entries WHERE fingerprint IN ({marks})", chunk))
    return found

def existing_fingerprints(user_id: str, fingerprints: list[str]) -> set[str]:
    """Which of the given import fingerprints are already stored for this user (dry-run preview)."""
    with closing(_connect(user_id)) as conn:
        return _existing_fingerprints(conn, fingerprints)

def create_entries(user_id: str, items: Any) -> dict[str, Any]:
    if not isinstance(items, list) or not items:
        raise HTTPException(400, "没有可保存的账目")
    if len(items) > 5000:
        raise HTTPException(400, "单次最多保存 5000 条账目")
    rows: list[dict[str, Any]] = []
    for idx, raw in enumerate(items):
        try:
            row = _normalize(raw)
        except HTTPException as exc:
            raise HTTPException(400, f"第 {idx + 1} 条：{exc.detail}") from exc
        row["id"] = f"le_{uuid.uuid4().hex[:12]}"
        row["created_at"] = row["updated_at"] = now_ms()
        rows.append(row)
    with closing(_connect(user_id)) as conn, conn:
        known = _existing_fingerprints(conn, [r["fingerprint"] for r in rows])
        fresh: list[dict[str, Any]] = []
        for row in rows:
            fp = row["fingerprint"]
            if fp and fp in known:
                continue
            known.add(fp)
            fresh.append(row)
        conn.executemany(
            f"INSERT INTO ledger_entries ({','.join(ENTRY_FIELDS)}) VALUES ({','.join('?' * len(ENTRY_FIELDS))})",
            [tuple(r[f] for f in ENTRY_FIELDS) for r in fresh],
        )
    inserted = [{k: r[k] for k in ENTRY_FIELDS} for r in fresh]
    bus = emit_event(
        PluginEvent(
            name="ledger.entry_created",
            user_id=user_id,
            origin="ledger",
            actor=user_id,
            payload={"count": len(inserted), "entries": inserted[:20]},
        )
    ) if inserted else {"auto_synced": [], "sync_warnings": []}
    return {
        "ok": True,
        "inserted": inserted,
        "skipped": len(rows) - len(fresh),
        "linked_context": build_linked_context(
            auto_synced=bus["auto_synced"],
            sync_warnings=bus["sync_warnings"] or None,
        ),
    }

def update_entry(user_id: str, entry_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    with closing(_connect(user_id)) as conn, conn:
        cur = conn.execute("SELECT * FROM ledger_entries WHERE id = ?", (entry_id,)).fetchone()
        if not cur:
            raise HTTPException(404, "账目不存在")
        row = _normalize(patch, dict(cur))
        row["updated_at"] = now_ms()
        assignments = ",".join(f"{f} = ?" for f in ENTRY_FIELDS if f not in ("id", "created_at"))
        conn.execute(
            f"UPDATE ledger_entries SET {assignments} WHERE id = ?",
            tuple(row[f] for f in ENTRY_FIELDS if f not in ("id", "created_at")) + (entry_id,),
        )
        saved = conn.execute("SELECT * FROM ledger_entries WHERE id = ?", (entry_id,)).fetchone()
    return {k: saved[k] for k in ENTRY_FIELDS}

def delete_entry(user_id: str, entry_id: str) -> dict[str, Any]:
    with closing(_connect(user_id)) as conn, conn:
        cur = conn.execute("DELETE FROM ledger_entries WHERE id = ?", (entry_id,))
    if cur.rowcount == 0:
        raise HTTPException(404, "账目不存在")
    return {"ok": True, "id": entry_id}

def _read_settings(conn: sqlite3.Connection) -> dict[str, Any]:
    stored = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM ledger_settings")}
    try:
        budget = float(stored.get("monthly_budget", 0) or 0)
    except (TypeError, ValueError):
        budget = 0.0
    return {
        "monthly_budget": budget if math.isfinite(budget) and budget >= 0 else 0.0,
        "strict_offline": stored.get("strict_offline", "1") == "1",
    }

def update_settings(user_id: str, monthly_budget: Optional[float] = None, strict_offline: Optional[bool] = None) -> dict[str, Any]:
    if monthly_budget is not None and (not math.isfinite(monthly_budget) or monthly_budget < 0):
        raise HTTPException(400, "预算不能为负数")
    with closing(_connect(user_id)) as conn, conn:
        if monthly_budget is not None:
            conn.execute("INSERT OR REPLACE INTO ledger_settings VALUES ('monthly_budget', ?)", (repr(round(monthly_budget, 2)),))
        if strict_offline is not None:
            conn.execute("INSERT OR REPLACE INTO ledger_settings VALUES ('strict_offline', ?)", ("1" if strict_offline else "0",))
        return _read_settings(conn)

def _hidden_leaks(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    groups: dict[str, list[float]] = {}
    for row in rows:
        ride = row["category"] == "交通" and RIDE_RE.search(f"{row['merchant']} {row['note']}")
        groups.setdefault("打车" if ride else row["category"], []).append(row["amount"])
    return sorted(
        ({"label": label, "count": len(amounts), "total": round(sum(amounts), 2), "avg": round(sum(amounts) / len(amounts), 2)}
         for label, amounts in groups.items()
         if len(amounts) >= LEAK_MIN_COUNT and sum(amounts) / len(amounts) <= LEAK_MAX_AVG),
        key=lambda leak: -leak["total"],
    )

def _category_breakdown(rows: list[sqlite3.Row], total: float) -> list[dict[str, Any]]:
    buckets: dict[str, dict[str, Any]] = {}
    for row in rows:
        slot = buckets.setdefault(row["category"], {"name": row["category"], "total": 0.0, "count": 0})
        slot["total"] += row["amount"]
        slot["count"] += 1
    return sorted(
        ({**b, "total": round(b["total"], 2), "pct": round(b["total"] / total * 100, 1) if total else 0.0}
         for b in buckets.values()),
        key=lambda c: -c["total"],
    )

def get_ledger_overview(user_id: str, month: Optional[str] = None) -> dict[str, Any]:
    _validate_month(month)
    this_month = date.today().strftime("%Y-%m")
    with closing(_connect(user_id)) as conn:
        months = [r[0] for r in conn.execute("SELECT DISTINCT month FROM ledger_entries ORDER BY month DESC")]
        if not month:
            month = months[0] if months else this_month
        rows = conn.execute(
            "SELECT * FROM ledger_entries WHERE month = ? ORDER BY occurred_date DESC, created_at DESC LIMIT 2000",
            (month,),
        ).fetchall()
        settings = _read_settings(conn)
    expense_rows = [r for r in rows if (r["entry_type"] or "expense") != "income"]
    income_rows = [r for r in rows if (r["entry_type"] or "expense") == "income"]
    total = round(sum(r["amount"] for r in expense_rows), 2)
    income_total = round(sum(r["amount"] for r in income_rows), 2)
    net_balance = round(income_total - total, 2)
    days_in = calendar.monthrange(int(month[:4]), int(month[5:7]))[1]
    elapsed = date.today().day if month == this_month else (days_in if month < this_month else 0)
    days_left = max(days_in - elapsed + (1 if month == this_month else 0), 1)
    budget = settings["monthly_budget"]
    remaining = round(budget - total, 2) if budget > 0 else 0.0  # no budget set -> nothing to compare against
    return {
        "month": month, "available_months": months, "settings": settings,
        "summary": {
            "month_total": total, "month_income": income_total, "net_balance": net_balance,
            "count": len(rows), "expense_count": len(expense_rows), "income_count": len(income_rows),
            "daily_avg": round(total / elapsed, 2) if elapsed else 0.0,
            "budget": budget, "budget_remaining": remaining,
            "budget_pct": round(total / budget * 100, 1) if budget > 0 else 0.0,
            "daily_allowance": round(remaining / days_left, 2) if budget > 0 and remaining > 0 else 0.0,
        },
        "categories": _category_breakdown(expense_rows, total),
        "income_categories": _category_breakdown(income_rows, income_total),
        "hidden_leaks": _hidden_leaks(expense_rows),
        "top_expenses": sorted(
            ({"id": r["id"], "amount": r["amount"], "category": r["category"], "merchant": r["merchant"],
              "occurred_date": r["occurred_date"]} for r in expense_rows),
            key=lambda expense: -expense["amount"],
        )[:5],
        "top_incomes": sorted(
            ({"id": r["id"], "amount": r["amount"], "category": r["category"], "merchant": r["merchant"],
              "occurred_date": r["occurred_date"]} for r in income_rows),
            key=lambda inc: -inc["amount"],
        )[:5],
        "entries": [{k: r[k] for k in ENTRY_FIELDS} for r in rows],
    }

def export_ledger_csv(user_id: str, month: Optional[str] = None) -> bytes:
    _validate_month(month)
    query = "SELECT * FROM ledger_entries" + (" WHERE month = ?" if month else "") + " ORDER BY occurred_date, created_at"
    with closing(_connect(user_id)) as conn:
        rows = conn.execute(query, (month,) if month else ()).fetchall()
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(EXPORT_COLUMNS)
    for row in rows:
        dir_label = "收入" if (row["entry_type"] or "expense") == "income" else "支出"
        cells = [row["occurred_date"], row["month"], dir_label, f"{row['amount']:.2f}", row["category"], row["merchant"],
                 row["payment_method"], row["note"], row["source"], row["created_at"]]
        writer.writerow(["'" + c if isinstance(c, str) and c[:1] in "=+-@\t\r" else c for c in cells])
    return b"\xef\xbb\xbf" + buffer.getvalue().encode("utf-8")

def wipe_all_ledger_data(user_id: str) -> dict[str, Any]:
    """Delete every entry and reset settings for this user only, then VACUUM so pages are really freed."""
    with closing(_connect(user_id)) as conn, conn:
        removed = conn.execute("DELETE FROM ledger_entries").rowcount
        conn.execute("DELETE FROM ledger_settings")
        conn.commit()  # VACUUM cannot run inside an open transaction
        conn.execute("VACUUM")
    return {"ok": True, "removed": removed}


def get_budget_tag_summary(
    user_id: str,
    *,
    month: Optional[str] = None,
    budget_tag: Optional[str] = None,
    project_id: Optional[str] = None,
) -> dict[str, Any]:
    """Summarize ledger spending/income grouped by `budget_tag` and `project_id`."""
    _validate_month(month)
    clauses: list[str] = []
    params: list[Any] = []
    if month:
        clauses.append("month = ?")
        params.append(month)
    if budget_tag:
        clauses.append("budget_tag = ?")
        params.append(budget_tag.strip())
    if project_id:
        clauses.append("project_id = ?")
        params.append(project_id.strip())
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    with closing(_connect(user_id)) as conn:
        rows = conn.execute(
            f"SELECT * FROM ledger_entries{where} ORDER BY occurred_date DESC, created_at DESC LIMIT 2000",
            tuple(params),
        ).fetchall()
    by_tag: dict[str, dict[str, Any]] = {}
    by_proj: dict[str, dict[str, Any]] = {}
    for r in rows:
        amt = float(r["amount"])
        is_inc = (r["entry_type"] or "expense") == "income"
        tag = str(r["budget_tag"] or "").strip()
        if tag:
            slot = by_tag.setdefault(tag, {"budget_tag": tag, "expense": 0.0, "income": 0.0, "count": 0})
            slot["income" if is_inc else "expense"] += amt
            slot["count"] += 1
        pid = str(r["project_id"] or "").strip()
        if pid:
            slot = by_proj.setdefault(pid, {"project_id": pid, "expense": 0.0, "income": 0.0, "count": 0})
            slot["income" if is_inc else "expense"] += amt
            slot["count"] += 1
    for d in list(by_tag.values()) + list(by_proj.values()):
        d["expense"] = round(d["expense"], 2)
        d["income"] = round(d["income"], 2)
        d["net"] = round(d["income"] - d["expense"], 2)
    return {
        "ok": True,
        "month": month or "all",
        "budget_tags": sorted(by_tag.values(), key=lambda x: -x["expense"]),
        "projects": sorted(by_proj.values(), key=lambda x: -x["expense"]),
        "count": len(rows),
    }


def get_ledger_period_summary(user_id: str, start_day: str, end_day: str) -> dict[str, Any]:
    """Shared official-plugin period summary interface consumed by Briefings & Agent tools."""
    db_path = _db_path(user_id)
    if not db_path.is_file():
        return {"has_data": False}
    with closing(_connect(user_id)) as conn:
        rows = conn.execute(
            """
            SELECT occurred_date, amount, category, merchant, entry_type, budget_tag
            FROM ledger_entries
            WHERE occurred_date >= ? AND occurred_date <= ?
            ORDER BY occurred_date DESC
            """,
            (start_day, end_day),
        ).fetchall()
        month_prefix = end_day[:7]
        month_rows = conn.execute(
            "SELECT amount, entry_type FROM ledger_entries WHERE month = ?",
            (month_prefix,),
        ).fetchall()
        settings = _read_settings(conn)
    exp_rows = [r for r in rows if (r["entry_type"] or "expense") != "income"]
    inc_rows = [r for r in rows if (r["entry_type"] or "expense") == "income"]
    cat_totals: dict[str, float] = {}
    for r in exp_rows:
        cat_totals[str(r["category"])] = cat_totals.get(str(r["category"]), 0.0) + float(r["amount"])
    top_cats = sorted(cat_totals.items(), key=lambda x: -x[1])[:4]
    month_total = round(sum(float(r["amount"]) for r in month_rows if (r["entry_type"] or "expense") != "income"), 2)
    month_income = round(sum(float(r["amount"]) for r in month_rows if (r["entry_type"] or "expense") == "income"), 2)
    return {
        "has_data": True,
        "window_expense": round(sum(float(r["amount"]) for r in exp_rows), 2),
        "window_expense_count": len(exp_rows),
        "window_income": round(sum(float(r["amount"]) for r in inc_rows), 2),
        "window_income_count": len(inc_rows),
        "month_total": month_total,
        "month_income": month_income,
        "monthly_budget": settings["monthly_budget"],
        "top_categories": [{"name": k, "total": round(v, 2)} for k, v in top_cats],
    }


def convert_entry_to_reimbursement(
    user_id: str,
    entry_id: str,
    *,
    extra: Optional[dict[str, Any]] = None,
    actor: Optional[str] = None,
) -> dict[str, Any]:
    """Convert a misclassified personal expense into an official Reimbursement & remove from personal ledger."""
    if not get_edition().enable_reimbursements:
        raise HTTPException(status_code=404, detail="Module not available in this edition")
    with closing(_connect(user_id)) as conn:
        cur = conn.execute("SELECT * FROM ledger_entries WHERE id = ?", (entry_id,)).fetchone()
        if not cur:
            raise HTTPException(status_code=404, detail="账目不存在")
        entry = {k: cur[k] for k in ENTRY_FIELDS}
    if (entry.get("entry_type") or "expense") == "income":
        raise HTTPException(status_code=400, detail="收入条目不能转为报销")

    from .reimbursement import create_reimbursement

    opts = dict(extra or {})
    default_title = " ".join(x for x in (entry["merchant"], entry["note"]) if x).strip() or f"{entry['category']}垫付"
    reimb_payload: dict[str, Any] = {
        "spend_date": entry["occurred_date"],
        "title": str(opts.get("title") or default_title)[:160],
        "platform": str(opts.get("platform") or entry["merchant"] or entry["payment_method"] or "")[:64],
        "amount": float(entry["amount"]),
        "has_invoice": str(opts.get("has_invoice") or "待开"),
        "has_order": str(opts.get("has_order") or "有"),
        "has_payment": str(opts.get("has_payment") or "有"),
        "material_status": str(opts.get("material_status") or "待补"),
        "claim_status": str(opts.get("claim_status") or "未整理"),
        "note": str(opts.get("note") or f"由个人账目 {entry_id} 转为报销" + (f" · {entry['note']}" if entry["note"] else ""))[:500],
        "attachment_path": str(opts.get("attachment_path") or ""),
        "project_id": opts.get("project_id") or entry.get("project_id") or None,
        "task_ids": opts.get("task_ids") or None,
    }
    reimb_res = create_reimbursement(user_id, reimb_payload, actor=actor or user_id)
    delete_entry(user_id, entry_id)

    lc = dict(reimb_res.get("linked_context") or build_linked_context())
    synced = list(lc.get("auto_synced") or [])
    synced.append({"module": "ledger", "action": "removed_converted_entry", "id": entry_id})
    lc["auto_synced"] = synced
    return {
        "ok": True,
        "converted_entry_id": entry_id,
        "reimbursement": reimb_res["item"],
        "linked_context": lc,
    }
