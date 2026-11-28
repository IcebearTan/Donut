#!/usr/bin/env python3
"""Official Donut Source Fetcher CLI for OpenClaw agents & scheduled diff monitors.

Stdlib-only. Calls Donut Portal's loopback `/portal-api/agent/sources/*` endpoints
so SSRF protection, two-user isolation, and `seen.db` dedup watermarks stay unified.

Subcommands:
  - list      : list current user's subscribed external sources and seen counts
  - upsert    : create or update an arXiv or RSS/Atom source
  - delete    : delete a source and its seen watermark
  - fetch     : 0-token fetch (default: only_new=true, dry_run=true)
  - mark-seen : advance seen.db watermark after items are safely consumed
"""
from __future__ import annotations

import argparse
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_PORTAL_URL = os.environ.get("PORTAL_LOCAL_URL", "http://127.0.0.1:8081").rstrip("/")


def _workspace_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _infer_agent_id() -> str:
    env_id = (os.environ.get("OPENCLAW_AGENT_ID") or "").strip()
    if env_id:
        return env_id
    name = _workspace_root().name.lower()
    if name.startswith("workspace-"):
        return name.split("workspace-", 1)[1]
    return "main"


def _load_gateway_token() -> str:
    env_tok = (os.environ.get("OPENCLAW_GATEWAY_TOKEN") or "").strip()
    if env_tok:
        return env_tok
    oc_home = Path(os.environ.get("OPENCLAW_HOME", str(Path.home())))
    cfg = oc_home / ".openclaw" / "openclaw.json"
    if cfg.is_file():
        try:
            tok = json.loads(cfg.read_text(encoding="utf-8")).get("gateway", {}).get("auth", {}).get("token", "")
            if tok:
                return str(tok).strip()
        except Exception:
            pass
    return ""


def _call_portal(
    method: str,
    path: str,
    payload: dict[str, Any] | None = None,
    *,
    portal_url: str,
    agent_id: str,
) -> dict[str, Any]:
    token = _load_gateway_token()
    if not token:
        raise SystemExit("Missing OpenClaw Gateway token (OPENCLAW_GATEWAY_TOKEN or ~/.openclaw/openclaw.json)")
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        f"{portal_url}{path}",
        data=data,
        method=method,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {token}",
            "X-OpenClaw-Agent-Id": agent_id,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=25) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:400]
        raise SystemExit(f"Portal API HTTP {exc.code}: {detail}")
    except Exception as exc:
        raise SystemExit(f"Portal API call failed: {exc}")


def _split_csv(raw: str) -> list[str]:
    return [x.strip() for x in re.split(r"[,，]+", raw or "") if x.strip()]


def main() -> None:
    parser = argparse.ArgumentParser(description="Donut Source Fetcher Official Agent CLI")
    parser.add_argument("--portal-url", default=DEFAULT_PORTAL_URL)
    parser.add_argument("--agent-id", default=_infer_agent_id())
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list")

    p_up = sub.add_parser("upsert")
    p_up.add_argument("--id", default=None)
    p_up.add_argument("--name", required=True)
    p_up.add_argument("--adapter", choices=("arxiv", "rss"), required=True)
    p_up.add_argument("--categories", default="", help="arXiv categories, comma-separated (e.g. cs.AI,cs.CL)")
    p_up.add_argument("--keywords", default="", help="arXiv keywords, comma-separated")
    p_up.add_argument("--raw-query", default="", help="Optional raw arXiv search_query")
    p_up.add_argument("--url", default="", help="RSS/Atom feed URL (http/https public URL)")
    p_up.add_argument("--max-items", type=int, default=8)
    p_up.add_argument("--enabled", choices=("true", "false"), default="true")

    p_del = sub.add_parser("delete")
    p_del.add_argument("--id", required=True)

    p_fetch = sub.add_parser("fetch")
    p_fetch.add_argument("--ids", default="", help="Comma-separated source IDs (omit for all enabled)")
    p_fetch.add_argument("--all", action="store_true", help="Include already-seen items (only_new=false)")
    p_fetch.add_argument("--mark-seen", action="store_true", help="Advance seen.db watermark immediately")
    p_fetch.add_argument("--limit", type=int, default=None)

    p_mark = sub.add_parser("mark-seen")
    p_mark.add_argument("--source", required=True)
    p_mark.add_argument("--fingerprints", default="", help="Comma-separated item fingerprints")
    p_mark.add_argument("--items-file", default="", help="Optional JSON file containing normalized items")

    args = parser.parse_args()
    portal_url = args.portal_url.rstrip("/")
    agent_id = args.agent_id

    if args.cmd == "list":
        res = _call_portal("GET", "/portal-api/agent/sources", portal_url=portal_url, agent_id=agent_id)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return

    if args.cmd == "delete":
        res = _call_portal("DELETE", f"/portal-api/agent/sources/{args.id}", portal_url=portal_url, agent_id=agent_id)
        print(json.dumps(res, ensure_ascii=False))
        return

    if args.cmd == "upsert":
        config: dict[str, Any]
        if args.adapter == "arxiv":
            config = {
                "categories": _split_csv(args.categories),
                "keywords": _split_csv(args.keywords),
                "max_results": max(10, min(30, args.max_items * 2)),
            }
            if args.raw_query.strip():
                config["raw_query"] = args.raw_query.strip()
        else:
            config = {"url": args.url.strip()}
        payload: dict[str, Any] = {
            "name": args.name.strip(),
            "adapter": args.adapter,
            "enabled": args.enabled == "true",
            "config": config,
            "max_items_per_fetch": max(1, min(20, args.max_items)),
        }
        if args.id:
            payload["id"] = args.id.strip()
        res = _call_portal("POST", "/portal-api/agent/sources", payload, portal_url=portal_url, agent_id=agent_id)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return

    if args.cmd == "fetch":
        source_ids = _split_csv(args.ids) if args.ids else None
        payload = {
            "source_ids": source_ids,
            "only_new": not args.all,
            "dry_run": not args.mark_seen,
        }
        if args.limit is not None:
            payload["limit_per_source"] = max(1, min(20, args.limit))
        res = _call_portal("POST", "/portal-api/agent/sources/fetch", payload, portal_url=portal_url, agent_id=agent_id)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return

    if args.cmd == "mark-seen":
        fps = _split_csv(args.fingerprints)
        items: list[dict[str, Any]] = []
        if args.items_file:
            raw = json.loads(Path(args.items_file).read_text(encoding="utf-8"))
            if isinstance(raw, list):
                items = [x for x in raw if isinstance(x, dict)]
            elif isinstance(raw, dict) and isinstance(raw.get("items"), list):
                items = [x for x in raw["items"] if isinstance(x, dict)]
        payload = {"source_id": args.source, "fingerprints": fps, "items": items}
        res = _call_portal("POST", "/portal-api/agent/sources/mark-seen", payload, portal_url=portal_url, agent_id=agent_id)
        print(json.dumps(res, ensure_ascii=False))


if __name__ == "__main__":
    main()
