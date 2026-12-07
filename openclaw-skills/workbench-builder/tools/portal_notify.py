#!/usr/bin/env python3
"""Official Donut Portal notification CLI for OpenClaw agents & scheduled jobs.

Two web notification channels (strictly scoped to the caller's own agent workspace):
  - banner : macOS-style right-side sliding popup (for short reminders & alerts)
  - chat   : Main Chat assistant bubble push (for daily/weekly reports & long summaries)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

DEFAULT_PORTAL_URL = os.environ.get("PORTAL_LOCAL_URL", "http://127.0.0.1:8081").rstrip("/")


def _infer_agent_id() -> str:
    env_id = (os.environ.get("OPENCLAW_AGENT_ID") or "").strip()
    if env_id:
        return env_id
    ws_root = Path(__file__).resolve().parent.parent
    name = ws_root.name.lower()
    if name.startswith("workspace-"):
        return name.split("workspace-", 1)[1]
    if name.startswith("u_"):
        return name
    return "main"


def _load_gateway_token() -> str:
    env_tok = (os.environ.get("OPENCLAW_GATEWAY_TOKEN") or "").strip()
    if env_tok:
        return env_tok
    oc_home = Path(os.environ.get("OPENCLAW_HOME", str(Path.home())))
    cfg = oc_home / ".openclaw" / "openclaw.json"
    if cfg.is_file():
        try:
            data = json.loads(cfg.read_text(encoding="utf-8"))
            tok = data.get("gateway", {}).get("auth", {}).get("token", "")
            if tok:
                return str(tok).strip()
        except Exception:
            pass
    return ""


def _post_json(path: str, payload: dict, *, portal_url: str, agent_id: str, token: str) -> dict:
    url = f"{portal_url}{path}"
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
            "X-OpenClaw-Agent-Id": agent_id,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:300]
        raise SystemExit(f"Portal notify HTTP {exc.code}: {detail}")
    except Exception as exc:
        raise SystemExit(f"Portal notify failed: {exc}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Send a Donut Portal web notification.")
    parser.add_argument("--portal-url", default=DEFAULT_PORTAL_URL)
    parser.add_argument("--agent-id", default=_infer_agent_id())
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_banner = sub.add_parser("banner", help="macOS-style side popup for concise alerts")
    p_banner.add_argument("--title", required=True)
    p_banner.add_argument("--body", default="")
    p_banner.add_argument("--level", choices=("info", "success", "warning"), default="info")
    p_banner.add_argument("--route", default="", help="Optional hash route e.g. #chat or #workbench/cron")
    p_banner.add_argument("--action-label", default="")
    p_banner.add_argument("--dedupe-key", default=None)

    p_chat = sub.add_parser("chat", help="Push a long-form assistant bubble into Main Chat")
    p_chat.add_argument("--title", default="")
    p_chat.add_argument("--content", default="", help="Markdown content (or pass --content-file / stdin)")
    p_chat.add_argument("--content-file", default="")
    p_chat.add_argument("--no-banner", action="store_true", help="Do not emit the companion side hint")
    p_chat.add_argument("--dedupe-key", default=None)

    args = parser.parse_args()
    token = _load_gateway_token()
    if not token:
        raise SystemExit("Missing OpenClaw Gateway token (OPENCLAW_GATEWAY_TOKEN or ~/.openclaw/openclaw.json)")

    if args.cmd == "banner":
        res = _post_json(
            "/portal-api/notify/banner",
            {
                "title": args.title,
                "body": args.body,
                "level": args.level,
                "source": "agent",
                "action_route": args.route,
                "action_label": args.action_label,
                "dedupe_key": args.dedupe_key,
            },
            portal_url=args.portal_url.rstrip("/"),
            agent_id=args.agent_id,
            token=token,
        )
    else:
        content = args.content
        if args.content_file:
            content = Path(args.content_file).read_text(encoding="utf-8")
        elif not content and not sys.stdin.isatty():
            content = sys.stdin.read()
        content = content.strip()
        if not content:
            raise SystemExit("Empty chat notification content")
        res = _post_json(
            "/portal-api/notify/chat",
            {
                "title": args.title,
                "content": content,
                "source": "agent",
                "also_banner": not args.no_banner,
                "dedupe_key": args.dedupe_key,
            },
            portal_url=args.portal_url.rstrip("/"),
            agent_id=args.agent_id,
            token=token,
        )

    print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
