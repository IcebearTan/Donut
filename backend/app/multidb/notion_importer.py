"""Idempotent Notion HQ -> Donut MultiDB lossless importer.

Imports Projects, Tasks (with dual relation & native date windows), Supplements,
Reimbursements (with Formula 2.0 spend_month/archive_month), and Knowledge/SOP/Reports
using Notion page IDs as `source_ref` for zero-duplicate re-runs.
"""
from __future__ import annotations

import re
import sqlite3
from typing import Any

from .hq_preset import ensure_hq_preset, normalize_project_domain, normalize_project_status
from .records_service import create_record, update_record
from .schema_service import get_data_source

_NOTION_ID_RE = re.compile(r"([0-9a-f]{32})", re.IGNORECASE)
_MENTION_RE = re.compile(r'<mention\s+url="https?://[^"]*?([0-9a-f]{32})[^"]*"[^>]*>(.*?)</mention>', re.IGNORECASE)
_DATE_TAG_RE = re.compile(r'<date\s+start="([^"]+)"(?:\s+end="([^"]+)")?[^/]*/>')
_DB_TAG_RE = re.compile(r"<database\b[^>]*>.*?</database>", re.DOTALL)


def extract_notion_id(url_or_id: str | None) -> str:
    if not url_or_id:
        return ""
    cleaned = str(url_or_id).replace("-", "")
    m = _NOTION_ID_RE.search(cleaned)
    return m.group(1).lower() if m else str(url_or_id).strip()


def _as_bool(val: Any) -> bool:
    if isinstance(val, bool):
        return val
    if isinstance(val, str):
        return val.strip().lower() in ("true", "1", "yes", "__yes__")
    return bool(val)


def _date_val(start: Any, end: Any = None) -> dict[str, Any] | None:
    if isinstance(start, dict):
        s = start.get("start")
        e = end or start.get("end")
        return {"start": str(s), **({"end": str(e)} if e else {})} if s else None
    if not start:
        return None
    s = str(start).strip()
    if not s:
        return None
    out: dict[str, Any] = {"start": s}
    if end and str(end).strip() and str(end).strip() != s:
        out["end"] = str(end).strip()
    return out


def _clean_notion_md(md: str, ref_to_rec: dict[str, str]) -> str:
    if not md:
        return ""
    text = _DB_TAG_RE.sub("", md)
    text = _DATE_TAG_RE.sub(lambda m: f"{m.group(1)}~{m.group(2)}" if m.group(2) else m.group(1), text)

    def _repl_mention(m: re.Match[str]) -> str:
        nid, label = m.group(1).lower(), m.group(2).strip()
        rec_id = ref_to_rec.get(nid)
        return f"[[rec:{rec_id}]]（{label}）" if rec_id else label

    text = _MENTION_RE.sub(_repl_mention, text)
    text = re.sub(r"</?b>", "**", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _find_by_source_ref(conn: sqlite3.Connection, ds_id: str, source_ref: str) -> str | None:
    row = conn.execute(
        "SELECT id FROM records WHERE data_source_id = ? AND source_ref = ? AND lifecycle != 'deleted'",
        (ds_id, source_ref),
    ).fetchone()
    return row["id"] if row else None


def _upsert(
    conn: sqlite3.Connection,
    ds_id: str,
    *,
    source_ref: str,
    title: str,
    props: dict[str, Any],
    body_md: str = "",
    icon: str = "",
    actor: str = "bear",
) -> tuple[str, bool]:
    existing_id = _find_by_source_ref(conn, ds_id, source_ref)
    if existing_id:
        update_record(conn, existing_id, title=title, props=props, body_md=body_md, actor=actor)
        return existing_id, False
    rec = create_record(
        conn, ds_id, title=title, props=props, body_md=body_md,
        icon=icon, source_ref=source_ref, actor=actor,
    )
    return rec["id"], True


def _infer_doc_date(title: str, explicit: str | None = None) -> dict[str, Any] | None:
    if explicit:
        return _date_val(explicit)
    m = re.search(r"(\d{4}-\d{2}-\d{2})", title or "")
    return {"start": m.group(1)} if m else None


def import_notion_hq_snapshot(
    conn: sqlite3.Connection,
    snapshot: dict[str, Any],
    *,
    actor: str = "bear",
) -> dict[str, Any]:
    """Idempotently import a Notion HQ JSON snapshot into MultiDB."""
    ensure_hq_preset(conn, actor=actor)
    ds_map = {slug: get_data_source(conn, slug)["id"] for slug in ("projects", "tasks", "supplements", "reimbursements", "knowledge")}
    ref_to_rec: dict[str, str] = {}
    counts: dict[str, dict[str, int]] = {k: {"created": 0, "updated": 0} for k in ds_map}

    # 1. Projects
    for p in snapshot.get("projects", []):
        nid = extract_notion_id(p.get("source_ref") or p.get("url"))
        raw_dom = p.get("domain") or p.get("分类")
        props = {
            k: v
            for k, v in {
                "domain": normalize_project_domain(raw_dom) if raw_dom else None,
                "status": normalize_project_status(p.get("status") or "推进中"),
            }.items()
            if v
        }
        rec_id, is_new = _upsert(
            conn, ds_map["projects"], source_ref=f"notion:{nid}",
            title=str(p.get("title") or p.get("名称") or "未命名项目"),
            props=props, body_md=str(p.get("body_md") or ""), icon=str(p.get("icon") or ""), actor=actor,
        )
        ref_to_rec[nid] = rec_id
        counts["projects"]["created" if is_new else "updated"] += 1

    # 2. Tasks
    for t in snapshot.get("tasks", []):
        nid = extract_notion_id(t.get("source_ref") or t.get("url"))
        proj_refs = t.get("project_refs") or t.get("项目") or []
        if isinstance(proj_refs, str):
            proj_refs = [proj_refs]
        proj_ids = [ref_to_rec[extract_notion_id(r)] for r in proj_refs if extract_notion_id(r) in ref_to_rec]
        do_date = _date_val(t.get("do_date") or t.get("执行日期"), t.get("plan_window_end") or t.get("计划窗口结束日"))
        props: dict[str, Any] = {
            "status": t.get("status") or t.get("状态") or "待整理",
            "parked": _as_bool(t.get("parked") if "parked" in t else t.get("日程停放")),
            "archived": _as_bool(t.get("archived") if "archived" in t else t.get("已归档")),
            "project": proj_ids,
        }
        if t.get("deadline") or t.get("截止日期"):
            props["deadline"] = _date_val(t.get("deadline") or t.get("截止日期"))
        if t.get("deadline_nature") or t.get("截止性质"):
            props["deadline_nature"] = t.get("deadline_nature") or t.get("截止性质")
        if do_date:
            props["do_date"] = do_date
        if t.get("must_do_date") or t.get("本人指定必做日"):
            props["must_do_date"] = _date_val(t.get("must_do_date") or t.get("本人指定必做日"))
        if t.get("completed_at") or t.get("完成日期"):
            props["completed_at"] = _date_val(t.get("completed_at") or t.get("完成日期"))
        if t.get("progress_note") or t.get("当前进展"):
            props["progress_note"] = str(t.get("progress_note") or t.get("当前进展"))

        rec_id, is_new = _upsert(
            conn, ds_map["tasks"], source_ref=f"notion:{nid}",
            title=str(t.get("title") or t.get("内容") or "未命名任务"),
            props=props, body_md=str(t.get("body_md") or ""), actor=actor,
        )
        ref_to_rec[nid] = rec_id
        counts["tasks"]["created" if is_new else "updated"] += 1

    # 3. Supplements
    for s in snapshot.get("supplements", []):
        nid = extract_notion_id(s.get("source_ref") or s.get("url"))
        props = {
            "log_date": _date_val(s.get("log_date") or s.get("日期")),
            "ps_dha_1": _as_bool(s.get("ps_dha_1") if "ps_dha_1" in s else s.get("PS+DHA ①")),
            "ps_dha_2": _as_bool(s.get("ps_dha_2") if "ps_dha_2" in s else s.get("PS+DHA ②")),
            "vit_b": _as_bool(s.get("vit_b") if "vit_b" in s else s.get("复合维生素 B")),
            "liver_care": _as_bool(s.get("liver_care") if "liver_care" in s else s.get("护肝片")),
            "vit_c": _as_bool(s.get("vit_c") if "vit_c" in s else s.get("维生素 C")),
            "note": str(s.get("note") or s.get("备注") or ""),
        }
        rec_id, is_new = _upsert(
            conn, ds_map["supplements"], source_ref=f"notion:{nid}",
            title=str(s.get("title") or s.get("记录") or "保健品记录"),
            props=props, actor=actor,
        )
        ref_to_rec[nid] = rec_id
        counts["supplements"]["created" if is_new else "updated"] += 1

    # 4. Reimbursements
    for r in snapshot.get("reimbursements", []):
        nid = extract_notion_id(r.get("source_ref") or r.get("url"))
        tags = r.get("tags") if "tags" in r else r.get("标签")
        if isinstance(tags, str):
            tags = [x.strip() for x in tags.split(",") if x.strip()]
        props = {
            "status": r.get("status") or r.get("报单状态") or "未整理",
            "tags": tags or [],
        }
        for dst, src in (
            ("amount", "消费金额"), ("platform", "平台"), ("source", "来源"),
            ("local_receipt_path", "本地原件位置"), ("note", "备注"),
            ("raw_row_num", "原表行号"), ("raw_date_text", "原日期文本"), ("raw_text", "原文本"),
        ):
            val = r.get(dst) if dst in r else r.get(src)
            if val is not None and val != "":
                props[dst] = val
        for dst, src in (
            ("spend_date", "消费日期"), ("handover_date", "交接日期"),
            ("submit_date", "正式提交日期"), ("closed_date", "闭环日期"),
        ):
            dv = _date_val(r.get(dst) if dst in r else r.get(src))
            if dv:
                props[dst] = dv
        rec_id, is_new = _upsert(
            conn, ds_map["reimbursements"], source_ref=f"notion:{nid}",
            title=str(r.get("title") or r.get("商品") or "报销记录"),
            props=props, actor=actor,
        )
        ref_to_rec[nid] = rec_id
        counts["reimbursements"]["created" if is_new else "updated"] += 1

    # 5. Knowledge / SOP / Daily & Weekly Reports / Archives
    for doc in snapshot.get("knowledge", []):
        nid = extract_notion_id(doc.get("source_ref") or doc.get("url"))
        title = str(doc.get("title") or "未命名文档")
        props = {"category": doc.get("category") or "项目笔记", "tags": doc.get("tags") or []}
        dd = _infer_doc_date(title, doc.get("doc_date"))
        if dd:
            props["doc_date"] = dd
        proj_ref = extract_notion_id(doc.get("project_ref"))
        if proj_ref and proj_ref in ref_to_rec:
            props["project"] = [ref_to_rec[proj_ref]]
        body_md = _clean_notion_md(str(doc.get("body_md") or ""), ref_to_rec)
        rec_id, is_new = _upsert(
            conn, ds_map["knowledge"], source_ref=f"notion:{nid}",
            title=title, props=props, body_md=body_md, icon=str(doc.get("icon") or ""), actor=actor,
        )
        ref_to_rec[nid] = rec_id
        counts["knowledge"]["created" if is_new else "updated"] += 1

    # Second pass: rewrite project body_md mentions into native [[rec:...]] backlinks
    for p in snapshot.get("projects", []):
        nid = extract_notion_id(p.get("source_ref") or p.get("url"))
        raw_md = str(p.get("body_md") or "")
        if nid in ref_to_rec and raw_md:
            cleaned = _clean_notion_md(raw_md, ref_to_rec)
            if cleaned != raw_md:
                update_record(conn, ref_to_rec[nid], body_md=cleaned, actor=actor)

    return {"counts": counts, "total_mapped": len(ref_to_rec)}
