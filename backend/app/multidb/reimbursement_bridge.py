"""MultiDB Single-Source-of-Truth bridge for 报销台账 (Reimbursements).

Eliminates CSV <-> MultiDB dual-write:
- All reimbursement CRUD runs directly against MultiDB `reimbursements`.
- Idempotently deduplicates and migrates legacy `archive/报销/ledger.csv` once,
  renaming it to `ledger.csv.migrated.bak`.
- Returns `linked_context` (linked projects, open tasks & focus presence) on mutations.
"""
from __future__ import annotations

import csv
import io
import re
import sqlite3
import zipfile
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote

from fastapi import HTTPException

from .. import config
from ..plugin_bus import PluginEvent, build_linked_context, emit_event
from ..workbench_focus import list_focus_items_by_source_ids
from .hq_preset import ensure_hq_preset
from .hq_preset_extra import ensure_reimbursements_preset, ensure_reimbursements_schema_v2
from .records_service import RecordError, create_record, get_record, update_record
from .schema_service import get_data_source
from .storage import PRIVATE_SCOPE, repo_session
from .types import today_cn_str

BASE_COLUMNS = [
    "消费日期", "项目", "平台", "金额", "发票",
    "订单", "支付记录", "材料状态", "报单状态", "备注",
]
ATTACHMENT_COL = "附件路径"
CANONICAL_CLAIM_STATUSES = [
    "未整理", "已整理-未报销", "已报销-未结款", "被打回", "已完成", "取消报销",
]
MATERIAL_STATUS_OPTIONS = ["齐全", "缺材料", "待补", "核对中"]
DOC_CHECK_OPTIONS = ["有", "无", "金额不符", "待开"]

_STATUS_ALIAS = {
    "待整理": "未整理",
    "已结款": "已完成",
    "已报销": "已完成",
    "已核销": "已完成",
}
_CLOSED_STATUSES = frozenset({"已完成", "取消报销"})


def normalize_claim_status(raw: Any, default: str = "未整理") -> str:
    s = str(raw or "").strip()
    if not s:
        return default
    return _STATUS_ALIAS.get(s, s)


def parse_amount(val: Any) -> float:
    if val is None:
        return 0.0
    s = re.sub(r"[^\d.\-]", "", str(val))
    try:
        return round(float(s), 2)
    except ValueError:
        return 0.0


def _date_start(val: Any) -> str:
    if isinstance(val, dict):
        return str(val.get("start") or "")[:10]
    return str(val or "")[:10]


def _build_opt_map(ds: dict[str, Any]) -> dict[str, str]:
    out: dict[str, str] = {}
    for prop in ds.get("properties") or []:
        for opt in (prop.get("config") or {}).get("options") or []:
            if isinstance(opt, dict) and opt.get("id") and opt.get("name"):
                out[str(opt["id"])] = str(opt["name"])
    return out


def _opt_name(val: Any, opt_map: dict[str, str], default: str = "") -> str:
    s = str(val or "").strip()
    return opt_map.get(s, s) or default


def _archive_root(user_id: str) -> Path:
    root = config.get_user_vault_root(user_id, vault_dir=config.VAULT_DIR) / "archive"
    root.mkdir(parents=True, exist_ok=True)
    return root


def _resolve_archive_file(user_id: str, rel_path: str) -> Path | None:
    root = _archive_root(user_id).resolve()
    cand = (root / rel_path).resolve()
    try:
        cand.relative_to(root)
    except ValueError:
        return None
    return cand if cand.is_file() else None


def scan_invoice_files(user_id: str) -> list[dict[str, str]]:
    archive_root = _archive_root(user_id)
    indexed: list[dict[str, str]] = []
    for folder_name in ("报销", "invoices"):
        base = archive_root / folder_name
        if not base.exists() or not base.is_dir():
            continue
        for p in base.rglob("*"):
            if not p.is_file():
                continue
            low_name = p.name.lower()
            if p.name.startswith(".") or low_name in ("ledger.csv", "ledger.csv.migrated.bak", "readme.md"):
                continue
            rel = p.relative_to(archive_root).as_posix()
            indexed.append({
                "path": rel,
                "name": p.name,
                "lower": rel.lower(),
                "ext": p.suffix.lower(),
                "url": f"/portal-api/vault/download/archive/{quote(rel, safe='/')}",
            })
    return indexed


def match_attachments_for_item(
    spend_date: str, title: str, platform: str, explicit_path: str, all_files: list[dict[str, str]]
) -> list[dict[str, str]]:
    explicit = str(explicit_path or "").strip()
    if explicit:
        parts = [p.strip().strip("/") for p in re.split(r"[;,|]", explicit) if p.strip()]
        hits: list[dict[str, str]] = []
        seen: set[str] = set()
        for part in parts:
            for f in all_files:
                if f["path"] == part or f["path"].startswith(part + "/"):
                    if f["path"] not in seen:
                        seen.add(f["path"])
                        hits.append({"path": f["path"], "name": f["name"], "url": f["url"], "ext": f["ext"]})
        if hits:
            return hits[:12]

    month_key = spend_date[:7] if len(spend_date) >= 7 else ""
    tokens = [
        t.lower()
        for t in re.findall(r"[A-Za-z0-9]{2,}|[\u4e00-\u9fff]{2,}", f"{title} {platform}")
        if t.lower() not in ("plan", "max", "coding", "11月", "10月", "9月", "8月", "7月")
    ]
    if platform and platform.lower() not in tokens:
        tokens.append(platform.lower())

    candidates: list[tuple[int, dict[str, str]]] = []
    for f in all_files:
        low = f["lower"]
        if month_key and month_key not in low:
            continue
        score = sum(2 if tok != platform.lower() else 1 for tok in tokens if tok in low)
        if score >= 2:
            candidates.append((score, f))
    candidates.sort(key=lambda x: (-x[0], x[1]["name"]))
    return [{"path": f["path"], "name": f["name"], "url": f["url"], "ext": f["ext"]} for _, f in candidates[:6]]


def _find_legacy_csv(user_id: str) -> Path | None:
    archive_root = _archive_root(user_id)
    for rel in ("报销/ledger.csv", "invoices/ledger.csv"):
        p = archive_root / rel
        if p.is_file():
            return p
    return None


_STATUS_RANK: dict[str, int] = {
    "未整理": 0,
    "已整理-未报销": 1,
    "被打回": 1,
    "已报销-未结款": 2,
    "已完成": 3,
    "取消报销": 3,
}


def _norm_title_key(s: str) -> str:
    return re.sub(r"[\s\-_()/（）→]+", "", str(s or "").strip().lower())


def _rec_date_hints(rp: dict[str, Any]) -> tuple[str, str, str]:
    """Return (exact_ymd, mm_dd_hint, yyyy_mm_hint) extracted from spend_date/raw_date_text/path."""
    ymd = _date_start(rp.get("spend_date"))
    mm_dd = ymd[5:10] if len(ymd) == 10 else ""
    ym = ymd[:7] if len(ymd) >= 7 else ""

    raw_dt = str(rp.get("raw_date_text") or "").strip()
    if raw_dt and not mm_dd:
        m = re.match(r"^(\d{1,2})\.(\d{1,2})$", raw_dt)
        if m:
            mm_dd = f"{int(m.group(1)):02d}-{int(m.group(2)):02d}"

    path_str = str(rp.get("local_receipt_path") or "")
    if path_str:
        m8 = re.search(r"(20\d{2})(\d{2})(\d{2})", path_str)
        if m8 and not ymd:
            ymd = f"{m8.group(1)}-{m8.group(2)}-{m8.group(3)}"
            mm_dd = mm_dd or ymd[5:10]
            ym = ym or ymd[:7]
        m6 = re.search(r"(20\d{2})-(\d{2})", path_str)
        if m6 and not ym:
            ym = f"{m6.group(1)}-{m6.group(2)}"
    return ymd, mm_dd, ym


def _match_legacy_record(
    spend_date: str,
    tkey: str,
    platform: str,
    amount: float,
    existing_recs: list[dict[str, Any]],
    matched_ids: set[str],
    opt_map: dict[str, str],
) -> dict[str, Any] | None:
    """Multi-tier dedup matcher for legacy CSV rows against existing MultiDB records."""
    cands = [
        rec for rec in existing_recs
        if rec["id"] not in matched_ids
        and abs(round(float((rec.get("props_by_key") or {}).get("amount") or 0.0), 2) - amount) < 0.01
    ]
    if not cands:
        return None

    csv_mm_dd = spend_date[5:10] if len(spend_date) == 10 else ""
    csv_ym = spend_date[:7] if len(spend_date) >= 7 else ""
    csv_plat = platform.strip().lower()

    def _title_overlap(rec: dict[str, Any]) -> bool:
        rt = _norm_title_key(rec.get("title", ""))
        return bool(tkey and rt and (rt == tkey or tkey in rt or rt in tkey))

    # Tier 1: exact spend_date + title match
    for rec in cands:
        r_date = _date_start((rec.get("props_by_key") or {}).get("spend_date"))
        if spend_date and r_date == spend_date and _title_overlap(rec):
            return rec

    # Tier 2: date/month hint (from spend_date, raw_date_text, or local_receipt_path)
    scored: list[tuple[int, dict[str, Any]]] = []
    for rec in cands:
        rp = rec.get("props_by_key") or {}
        ymd, mm_dd, ym = _rec_date_hints(rp)
        date_score = 0
        if spend_date and ymd == spend_date:
            date_score = 6
        elif csv_mm_dd and mm_dd == csv_mm_dd:
            date_score = 5
        elif csv_ym and ym == csv_ym:
            date_score = 3
        if date_score > 0:
            r_plat = _opt_name(rp.get("platform"), opt_map, "").strip().lower()
            extra = (3 if _title_overlap(rec) else 0) + (2 if csv_plat and r_plat == csv_plat else 0)
            scored.append((date_score + extra, rec))
    if scored:
        scored.sort(key=lambda x: -x[0])
        return scored[0][1]

    # Tier 3: legacy record missing spend_date with unique (amount, platform) match
    no_date = [
        rec for rec in cands
        if not _date_start((rec.get("props_by_key") or {}).get("spend_date"))
        and (
            not csv_plat
            or _opt_name((rec.get("props_by_key") or {}).get("platform"), opt_map, "").strip().lower() == csv_plat
        )
    ]
    if len(no_date) == 1:
        return no_date[0]
    for rec in no_date:
        if _title_overlap(rec):
            return rec
    return None


def migrate_legacy_reimbursement_csv(
    conn: sqlite3.Connection, user_id: str, *, actor: str = "system", dry_run: bool = False
) -> dict[str, Any]:
    """Idempotently migrate & deduplicate legacy `ledger.csv` into MultiDB `reimbursements`."""
    csv_path = _find_legacy_csv(user_id)
    if not csv_path:
        return {"found": False, "matched": 0, "created": 0, "details": []}

    text = csv_path.read_text(encoding="utf-8-sig", errors="replace")
    if not text.strip():
        return {"found": True, "path": str(csv_path), "matched": 0, "created": 0, "details": []}

    rows = [
        {k: str(v or "").strip() for k, v in raw.items() if k is not None}
        for raw in csv.DictReader(io.StringIO(text))
        if raw and any(str(v or "").strip() for v in raw.values())
    ]
    ds = get_data_source(conn, "reimbursements")
    opt_map = _build_opt_map(ds)
    existing_recs = [
        get_record(conn, r["id"])
        for r in conn.execute(
            "SELECT id FROM records WHERE data_source_id = ? AND lifecycle != 'trashed'",
            (ds["id"],),
        ).fetchall()
    ]

    matched_ids: set[str] = set()
    matched_cnt = 0
    created_cnt = 0
    details: list[dict[str, Any]] = []
    for row in rows:
        spend_date = row.get("消费日期", "")[:10]
        title = row.get("项目", "").strip()
        if not title:
            continue
        amount = parse_amount(row.get("金额"))
        platform = row.get("平台", "").strip()
        tkey = _norm_title_key(title)

        hit = _match_legacy_record(spend_date, tkey, platform, amount, existing_recs, matched_ids, opt_map)

        patch_fields = {
            "invoice_check": row.get("发票") or None,
            "order_check": row.get("订单") or None,
            "payment_check": row.get("支付记录") or None,
            "material_status": row.get("材料状态") or None,
            "local_receipt_path": row.get(ATTACHMENT_COL) or None,
            "platform": platform or None,
            "note": row.get("备注") or None,
        }
        csv_st = normalize_claim_status(row.get("报单状态"), default="未整理")
        if hit:
            matched_ids.add(hit["id"])
            rp = hit.get("props_by_key") or {}
            enrich: dict[str, Any] = {}
            if spend_date and not _date_start(rp.get("spend_date")):
                enrich["spend_date"] = {"start": spend_date}
            for k, val in patch_fields.items():
                if val and not rp.get(k):
                    enrich[k] = val
            cur_st = normalize_claim_status(_opt_name(rp.get("status"), opt_map, "未整理"))
            if _STATUS_RANK.get(csv_st, -1) > _STATUS_RANK.get(cur_st, -1):
                enrich["status"] = csv_st
                if csv_st in _CLOSED_STATUSES and not _date_start(rp.get("closed_date")):
                    enrich["closed_date"] = {"start": today_cn_str()}
                csv_note = patch_fields["note"] or ""
                old_note = str(rp.get("note") or "")
                if csv_note and csv_note not in old_note:
                    enrich["note"] = f"{old_note}\n{csv_note}".strip()
            if enrich and not dry_run:
                update_record(conn, hit["id"], props=enrich, actor=actor, reason="csv_dedup_enrich")
            matched_cnt += 1
            details.append({"action": "enrich", "record_id": hit["id"], "title": title, "amount": amount, "fields": sorted(enrich)})
        else:
            props: dict[str, Any] = {
                "amount": amount,
                "status": csv_st,
                "spend_date": {"start": spend_date} if spend_date else None,
                "closed_date": {"start": today_cn_str()} if csv_st in _CLOSED_STATUSES else None,
                **{k: v for k, v in patch_fields.items() if v},
            }
            rec_id = "dry_run_new"
            if not dry_run:
                created_rec = create_record(
                    conn, ds["id"], title=title, props=props, source_ref="csv_migrated", actor=actor
                )
                existing_recs.append(created_rec)
                matched_ids.add(created_rec["id"])
                rec_id = created_rec["id"]
            created_cnt += 1
            details.append({"action": "create", "record_id": rec_id, "title": title, "amount": amount, "status": csv_st})

    if not dry_run:
        bak = csv_path.with_name("ledger.csv.migrated.bak")
        if bak.exists():
            bak.unlink()
        csv_path.rename(bak)

    return {
        "found": True,
        "path": str(csv_path),
        "matched": matched_cnt,
        "created": created_cnt,
        "details": details,
        "existing_statuses_checked": len(opt_map),
    }


def _ensure_reimb_ready(conn: sqlite3.Connection, user_id: str, *, actor: str) -> dict[str, Any]:
    ensure_hq_preset(conn, actor=actor)
    ensure_reimbursements_preset(conn, actor=actor)
    ensure_reimbursements_schema_v2(conn, actor=actor)
    migrate_legacy_reimbursement_csv(conn, user_id, actor=actor, dry_run=False)
    return get_data_source(conn, "reimbursements")


def _active_reimb_records(conn: sqlite3.Connection, ds_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT id FROM records WHERE data_source_id = ? AND lifecycle = 'active' ORDER BY created_at ASC, id ASC",
        (ds_id,),
    ).fetchall()
    return [get_record(conn, r["id"]) for r in rows]


def _rec_to_item(
    idx: int, rec: dict[str, Any], opt_map: dict[str, str], all_files: list[dict[str, str]]
) -> dict[str, Any]:
    p = rec.get("props_by_key") or {}
    spend_date = _date_start(p.get("spend_date"))
    month = spend_date[:7] if len(spend_date) >= 7 else ""
    title = str(rec.get("title") or "")
    platform = _opt_name(p.get("platform"), opt_map, "") or str(p.get("source") or "")
    amount = round(float(p.get("amount") or 0.0), 2)
    att_path = str(p.get("local_receipt_path") or "").strip()
    return {
        "row_index": idx,
        "record_id": rec["id"],
        "fingerprint": f"{rec['id']}:r{rec['revision']}",
        "spend_date": spend_date,
        "month": month,
        "title": title,
        "platform": platform,
        "amount": amount,
        "has_invoice": _opt_name(p.get("invoice_check"), opt_map, "有"),
        "has_order": _opt_name(p.get("order_check"), opt_map, "有"),
        "has_payment": _opt_name(p.get("payment_check"), opt_map, "有"),
        "material_status": _opt_name(p.get("material_status"), opt_map, "齐全"),
        "claim_status": normalize_claim_status(_opt_name(p.get("status"), opt_map, "未整理")),
        "note": str(p.get("note") or ""),
        "attachment_path": att_path,
        "attachments": match_attachments_for_item(spend_date, title, platform, att_path, all_files),
        "project_ids": [str(x) for x in (p.get("project") or []) if x],
        "task_ids": [str(x) for x in (p.get("related_tasks") or []) if x],
    }


def _collect_linked_entities(
    conn: sqlite3.Connection, user_id: str, rec: dict[str, Any]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]]:
    p = rec.get("props_by_key") or {}
    proj_ids = [str(x) for x in (p.get("project") or []) if x]
    task_ids = [str(x) for x in (p.get("related_tasks") or []) if x]

    linked_projects: list[dict[str, Any]] = []
    for pid in proj_ids:
        try:
            pr = get_record(conn, pid)
            if pr.get("lifecycle") == "active":
                linked_projects.append({"record_id": pr["id"], "title": pr["title"]})
        except RecordError:
            pass

    focus_items = list_focus_items_by_source_ids(user_id, task_ids) if task_ids else []
    in_focus_ids = {f["source_record_id"] for f in focus_items if not f.get("done")}

    linked_open_tasks: list[dict[str, Any]] = []
    if task_ids:
        try:
            task_ds = get_data_source(conn, "tasks")
            t_opts = _build_opt_map(task_ds)
        except Exception:
            t_opts = {}
        for tid in task_ids:
            try:
                tr = get_record(conn, tid)
            except RecordError:
                continue
            if tr.get("lifecycle") != "active":
                continue
            tp = tr.get("props_by_key") or {}
            st = _opt_name(tp.get("status"), t_opts, "待办")
            if st != "已完成" and not bool(tp.get("archived")):
                linked_open_tasks.append({
                    "record_id": tr["id"],
                    "code": str(tp.get("code") or ""),
                    "title": tr["title"],
                    "status": st,
                    "in_focus": tr["id"] in in_focus_ids,
                })
    return linked_projects, linked_open_tasks, focus_items


def _resolve_target_record(
    conn: sqlite3.Connection, ds_id: str, row_ref: str | int, expected_fingerprint: Optional[str] = None
) -> tuple[int, dict[str, Any]]:
    recs = _active_reimb_records(conn, ds_id)
    ref_str = str(row_ref).strip()
    if ref_str.startswith("rec_"):
        for idx, rec in enumerate(recs):
            if rec["id"] == ref_str:
                return idx, rec
        raise HTTPException(status_code=404, detail="未找到该报销记录")
    if expected_fingerprint and expected_fingerprint.startswith("rec_"):
        fp_id = expected_fingerprint.split(":r", 1)[0]
        for idx, rec in enumerate(recs):
            if rec["id"] == fp_id:
                return idx, rec
    try:
        idx = int(ref_str)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail="无效的报销记录标识") from exc
    if idx < 0 or idx >= len(recs):
        raise HTTPException(status_code=404, detail="未找到该报销记录，请刷新重试")
    return idx, recs[idx]


def list_reimbursements_from_multidb(
    user_id: str, *, month: str | None = None, status: str | None = None
) -> dict[str, Any]:
    all_files = scan_invoice_files(user_id)
    with repo_session(user_id, scope=PRIVATE_SCOPE) as conn:
        ds = _ensure_reimb_ready(conn, user_id, actor=user_id)
        opt_map = _build_opt_map(ds)
        recs = _active_reimb_records(conn, ds["id"])
        items = [_rec_to_item(idx, r, opt_map, all_files) for idx, r in enumerate(recs)]

    norm_status_filter = normalize_claim_status(status) if status else None
    active_total = pending_submit_total = in_flight_total = settled_total = 0.0
    pending_submit_count = in_flight_count = settled_count = cancelled_count = 0
    months_set: set[str] = set()
    platforms_set: set[str] = set()
    statuses_set: set[str] = set(CANONICAL_CLAIM_STATUSES)

    filtered: list[dict[str, Any]] = []
    for it in items:
        if it["month"]:
            months_set.add(it["month"])
        if it["platform"]:
            platforms_set.add(it["platform"])
        st = it["claim_status"] or "未整理"
        statuses_set.add(st)
        if month and it["month"] != month:
            continue
        if norm_status_filter and st != norm_status_filter:
            continue
        filtered.append(it)
        amt = float(it["amount"])
        if "取消" in st:
            cancelled_count += 1
            continue
        active_total += amt
        if st in ("已完成", "已结款", "已报销"):
            settled_total += amt
            settled_count += 1
        elif "未结款" in st or "已提交" in st or "投单" in st:
            in_flight_total += amt
            in_flight_count += 1
        else:
            pending_submit_total += amt
            pending_submit_count += 1

    items_sorted = sorted(filtered, key=lambda x: (x["spend_date"], x["row_index"]), reverse=True)
    return {
        "ledger_path": "multidb:reimbursements",
        "storage": "multidb",
        "items": items_sorted,
        "summary": {
            "total_count": len(filtered),
            "active_total": round(active_total, 2),
            "pending_submit_total": round(pending_submit_total, 2),
            "pending_submit_count": pending_submit_count,
            "in_flight_total": round(in_flight_total, 2),
            "in_flight_count": in_flight_count,
            "settled_total": round(settled_total, 2),
            "settled_count": settled_count,
            "cancelled_count": cancelled_count,
        },
        "facets": {
            "months": sorted(months_set, reverse=True),
            "platforms": sorted(platforms_set),
            "claim_statuses": CANONICAL_CLAIM_STATUSES + sorted(s for s in statuses_set if s not in CANONICAL_CLAIM_STATUSES),
            "material_statuses": MATERIAL_STATUS_OPTIONS,
            "doc_checks": DOC_CHECK_OPTIONS,
        },
    }


def create_reimbursement_in_multidb(
    user_id: str, payload: dict[str, Any], *, actor: str | None = None
) -> dict[str, Any]:
    title = str(payload.get("title") or "").strip()
    if not title:
        raise HTTPException(status_code=400, detail="请填写报销项目名称")
    who = actor or user_id
    st = normalize_claim_status(payload.get("claim_status"), default="已整理-未报销")
    spend_date = str(payload.get("spend_date") or "").strip()[:10]
    props: dict[str, Any] = {
        "amount": parse_amount(payload.get("amount")),
        "status": st,
        "invoice_check": str(payload.get("has_invoice") or "有").strip(),
        "order_check": str(payload.get("has_order") or "有").strip(),
        "payment_check": str(payload.get("has_payment") or "有").strip(),
        "material_status": str(payload.get("material_status") or "齐全").strip(),
        "note": str(payload.get("note") or "").strip(),
        "local_receipt_path": str(payload.get("attachment_path") or "").strip(),
    }
    if spend_date:
        props["spend_date"] = {"start": spend_date}
    if str(payload.get("platform") or "").strip():
        props["platform"] = str(payload["platform"]).strip()
    if st in _CLOSED_STATUSES:
        props["closed_date"] = {"start": today_cn_str()}
    proj_ids = [str(x).strip() for x in (payload.get("project_ids") or []) if str(x).strip()]
    if payload.get("project_id"):
        pid = str(payload["project_id"]).strip()
        if pid and pid not in proj_ids:
            proj_ids.append(pid)
    if proj_ids:
        props["project"] = proj_ids
    task_ids = [str(x).strip() for x in (payload.get("task_ids") or []) if str(x).strip()]
    if task_ids:
        props["related_tasks"] = task_ids

    all_files = scan_invoice_files(user_id)
    with repo_session(user_id, scope=PRIVATE_SCOPE) as conn:
        ds = _ensure_reimb_ready(conn, user_id, actor=who)
        opt_map = _build_opt_map(ds)
        try:
            rec = create_record(conn, ds["id"], title=title, props=props, actor=who)
        except RecordError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        recs = _active_reimb_records(conn, ds["id"])
        idx = next((i for i, r in enumerate(recs) if r["id"] == rec["id"]), len(recs) - 1)
        item = _rec_to_item(idx, rec, opt_map, all_files)
        linked_projects, linked_open_tasks, focus_items = _collect_linked_entities(conn, user_id, rec)

    bus = emit_event(
        PluginEvent(name="reimbursement.created", user_id=user_id, origin="reimbursement", actor=who, payload={"record_id": rec["id"], "item": item})
    )
    return {
        "ok": True,
        "item": item,
        "linked_context": build_linked_context(
            auto_synced=bus["auto_synced"],
            linked_open_tasks=linked_open_tasks,
            linked_focus_items=focus_items,
            linked_projects=linked_projects,
            sync_warnings=bus["sync_warnings"] or None,
        ),
    }


def update_reimbursement_in_multidb(
    user_id: str, row_ref: str | int, payload: dict[str, Any], *, actor: str | None = None
) -> dict[str, Any]:
    who = actor or user_id
    all_files = scan_invoice_files(user_id)
    with repo_session(user_id, scope=PRIVATE_SCOPE) as conn:
        ds = _ensure_reimb_ready(conn, user_id, actor=who)
        opt_map = _build_opt_map(ds)
        idx, target = _resolve_target_record(conn, ds["id"], row_ref, payload.get("expected_fingerprint"))
        expected_fp = payload.get("expected_fingerprint")
        cur_fp = f"{target['id']}:r{target['revision']}"
        if expected_fp and expected_fp != cur_fp:
            raise HTTPException(status_code=409, detail="该报销记录刚被更新过，请刷新后再修改")

        props: dict[str, Any] = {}
        new_title: str | None = None
        if "title" in payload and payload["title"] is not None:
            new_title = str(payload["title"]).strip()
            if not new_title:
                raise HTTPException(status_code=400, detail="报销项目名称不能为空")
        if "spend_date" in payload and payload["spend_date"] is not None:
            sd = str(payload["spend_date"]).strip()[:10]
            props["spend_date"] = {"start": sd} if sd else None
        if "platform" in payload and payload["platform"] is not None:
            props["platform"] = str(payload["platform"]).strip() or None
        if "amount" in payload and payload["amount"] is not None:
            props["amount"] = parse_amount(payload["amount"])
        for api_k, prop_k in (
            ("has_invoice", "invoice_check"),
            ("has_order", "order_check"),
            ("has_payment", "payment_check"),
            ("material_status", "material_status"),
            ("note", "note"),
            ("attachment_path", "local_receipt_path"),
        ):
            if api_k in payload and payload[api_k] is not None:
                props[prop_k] = str(payload[api_k]).strip()
        if "claim_status" in payload and payload["claim_status"] is not None:
            st = normalize_claim_status(payload["claim_status"])
            props["status"] = st
            if st in _CLOSED_STATUSES and not (target.get("props_by_key") or {}).get("closed_date"):
                props["closed_date"] = {"start": today_cn_str()}
        if "project_ids" in payload and payload["project_ids"] is not None:
            props["project"] = [str(x).strip() for x in payload["project_ids"] if str(x).strip()]
        elif payload.get("project_id") is not None:
            pid = str(payload["project_id"]).strip()
            props["project"] = [pid] if pid else []
        if "task_ids" in payload and payload["task_ids"] is not None:
            props["related_tasks"] = [str(x).strip() for x in payload["task_ids"] if str(x).strip()]

        try:
            updated = update_record(conn, target["id"], title=new_title, props=props or None, actor=who)
        except RecordError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        item = _rec_to_item(idx, updated, opt_map, all_files)
        linked_projects, linked_open_tasks, focus_items = _collect_linked_entities(conn, user_id, updated)

    bus = emit_event(
        PluginEvent(name="reimbursement.updated", user_id=user_id, origin="reimbursement", actor=who, payload={"record_id": updated["id"], "item": item})
    )
    return {
        "ok": True,
        "item": item,
        "linked_context": build_linked_context(
            auto_synced=bus["auto_synced"],
            linked_open_tasks=linked_open_tasks,
            linked_focus_items=focus_items,
            linked_projects=linked_projects,
            sync_warnings=bus["sync_warnings"] or None,
        ),
    }


def delete_reimbursement_in_multidb(
    user_id: str, row_ref: str | int, *, expected_fingerprint: Optional[str] = None, actor: str | None = None
) -> dict[str, Any]:
    who = actor or user_id
    with repo_session(user_id, scope=PRIVATE_SCOPE) as conn:
        ds = _ensure_reimb_ready(conn, user_id, actor=who)
        _, target = _resolve_target_record(conn, ds["id"], row_ref, expected_fingerprint)
        cur_fp = f"{target['id']}:r{target['revision']}"
        if expected_fingerprint and expected_fingerprint != cur_fp:
            raise HTTPException(status_code=409, detail="该报销记录刚被改动，请刷新后再删除")
        update_record(conn, target["id"], lifecycle="trashed", actor=who, reason="reimbursement_delete")
        rec_id = target["id"]
    bus = emit_event(
        PluginEvent(name="reimbursement.deleted", user_id=user_id, origin="reimbursement", actor=who, payload={"record_id": rec_id})
    )
    return {"ok": True, "record_id": rec_id, "linked_context": build_linked_context(auto_synced=bus["auto_synced"], sync_warnings=bus["sync_warnings"] or None)}


def build_reimbursement_export_zip_from_multidb(
    user_id: str, row_indices: Optional[list[int]] = None, record_ids: Optional[list[str]] = None
) -> bytes:
    """Dynamically synthesize UTF-8-BOM CSV + linked invoice files into a ZIP directly from MultiDB."""
    data = list_reimbursements_from_multidb(user_id)
    by_idx = {it["row_index"]: it for it in data["items"]}
    by_id = {it["record_id"]: it for it in data["items"]}

    selected: list[dict[str, Any]] = []
    if record_ids:
        selected = [by_id[rid] for rid in record_ids if rid in by_id]
    elif row_indices:
        selected = [by_idx[i] for i in row_indices if i in by_idx]
    else:
        selected = sorted(data["items"], key=lambda x: x["row_index"])

    if not selected:
        raise HTTPException(status_code=400, detail="没有可导出的报销记录")

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        csv_buf = io.StringIO()
        writer = csv.DictWriter(csv_buf, fieldnames=BASE_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        total = 0.0
        for it in selected:
            writer.writerow({
                "消费日期": it["spend_date"],
                "项目": it["title"],
                "平台": it["platform"],
                "金额": f"{float(it['amount']):.2f}",
                "发票": it["has_invoice"],
                "订单": it["has_order"],
                "支付记录": it["has_payment"],
                "材料状态": it["material_status"],
                "报单状态": it["claim_status"],
                "备注": it["note"],
            })
            if "取消" not in str(it["claim_status"] or ""):
                total += float(it["amount"])
        writer.writerow({"消费日期": "合计", "项目": f"共 {len(selected)} 笔", "金额": f"{total:.2f}"})
        zf.writestr("报销汇总表.csv", ("\ufeff" + csv_buf.getvalue()).encode("utf-8"))

        added_paths: set[str] = set()
        for it in selected:
            for att in it.get("attachments") or []:
                rel = att["path"]
                if rel in added_paths:
                    continue
                fp = _resolve_archive_file(user_id, rel)
                if fp and fp.exists() and fp.is_file():
                    added_paths.add(rel)
                    zf.write(fp, arcname=f"凭证原件/{rel}")
    return out.getvalue()
