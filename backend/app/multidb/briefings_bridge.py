"""Bridge backing 时光简报 (Briefings) issues archive & HQ aggregation on Donut MultiDB.

- Stores every briefing issue as a `knowledge` record in the user's private MultiDB
  (automatically indexed by FTS5, revisioned, and exportable).
- Surfaces imported Notion HQ daily/weekly reports alongside newly published issues.
- Automatically migrates legacy `briefings/index.json` + `issues/*.md` once if present.
- Provides zero-token deterministic HQ aggregation (`tasks`, `reimbursements`, `supplements`)
  for briefing generation.
"""
from __future__ import annotations

import datetime
import json
import re
import sqlite3
import uuid
from pathlib import Path
from typing import Any, Optional

from fastapi import HTTPException

from .. import config
from .hq_preset import ensure_hq_preset
from .records_service import create_record, get_record, update_record
from .schema_service import get_data_source
from .storage import PRIVATE_SCOPE, repo_session

TZ_CN = datetime.timezone(datetime.timedelta(hours=8))
_CADENCE_TO_CATEGORY = {
    "daily": "日报",
    "weekly": "工作周报",
    "monthly": "月度总览",
    "yearly": "年度回望",
    "custom": "定制简报",
}
_CATEGORY_TO_CADENCE = {v: k for k, v in _CADENCE_TO_CATEGORY.items()}


def _sync_vault_dir(vault_dir: Path | None) -> Path:
    prev = config.VAULT_DIR
    if vault_dir is not None and vault_dir != config.VAULT_DIR:
        config.VAULT_DIR = vault_dir
    return prev


def _parse_meta(raw: Any) -> dict[str, Any]:
    if not raw or not isinstance(raw, str):
        return {}
    try:
        parsed = json.loads(raw)
        return parsed if isinstance(parsed, dict) else {}
    except Exception:
        return {}


def _date_str(val: Any) -> str:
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
    s = str(val or "")
    return opt_map.get(s, s) or default


_TITLE_DATE_RE = re.compile(r"(20\d{2}-\d{2}-\d{2})(?:[—~～至](?:(20\d{2}-)?(\d{2}-\d{2})))?")


def _infer_historical_ms(doc_date: str, title: str, fallback_ms: int) -> int:
    m = _TITLE_DATE_RE.search(title or "")
    cand = doc_date
    if m:
        start_d = m.group(1)
        if m.group(3):
            yr = (m.group(2) or f"{start_d[:4]}-")
            cand = f"{yr}{m.group(3)}"
        elif not cand:
            cand = start_d
    if cand and len(cand) == 10:
        try:
            d = datetime.date.fromisoformat(cand)
            dt = datetime.datetime(d.year, d.month, d.day, 8, 0, tzinfo=TZ_CN)
            return int(dt.timestamp() * 1000)
        except ValueError:
            pass
    return fallback_ms


def _record_to_issue(
    rec: dict[str, Any], opt_map: dict[str, str], *, include_content: bool = False
) -> dict[str, Any] | None:
    p = rec.get("props_by_key") or {}
    meta = _parse_meta(p.get("briefing_meta"))
    cat = _opt_name(p.get("category"), opt_map)
    if not meta and cat not in _CATEGORY_TO_CADENCE:
        return None
    cadence = str(meta.get("cadence") or _CATEGORY_TO_CADENCE.get(cat) or "custom")
    doc_date = _date_str(p.get("doc_date"))
    issue_id = str(meta.get("id") or rec["id"])
    body = str(rec.get("body_md") or "")
    title_str = str(rec.get("title") or "未命名简报")
    summary = str(meta.get("summary") or "") or (body[:177].replace("\n", " ").strip() + ("…" if len(body) > 180 else ""))
    created_ms = int(meta["created_at"]) if meta.get("created_at") else _infer_historical_ms(
        doc_date, title_str, int(rec.get("created_at") or 0)
    )
    entry: dict[str, Any] = {
        "id": issue_id,
        "record_id": rec["id"],
        "stream_id": str(meta.get("stream_id") or cadence),
        "stream_name": str(meta.get("stream_name") or cat or "时光简报"),
        "cadence": cadence,
        "title": title_str,
        "period_label": str(meta.get("period_label") or doc_date or ""),
        "summary": summary,
        "metrics": list(meta.get("metrics") or []),
        "file_rel": str(meta.get("file_rel") or ""),
        "starred": bool(meta.get("starred", False)),
        "dedupe_key": meta.get("dedupe_key"),
        "created_at": created_ms,
    }
    if include_content:
        entry["content"] = body
    return entry


def _maybe_migrate_legacy_briefings(conn: sqlite3.Connection, user_id: str, legacy_root: Path | None) -> None:
    if not legacy_root:
        return
    idx_path = legacy_root / "index.json"
    if not idx_path.is_file():
        return
    know_ds = get_data_source(conn, "knowledge")
    existing = conn.execute(
        "SELECT source_ref FROM records WHERE data_source_id = ? AND source_ref LIKE 'briefing:%' AND lifecycle != 'trashed'",
        (know_ds["id"],),
    ).fetchall()
    seen_refs = {r["source_ref"] for r in existing}
    try:
        items = json.loads(idx_path.read_text(encoding="utf-8"))
        if not isinstance(items, list):
            return
    except Exception:
        return
    root_resolved = legacy_root.resolve()
    for item in items:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        sref = f"briefing:{item['id']}"
        if sref in seen_refs:
            continue
        md_text = str(item.get("summary") or "")
        file_rel = str(item.get("file_rel") or "")
        if file_rel:
            target = (root_resolved / file_rel).resolve()
            if root_resolved in target.parents and target.is_file():
                md_text = target.read_text(encoding="utf-8").strip()
        cadence = str(item.get("cadence") or "custom")
        cat = _CADENCE_TO_CATEGORY.get(cadence, "定制简报")
        period = str(item.get("period_label") or "")
        doc_date = period[:10] if len(period) >= 10 and period[4] == "-" else None
        props: dict[str, Any] = {
            "category": cat,
            "briefing_meta": json.dumps(item, ensure_ascii=False),
            **({"doc_date": {"start": doc_date}} if doc_date else {}),
        }
        create_record(
            conn, know_ds["id"], title=str(item.get("title") or "历史简报"),
            props=props, body_md=md_text, source_ref=sref, actor=user_id,
        )
        seen_refs.add(sref)


def _find_issue_record_id(conn: sqlite3.Connection, ds_id: str, issue_id: str) -> str | None:
    row = conn.execute(
        """
        SELECT id FROM records
        WHERE data_source_id = ? AND lifecycle != 'trashed'
          AND (id = ? OR source_ref = ?)
        LIMIT 1
        """,
        (ds_id, issue_id, f"briefing:{issue_id}"),
    ).fetchone()
    return row["id"] if row else None


def publish_issue_to_multidb(
    user_id: str,
    *,
    entry: dict[str, Any],
    content: str,
    vault_dir: Path | None = None,
    legacy_root: Path | None = None,
) -> tuple[dict[str, Any], bool]:
    prev = _sync_vault_dir(vault_dir)
    try:
        with repo_session(user_id, scope=PRIVATE_SCOPE) as conn:
            ensure_hq_preset(conn, actor=user_id)
            _maybe_migrate_legacy_briefings(conn, user_id, legacy_root)
            know_ds = get_data_source(conn, "knowledge")
            k_opts = _build_opt_map(know_ds)

            dkey = entry.get("dedupe_key")
            if dkey:
                for r in conn.execute(
                    "SELECT id FROM records WHERE data_source_id = ? AND lifecycle = 'active'",
                    (know_ds["id"],),
                ).fetchall():
                    rec = get_record(conn, r["id"])
                    meta = _parse_meta((rec.get("props_by_key") or {}).get("briefing_meta"))
                    if meta.get("dedupe_key") == dkey:
                        existing = _record_to_issue(rec, k_opts)
                        assert existing is not None
                        return existing, False

            cadence = str(entry.get("cadence") or "custom")
            cat = _CADENCE_TO_CATEGORY.get(cadence, "定制简报")
            period = str(entry.get("period_label") or "")
            doc_date = period[:10] if len(period) >= 10 and period[4] == "-" else datetime.datetime.now(TZ_CN).strftime("%Y-%m-%d")
            props: dict[str, Any] = {
                "category": cat,
                "doc_date": {"start": doc_date},
                "briefing_meta": json.dumps(entry, ensure_ascii=False),
            }
            rec = create_record(
                conn, know_ds["id"], title=str(entry["title"]), props=props,
                body_md=content, source_ref=f"briefing:{entry['id']}", actor=user_id,
            )
            return {**entry, "record_id": rec["id"]}, True
    finally:
        config.VAULT_DIR = prev


def list_issues_from_multidb(
    user_id: str,
    *,
    stream_id: Optional[str] = None,
    cadence: Optional[str] = None,
    starred: Optional[bool] = None,
    q: str = "",
    limit: int = 50,
    vault_dir: Path | None = None,
    legacy_root: Path | None = None,
) -> list[dict[str, Any]]:
    prev = _sync_vault_dir(vault_dir)
    try:
        with repo_session(user_id, scope=PRIVATE_SCOPE) as conn:
            ensure_hq_preset(conn, actor=user_id)
            _maybe_migrate_legacy_briefings(conn, user_id, legacy_root)
            know_ds = get_data_source(conn, "knowledge")
            k_opts = _build_opt_map(know_ds)
            rows = conn.execute(
                "SELECT id FROM records WHERE data_source_id = ? AND lifecycle = 'active' ORDER BY created_at DESC",
                (know_ds["id"],),
            ).fetchall()
            ql = (q or "").strip().lower()
            out: list[dict[str, Any]] = []
            for r in rows:
                rec = get_record(conn, r["id"])
                item = _record_to_issue(rec, k_opts, include_content=bool(ql))
                if not item:
                    continue
                if stream_id and item.get("stream_id") != stream_id:
                    continue
                if cadence and item.get("cadence") != cadence:
                    continue
                if starred is True and not item.get("starred"):
                    continue
                if ql:
                    hay = f"{item.get('title', '')} {item.get('summary', '')} {item.get('stream_name', '')} {item.get('content', '')}".lower()
                    if ql not in hay:
                        continue
                    item.pop("content", None)
                out.append(item)
            out.sort(key=lambda x: -int(x.get("created_at") or 0))
            return out[: max(1, min(200, int(limit)))]
    finally:
        config.VAULT_DIR = prev


def get_issue_from_multidb(
    user_id: str, issue_id: str, *, vault_dir: Path | None = None, legacy_root: Path | None = None
) -> dict[str, Any]:
    prev = _sync_vault_dir(vault_dir)
    try:
        with repo_session(user_id, scope=PRIVATE_SCOPE) as conn:
            ensure_hq_preset(conn, actor=user_id)
            _maybe_migrate_legacy_briefings(conn, user_id, legacy_root)
            know_ds = get_data_source(conn, "knowledge")
            k_opts = _build_opt_map(know_ds)
            rid = _find_issue_record_id(conn, know_ds["id"], issue_id)
            if not rid:
                raise HTTPException(404, "未找到该期简报")
            rec = get_record(conn, rid)
            issue = _record_to_issue(rec, k_opts, include_content=True)
            if not issue:
                raise HTTPException(404, "未找到该期简报")
            return issue
    finally:
        config.VAULT_DIR = prev


def patch_issue_in_multidb(
    user_id: str, issue_id: str, *, starred: Optional[bool] = None, vault_dir: Path | None = None, legacy_root: Path | None = None
) -> dict[str, Any]:
    prev = _sync_vault_dir(vault_dir)
    try:
        with repo_session(user_id, scope=PRIVATE_SCOPE) as conn:
            ensure_hq_preset(conn, actor=user_id)
            _maybe_migrate_legacy_briefings(conn, user_id, legacy_root)
            know_ds = get_data_source(conn, "knowledge")
            k_opts = _build_opt_map(know_ds)
            rid = _find_issue_record_id(conn, know_ds["id"], issue_id)
            if not rid:
                raise HTTPException(404, "未找到该期简报")
            rec = get_record(conn, rid)
            issue = _record_to_issue(rec, k_opts)
            if not issue:
                raise HTTPException(404, "未找到该期简报")
            meta = _parse_meta((rec.get("props_by_key") or {}).get("briefing_meta")) or {
                k: v for k, v in issue.items() if k != "record_id"
            }
            if starred is not None:
                meta["starred"] = bool(starred)
            update_record(conn, rid, props={"briefing_meta": json.dumps(meta, ensure_ascii=False)}, actor=user_id)
            updated = _record_to_issue(get_record(conn, rid), k_opts)
            assert updated is not None
            return updated
    finally:
        config.VAULT_DIR = prev


def delete_issue_in_multidb(
    user_id: str, issue_id: str, *, vault_dir: Path | None = None, legacy_root: Path | None = None
) -> bool:
    prev = _sync_vault_dir(vault_dir)
    try:
        with repo_session(user_id, scope=PRIVATE_SCOPE) as conn:
            ensure_hq_preset(conn, actor=user_id)
            _maybe_migrate_legacy_briefings(conn, user_id, legacy_root)
            know_ds = get_data_source(conn, "knowledge")
            rid = _find_issue_record_id(conn, know_ds["id"], issue_id)
            if not rid:
                raise HTTPException(404, "未找到该期简报")
            conn.execute("UPDATE records SET lifecycle = 'trashed' WHERE id = ?", (rid,))
            return True
    finally:
        config.VAULT_DIR = prev


def collect_multidb_hq_summary(
    user_id: str, start_day: str, end_day: str, cadence: str, *, vault_dir: Path | None = None
) -> tuple[str, list[dict[str, str]]]:
    """Zero-token MultiDB HQ aggregator for briefings (tasks, reimbursements, supplements)."""
    prev = _sync_vault_dir(vault_dir)
    try:
        with repo_session(user_id, scope=PRIVATE_SCOPE) as conn:
            ensure_hq_preset(conn, actor=user_id)
            task_ds = get_data_source(conn, "tasks")
            reimb_ds = get_data_source(conn, "reimbursements")
            sup_ds = get_data_source(conn, "supplements")
            t_opts = _build_opt_map(task_ds)
            r_opts = _build_opt_map(reimb_ds)

            done_in_window: list[str] = []
            doing_list: list[str] = []
            overdue_list: list[str] = []
            upcoming_list: list[str] = []
            hard_ddl_list: list[str] = []
            by_ddl_day: dict[str, list[str]] = {}
            today_d = datetime.date.fromisoformat(end_day)
            for r in conn.execute(
                "SELECT id FROM records WHERE data_source_id = ? AND lifecycle = 'active'",
                (task_ds["id"],),
            ).fetchall():
                rec = get_record(conn, r["id"])
                p = rec.get("props_by_key") or {}
                if bool(p.get("archived")):
                    continue
                st = _opt_name(p.get("status"), t_opts)
                cat_at = _date_str(p.get("completed_at"))
                note = str(p.get("progress_note") or "").strip()
                if st == "已完成" and start_day <= cat_at <= end_day:
                    done_in_window.append(f"{rec['title']}（{cat_at}）")
                elif st != "已完成" and not bool(p.get("parked")):
                    if st == "进行中":
                        doing_list.append(rec["title"])
                    ddl = _date_str(p.get("deadline"))
                    nature = _opt_name(p.get("deadline_nature"), t_opts) or "待确认"
                    if ddl:
                        try:
                            d_left = (datetime.date.fromisoformat(ddl) - today_d).days
                        except ValueError:
                            d_left = None
                        if d_left is not None and d_left <= 14:
                            by_ddl_day.setdefault(ddl, []).append(rec["title"])
                        note_sfx = f" — {note}" if note else ""
                        if d_left is not None and d_left < 0:
                            tag = "硬截止逾期" if nature == "已确认硬截止" else "计划日已过"
                            overdue_list.append(f"[{tag} {-d_left}天 · 原定 {ddl}] {rec['title']}{note_sfx}")
                        elif d_left is not None and d_left <= 7:
                            when = "今天截止" if d_left == 0 else ("明天截止" if d_left == 1 else f"{d_left}天后（{ddl}）")
                            ntag = " · 硬截止" if nature == "已确认硬截止" else ""
                            upcoming_list.append(f"{rec['title']}（{when}{ntag}）{note_sfx}")
                        if nature == "已确认硬截止":
                            hard_ddl_list.append(f"{rec['title']}（{ddl}）")

            collisions = [
                f"{d}（{len(titles)} 项撞车：{'、'.join(titles[:4])}）"
                for d, titles in sorted(by_ddl_day.items())
                if len(titles) >= 2
            ]

            active_reimb = 0
            active_reimb_sum = 0.0
            for r in conn.execute(
                "SELECT id FROM records WHERE data_source_id = ? AND lifecycle = 'active'",
                (reimb_ds["id"],),
            ).fetchall():
                p = get_record(conn, r["id"]).get("props_by_key") or {}
                if _opt_name(p.get("status"), r_opts) not in ("已完成", "取消报销"):
                    active_reimb += 1
                    if isinstance(p.get("amount"), (int, float)):
                        active_reimb_sum += float(p["amount"])

            sup_checked = 0
            for r in conn.execute(
                "SELECT id FROM records WHERE data_source_id = ? AND lifecycle = 'active'",
                (sup_ds["id"],),
            ).fetchall():
                p = get_record(conn, r["id"]).get("props_by_key") or {}
                ld = _date_str(p.get("log_date"))
                if start_day <= ld <= end_day and any(bool(p.get(k)) for k in ("ps_dha_1", "ps_dha_2", "vit_b", "liver_care", "vit_c")):
                    sup_checked += 1

            lines = [
                f"- HQ 任务：本周期完成 {len(done_in_window)} 项，当前进行中 {len(doing_list)} 项，逾期/超期 {len(overdue_list)} 项，已确认硬截止 {len(hard_ddl_list)} 项",
            ]
            if done_in_window:
                lines.append("  - 昨日/周期完成：" + "；".join(done_in_window[:8]))
            else:
                lines.append("  - 昨日/周期完成：无")
            if overdue_list:
                lines.append("  - 逾期与计划超期：" + "；".join(overdue_list[:6]))
            if upcoming_list:
                lines.append("  - 近 7 天待办与截止：" + "；".join(upcoming_list[:8]))
            if collisions:
                lines.append("  - 同日多项撞车预警：" + "；".join(collisions[:4]))
            elif hard_ddl_list:
                lines.append("  - 临近硬截止：" + "、".join(hard_ddl_list[:5]))
            if active_reimb > 0:
                lines.append(f"- 报销台账：待推进/审批中 {active_reimb} 笔，合计 ¥{active_reimb_sum:.2f}")
            if sup_checked > 0:
                lines.append(f"- 保健品记录：本周期有 {sup_checked} 天已打卡")
            metric = {"label": "HQ 动态", "value": f"{len(done_in_window)} 完成 · {len(overdue_list)} 逾期" if overdue_list else f"{len(done_in_window)} 完成 · {len(doing_list)} 进行中"}
            return "\n".join(lines), [metric]
    except Exception:
        return "", []
    finally:
        config.VAULT_DIR = prev
