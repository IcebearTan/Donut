"""Will admin user management endpoints (KPIs, quota overrides, suspension, broadcast).

Strictly gated to `PORTAL_EDITION=will` (returns 404 in Donut edition) and `role == 'admin'`.
Never inspects private chat content or vault file contents — metadata & aggregate counts only.
"""
from __future__ import annotations

import datetime
import os
import secrets
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from .auth import get_current_user, hash_password
from .config import get_user_vault_root
from .db import db_session, now_ms
from .edition import get_edition
from .notifications import push_banner_notification
from .usage_guard import TZ_CN, global_daily_limits, resolve_effective_limits

router = APIRouter(prefix="/portal-api/admin/users", tags=["will-users-admin"])

_VALID_STATUS = frozenset({"active", "disabled"})
_VALID_ROLES = frozenset({"user", "admin"})
_VALID_LEVELS = frozenset({"info", "success", "warning", "error"})
_PASS_ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnpqrstuvwxyz"
_DAY_MS = 86_400_000


def _require_will_admin(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if not get_edition().is_will:
        raise HTTPException(status_code=404, detail="User management is only available in Will edition")
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可访问用户管理面板")
    return user


def _cn_day_start_ms(days_ago: int = 0) -> int:
    now = datetime.datetime.now(TZ_CN)
    start = (now - datetime.timedelta(days=days_ago)).replace(hour=0, minute=0, second=0, microsecond=0)
    return int(start.timestamp() * 1000)


def _quota_state(role: str, eff_turns: int, eff_tokens: int, turns: int, tokens: int) -> str:
    if role == "admin" or (eff_turns <= 0 and eff_tokens <= 0):
        return "unlimited"
    if (eff_turns > 0 and turns >= eff_turns) or (eff_tokens > 0 and tokens >= eff_tokens):
        return "exceeded"
    if (eff_turns > 0 and turns >= eff_turns * 0.8) or (eff_tokens > 0 and tokens >= eff_tokens * 0.8):
        return "warn"
    return "ok"


def _vault_metadata(user_id: str) -> tuple[int, int]:
    """Return (files_count, total_bytes) for user's vault without reading any file contents."""
    try:
        root: Path = get_user_vault_root(user_id)
        if not root.exists():
            return (0, 0)
        count = 0
        total_bytes = 0
        for dirpath, _dirnames, filenames in os.walk(root):
            for fname in filenames:
                count += 1
                try:
                    total_bytes += os.path.getsize(os.path.join(dirpath, fname))
                except OSError:
                    pass
                if count >= 2000:
                    return (count, total_bytes)
        return (count, total_bytes)
    except Exception:
        return (0, 0)


def _fetch_enriched_users(conn: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    today_ms = _cn_day_start_ms(0)
    week_ms = _cn_day_start_ms(6)
    g_turns, g_tokens = global_daily_limits()

    u_rows = conn.execute(
        """
        SELECT id, display_name, email, avatar_emoji, avatar_url, assistant_name, role,
               status, disabled_reason, daily_turns_limit, daily_tokens_limit,
               admin_note, created_at, last_active_at
        FROM users
        ORDER BY created_at DESC
        """
    ).fetchall()

    usage_map: dict[str, dict[str, int]] = {}
    for r in conn.execute(
        """
        SELECT user_id,
               SUM(CASE WHEN created_at >= ? THEN 1 ELSE 0 END) AS today_turns,
               COALESCE(SUM(CASE WHEN created_at >= ? THEN total_tokens ELSE 0 END), 0) AS today_tokens,
               COUNT(*) AS week_turns,
               COALESCE(SUM(total_tokens), 0) AS week_tokens,
               MAX(created_at) AS max_usage_at
        FROM llm_usage_logs
        WHERE status = 'ok' AND created_at >= ?
        GROUP BY user_id
        """,
        (today_ms, today_ms, week_ms),
    ).fetchall():
        usage_map[r["user_id"]] = {k: int(r[k] or 0) for k in r.keys() if k != "user_id"}

    sess_map = {
        r["user_id"]: (int(r["cnt"] or 0), int(r["max_upd"] or 0))
        for r in conn.execute(
            "SELECT user_id, COUNT(*) AS cnt, MAX(updated_at) AS max_upd FROM chat_sessions GROUP BY user_id"
        ).fetchall()
    }
    proj_map = {
        r["user_id"]: int(r["cnt"] or 0)
        for r in conn.execute("SELECT user_id, COUNT(*) AS cnt FROM projects GROUP BY user_id").fetchall()
    }
    beta_map: dict[str, tuple[str, str]] = {}
    for r in conn.execute(
        "SELECT LOWER(email) AS em, affiliation, role_type FROM beta_applications ORDER BY created_at DESC"
    ).fetchall():
        if r["em"] and r["em"] not in beta_map:
            beta_map[r["em"]] = (r["affiliation"] or "", r["role_type"] or "")

    items: list[dict[str, Any]] = []
    summary = {
        "total_users": len(u_rows),
        "admin_count": 0,
        "active_count": 0,
        "disabled_count": 0,
        "new_7d_count": 0,
        "dau": 0,
        "wau": 0,
        "today_turns": 0,
        "today_tokens": 0,
        "quota_warn_count": 0,
        "global_turns_limit": g_turns,
        "global_tokens_limit": g_tokens,
    }

    for row in u_rows:
        uid = row["id"]
        role = row["role"] or "user"
        status = row["status"] or "active"
        u_stat = usage_map.get(uid, {})
        t_turns = u_stat.get("today_turns", 0)
        t_tokens = u_stat.get("today_tokens", 0)
        w_turns = u_stat.get("week_turns", 0)
        w_tokens = u_stat.get("week_tokens", 0)
        sess_cnt, sess_upd = sess_map.get(uid, (0, 0))
        eff_turns, eff_tokens = resolve_effective_limits(
            row["daily_turns_limit"], row["daily_tokens_limit"], role
        )
        q_state = _quota_state(role, eff_turns, eff_tokens, t_turns, t_tokens)
        last_active = max(
            int(row["last_active_at"] or 0),
            u_stat.get("max_usage_at", 0),
            sess_upd,
            int(row["created_at"] or 0),
        )
        em_lower = (row["email"] or "").strip().lower()
        aff, b_role = beta_map.get(em_lower, ("", ""))

        if role == "admin":
            summary["admin_count"] += 1
        if status == "disabled":
            summary["disabled_count"] += 1
        else:
            summary["active_count"] += 1
        if int(row["created_at"] or 0) >= week_ms:
            summary["new_7d_count"] += 1
        if last_active >= today_ms or t_turns > 0:
            summary["dau"] += 1
        if last_active >= week_ms or w_turns > 0:
            summary["wau"] += 1
        summary["today_turns"] += t_turns
        summary["today_tokens"] += t_tokens
        if q_state in {"warn", "exceeded"}:
            summary["quota_warn_count"] += 1

        items.append(
            {
                "id": uid,
                "display_name": row["display_name"],
                "email": row["email"] or "",
                "avatar_emoji": row["avatar_emoji"] or "🌱",
                "avatar_url": row["avatar_url"] or "",
                "assistant_name": row["assistant_name"] or "Will",
                "role": role,
                "status": status,
                "disabled_reason": row["disabled_reason"] or "",
                "admin_note": row["admin_note"] or "",
                "daily_turns_limit": row["daily_turns_limit"],
                "daily_tokens_limit": row["daily_tokens_limit"],
                "effective_turns_limit": eff_turns,
                "effective_tokens_limit": eff_tokens,
                "created_at": int(row["created_at"] or 0),
                "last_active_at": last_active,
                "today_turns": t_turns,
                "today_tokens": t_tokens,
                "week_turns": w_turns,
                "week_tokens": w_tokens,
                "sessions_count": sess_cnt,
                "projects_count": proj_map.get(uid, 0),
                "quota_state": q_state,
                "beta_affiliation": aff,
                "beta_role_type": b_role,
            }
        )

    return items, summary


@router.get("")
def api_list_users(
    status: str = Query(default="all", max_length=24),
    q: str = Query(default="", max_length=80),
    sort: str = Query(default="today_tokens", max_length=24),
    _admin: dict[str, Any] = Depends(_require_will_admin),
) -> dict[str, Any]:
    today_ms = _cn_day_start_ms(0)
    with db_session() as conn:
        items, summary = _fetch_enriched_users(conn)

    if status == "active":
        items = [u for u in items if u["status"] == "active"]
    elif status == "disabled":
        items = [u for u in items if u["status"] == "disabled"]
    elif status == "admin":
        items = [u for u in items if u["role"] == "admin"]
    elif status == "today_active":
        items = [u for u in items if u["last_active_at"] >= today_ms or u["today_turns"] > 0]
    elif status == "quota_warn":
        items = [u for u in items if u["quota_state"] in {"warn", "exceeded"}]

    needle = q.strip().lower()
    if needle:
        items = [
            u
            for u in items
            if needle in u["display_name"].lower()
            or needle in u["id"].lower()
            or needle in u["email"].lower()
            or needle in u["admin_note"].lower()
            or needle in u["beta_affiliation"].lower()
        ]

    if sort == "last_active":
        items.sort(key=lambda u: (u["last_active_at"], u["created_at"]), reverse=True)
    elif sort == "created_at":
        items.sort(key=lambda u: u["created_at"], reverse=True)
    elif sort == "week_tokens":
        items.sort(key=lambda u: (u["week_tokens"], u["week_turns"]), reverse=True)
    else:
        items.sort(key=lambda u: (u["today_tokens"], u["today_turns"], u["last_active_at"]), reverse=True)

    return {"summary": summary, "users": items}


@router.get("/{user_id}")
def api_get_user_detail(
    user_id: str,
    _admin: dict[str, Any] = Depends(_require_will_admin),
) -> dict[str, Any]:
    week_ms = _cn_day_start_ms(6)
    with db_session() as conn:
        items, _ = _fetch_enriched_users(conn)
        target = next((u for u in items if u["id"] == user_id), None)
        if not target:
            raise HTTPException(status_code=404, detail="用户不存在")
        msg_row = conn.execute(
            """
            SELECT COUNT(*) AS cnt FROM chat_messages m
            JOIN chat_sessions s ON s.id = m.session_id
            WHERE s.user_id = ?
            """,
            (user_id,),
        ).fetchone()
        usage_rows = conn.execute(
            """
            SELECT total_tokens, created_at FROM llm_usage_logs
            WHERE user_id = ? AND status = 'ok' AND created_at >= ?
            """,
            (user_id, week_ms),
        ).fetchall()

    now_cn = datetime.datetime.now(TZ_CN)
    buckets: dict[str, dict[str, Any]] = {}
    day_keys: list[str] = []
    for offset in range(6, -1, -1):
        d = (now_cn - datetime.timedelta(days=offset)).strftime("%Y-%m-%d")
        day_keys.append(d)
        buckets[d] = {"date": d, "turns": 0, "tokens": 0}
    for r in usage_rows:
        d = datetime.datetime.fromtimestamp(int(r["created_at"]) / 1000, TZ_CN).strftime("%Y-%m-%d")
        if d in buckets:
            buckets[d]["turns"] += 1
            buckets[d]["tokens"] += int(r["total_tokens"] or 0)

    vault_files, vault_bytes = _vault_metadata(user_id)
    return {
        "user": target,
        "messages_count": int(msg_row["cnt"] or 0) if msg_row else 0,
        "vault_files_count": vault_files,
        "vault_bytes": vault_bytes,
        "daily_series": [buckets[k] for k in day_keys],
    }


class UserUpdatePayload(BaseModel):
    status: Optional[str] = None
    disabled_reason: Optional[str] = Field(default=None, max_length=160)
    role: Optional[str] = None
    daily_turns_limit: Optional[int] = Field(default=None, ge=-1, le=100_000)
    daily_tokens_limit: Optional[int] = Field(default=None, ge=-1, le=100_000_000)
    admin_note: Optional[str] = Field(default=None, max_length=240)


@router.patch("/{user_id}")
def api_update_user(
    user_id: str,
    body: UserUpdatePayload,
    admin: dict[str, Any] = Depends(_require_will_admin),
) -> dict[str, Any]:
    fields = body.model_fields_set
    with db_session() as conn:
        row = conn.execute(
            "SELECT id, role, status FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="用户不存在")

        updates: list[str] = []
        params: list[Any] = []
        bump_token = False

        if "status" in fields and body.status is not None:
            if body.status not in _VALID_STATUS:
                raise HTTPException(status_code=400, detail="无效的账号状态")
            if user_id == admin["id"] and body.status == "disabled":
                raise HTTPException(status_code=400, detail="不能停用当前登录的管理员账号")
            updates.append("status = ?")
            params.append(body.status)
            if body.status == "disabled":
                bump_token = True
            elif "disabled_reason" not in fields:
                updates.append("disabled_reason = ''")

        if "disabled_reason" in fields and body.disabled_reason is not None:
            updates.append("disabled_reason = ?")
            params.append(body.disabled_reason.strip())

        if "role" in fields and body.role is not None:
            if body.role not in _VALID_ROLES:
                raise HTTPException(status_code=400, detail="无效的角色类型")
            if user_id == admin["id"] and body.role != "admin":
                raise HTTPException(status_code=400, detail="不能取消自己的管理员权限")
            if row["role"] == "admin" and body.role != "admin":
                adm_cnt = int(
                    conn.execute("SELECT COUNT(*) FROM users WHERE role = 'admin'").fetchone()[0] or 0
                )
                if adm_cnt <= 1:
                    raise HTTPException(status_code=400, detail="至少需要保留一名管理员")
            updates.append("role = ?")
            params.append(body.role)

        if "daily_turns_limit" in fields:
            updates.append("daily_turns_limit = ?")
            params.append(body.daily_turns_limit)
        if "daily_tokens_limit" in fields:
            updates.append("daily_tokens_limit = ?")
            params.append(body.daily_tokens_limit)
        if "admin_note" in fields and body.admin_note is not None:
            updates.append("admin_note = ?")
            params.append(body.admin_note.strip())
        if bump_token:
            updates.append("token_version = token_version + 1")

        if updates:
            params.append(user_id)
            conn.execute(f"UPDATE users SET {', '.join(updates)} WHERE id = ?", params)

        items, _ = _fetch_enriched_users(conn)
        updated = next((u for u in items if u["id"] == user_id), None)
    return {"ok": True, "user": updated}


@router.post("/{user_id}/force-logout")
def api_force_logout_user(
    user_id: str,
    _admin: dict[str, Any] = Depends(_require_will_admin),
) -> dict[str, Any]:
    with db_session() as conn:
        cur = conn.execute(
            "UPDATE users SET token_version = token_version + 1 WHERE id = ?", (user_id,)
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="用户不存在")
    return {"ok": True}


class ResetPasswordPayload(BaseModel):
    new_password: Optional[str] = Field(default=None, min_length=8, max_length=128)


@router.post("/{user_id}/reset-password")
def api_reset_user_password(
    user_id: str,
    body: ResetPasswordPayload = ResetPasswordPayload(),
    _admin: dict[str, Any] = Depends(_require_will_admin),
) -> dict[str, Any]:
    temp_pw = (body.new_password or "").strip() or "".join(
        secrets.choice(_PASS_ALPHABET) for _ in range(12)
    )
    with db_session() as conn:
        cur = conn.execute(
            "UPDATE users SET pass_hash = ?, token_version = token_version + 1 WHERE id = ?",
            (hash_password(temp_pw), user_id),
        )
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="用户不存在")
    return {"ok": True, "temp_password": temp_pw}


class NotifyUserPayload(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    body: str = Field(default="", max_length=320)
    level: str = Field(default="info", max_length=16)


@router.post("/{user_id}/notify")
def api_notify_user(
    user_id: str,
    body: NotifyUserPayload,
    _admin: dict[str, Any] = Depends(_require_will_admin),
) -> dict[str, Any]:
    lvl = body.level if body.level in _VALID_LEVELS else "info"
    with db_session() as conn:
        exists = conn.execute("SELECT id FROM users WHERE id = ?", (user_id,)).fetchone()
    if not exists:
        raise HTTPException(status_code=404, detail="用户不存在")
    push_banner_notification(
        user_id=user_id,
        title=body.title.strip(),
        body=body.body.strip(),
        level=lvl,
        source="admin",
    )
    return {"ok": True}


class BroadcastPayload(BaseModel):
    title: str = Field(min_length=1, max_length=80)
    body: str = Field(default="", max_length=360)
    level: str = Field(default="info", max_length=16)
    include_admins: bool = True


@router.post("/broadcast")
def api_broadcast_notice(
    body: BroadcastPayload,
    _admin: dict[str, Any] = Depends(_require_will_admin),
) -> dict[str, Any]:
    lvl = body.level if body.level in _VALID_LEVELS else "info"
    with db_session() as conn:
        rows = conn.execute(
            "SELECT id, role FROM users WHERE COALESCE(status, 'active') = 'active'"
        ).fetchall()
    targets = [r["id"] for r in rows if body.include_admins or r["role"] != "admin"]
    for uid in targets:
        push_banner_notification(
            user_id=uid,
            title=body.title.strip(),
            body=body.body.strip(),
            level=lvl,
            source="announcement",
        )
    return {"ok": True, "recipients_count": len(targets)}


class DeleteUserPayload(BaseModel):
    confirm_name: str = Field(min_length=1, max_length=60)


@router.delete("/{user_id}")
def api_delete_user(
    user_id: str,
    body: DeleteUserPayload,
    admin: dict[str, Any] = Depends(_require_will_admin),
) -> dict[str, Any]:
    if user_id == admin["id"]:
        raise HTTPException(status_code=400, detail="不能删除当前登录的管理员账号")
    with db_session() as conn:
        row = conn.execute(
            "SELECT id, display_name, role FROM users WHERE id = ?", (user_id,)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="用户不存在")
        if row["role"] == "admin":
            raise HTTPException(status_code=400, detail="不能直接删除管理员账号，请先取消其管理员身份")
        if body.confirm_name.strip() != row["display_name"]:
            raise HTTPException(status_code=400, detail="输入的昵称与目标用户不一致")
        conn.execute("DELETE FROM llm_usage_logs WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM email_verification_codes WHERE user_id = ?", (user_id,))
        conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
    return {"ok": True}
