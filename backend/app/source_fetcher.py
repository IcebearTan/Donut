"""Per-user Source Fetcher registry (`sources.json`) and persistent dedup watermark (`seen.db`)."""
from __future__ import annotations

import json
import os
import re
import sqlite3
from pathlib import Path
from typing import Any, Optional

from .config import VAULT_DIR, get_user_vault_root
from .db import now_ms
from .source_adapters import (
    ADAPTER_TYPES,
    SourceFetchError,
    fetch_adapter_items,
    validate_public_url,
)

MAX_USER_SOURCES = 32
MAX_ITEMS_PER_FETCH = 20
MAX_SEEN_ROWS_PER_SOURCE = 2000
_SLUG_RE = re.compile(r"[^a-z0-9_-]+")


def _sources_root(user_id: str) -> Path:
    root = (get_user_vault_root(str(user_id), vault_dir=VAULT_DIR) / "sources").resolve()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _config_path(user_id: str) -> Path:
    return _sources_root(user_id) / "sources.json"


def _seen_db_path(user_id: str) -> Path:
    return _sources_root(user_id) / "seen.db"


def _atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _open_seen_db(user_id: str) -> sqlite3.Connection:
    db_path = _seen_db_path(user_id)
    is_new = not db_path.exists()
    conn = sqlite3.connect(str(db_path), timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS seen_items (
            source_id TEXT NOT NULL,
            fingerprint TEXT NOT NULL,
            title TEXT NOT NULL DEFAULT '',
            url TEXT NOT NULL DEFAULT '',
            published_at TEXT NOT NULL DEFAULT '',
            first_seen_at INTEGER NOT NULL,
            PRIMARY KEY (source_id, fingerprint)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_seen_time ON seen_items(source_id, first_seen_at DESC)"
    )
    if is_new:
        try:
            os.chmod(db_path, 0o600)
        except OSError:
            pass
    return conn


def _sanitize_slug(raw: str, fallback: str = "src") -> str:
    cleaned = _SLUG_RE.sub("-", (raw or "").strip().lower()).strip("-_")
    if not cleaned:
        cleaned = fallback
    return cleaned[:40]


def _normalize_source_config(adapter: str, raw_cfg: Any) -> dict[str, Any]:
    cfg = raw_cfg if isinstance(raw_cfg, dict) else {}
    if adapter == "arxiv":
        cats = [str(c).strip() for c in (cfg.get("categories") or []) if str(c).strip()][:8]
        kws = [str(k).strip() for k in (cfg.get("keywords") or []) if str(k).strip()][:8]
        raw_query = str(cfg.get("raw_query") or "").strip()[:240]
        if not cats and not kws and not raw_query:
            raise ValueError("arXiv 信源至少需要填写分类（categories）或关键词（keywords）")
        sort_by = str(cfg.get("sort_by") or "submittedDate").strip()
        if sort_by not in {"submittedDate", "lastUpdatedDate", "relevance"}:
            sort_by = "submittedDate"
        max_results = max(1, min(30, int(cfg.get("max_results") or 15)))
        out: dict[str, Any] = {
            "categories": cats,
            "keywords": kws,
            "max_results": max_results,
            "sort_by": sort_by,
        }
        if raw_query:
            out["raw_query"] = raw_query
        return out

    if adapter == "rss":
        url = str(cfg.get("url") or "").strip()
        try:
            safe_url = validate_public_url(url, resolve_dns=False)
        except SourceFetchError as exc:
            raise ValueError(str(exc)) from exc
        return {"url": safe_url}

    raise ValueError(f"不支持的信源适配器：{adapter}")


def _load_registry(user_id: str) -> dict[str, Any]:
    path = _config_path(user_id)
    if not path.exists():
        return {"version": 1, "updated_at": now_ms(), "sources": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("sources"), list):
            return data
    except Exception:
        pass
    return {"version": 1, "updated_at": now_ms(), "sources": []}


def _seen_counts_by_source(user_id: str) -> dict[str, int]:
    if not _seen_db_path(user_id).exists():
        return {}
    conn = _open_seen_db(user_id)
    try:
        rows = conn.execute(
            "SELECT source_id, COUNT(*) AS cnt FROM seen_items GROUP BY source_id"
        ).fetchall()
        return {str(r["source_id"]): int(r["cnt"]) for r in rows}
    finally:
        conn.close()


def list_sources(user_id: str, *, include_stats: bool = True) -> list[dict[str, Any]]:
    registry = _load_registry(user_id)
    counts = _seen_counts_by_source(user_id) if include_stats else {}
    out: list[dict[str, Any]] = []
    for item in registry.get("sources", []):
        if not isinstance(item, dict) or not item.get("id"):
            continue
        copy = dict(item)
        if include_stats:
            copy["seen_count"] = counts.get(str(copy["id"]), 0)
        out.append(copy)
    return out


def get_source(user_id: str, source_id: str) -> Optional[dict[str, Any]]:
    sid = (source_id or "").strip()
    for src in list_sources(user_id, include_stats=True):
        if src["id"] == sid:
            return src
    return None


def upsert_source(user_id: str, payload: dict[str, Any]) -> dict[str, Any]:
    registry = _load_registry(user_id)
    sources: list[dict[str, Any]] = [
        dict(s) for s in registry.get("sources", []) if isinstance(s, dict) and s.get("id")
    ]
    raw_id = str(payload.get("id") or "").strip()
    existing_idx = next((i for i, s in enumerate(sources) if s["id"] == raw_id), None) if raw_id else None
    existing = sources[existing_idx] if existing_idx is not None else None

    adapter = str(payload.get("adapter") or (existing or {}).get("adapter") or "").strip().lower()
    if adapter not in ADAPTER_TYPES:
        raise ValueError(f"adapter 仅支持 {', '.join(ADAPTER_TYPES)}")

    name = str(payload.get("name") or (existing or {}).get("name") or "").strip()[:60]
    if not name:
        raise ValueError("信源名称不能为空")

    raw_cfg = payload.get("config") if "config" in payload and payload.get("config") is not None else (existing or {}).get("config")
    config = _normalize_source_config(adapter, raw_cfg)

    enabled = bool(payload["enabled"]) if "enabled" in payload and payload["enabled"] is not None else bool((existing or {}).get("enabled", True))
    max_items = int(
        payload.get("max_items_per_fetch")
        if payload.get("max_items_per_fetch") is not None
        else (existing or {}).get("max_items_per_fetch", 8)
    )
    max_items = max(1, min(MAX_ITEMS_PER_FETCH, max_items))

    ts = now_ms()
    if existing is not None:
        sid = existing["id"]
        created_at = int(existing.get("created_at") or ts)
    else:
        if len(sources) >= MAX_USER_SOURCES:
            raise ValueError(f"单用户最多订阅 {MAX_USER_SOURCES} 个底层信源")
        base_slug = _sanitize_slug(raw_id or f"{adapter}-{name}", fallback=adapter)
        existing_ids = {s["id"] for s in sources}
        sid = base_slug
        n = 2
        while sid in existing_ids:
            sid = f"{base_slug[:34]}-{n}"
            n += 1
        created_at = ts

    record = {
        "id": sid,
        "name": name,
        "adapter": adapter,
        "enabled": enabled,
        "config": config,
        "max_items_per_fetch": max_items,
        "created_at": created_at,
        "updated_at": ts,
    }
    if existing_idx is not None:
        sources[existing_idx] = record
    else:
        sources.append(record)

    registry["sources"] = sources
    registry["updated_at"] = ts
    _atomic_write_json(_config_path(user_id), registry)
    record["seen_count"] = _seen_counts_by_source(user_id).get(sid, 0)
    return record


def delete_source(user_id: str, source_id: str) -> bool:
    sid = (source_id or "").strip()
    registry = _load_registry(user_id)
    sources = [s for s in registry.get("sources", []) if isinstance(s, dict) and s.get("id")]
    remaining = [s for s in sources if s["id"] != sid]
    if len(remaining) == len(sources):
        return False
    registry["sources"] = remaining
    registry["updated_at"] = now_ms()
    _atomic_write_json(_config_path(user_id), registry)
    if _seen_db_path(user_id).exists():
        conn = _open_seen_db(user_id)
        try:
            conn.execute("DELETE FROM seen_items WHERE source_id = ?", (sid,))
            conn.commit()
        finally:
            conn.close()
    return True


def get_seen_fingerprints(user_id: str, source_id: str, fingerprints: list[str]) -> set[str]:
    clean = [str(fp).strip() for fp in fingerprints if str(fp).strip()]
    if not clean or not _seen_db_path(user_id).exists():
        return set()
    conn = _open_seen_db(user_id)
    try:
        placeholders = ",".join("?" for _ in clean)
        rows = conn.execute(
            f"SELECT fingerprint FROM seen_items WHERE source_id = ? AND fingerprint IN ({placeholders})",
            [source_id, *clean],
        ).fetchall()
        return {str(r["fingerprint"]) for r in rows}
    finally:
        conn.close()


def mark_items_seen(user_id: str, source_id: str, items_or_fingerprints: list[Any]) -> int:
    """Persist consumed item fingerprints into per-user seen.db and cap retention."""
    sid = (source_id or "").strip()
    if not sid or not items_or_fingerprints:
        return 0
    ts = now_ms()
    rows: list[tuple[str, str, str, str, str, int]] = []
    for entry in items_or_fingerprints:
        if isinstance(entry, str):
            fp = entry.strip()
            if fp:
                rows.append((sid, fp, "", "", "", ts))
        elif isinstance(entry, dict):
            fp = str(entry.get("fingerprint") or "").strip()
            if fp:
                rows.append(
                    (
                        sid,
                        fp,
                        str(entry.get("title") or "")[:240],
                        str(entry.get("url") or "")[:500],
                        str(entry.get("published_at") or "")[:64],
                        ts,
                    )
                )
    if not rows:
        return 0
    conn = _open_seen_db(user_id)
    try:
        before = conn.total_changes
        conn.executemany(
            """
            INSERT OR IGNORE INTO seen_items
            (source_id, fingerprint, title, url, published_at, first_seen_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            rows,
        )
        inserted = conn.total_changes - before
        conn.execute(
            """
            DELETE FROM seen_items
            WHERE source_id = ? AND fingerprint NOT IN (
                SELECT fingerprint FROM seen_items
                WHERE source_id = ?
                ORDER BY first_seen_at DESC
                LIMIT ?
            )
            """,
            (sid, sid, MAX_SEEN_ROWS_PER_SOURCE),
        )
        conn.commit()
        return int(inserted)
    finally:
        conn.close()


def test_source_draft(draft: dict[str, Any], *, limit: int = 3) -> list[dict[str, Any]]:
    """Dry-run fetch an unsaved or existing source config without touching seen.db."""
    adapter = str(draft.get("adapter") or "").strip().lower()
    if adapter not in ADAPTER_TYPES:
        raise ValueError(f"adapter 仅支持 {', '.join(ADAPTER_TYPES)}")
    config = _normalize_source_config(adapter, draft.get("config"))
    temp_source = {
        "id": str(draft.get("id") or "preview"),
        "name": str(draft.get("name") or "试抓预览"),
        "adapter": adapter,
        "config": config,
        "max_items_per_fetch": max(1, min(10, int(limit))),
    }
    return fetch_adapter_items(temp_source, limit=max(1, min(10, int(limit))))


def fetch_sources(
    user_id: str,
    *,
    source_ids: Optional[list[str]] = None,
    only_new: bool = True,
    dry_run: bool = True,
    limit_per_source: Optional[int] = None,
) -> dict[str, Any]:
    """Fetch one or more user sources, apply seen.db dedup, and optionally mark seen."""
    all_sources = list_sources(user_id, include_stats=False)
    wanted = {str(s).strip() for s in (source_ids or []) if str(s).strip()}
    targets = [
        s for s in all_sources
        if (s["id"] in wanted if wanted else bool(s.get("enabled", True)))
    ]

    all_items: list[dict[str, Any]] = []
    by_source: list[dict[str, Any]] = []
    errors: list[dict[str, str]] = []
    total_fetched = 0
    marked_count = 0

    for src in targets:
        sid = src["id"]
        lim = max(
            1,
            min(
                MAX_ITEMS_PER_FETCH,
                int(limit_per_source or src.get("max_items_per_fetch") or 8),
            ),
        )
        try:
            fetched = fetch_adapter_items(src, limit=lim)
        except SourceFetchError as exc:
            errors.append({"source_id": sid, "source_name": src["name"], "error": str(exc)})
            continue
        except Exception as exc:
            errors.append({"source_id": sid, "source_name": src["name"], "error": f"抓取异常：{exc}"})
            continue

        total_fetched += len(fetched)
        if only_new:
            seen_set = get_seen_fingerprints(user_id, sid, [i["fingerprint"] for i in fetched])
            kept = [i for i in fetched if i["fingerprint"] not in seen_set]
        else:
            kept = fetched

        if not dry_run and kept:
            marked_count += mark_items_seen(user_id, sid, kept)

        all_items.extend(kept)
        by_source.append(
            {
                "source_id": sid,
                "source_name": src["name"],
                "adapter": src["adapter"],
                "fetched_count": len(fetched),
                "new_count": len(kept),
                "items": kept,
            }
        )

    return {
        "fetched_at": now_ms(),
        "source_count": len(targets),
        "total_fetched": total_fetched,
        "new_count": len(all_items),
        "marked_seen": (not dry_run),
        "marked_count": marked_count,
        "items": all_items,
        "by_source": by_source,
        "errors": errors,
    }
