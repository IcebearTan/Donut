"""Will email verification code service & pluggable mail delivery router.

Reuses `will_mailer.send_smtp_email` (botanical HTML + plain-text SMTP config via
`WILL_SMTP_*`) and also supports an HTTP mail-pool webhook (`PORTAL_MAIL_WEBHOOK_URL`)
or in-process custom mail sender hook (`set_mail_sender`) for zero-friction mail-pool swap.
"""
from __future__ import annotations

import hashlib
import hmac
import html
import json
import os
import secrets
import urllib.request
import uuid
from typing import Any, Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from .auth import get_optional_current_user, normalize_email, validate_email
from .config import SECRET_KEY
from .db import db_session, now_ms
from .edition import get_edition
from .rate_limit import SlidingWindowLimiter, extract_client_ip
from .will_mailer import _wrap_botanical_html, load_smtp_config, send_smtp_email

router = APIRouter(tags=["email-verification"])

VALID_PURPOSES = frozenset({"register", "change_email", "change_password"})
CODE_TTL_MS = 10 * 60 * 1000
RESEND_COOLDOWN_MS = 60 * 1000
MAX_VERIFY_ATTEMPTS = 5

email_code_ip_limiter = SlidingWindowLimiter(max_failures=15, window=600.0, lock=600.0)

MailSenderFn = Callable[[str, str, str], None]
_custom_mail_sender: Optional[MailSenderFn] = None

_PURPOSE_LABELS = {
    "register": ("注册账号", "完成 Will 账号注册"),
    "change_email": ("绑定 / 换绑邮箱", "确认你的新登录邮箱"),
    "change_password": ("修改登录密码", "验证身份并修改登录密码"),
}


def set_mail_sender(sender: Optional[MailSenderFn]) -> None:
    """Register an in-process custom mail sender (e.g. from a mail pool provider or tests)."""
    global _custom_mail_sender
    _custom_mail_sender = sender


def is_dev_echo_enabled() -> bool:
    return os.environ.get("PORTAL_MAIL_DEV_ECHO", "").strip().lower() in {"1", "true", "yes"}


def is_mail_service_configured() -> bool:
    if _custom_mail_sender is not None:
        return True
    if os.environ.get("PORTAL_MAIL_WEBHOOK_URL", "").strip():
        return True
    if load_smtp_config().configured:
        return True
    return is_dev_echo_enabled()


def _hash_code(email: str, purpose: str, code: str) -> str:
    msg = f"{normalize_email(email)}:{purpose}:{code.strip()}".encode("utf-8")
    return hmac.new(SECRET_KEY.encode("utf-8"), msg, hashlib.sha256).hexdigest()


def _build_verification_email(purpose: str, code: str) -> tuple[str, str, str]:
    brand = get_edition().brand_name
    title, action = _PURPOSE_LABELS.get(purpose, ("安全验证", "完成本次安全操作"))
    subject = f"【{brand}】{title}验证码：{code}"
    plain = (
        f"你好，\n\n"
        f"你正在{action}，本次邮箱验证码为：{code}\n"
        f"验证码 10 分钟内有效，请勿向他人泄露。\n\n"
        f"如非本人操作，请忽略此邮件。\n"
        f"—— {brand} 团队\n"
    )
    body_html = f"""
      <p style="margin:0 0 14px;">你好，</p>
      <p style="margin:0 0 18px;">你正在<strong>{html.escape(action)}</strong>，请在页面中输入下方 6 位验证码：</p>
      <div style="margin:20px 0;padding:20px 22px;background:#EAF2EC;border:1px solid #CFE3D5;border-radius:16px;text-align:center;">
        <div style="font-size:12px;color:#518266;font-weight:600;">邮箱安全验证码（10 分钟内有效）</div>
        <div style="margin-top:8px;font-size:30px;font-weight:700;letter-spacing:0.18em;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:#23302A;">{html.escape(code)}</div>
      </div>
      <p style="margin:0;font-size:13px;color:#56685E;">请勿将验证码透露给任何人。如非本人操作，忽略此邮件即可。</p>
    """
    html_body = _wrap_botanical_html(
        title=f"{title} · 邮箱验证",
        eyebrow=f"{brand} 安全验证",
        body_html=body_html,
        footer_note="此邮件由系统自动发送，请勿直接回复。",
    )
    return subject, plain, html_body


def _send_via_webhook(to_email: str, code: str, purpose: str) -> None:
    url = os.environ.get("PORTAL_MAIL_WEBHOOK_URL", "").strip()
    token = os.environ.get("PORTAL_MAIL_WEBHOOK_TOKEN", "").strip()
    subject, plain, html_body = _build_verification_email(purpose, code)
    payload = json.dumps(
        {
            "to": to_email,
            "subject": subject,
            "text": plain,
            "html": html_body,
            "code": code,
            "purpose": purpose,
            "brand": get_edition().brand_name,
        },
        ensure_ascii=False,
    ).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=payload, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=10) as resp:
        if resp.status >= 400:
            raise RuntimeError(f"Mail webhook returned HTTP {resp.status}")


def dispatch_verification_email(to_email: str, code: str, purpose: str) -> None:
    if _custom_mail_sender is not None:
        _custom_mail_sender(to_email, code, purpose)
        return
    if os.environ.get("PORTAL_MAIL_WEBHOOK_URL", "").strip():
        _send_via_webhook(to_email, code, purpose)
        return
    cfg = load_smtp_config()
    if cfg.configured:
        subject, plain, html_body = _build_verification_email(purpose, code)
        ok, status = send_smtp_email(
            to_email=to_email,
            subject=subject,
            plain_body=plain,
            html_body=html_body,
            cfg=cfg,
        )
        if not ok:
            raise HTTPException(status_code=502, detail=f"验证码邮件发送失败：{status}")
        return
    if is_dev_echo_enabled():
        return
    raise HTTPException(
        status_code=503,
        detail="邮箱发信服务正在接入中，暂无法发送验证码，请稍后再试",
    )


def issue_verification_code(
    email: str,
    purpose: str,
    *,
    user_id: Optional[str] = None,
    client_ip: str = "",
) -> dict[str, Any]:
    if purpose not in VALID_PURPOSES:
        raise HTTPException(status_code=400, detail="不支持的验证码类型")
    clean_email = validate_email(email)

    ip_key = f"ecode:{client_ip or 'local'}"
    if not email_code_ip_limiter.check_allowed(ip_key):
        raise email_code_ip_limiter.locked_error(ip_key)

    now = now_ms()
    code = f"{secrets.randbelow(1_000_000):06d}"
    code_id = f"ec_{uuid.uuid4().hex[:14]}"
    code_hash = _hash_code(clean_email, purpose, code)

    with db_session() as conn:
        recent = conn.execute(
            """
            SELECT created_at FROM email_verification_codes
            WHERE LOWER(email) = ? AND purpose = ?
            ORDER BY created_at DESC LIMIT 1
            """,
            (clean_email, purpose),
        ).fetchone()
        if recent and (now - int(recent["created_at"])) < RESEND_COOLDOWN_MS:
            wait_sec = max(1, int((RESEND_COOLDOWN_MS - (now - int(recent["created_at"])) + 999) // 1000))
            raise HTTPException(status_code=429, detail=f"发送过于频繁，请 {wait_sec} 秒后再试")

        conn.execute(
            """
            INSERT INTO email_verification_codes
                (id, email, purpose, user_id, code_hash, attempts, expires_at, used_at, created_at)
            VALUES (?, ?, ?, ?, ?, 0, ?, NULL, ?)
            """,
            (code_id, clean_email, purpose, user_id, code_hash, now + CODE_TTL_MS, now),
        )

    try:
        dispatch_verification_email(clean_email, code, purpose)
    except HTTPException:
        with db_session() as conn:
            conn.execute("DELETE FROM email_verification_codes WHERE id = ?", (code_id,))
        raise
    except Exception as exc:
        with db_session() as conn:
            conn.execute("DELETE FROM email_verification_codes WHERE id = ?", (code_id,))
        raise HTTPException(status_code=502, detail=f"验证码发送失败，请稍后重试（{type(exc).__name__}）")

    email_code_ip_limiter.record_failure(ip_key)
    res: dict[str, Any] = {
        "ok": True,
        "email": clean_email,
        "purpose": purpose,
        "cooldown_seconds": RESEND_COOLDOWN_MS // 1000,
        "expires_in_seconds": CODE_TTL_MS // 1000,
    }
    if is_dev_echo_enabled():
        res["dev_code"] = code
    return res


def verify_and_consume_code(
    email: str,
    purpose: str,
    code: str,
    *,
    user_id: Optional[str] = None,
) -> None:
    clean_email = validate_email(email)
    clean_code = (code or "").strip()
    if len(clean_code) != 6 or not clean_code.isdigit():
        raise HTTPException(status_code=400, detail="请输入 6 位邮箱验证码")

    now = now_ms()
    expected_hash = _hash_code(clean_email, purpose, clean_code)

    with db_session() as conn:
        if user_id:
            row = conn.execute(
                """
                SELECT * FROM email_verification_codes
                WHERE LOWER(email) = ? AND purpose = ? AND user_id = ?
                  AND used_at IS NULL
                ORDER BY created_at DESC LIMIT 1
                """,
                (clean_email, purpose, user_id),
            ).fetchone()
        else:
            row = conn.execute(
                """
                SELECT * FROM email_verification_codes
                WHERE LOWER(email) = ? AND purpose = ?
                  AND used_at IS NULL
                ORDER BY created_at DESC LIMIT 1
                """,
                (clean_email, purpose),
            ).fetchone()

        if not row or int(row["expires_at"]) < now:
            raise HTTPException(status_code=400, detail="验证码无效或已过期，请重新获取")
        if int(row["attempts"]) >= MAX_VERIFY_ATTEMPTS:
            raise HTTPException(status_code=400, detail="验证码错误次数过多，请重新获取")

        if not hmac.compare_digest(str(row["code_hash"]), expected_hash):
            conn.execute(
                "UPDATE email_verification_codes SET attempts = attempts + 1 WHERE id = ?",
                (row["id"],),
            )
            raise HTTPException(status_code=400, detail="验证码不正确，请核对后重试")

        conn.execute(
            """
            UPDATE email_verification_codes
            SET used_at = ?
            WHERE LOWER(email) = ? AND purpose = ? AND used_at IS NULL
            """,
            (now, clean_email, purpose),
        )


class SendEmailCodeRequest(BaseModel):
    purpose: str = Field(min_length=4, max_length=32)
    email: str = Field(default="", max_length=120)


@router.get("/portal-api/auth/email-code/status")
def email_code_status() -> dict[str, Any]:
    if not get_edition().allow_register:
        raise HTTPException(status_code=404, detail="Email verification is not enabled")
    return {
        "configured": is_mail_service_configured(),
        "cooldown_seconds": RESEND_COOLDOWN_MS // 1000,
    }


@router.post("/portal-api/auth/email-code/send")
def send_email_code(
    body: SendEmailCodeRequest,
    request: Request,
    user: Optional[dict[str, Any]] = Depends(get_optional_current_user),
) -> dict[str, Any]:
    if not get_edition().allow_register:
        raise HTTPException(status_code=404, detail="Email verification is not enabled")

    purpose = body.purpose.strip().lower()
    if purpose not in VALID_PURPOSES:
        raise HTTPException(status_code=400, detail="不支持的验证码类型")

    client_ip = extract_client_ip(request)

    if purpose == "register":
        target_email = validate_email(body.email)
        with db_session() as conn:
            exists = conn.execute(
                "SELECT id FROM users WHERE LOWER(email) = ?",
                (target_email,),
            ).fetchone()
            if exists:
                raise HTTPException(status_code=409, detail="该邮箱已被注册，请直接登录")
        return issue_verification_code(target_email, purpose, client_ip=client_ip)

    if not user:
        raise HTTPException(status_code=401, detail="请先登录后再操作")

    if purpose == "change_email":
        target_email = validate_email(body.email)
        current_email = normalize_email(user.get("email"))
        if current_email and target_email == current_email:
            raise HTTPException(status_code=400, detail="新邮箱不能与当前已绑定邮箱相同")
        with db_session() as conn:
            conflict = conn.execute(
                "SELECT id FROM users WHERE LOWER(email) = ? AND id != ?",
                (target_email, user["id"]),
            ).fetchone()
            if conflict:
                raise HTTPException(status_code=409, detail="该邮箱已被其他账号绑定")
        return issue_verification_code(
            target_email, purpose, user_id=user["id"], client_ip=client_ip
        )

    # purpose == "change_password"
    bound_email = normalize_email(user.get("email"))
    if not bound_email:
        raise HTTPException(status_code=400, detail="请先绑定登录邮箱后再修改密码")
    return issue_verification_code(
        bound_email, purpose, user_id=user["id"], client_ip=client_ip
    )
