"""Will botanical HTML + plain-text SMTP mailer for beta application notifications.

Zero external dependencies (uses Python stdlib `smtplib` + `email.message.EmailMessage`).
Configured via `/opt/will/backend/.env`:
  WILL_SMTP_HOST, WILL_SMTP_PORT (default 465), WILL_SMTP_USER, WILL_SMTP_PASS,
  WILL_SMTP_FROM_EMAIL (defaults to WILL_SMTP_USER), WILL_SMTP_FROM_NAME (default "Will 团队"),
  WILL_SMTP_TLS ("ssl" | "starttls" | "none", auto-inferred from port if unset),
  WILL_PUBLIC_WEB_URL (default "https://ameii-will.top:18760"),
  WILL_OFFICIAL_SITE_URL (default "https://ameii-will.top:18760/official/").
"""
from __future__ import annotations

import html
import os
import smtplib
import ssl
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr


@dataclass(frozen=True)
class SmtpConfig:
    host: str
    port: int
    user: str
    password: str
    from_email: str
    from_name: str
    tls_mode: str  # "ssl" | "starttls" | "none"
    web_url: str
    site_url: str

    @property
    def configured(self) -> bool:
        return bool(self.host and self.from_email and (not self.user or self.password))


def load_smtp_config() -> SmtpConfig:
    host = (os.environ.get("WILL_SMTP_HOST") or os.environ.get("SMTP_HOST") or "").strip()
    port_raw = (os.environ.get("WILL_SMTP_PORT") or os.environ.get("SMTP_PORT") or "465").strip()
    try:
        port = max(1, min(65535, int(port_raw)))
    except ValueError:
        port = 465
    user = (os.environ.get("WILL_SMTP_USER") or os.environ.get("SMTP_USER") or "").strip()
    password = (os.environ.get("WILL_SMTP_PASS") or os.environ.get("SMTP_PASS") or "").strip()
    from_email = (
        os.environ.get("WILL_SMTP_FROM_EMAIL")
        or os.environ.get("SMTP_FROM_EMAIL")
        or user
    ).strip()
    from_name = (
        os.environ.get("WILL_SMTP_FROM_NAME")
        or os.environ.get("SMTP_FROM_NAME")
        or "Will 团队"
    ).strip()
    tls_raw = (os.environ.get("WILL_SMTP_TLS") or os.environ.get("SMTP_TLS") or "").strip().lower()
    if tls_raw in {"ssl", "starttls", "none"}:
        tls_mode = tls_raw
    else:
        tls_mode = "ssl" if port == 465 else "starttls"
    web_url = (
        os.environ.get("WILL_PUBLIC_WEB_URL") or "https://ameii-will.top:18760"
    ).strip().rstrip("/")
    site_url = (
        os.environ.get("WILL_OFFICIAL_SITE_URL") or f"{web_url}/official/"
    ).strip()
    return SmtpConfig(
        host=host,
        port=port,
        user=user,
        password=password,
        from_email=from_email,
        from_name=from_name,
        tls_mode=tls_mode,
        web_url=web_url,
        site_url=site_url,
    )


def smtp_public_status() -> dict[str, object]:
    cfg = load_smtp_config()
    return {
        "configured": cfg.configured,
        "host": cfg.host,
        "port": cfg.port,
        "from_email": cfg.from_email,
        "tls_mode": cfg.tls_mode,
    }


def _wrap_botanical_html(title: str, eyebrow: str, body_html: str, footer_note: str) -> str:
    return f"""<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8" /><title>{html.escape(title)}</title></head>
<body style="margin:0;padding:28px 16px;background:#F4F7F2;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Segoe UI','Microsoft YaHei',sans-serif;color:#23302A;">
  <table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="max-width:560px;margin:0 auto;background:#FFFFFF;border:1px solid #E3EAE3;border-radius:20px;overflow:hidden;">
    <tr>
      <td style="padding:28px 32px 20px;background:#FBFCF9;border-bottom:1px solid #E3EAE3;">
        <div style="display:inline-block;padding:4px 10px;border-radius:999px;background:#EAF2EC;color:#518266;font-size:12px;font-weight:600;letter-spacing:0.02em;">{html.escape(eyebrow)}</div>
        <h1 style="margin:14px 0 0;font-size:22px;line-height:1.35;color:#23302A;font-weight:600;">{html.escape(title)}</h1>
      </td>
    </tr>
    <tr>
      <td style="padding:26px 32px;font-size:14.5px;line-height:1.75;color:#3E4F46;">
        {body_html}
      </td>
    </tr>
    <tr>
      <td style="padding:18px 32px 24px;background:#FBFCF9;border-top:1px solid #E3EAE3;font-size:12px;line-height:1.6;color:#829389;">
        <div>{html.escape(footer_note)}</div>
        <div style="margin-top:6px;">Will · 你的个人 AI 学习与项目工作台（校内私有部署）</div>
      </td>
    </tr>
  </table>
</body>
</html>"""


def build_apply_greeting_email(
    *,
    name: str,
    receipt_code: str,
    platform_pref: str,
    cfg: SmtpConfig,
) -> tuple[str, str, str]:
    safe_name = html.escape(name)
    safe_code = html.escape(receipt_code)
    platform_map = {
        "web": "Web / PWA",
        "android": "Android 原生客户端",
        "ios": "iOS Safari 轻应用",
        "desktop": "Windows / macOS 桌面端预约",
    }
    plat_label = platform_map.get(platform_pref, "Web / PWA")
    subject = f"已收到你的 Will 内测申请 · 回执码 {receipt_code}"

    plain = (
        f"你好 {name}，\n\n"
        f"感谢你申请体验 Will（你的个人 AI 学习与项目工作台）！我们已收到你的内测资格申请，管理员会尽快完成审阅。\n\n"
        f"申请回执码：{receipt_code}\n"
        f"设备偏好：{plat_label}\n\n"
        f"你可以随时访问 Will 官网（{cfg.site_url}），点击「申请内测 → 查询进度」，输入你的邮箱与上方回执码查看审核进展。\n"
        f"审核通过后，我们会再次发送邮件送上专属内测邀请码与快速上手指引。\n\n"
        f"祝学习科研顺利，回到自己的节奏。\n"
        f"—— Will 团队\n"
    )

    body_html = f"""
      <p style="margin:0 0 14px;">你好 <strong>{safe_name}</strong>，</p>
      <p style="margin:0 0 18px;">感谢你申请体验 <strong>Will</strong>！我们已经收到你的内测资格申请，管理员将在审阅后通过邮件向你发送内测邀请码。</p>
      <div style="margin:20px 0;padding:18px 20px;background:#F4F7F2;border:1px solid #E3EAE3;border-radius:14px;">
        <div style="font-size:12px;color:#829389;">你的专属申请回执码</div>
        <div style="margin-top:6px;font-size:22px;font-weight:700;letter-spacing:0.08em;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:#23302A;">{safe_code}</div>
        <div style="margin-top:8px;font-size:12.5px;color:#56685E;">设备偏好：{html.escape(plat_label)}</div>
      </div>
      <p style="margin:0 0 20px;">你可以随时前往 Will 官网，点击「查询进度」并输入邮箱与上方回执码，实时查看审核状态。</p>
      <a href="{html.escape(cfg.site_url)}" style="display:inline-block;padding:11px 22px;background:#518266;color:#FFFFFF;text-decoration:none;border-radius:12px;font-size:14px;font-weight:600;">前往 Will 官网查看进度</a>
    """
    html_body = _wrap_botanical_html(
        title="已收到你的内测资格申请",
        eyebrow="Will 内测计划 · 申请确认",
        body_html=body_html,
        footer_note="此邮件由 Will 系统自动发送，若非本人申请请忽略即可。",
    )
    return subject, plain, html_body


def build_approval_email(
    *,
    name: str,
    receipt_code: str,
    invite_code: str,
    admin_note: str,
    cfg: SmtpConfig,
) -> tuple[str, str, str]:
    safe_name = html.escape(name)
    safe_code = html.escape(receipt_code)
    clean_invite = invite_code.strip() or "请联系管理员获取"
    safe_invite = html.escape(clean_invite)
    note_block_plain = f"\n管理员备注：{admin_note.strip()}\n" if admin_note.strip() else ""
    note_block_html = (
        f'<div style="margin:16px 0;padding:12px 16px;background:#FBFCF9;border-left:3px solid #518266;border-radius:8px;font-size:13.5px;color:#56685E;">'
        f'<strong>管理员备注：</strong>{html.escape(admin_note.strip())}</div>'
        if admin_note.strip()
        else ""
    )

    subject = "欢迎加入 Will 内测 · 你的专属邀请码已送达"
    plain = (
        f"你好 {name}，\n\n"
        f"好消息！你的 Will 内测资格申请（回执码 {receipt_code}）已通过审核，欢迎加入 Will 校园内测！\n"
        f"{note_block_plain}\n"
        f"内测邀请码：{clean_invite}\n"
        f"Web 工作台地址：{cfg.web_url}\n"
        f"官网与客户端下载：{cfg.site_url}\n\n"
        f"3 步开启你的专属空间：\n"
        f"1. 在校园网或校园 VPN 环境下打开 {cfg.web_url}，切换到「邀请码注册」；\n"
        f"2. 输入用户名、邮箱、8 位以上密码及上方邀请码，系统将自动为你创建独立隔离的个人空间与 AI 助手；\n"
        f"3. 如需手机端体验，可在官网下载中心直接安装 Android 正式版 APK，或在 iOS / 电脑浏览器添加为 PWA 应用。\n\n"
        f"愿 Will 陪你把思考、计划与专注收进自己的节奏。\n"
        f"—— Will 团队\n"
    )

    body_html = f"""
      <p style="margin:0 0 14px;">你好 <strong>{safe_name}</strong>，</p>
      <p style="margin:0 0 16px;">好消息！你的 Will 内测资格申请（回执码 <code style="background:#F1F5F0;padding:2px 6px;border-radius:6px;">{safe_code}</code>）已经<strong>审核通过</strong>，欢迎成为 Will 校园内测伙伴！</p>
      {note_block_html}
      <div style="margin:20px 0;padding:20px 22px;background:#EAF2EC;border:1px solid #CFE3D5;border-radius:16px;">
        <div style="font-size:12px;color:#518266;font-weight:600;">你的内测注册邀请码</div>
        <div style="margin-top:6px;font-size:24px;font-weight:700;letter-spacing:0.08em;font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;color:#23302A;">{safe_invite}</div>
      </div>
      <div style="margin:0 0 22px;padding:16px 18px;background:#F4F7F2;border-radius:14px;font-size:13.5px;color:#56685E;">
        <div style="font-weight:600;color:#23302A;margin-bottom:8px;">3 步开启你的专属空间：</div>
        <div>1. 在校园网或 VPN 下打开 Will 工作台，切换至「邀请码注册」；</div>
        <div>2. 填写昵称、邮箱、密码及上方邀请码，自动开通个人独立智能体与文件仓；</div>
        <div>3. 可前往官网下载 Android 正式版 APK，或按指引一键安装桌面 / iOS PWA。</div>
      </div>
      <div>
        <a href="{html.escape(cfg.web_url)}" style="display:inline-block;padding:11px 22px;background:#518266;color:#FFFFFF;text-decoration:none;border-radius:12px;font-size:14px;font-weight:600;margin-right:10px;">立即进入工作台注册</a>
        <a href="{html.escape(cfg.site_url)}" style="display:inline-block;padding:10px 18px;background:#FFFFFF;color:#23302A;border:1px solid #CBD7CC;text-decoration:none;border-radius:12px;font-size:14px;font-weight:500;">下载客户端</a>
      </div>
    """
    html_body = _wrap_botanical_html(
        title="欢迎加入 Will 校园内测",
        eyebrow="Will 内测资格 · 审核通过",
        body_html=body_html,
        footer_note="请妥善保管你的邀请码，勿公开转发到外部社交平台。",
    )
    return subject, plain, html_body


def send_smtp_email(
    *,
    to_email: str,
    subject: str,
    plain_body: str,
    html_body: str,
    cfg: SmtpConfig | None = None,
    timeout: float = 12.0,
) -> tuple[bool, str]:
    """Send one email synchronously. Returns `(ok, status_or_error)` without raising."""
    conf = cfg or load_smtp_config()
    if not conf.configured:
        return False, "skipped: SMTP 未配置"

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = formataddr((conf.from_name, conf.from_email))
    msg["To"] = to_email
    msg.set_content(plain_body, subtype="plain", charset="utf-8")
    msg.add_alternative(html_body, subtype="html", charset="utf-8")

    try:
        if conf.tls_mode == "ssl":
            ctx = ssl.create_default_context()
            with smtplib.SMTP_SSL(conf.host, conf.port, timeout=timeout, context=ctx) as server:
                if conf.user:
                    server.login(conf.user, conf.password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(conf.host, conf.port, timeout=timeout) as server:
                server.ehlo()
                if conf.tls_mode == "starttls":
                    ctx = ssl.create_default_context()
                    server.starttls(context=ctx)
                    server.ehlo()
                if conf.user:
                    server.login(conf.user, conf.password)
                server.send_message(msg)
        return True, "sent"
    except Exception as exc:
        return False, f"failed: {type(exc).__name__}: {str(exc)[:180]}"
