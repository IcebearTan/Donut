"""Per-user LLM usage telemetry and daily soft quota guard (active in `will` edition)."""

from __future__ import annotations

import datetime
import os
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from .auth import get_current_user, touch_user_last_active
from .db import db_session, now_ms
from .edition import get_edition

router = APIRouter(prefix="/portal-api/admin", tags=["admin"])

TZ_CN = datetime.timezone(datetime.timedelta(hours=8))


def _limit_int(key: str, default: int) -> int:
    raw = os.environ.get(key, "").strip()
    if not raw:
        return default
    try:
        return max(0, int(raw))
    except ValueError:
        return default


def global_daily_limits() -> tuple[int, int]:
    return (
        _limit_int("WILL_DAILY_TURNS_LIMIT", 120),
        _limit_int("WILL_DAILY_TOKENS_LIMIT", 300_000),
    )


def resolve_effective_limits(
    override_turns: int | None,
    override_tokens: int | None,
    role: str = "user",
) -> tuple[int, int]:
    """Return effective (turns_limit, tokens_limit); 0 means unlimited."""
    if role == "admin":
        return (0, 0)
    g_turns, g_tokens = global_daily_limits()
    eff_turns = g_turns if override_turns is None else (0 if override_turns < 0 else override_turns)
    eff_tokens = g_tokens if override_tokens is None else (0 if override_tokens < 0 else override_tokens)
    return (eff_turns, eff_tokens)


def _today_start_ms() -> int:
    now = datetime.datetime.now(TZ_CN)
    start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    return int(start.timestamp() * 1000)


def check_daily_quota(user: dict[str, Any]) -> str | None:
    """Return a gentle Chinese notice if a non-admin user hit today's soft cap."""
    if not get_edition().enable_daily_quota:
        return None
    if user.get("role") == "admin":
        return None

    since = _today_start_ms()
    with db_session() as conn:
        u_row = conn.execute(
            "SELECT daily_turns_limit, daily_tokens_limit FROM users WHERE id = ?",
            (user["id"],),
        ).fetchone()
        override_turns = u_row["daily_turns_limit"] if u_row else None
        override_tokens = u_row["daily_tokens_limit"] if u_row else None
        turns_limit, tokens_limit = resolve_effective_limits(
            override_turns, override_tokens, str(user.get("role") or "user")
        )
        if turns_limit <= 0 and tokens_limit <= 0:
            return None
        row = conn.execute(
            """
            SELECT COUNT(*) AS turns, COALESCE(SUM(total_tokens), 0) AS tokens
            FROM llm_usage_logs
            WHERE user_id = ? AND status = 'ok' AND created_at >= ?
            """,
            (user["id"], since),
        ).fetchone()
    turns = int(row["turns"] or 0) if row else 0
    tokens = int(row["tokens"] or 0) if row else 0
    if turns_limit > 0 and turns >= turns_limit:
        return f"今天的对话次数已达到内测每日上限（{turns_limit} 轮），明天零点会自动刷新，先休息一下吧。"
    if tokens_limit > 0 and tokens >= tokens_limit:
        return "今天的对话额度已达到内测每日上限，明天零点会自动恢复。"
    return None


def record_usage(
    *,
    user_id: str | None,
    usage: dict[str, Any] | None = None,
    latency_ms: int = 0,
    status: str = "ok",
    source: str = "openclaw",
) -> None:
    """Persist one turn usage record; never raises to disrupt chat streaming."""
    if not user_id:
        return
    u = usage or {}
    prompt_t = max(0, int(u.get("input_tokens") or u.get("prompt_tokens") or 0))
    comp_t = max(0, int(u.get("output_tokens") or u.get("completion_tokens") or 0))
    total_t = max(prompt_t + comp_t, int(u.get("total_tokens") or 0))
    try:
        with db_session() as conn:
            conn.execute(
                """
                INSERT INTO llm_usage_logs (
                    user_id, source, prompt_tokens, completion_tokens,
                    total_tokens, latency_ms, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    user_id,
                    source[:32],
                    prompt_t,
                    comp_t,
                    total_t,
                    max(0, int(latency_ms)),
                    status[:16],
                    now_ms(),
                ),
            )
        touch_user_last_active(user_id)
    except Exception:
        pass


@router.get("/usage")
def api_admin_usage(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    if user.get("role") != "admin":
        raise HTTPException(status_code=403, detail="仅管理员可查看额度统计")
    since = _today_start_ms()
    with db_session() as conn:
        rows = conn.execute(
            """
            SELECT u.id, u.display_name, u.role,
                   COUNT(l.id) AS today_turns,
                   COALESCE(SUM(l.total_tokens), 0) AS today_tokens
            FROM users u
            LEFT JOIN llm_usage_logs l
              ON l.user_id = u.id AND l.status = 'ok' AND l.created_at >= ?
            GROUP BY u.id
            ORDER BY today_tokens DESC, today_turns DESC
            """,
            (since,),
        ).fetchall()
    return {
        "edition": get_edition().id,
        "daily_turns_limit": _limit_int("WILL_DAILY_TURNS_LIMIT", 120),
        "daily_tokens_limit": _limit_int("WILL_DAILY_TOKENS_LIMIT", 300_000),
        "users": [dict(r) for r in rows],
    }
