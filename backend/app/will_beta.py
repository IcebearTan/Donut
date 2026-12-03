"""Will campus beta-access application endpoints (public apply + status check + admin review).

Strictly gated to `PORTAL_EDITION=will` (returns 404 in Donut edition).
"""
from __future__ import annotations

import hmac
import json
import secrets
import uuid
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field

from .auth import get_current_user, validate_email
from .config import get_invite_code
from .db import db_session, now_ms
from .edition import get_edition
from .notifications import push_banner_notification
from .rate_limit import SlidingWindowLimiter, extract_client_ip

router = APIRouter(tags=["will-beta"])

VALID_STATUSES = frozenset({"pending", "approved", "rejected"})
VALID_PLATFORMS = frozenset({"web", "android", "ios", "desktop"})
_CODE_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"

# Separate in-memory sliding-window limiters (8 attempts per 10 min per IP)
beta_apply_limiter = SlidingWindowLimiter(max_failures=8, window=600.0, lock=600.0)
beta_status_limiter = SlidingWindowLimiter(max_failures=12, window=600.0, lock=600.0)


def _require_will_edition() -> None:
    if not get_edition().is_will:
        raise HTTPException(status_code=404, detail="Beta application is only available in Will edition")


def _require_will_admin(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    _require_will_edition()
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可管理内测申请")
    return user


def _make_receipt_code() -> str:
    part1 = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(4))
    part2 = "".join(secrets.choice(_CODE_ALPHABET) for _ in range(2))
    return f"WILL-{part1}-{part2}"


def _serialize_row(row: Any) -> dict[str, Any]:
    try:
        scenarios = json.loads(row["scenarios_json"] or "[]")
        if not isinstance(scenarios, list):
            scenarios = []
    except Exception:
        scenarios = []
    return {
        "id": row["id"],
        "receipt_code": row["receipt_code"],
        "name": row["name"],
        "email": row["email"],
        "affiliation": row["affiliation"] or "",
        "role_type": row["role_type"] or "",
        "scenarios": [str(x) for x in scenarios if str(x).strip()],
        "platform_pref": row["platform_pref"] or "web",
        "note": row["note"] or "",
        "status": row["status"] or "pending",
        "admin_note": row["admin_note"] or "",
        "reviewed_by": row["reviewed_by"],
        "reviewed_at": row["reviewed_at"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def _notify_admins(name: str, affiliation: str, receipt_code: str, app_id: str) -> None:
    try:
        with db_session() as conn:
            admins = conn.execute("SELECT id FROM users WHERE role = 'admin'").fetchall()
        sub = f"{name}（{affiliation}）" if affiliation else name
        for adm in admins:
            push_banner_notification(
                user_id=str(adm["id"]),
                title="收到新的 Will 内测申请",
                body=f"{sub} 提交了内测资格申请，回执码 {receipt_code}。",
                level="info",
                source="beta",
                action_route="#settings/beta",
                action_label="去审核",
                meta={"beta_application_id": app_id, "receipt_code": receipt_code},
                dedupe_key=f"beta-apply:{app_id}",
            )
    except Exception:
        pass


class BetaApplyRequest(BaseModel):
    name: str = Field(min_length=2, max_length=40)
    email: str = Field(min_length=3, max_length=120)
    affiliation: str = Field(default="", max_length=60)
    role_type: str = Field(default="", max_length=32)
    scenarios: list[str] = Field(default_factory=list, max_length=10)
    platform_pref: str = Field(default="web", max_length=24)
    note: str = Field(default="", max_length=400)


class BetaStatusQuery(BaseModel):
    email: str = Field(min_length=3, max_length=120)
    receipt_code: str = Field(min_length=4, max_length=32)


class BetaReviewRequest(BaseModel):
    status: Optional[str] = Field(default=None, max_length=24)
    admin_note: Optional[str] = Field(default=None, max_length=300)


@router.post("/portal-api/will/beta-apply")
def submit_beta_application(body: BetaApplyRequest, request: Request) -> dict[str, Any]:
    _require_will_edition()
    ip_key = f"beta-apply:{extract_client_ip(request)}"
    if not beta_apply_limiter.check_allowed(ip_key):
        raise beta_apply_limiter.locked_error(ip_key)

    clean_name = body.name.strip()
    if len(clean_name) < 2:
        raise HTTPException(status_code=400, detail="请填写至少 2 个字符的姓名或昵称")
    clean_email = validate_email(body.email)
    clean_aff = body.affiliation.strip()[:60]
    clean_role = body.role_type.strip()[:32]
    clean_scenarios = [s.strip()[:24] for s in body.scenarios if isinstance(s, str) and s.strip()][:8]
    clean_platform = body.platform_pref.strip().lower()
    if clean_platform not in VALID_PLATFORMS:
        clean_platform = "web"
    clean_note = body.note.strip()[:400]

    with db_session() as conn:
        existing = conn.execute(
            """
            SELECT * FROM beta_applications
            WHERE LOWER(email) = ? AND status IN ('pending', 'approved')
            ORDER BY created_at DESC LIMIT 1
            """,
            (clean_email,),
        ).fetchone()
        if existing:
            beta_apply_limiter.record_failure(ip_key)
            return {
                "ok": True,
                "already_applied": True,
                "receipt_code": existing["receipt_code"],
                "status": existing["status"],
                "created_at": existing["created_at"],
            }

        app_id = f"beta_{uuid.uuid4().hex[:12]}"
        receipt_code = _make_receipt_code()
        for _ in range(6):
            clash = conn.execute(
                "SELECT 1 FROM beta_applications WHERE receipt_code = ?",
                (receipt_code,),
            ).fetchone()
            if not clash:
                break
            receipt_code = _make_receipt_code()

        ts = now_ms()
        conn.execute(
            """
            INSERT INTO beta_applications (
                id, receipt_code, name, email, affiliation, role_type,
                scenarios_json, platform_pref, note, status, admin_note,
                created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', '', ?, ?)
            """,
            (
                app_id,
                receipt_code,
                clean_name,
                clean_email,
                clean_aff,
                clean_role,
                json.dumps(clean_scenarios, ensure_ascii=False),
                clean_platform,
                clean_note,
                ts,
                ts,
            ),
        )

    beta_apply_limiter.record_failure(ip_key)
    _notify_admins(clean_name, clean_aff, receipt_code, app_id)
    return {
        "ok": True,
        "already_applied": False,
        "receipt_code": receipt_code,
        "status": "pending",
        "created_at": ts,
    }


@router.post("/portal-api/will/beta-status")
def query_beta_status(body: BetaStatusQuery, request: Request) -> dict[str, Any]:
    _require_will_edition()
    ip_key = f"beta-status:{extract_client_ip(request)}"
    if not beta_status_limiter.check_allowed(ip_key):
        raise beta_status_limiter.locked_error(ip_key)

    clean_email = validate_email(body.email)
    code = body.receipt_code.strip().upper()

    with db_session() as conn:
        rows = conn.execute(
            "SELECT * FROM beta_applications WHERE LOWER(email) = ? ORDER BY created_at DESC LIMIT 5",
            (clean_email,),
        ).fetchall()

    matched = None
    for row in rows:
        if hmac.compare_digest(str(row["receipt_code"]).upper(), code):
            matched = row
            break

    if not matched:
        beta_status_limiter.record_failure(ip_key)
        raise HTTPException(status_code=404, detail="未找到对应的申请记录，请核对邮箱与回执码")

    beta_status_limiter.reset(ip_key)
    return {
        "ok": True,
        "receipt_code": matched["receipt_code"],
        "name": matched["name"],
        "status": matched["status"],
        "admin_note": matched["admin_note"] or "",
        "created_at": matched["created_at"],
        "reviewed_at": matched["reviewed_at"],
    }


@router.get("/portal-api/admin/beta-applications")
def list_beta_applications(
    status: str = Query(default="all", max_length=20),
    q: str = Query(default="", max_length=80),
    _admin: dict[str, Any] = Depends(_require_will_admin),
) -> dict[str, Any]:
    status_filter = status.strip().lower()
    keyword = q.strip().lower()

    with db_session() as conn:
        counts_rows = conn.execute(
            "SELECT status, COUNT(*) AS cnt FROM beta_applications GROUP BY status"
        ).fetchall()
        counts = {"all": 0, "pending": 0, "approved": 0, "rejected": 0}
        for r in counts_rows:
            st = str(r["status"] or "pending")
            c = int(r["cnt"] or 0)
            counts["all"] += c
            if st in counts:
                counts[st] = c

        clauses: list[str] = []
        params: list[Any] = []
        if status_filter in VALID_STATUSES:
            clauses.append("status = ?")
            params.append(status_filter)
        if keyword:
            like = f"%{keyword}%"
            clauses.append(
                "(LOWER(name) LIKE ? OR LOWER(email) LIKE ? OR LOWER(affiliation) LIKE ? OR LOWER(receipt_code) LIKE ?)"
            )
            params.extend([like, like, like, like])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        rows = conn.execute(
            f"SELECT * FROM beta_applications {where_sql} ORDER BY created_at DESC LIMIT 200",
            tuple(params),
        ).fetchall()

    return {
        "counts": counts,
        "invite_code": get_invite_code(),
        "items": [_serialize_row(r) for r in rows],
    }


@router.patch("/portal-api/admin/beta-applications/{app_id}")
def review_beta_application(
    app_id: str,
    body: BetaReviewRequest,
    admin: dict[str, Any] = Depends(_require_will_admin),
) -> dict[str, Any]:
    with db_session() as conn:
        row = conn.execute(
            "SELECT * FROM beta_applications WHERE id = ?", (app_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="申请记录不存在")

        next_status = row["status"]
        if body.status is not None:
            cand = body.status.strip().lower()
            if cand not in VALID_STATUSES:
                raise HTTPException(status_code=400, detail="无效的审核状态")
            next_status = cand

        next_note = row["admin_note"] if body.admin_note is None else body.admin_note.strip()[:300]
        ts = now_ms()
        reviewed_at = ts if next_status in {"approved", "rejected"} else None
        reviewed_by = admin["display_name"] if reviewed_at else None

        conn.execute(
            """
            UPDATE beta_applications
            SET status = ?, admin_note = ?, reviewed_by = ?, reviewed_at = ?, updated_at = ?
            WHERE id = ?
            """,
            (next_status, next_note, reviewed_by, reviewed_at, ts, app_id),
        )
        updated = conn.execute(
            "SELECT * FROM beta_applications WHERE id = ?", (app_id,)
        ).fetchone()

    return {"ok": True, "item": _serialize_row(updated)}


@router.delete("/portal-api/admin/beta-applications/{app_id}")
def delete_beta_application(
    app_id: str,
    _admin: dict[str, Any] = Depends(_require_will_admin),
) -> dict[str, Any]:
    with db_session() as conn:
        cur = conn.execute("DELETE FROM beta_applications WHERE id = ?", (app_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="申请记录不存在")
    return {"ok": True}
