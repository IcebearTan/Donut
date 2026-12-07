#!/usr/bin/env python3
"""
Donut Workbench Focus Sync CLI
Default mode calls Donut Portal's loopback `/portal-api/agent/focus/*` API so
all focus mutations pass through the unified Domain Service & `plugin_bus`
(automatically syncing with linked MultiDB `tasks` via `source_record_id`).

Pass `--vault-dir` only for offline local-file fallback / unit tests.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Any

DEFAULT_PORTAL_URL = os.environ.get("PORTAL_LOCAL_URL", "http://127.0.0.1:8081").rstrip("/")
VALID_URGENCIES = {"must", "soon", "plan"}
VALID_COLORS = {"slate", "blue", "emerald", "amber", "rose", "violet"}
VALID_SOURCE_KINDS = {"", "manual", "multidb_task"}


def now_ms() -> int:
    return int(time.time() * 1000)


def _workspace_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _infer_agent_id() -> str:
    env_id = (os.environ.get("OPENCLAW_AGENT_ID") or "").strip()
    if env_id:
        return env_id
    name = _workspace_root().name.lower()
    if name.startswith("workspace-"):
        return name.split("workspace-", 1)[1]
    if name.startswith("u_"):
        return name
    return "main"


def _resolve_local_vault(vault_dir: str | None) -> Path | None:
    if vault_dir:
        return Path(vault_dir).expanduser().resolve()
    script_vault = _workspace_root() / "vault"
    if script_vault.exists():
        return script_vault
    cwd_vault = Path.cwd() / "vault"
    if cwd_vault.exists():
        return cwd_vault
    return None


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


def _call_portal(method: str, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    token = _load_gateway_token()
    if not token:
        raise SystemExit("Missing OPENCLAW_GATEWAY_TOKEN (and not found in ~/.openclaw/openclaw.json)")
    url = f"{DEFAULT_PORTAL_URL}{path}"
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
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise SystemExit(f"HTTP {exc.code}: {detail}") from exc
    except urllib.error.URLError as exc:
        raise SystemExit(f"Cannot reach Donut Portal at {url}: {exc}") from exc


def _q(segment: str) -> str:
    return urllib.parse.quote(segment, safe="")


def sanitize_url(raw: Any) -> str:
    val = str(raw or "").strip()
    return val[:500] if val.lower().startswith(("https://", "http://", "/")) else ""


def normalize_item(raw: dict[str, Any], ts: int) -> dict[str, Any]:
    title = str(raw.get("title") or "").strip()
    if not title:
        raise ValueError("Item title is required")
    urgency = str(raw.get("urgency") or "plan").strip().lower()
    if urgency not in VALID_URGENCIES:
        urgency = "plan"
    tag_color = str(raw.get("tag_color") or "slate").strip().lower()
    if tag_color not in VALID_COLORS:
        tag_color = "slate"
    src_id = str(raw.get("source_record_id") or "").strip()[:64]
    src_kind = str(raw.get("source_kind") or "").strip().lower()
    if src_kind not in VALID_SOURCE_KINDS:
        src_kind = "multidb_task" if src_id else ""
    elif src_id and not src_kind:
        src_kind = "multidb_task"
    return {
        "id": (str(raw.get("id") or "").strip() or f"fc_{uuid.uuid4().hex[:10]}")[:64],
        "title": title[:200],
        "urgency": urgency,
        "tag": str(raw.get("tag") or "").strip()[:32],
        "tag_color": tag_color,
        "countdown": str(raw.get("countdown") or "").strip()[:48],
        "progress": str(raw.get("progress") or "").strip()[:200],
        "source_url": sanitize_url(raw.get("source_url")),
        "source_kind": src_kind,
        "source_record_id": src_id,
        "done": bool(raw.get("done", False)),
        "created_at": int(raw.get("created_at") or ts),
        "updated_at": int(raw.get("updated_at") or ts),
    }


def _read_replace_payload(args: argparse.Namespace) -> tuple[list[dict[str, Any]], list[dict[str, Any]] | None]:
    if args.file:
        raw_text = Path(args.file).read_text(encoding="utf-8")
    elif args.json:
        raw_text = args.json
    else:
        raw_text = sys.stdin.read()
    payload = json.loads(raw_text)
    if isinstance(payload, list):
        return [x for x in payload if isinstance(x, dict)], None
    if isinstance(payload, dict):
        items = [x for x in (payload.get("items") or []) if isinstance(x, dict)]
        links = payload.get("external_links")
        return items, links if isinstance(links, list) else None
    raise SystemExit("Invalid JSON payload for replace")


def _run_api_mode(args: argparse.Namespace) -> int:
    if args.cmd == "list":
        out = _call_portal("GET", "/portal-api/agent/focus")
    elif args.cmd == "replace":
        items, links = _read_replace_payload(args)
        body: dict[str, Any] = {"items": items, "keep_done": bool(args.keep_done)}
        if links is not None:
            body["external_links"] = links
        out = _call_portal("PUT", "/portal-api/agent/focus", body)
    elif args.cmd == "add":
        body = {
            "title": args.title,
            "urgency": args.urgency,
            "tag": args.tag,
            "tag_color": args.tag_color,
            "countdown": args.countdown,
            "progress": args.progress,
            "source_url": args.source_url,
            "source_kind": args.source_kind,
            "source_record_id": args.source_record_id,
        }
        out = _call_portal("POST", "/portal-api/agent/focus/items", body)
    elif args.cmd == "update":
        patch: dict[str, Any] = {}
        for key in (
            "title", "urgency", "tag", "tag_color", "countdown",
            "progress", "source_url", "source_kind", "source_record_id",
        ):
            val = getattr(args, key)
            if val is not None:
                patch[key] = val
        if args.done is not None:
            patch["done"] = args.done == "true"
        out = _call_portal("PATCH", f"/portal-api/agent/focus/items/{_q(args.id)}", patch)
    elif args.cmd == "done":
        out = _call_portal(
            "PATCH",
            f"/portal-api/agent/focus/items/{_q(args.id)}",
            {"done": not args.undo},
        )
    elif args.cmd == "delete":
        out = _call_portal("DELETE", f"/portal-api/agent/focus/items/{_q(args.id)}")
    elif args.cmd == "clear-done":
        out = _call_portal("POST", "/portal-api/agent/focus/clear-done", {})
    elif args.cmd == "set-links":
        raw_links = json.loads(args.json)
        out = _call_portal("PUT", "/portal-api/agent/focus/links", {"external_links": raw_links})
    else:
        return 1
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0


def _run_offline_vault_mode(args: argparse.Namespace, vault_root: Path | None = None) -> int:
    resolved_vault = vault_root or _resolve_local_vault(args.vault_dir)
    if resolved_vault is None:
        raise SystemExit("Cannot locate workspace vault directory; pass --vault-dir explicitly")
    path = resolved_vault / "workbench" / "focus.json"
    ts = now_ms()
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        doc = {
            "version": 1,
            "updated_at": int(data.get("updated_at") or ts),
            "external_links": list(data.get("external_links") or []),
            "items": list(data.get("items") or []),
        }
    else:
        doc = {"version": 1, "updated_at": ts, "external_links": [], "items": []}

    def _save() -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        doc["version"] = 1
        doc["updated_at"] = now_ms()
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.replace(str(tmp), str(path))

    if args.cmd == "list":
        print(json.dumps(doc, ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "replace":
        raw_items, new_links = _read_replace_payload(args)
        items = [normalize_item(x, ts) for x in raw_items]
        if args.keep_done:
            seen = {x["id"] for x in items}
            items.extend(old for old in doc["items"] if old.get("done") and old.get("id") not in seen)
        doc["items"] = items
        if isinstance(new_links, list):
            doc["external_links"] = [
                {"id": str(l.get("id") or f"lnk_{uuid.uuid4().hex[:8]}")[:48],
                 "label": str(l.get("label") or "").strip()[:40],
                 "url": sanitize_url(l.get("url"))}
                for l in new_links if isinstance(l, dict) and str(l.get("label") or "").strip() and sanitize_url(l.get("url"))
            ][:8]
        _save()
        print(json.dumps({"ok": True, "count": len(doc["items"]), "path": str(path)}, ensure_ascii=False))
        return 0
    if args.cmd == "add":
        item = normalize_item(vars(args), ts)
        doc["items"].insert(0, item)
        _save()
        print(json.dumps({"ok": True, "item": item}, ensure_ascii=False))
        return 0
    if args.cmd == "update":
        for idx, cur in enumerate(doc["items"]):
            if cur.get("id") == args.id:
                merged = dict(cur)
                for key in ("title", "urgency", "tag", "tag_color", "countdown", "progress", "source_url", "source_kind", "source_record_id"):
                    val = getattr(args, key)
                    if val is not None:
                        merged[key] = val
                if args.done is not None:
                    merged["done"] = args.done == "true"
                merged["updated_at"] = ts
                doc["items"][idx] = normalize_item(merged, ts)
                _save()
                print(json.dumps({"ok": True, "item": doc["items"][idx]}, ensure_ascii=False))
                return 0
        raise SystemExit(f"Focus item not found: {args.id}")
    if args.cmd == "done":
        for cur in doc["items"]:
            if cur.get("id") == args.id:
                cur["done"] = not args.undo
                cur["updated_at"] = ts
                _save()
                print(json.dumps({"ok": True, "id": args.id, "done": cur["done"]}, ensure_ascii=False))
                return 0
        raise SystemExit(f"Focus item not found: {args.id}")
    if args.cmd == "delete":
        before = len(doc["items"])
        doc["items"] = [x for x in doc["items"] if x.get("id") != args.id]
        if len(doc["items"]) == before:
            raise SystemExit(f"Focus item not found: {args.id}")
        _save()
        print(json.dumps({"ok": True, "deleted": args.id}, ensure_ascii=False))
        return 0
    if args.cmd == "clear-done":
        before = len(doc["items"])
        doc["items"] = [x for x in doc["items"] if not x.get("done")]
        _save()
        print(json.dumps({"ok": True, "removed": before - len(doc["items"])}, ensure_ascii=False))
        return 0
    if args.cmd == "set-links":
        raw_links = json.loads(args.json)
        doc["external_links"] = [
            {"id": str(l.get("id") or f"lnk_{uuid.uuid4().hex[:8]}")[:48],
             "label": str(l.get("label") or "").strip()[:40],
             "url": sanitize_url(l.get("url"))}
            for l in raw_links if isinstance(l, dict) and str(l.get("label") or "").strip() and sanitize_url(l.get("url"))
        ][:8]
        _save()
        print(json.dumps({"ok": True, "external_links": doc["external_links"]}, ensure_ascii=False))
        return 0
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync Donut Workbench Today's Focus via Portal API")
    parser.add_argument("--vault-dir", help="Offline test fallback: directly operate on vault/workbench/focus.json")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="Get current focus list")

    p_rep = sub.add_parser("replace", help="Replace all focus items from JSON string or file")
    p_rep.add_argument("--file", help="Path to JSON file containing list of items or {items, external_links}")
    p_rep.add_argument("--json", help="Inline JSON string of items list or {items, external_links}")
    p_rep.add_argument("--keep-done", action="store_true", help="Keep existing completed items")

    p_add = sub.add_parser("add", help="Add a focus item")
    p_add.add_argument("--title", required=True)
    p_add.add_argument("--urgency", default="plan", choices=["must", "soon", "plan"])
    p_add.add_argument("--tag", default="")
    p_add.add_argument("--tag-color", default="slate", choices=sorted(VALID_COLORS))
    p_add.add_argument("--countdown", default="")
    p_add.add_argument("--progress", default="")
    p_add.add_argument("--source-url", default="")
    p_add.add_argument("--source-kind", default="", choices=["", "manual", "multidb_task"])
    p_add.add_argument("--source-record-id", default="")

    p_upd = sub.add_parser("update", help="Update an existing focus item by id")
    p_upd.add_argument("id")
    p_upd.add_argument("--title")
    p_upd.add_argument("--urgency", choices=["must", "soon", "plan"])
    p_upd.add_argument("--tag")
    p_upd.add_argument("--tag-color", choices=sorted(VALID_COLORS))
    p_upd.add_argument("--countdown")
    p_upd.add_argument("--progress")
    p_upd.add_argument("--source-url")
    p_upd.add_argument("--source-kind", choices=["", "manual", "multidb_task"])
    p_upd.add_argument("--source-record-id")
    p_upd.add_argument("--done", choices=["true", "false"])

    p_done = sub.add_parser("done", help="Mark a focus item done or undone")
    p_done.add_argument("id")
    p_done.add_argument("--undo", action="store_true")

    p_del = sub.add_parser("delete", help="Delete a single focus item by id")
    p_del.add_argument("id")

    sub.add_parser("clear-done", help="Remove all completed focus items")

    p_links = sub.add_parser("set-links", help="Configure external quick-access links")
    p_links.add_argument("--json", required=True, help='JSON array of {"label": "...", "url": "https://..."}')

    args = parser.parse_args()
    if args.vault_dir:
        return _run_offline_vault_mode(args)
    if _load_gateway_token():
        return _run_api_mode(args)
    local_vault = _resolve_local_vault(None)
    if local_vault is not None:
        return _run_offline_vault_mode(args, local_vault)
    return _run_api_mode(args)


if __name__ == "__main__":
    raise SystemExit(main())
