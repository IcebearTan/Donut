"""Offline 0-Token RapidOCR screenshot -> editable Today Focus candidates (+ optional Cockpit sync).

Reuses Donut's isolated memory-only RapidOCR subprocess (`workbench_ledger_ocr.py`)
so raw screenshots NEVER hit disk and main Uvicorn RAM stays lean.
"""

from __future__ import annotations

import datetime
import re
from typing import Any

from fastapi import HTTPException, UploadFile

from .workbench_cockpit import upsert_cockpit_task
from .workbench_focus import add_focus_item, get_focus_state
from .workbench_ledger_ocr import (
    ENGINE_MISSING,
    MAX_OCR_BYTES,
    _engine_available,
    _ocr_semaphore,
    _run_ocr,
    prepare_image,
)

TZ_CN = datetime.timezone(datetime.timedelta(hours=8))

_DATE_MD_RE = re.compile(r"(?:(\d{4})[年/-])?(\d{1,2})[月/.-](\d{1,2})日?")
_TIME_HM_RE = re.compile(r"(\d{1,2})[:：](\d{2})")
_DDL_WORDS_RE = re.compile(r"截止|ddl|提交|上交|答辩|考试|实验报告|作业|报名|汇报", re.I)
_SOON_WORDS_RE = re.compile(r"今晚|今天|明天|本周|尽快|务必|紧急|开会|讲座", re.I)
_NOISE_LINE_RE = re.compile(r"^[\d:：\s%WiFi45G+中国移动联通电信上午下午昨天星期周-]+$")


def ocr_capability_status() -> dict[str, Any]:
    return {
        "available": _engine_available(),
        "engine": "rapidocr-onnxruntime",
        "max_bytes": MAX_OCR_BYTES,
    }


def _extract_deadline(text: str) -> tuple[str, str]:
    """Return (YYYY-MM-DD, human countdown) if a date cue is found."""
    today = datetime.datetime.now(TZ_CN).date()
    m = _DATE_MD_RE.search(text)
    if m:
        year = int(m.group(1)) if m.group(1) else today.year
        month, day = int(m.group(2)), int(m.group(3))
        try:
            target = datetime.date(year, month, day)
        except ValueError:
            return "", ""
        if not m.group(1) and (target - today).days < -180:
            try:
                target = datetime.date(year + 1, month, day)
            except ValueError:
                pass
        hm_m = _TIME_HM_RE.search(text)
        hm = f" {int(hm_m.group(1)):02d}:{hm_m.group(2)}" if hm_m else ""
        delta = (target - today).days
        if delta == 0:
            cd = f"今天{hm}".strip()
        elif delta == 1:
            cd = f"明天{hm}".strip()
        elif delta < 0:
            cd = f"已逾期 {abs(delta)} 天"
        elif delta <= 7:
            cd = f"{delta} 天后{hm}".strip()
        else:
            cd = f"{target:%m-%d}{hm}".strip()
        return target.isoformat(), cd
    if "今晚" in text or "今天" in text:
        hm_m = _TIME_HM_RE.search(text)
        hm = f" {int(hm_m.group(1)):02d}:{hm_m.group(2)}" if hm_m else ""
        return today.isoformat(), f"今天{hm}".strip()
    if "明天" in text:
        hm_m = _TIME_HM_RE.search(text)
        hm = f" {int(hm_m.group(1)):02d}:{hm_m.group(2)}" if hm_m else ""
        return (today + datetime.timedelta(days=1)).isoformat(), f"明天{hm}".strip()
    return "", ""


def parse_focus_candidates(lines: list[str]) -> tuple[str, list[dict[str, Any]]]:
    """Extract structured Today Focus candidates from OCR text lines (0-Token local heuristics)."""
    cleaned = [
        ln.strip()
        for ln in lines
        if ln and len(ln.strip()) >= 3 and not _NOISE_LINE_RE.fullmatch(ln.strip())
    ]
    if not cleaned:
        return "未提取到有效条目", []

    candidates: list[dict[str, Any]] = []
    seen_titles: set[str] = set()

    for ln in cleaned:
        is_ddl = bool(_DDL_WORDS_RE.search(ln))
        is_soon = bool(_SOON_WORDS_RE.search(ln))
        deadline, countdown = _extract_deadline(ln)
        if not (is_ddl or is_soon or deadline):
            continue
        title = re.sub(r"^[•·\-*\d]+[.)、\s]+", "", ln).strip()[:120]
        if len(title) < 4 or title in seen_titles:
            continue
        seen_titles.add(title)
        urgency = "must" if is_ddl else ("soon" if is_soon else "plan")
        tag = "DDL" if is_ddl else "课程通知"
        tag_color = "rose" if is_ddl else "blue"
        candidates.append(
            {
                "title": title,
                "urgency": urgency,
                "tag": tag,
                "tag_color": tag_color,
                "countdown": countdown,
                "deadline": deadline,
                "progress": "",
            }
        )
        if len(candidates) >= 12:
            break

    # Fallback: combine full screenshot text into one editable draft if no explicit DDL cue matched
    if not candidates:
        joined = " ".join(cleaned)[:120]
        deadline, countdown = _extract_deadline(" ".join(cleaned))
        candidates.append(
            {
                "title": joined,
                "urgency": "soon",
                "tag": "截图待办",
                "tag_color": "blue",
                "countdown": countdown,
                "deadline": deadline,
                "progress": "",
            }
        )

    summary = f"离线识别出 {len(cleaned)} 行文字，已整理 {len(candidates)} 条可编辑待办"
    return summary, candidates


async def extract_focus_candidates_from_upload(file: UploadFile) -> dict[str, Any]:
    if not _engine_available():
        raise HTTPException(status_code=503, detail=ENGINE_MISSING)
    raw = await file.read()
    try:
        png_bytes = prepare_image(raw)
    finally:
        del raw

    async with _ocr_semaphore:
        rows = await _run_ocr(png_bytes)
    lines = [str(r.get("text") or "").strip() for r in rows if str(r.get("text") or "").strip()]
    if not lines:
        raise HTTPException(status_code=422, detail="未能从截图中识别出文字，请换一张更清晰的截图")

    summary, candidates = parse_focus_candidates(lines)
    return {
        "ocr_text": "\n".join(lines),
        "lines": lines,
        "summary": summary,
        "candidates": candidates,
    }


def confirm_ocr_candidates(
    user_id: str,
    items: list[dict[str, Any]],
    project_id: str | None = None,
) -> dict[str, Any]:
    added = 0
    synced = 0
    for item in items:
        title = str(item.get("title") or "").strip()[:200]
        if not title:
            continue
        source_kind = ""
        source_record_id = ""
        if project_id:
            try:
                res = upsert_cockpit_task(
                    user_id,
                    project_id,
                    {
                        "title": title,
                        "group": str(item.get("tag") or "截图导入")[:32],
                        "status": "待办",
                        "deadline": str(item.get("deadline") or "")[:10],
                        "deadline_nature": "已确认硬截止" if item.get("urgency") == "must" else "个人计划",
                        "note": str(item.get("progress") or "")[:300],
                    },
                )
                synced += 1
                rec_id = str((res.get("task") or {}).get("record_id") or "").strip()
                if rec_id:
                    source_kind = "multidb_task"
                    source_record_id = rec_id
            except Exception:
                pass
        add_focus_item(
            user_id,
            {
                "title": title,
                "urgency": item.get("urgency") or "soon",
                "tag": item.get("tag") or "",
                "tag_color": item.get("tag_color") or "blue",
                "countdown": item.get("countdown") or "",
                "progress": item.get("progress") or "",
                "source_kind": source_kind,
                "source_record_id": source_record_id,
            },
        )
        added += 1
    return {
        "ok": True,
        "added_count": added,
        "synced_cockpit_tasks": synced,
        "focus": get_focus_state(user_id),
    }
