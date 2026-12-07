#!/usr/bin/env python3
"""Official Donut MultiDB CLI for OpenClaw agents (stdlib-only, zero quota)."""
from __future__ import annotations

import argparse
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

DEFAULT_PORTAL_URL = os.environ.get("PORTAL_LOCAL_URL", "http://127.0.0.1:8081").rstrip("/")


def _infer_agent_id() -> str:
    env_id = (os.environ.get("OPENCLAW_AGENT_ID") or "").strip()
    if env_id:
        return env_id
    name = Path(__file__).resolve().parent.parent.name.lower()
    if name.startswith("workspace-"):
        return name.split("workspace-", 1)[1]
    if name.startswith("u_"):
        return name
    return "main"


def _load_gateway_token() -> str:
    env_tok = (os.environ.get("OPENCLAW_GATEWAY_TOKEN") or "").strip()
    if env_tok:
        return env_tok
    cfg = Path(os.environ.get("OPENCLAW_HOME", str(Path.home()))) / ".openclaw" / "openclaw.json"
    if cfg.is_file():
        try:
            tok = json.loads(cfg.read_text(encoding="utf-8")).get("gateway", {}).get("auth", {}).get("token", "")
            if tok:
                return str(tok).strip()
        except Exception:
            pass
    return ""


def _call(method: str, path: str, scope: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    token = _load_gateway_token()
    if not token:
        raise SystemExit("Missing OPENCLAW_GATEWAY_TOKEN")
    sep = "&" if "?" in path else "?"
    url = f"{DEFAULT_PORTAL_URL}{path}{sep}scope={urllib.parse.quote(scope)}"
    data = json.dumps(body, ensure_ascii=False).encode("utf-8") if body is not None else None
    headers = {
        "Authorization": f"Bearer {token}",
        "X-OpenClaw-Agent-Id": _infer_agent_id(),
        "Accept": "application/json",
    }
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise SystemExit(f"HTTP {exc.code}: {exc.read().decode('utf-8', errors='replace')}") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"Cannot reach Donut Portal at {url}: {exc}") from exc


def _q(seg: str) -> str:
    return urllib.parse.quote(seg, safe="")


def main() -> int:
    parser = argparse.ArgumentParser(description="Donut MultiDB CLI")
    parser.add_argument("--scope", default="private", choices=("private", "couple"))
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("digest", help="Compact schema & views digest")
    sub.add_parser("init-hq", help="Idempotently initialize HQ preset data sources")
    sub.add_parser("export", help="Export open JSON/CSV/Markdown snapshot")

    p_qv = sub.add_parser("query-view", help="Query a saved view")
    p_qv.add_argument("--view", required=True)
    p_qv.add_argument("--ds")
    p_qv.add_argument("--context-id")
    p_qv.add_argument("--limit", type=int, default=50)

    p_sql = sub.add_parser("sql", help="Run zero-quota read-only SQL over v_<slug> views")
    p_sql.add_argument("query")
    p_sql.add_argument("--params-json", default="[]")

    p_cr = sub.add_parser("create-record", help="Create a record")
    p_cr.add_argument("--ds", required=True)
    p_cr.add_argument("--title")
    p_cr.add_argument("--props-json", default="{}")
    p_cr.add_argument("--body-md")
    p_cr.add_argument("--template-id")
    p_cr.add_argument("--parent-id")

    p_ur = sub.add_parser("update-record", help="Update a record")
    p_ur.add_argument("--id", required=True)
    p_ur.add_argument("--title")
    p_ur.add_argument("--props-json")
    p_ur.add_argument("--body-md")
    p_ur.add_argument("--lifecycle")
    p_ur.add_argument("--expected-revision", type=int)

    p_bt = sub.add_parser("batch", help="Run atomic batch ops (supports --dry-run)")
    p_bt.add_argument("--file", required=True)
    p_bt.add_argument("--dry-run", action="store_true")

    p_rs = sub.add_parser("restore", help="Restore record to an earlier revision")
    p_rs.add_argument("--id", required=True)
    p_rs.add_argument("--revision", type=int, required=True)

    args = parser.parse_args()
    sc = args.scope

    if args.cmd == "digest":
        out = _call("GET", "/portal-api/agent/multidb/digest", sc)
    elif args.cmd == "init-hq":
        out = _call("POST", "/portal-api/agent/multidb/preset/hq", sc, {})
    elif args.cmd == "export":
        out = _call("POST", "/portal-api/agent/multidb/export", sc, {})
    elif args.cmd == "query-view":
        out = _call("POST", f"/portal-api/agent/multidb/views/{_q(args.view)}/query", sc, {
            "data_source": args.ds,
            "context_record_id": args.context_id,
            "limit": args.limit,
        })
    elif args.cmd == "sql":
        out = _call("POST", "/portal-api/agent/multidb/sql", sc, {
            "sql": args.query,
            "params": json.loads(args.params_json),
        })
    elif args.cmd == "create-record":
        out = _call("POST", f"/portal-api/agent/multidb/data-sources/{_q(args.ds)}/records", sc, {
            "title": args.title,
            "props": json.loads(args.props_json),
            "body_md": args.body_md,
            "template_id": args.template_id,
            "parent_record_id": args.parent_id,
        })
    elif args.cmd == "update-record":
        payload: dict[str, Any] = {}
        if args.title is not None:
            payload["title"] = args.title
        if args.props_json is not None:
            payload["props"] = json.loads(args.props_json)
        if args.body_md is not None:
            payload["body_md"] = args.body_md
        if args.lifecycle is not None:
            payload["lifecycle"] = args.lifecycle
        if args.expected_revision is not None:
            payload["expected_revision"] = args.expected_revision
        out = _call("PATCH", f"/portal-api/agent/multidb/records/{_q(args.id)}", sc, payload)
    elif args.cmd == "batch":
        ops = json.loads(Path(args.file).read_text(encoding="utf-8"))
        out = _call("POST", "/portal-api/agent/multidb/batch", sc, {"ops": ops, "dry_run": args.dry_run})
    elif args.cmd == "restore":
        out = _call("POST", f"/portal-api/agent/multidb/records/{_q(args.id)}/restore", sc, {"revision": args.revision})
    else:
        raise SystemExit(f"Unknown command: {args.cmd}")

    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
