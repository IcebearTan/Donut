"""Stage 3b: Record CRUD, shadow index & FTS5 sync, dual-relation sync, dependencies, backlinks, undo, and dry-run batch."""
from __future__ import annotations

import json
import re
import sqlite3
import time
import uuid
from typing import Any

from .automations_revisions import (
    evaluate_field_automations,
    load_revision_snapshot,
    resolve_dynamic_token,
    save_revision,
)
from .compute_service import get_computed_values, recompute_record
from .fractional import key_between
from .schema_service import _load_ds_properties, _next_sort_key, get_data_source
from .types import (
    SYSTEM_READONLY_TYPES,
    PropertyValidationError,
    expand_index_rows,
    normalize_cell_value,
    now_cn_iso,
    today_cn_str,
)

_MENTION_RE = re.compile(r"\[\[(rec|node):([a-zA-Z0-9_-]+)\]\]")
_UNSET = object()


class RecordError(ValueError):
    """Raised when a record mutation violates schema, relation, or dependency invariants."""


class RevisionConflictError(RecordError):
    """Raised on optimistic-concurrency mismatch (`expected_revision != current`)."""


def _now_ms() -> int:
    return int(time.time() * 1000)


def _prop_lookup(props_list: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], dict[str, str]]:
    by_id: dict[str, dict[str, Any]] = {}
    alias: dict[str, str] = {}
    for p in props_list:
        by_id[p["id"]] = p
        alias[p["id"]] = p["id"]
        alias[p["key"]] = p["id"]
        alias[p["name"]] = p["id"]
    return by_id, alias


def _sync_prop_index_and_fts(
    conn: sqlite3.Connection,
    rec_id: str,
    ds_id: str,
    title: str,
    body_md: str,
    props_map: dict[str, Any],
    props_by_id: dict[str, dict[str, Any]],
) -> None:
    conn.execute("DELETE FROM record_prop_index WHERE record_id = ?", (rec_id,))
    fts_parts: list[str] = []
    for pid, pdef in props_by_id.items():
        val = props_map.get(pid)
        rows = expand_index_rows(pdef["type"], pdef["config"], val)
        for seq, vt, vn, vb, vds, vde, vopt in rows:
            conn.execute(
                """
                INSERT INTO record_prop_index(
                    record_id, data_source_id, property_id, seq,
                    val_text, val_num, val_bool, val_date_start, val_date_end, val_option_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (rec_id, ds_id, pid, seq, vt, vn, vb, vds, vde, vopt),
            )
            if vt and pdef["type"] != "title":
                fts_parts.append(vt)
    conn.execute("DELETE FROM records_fts WHERE record_id = ?", (rec_id,))
    conn.execute(
        "INSERT INTO records_fts(record_id, data_source_id, title, props_text, body_md) VALUES (?, ?, ?, ?, ?)",
        (rec_id, ds_id, title, " ".join(fts_parts), body_md),
    )


def _sync_backlinks(conn: sqlite3.Connection, rec_id: str, body_md: str) -> None:
    conn.execute("DELETE FROM record_backlinks WHERE from_kind = 'record' AND from_id = ?", (rec_id,))
    ts = _now_ms()
    seen: set[tuple[str, str]] = set()
    for match in _MENTION_RE.finditer(body_md or ""):
        to_kind = "record" if match.group(1) == "rec" else "node"
        to_id = match.group(2)
        if (to_kind, to_id) in seen or (to_kind == "record" and to_id == rec_id):
            continue
        seen.add((to_kind, to_id))
        start = max(0, match.start() - 30)
        end = min(len(body_md), match.end() + 30)
        conn.execute(
            """
            INSERT INTO record_backlinks(from_kind, from_id, to_kind, to_id, snippet, updated_at)
            VALUES ('record', ?, ?, ?, ?, ?)
            """,
            (rec_id, to_kind, to_id, body_md[start:end].strip()[:120], ts),
        )


def _sync_relations_for_record(
    conn: sqlite3.Connection,
    rec_id: str,
    old_props: dict[str, Any],
    new_props: dict[str, Any],
    props_by_id: dict[str, dict[str, Any]],
) -> None:
    ts = _now_ms()
    for pid, pdef in props_by_id.items():
        if pdef["type"] != "relation":
            continue
        old_targets = list(old_props.get(pid) or [])
        new_targets = list(new_props.get(pid) or [])
        if old_targets == new_targets:
            continue
        target_ds = str(pdef["config"].get("target_data_source_id") or "")
        for tid in new_targets:
            t_row = conn.execute("SELECT data_source_id FROM records WHERE id = ?", (tid,)).fetchone()
            if not t_row or t_row["data_source_id"] != target_ds:
                raise RecordError(f"Relation target {tid!r} does not exist in target data source {target_ds!r}")

        conn.execute("DELETE FROM record_relations WHERE source_record_id = ? AND property_id = ?", (rec_id, pid))
        skey: str | None = None
        for tid in new_targets:
            skey = key_between(skey, None)
            conn.execute(
                "INSERT INTO record_relations(source_record_id, property_id, target_record_id, sort_key, created_at) VALUES (?, ?, ?, ?, ?)",
                (rec_id, pid, tid, skey, ts),
            )

        # Dual-property bidirectional sync
        rev_pid = pdef["config"].get("synced_property_id")
        if pdef["config"].get("sync_type") == "dual" and rev_pid:
            removed = [t for t in old_targets if t not in new_targets]
            added = [t for t in new_targets if t not in old_targets]
            for tid in removed:
                conn.execute(
                    "DELETE FROM record_relations WHERE source_record_id = ? AND property_id = ? AND target_record_id = ?",
                    (tid, rev_pid, rec_id),
                )
                _patch_target_relation_json(conn, tid, rev_pid, remove_id=rec_id)
            for tid in added:
                conn.execute(
                    "INSERT OR IGNORE INTO record_relations(source_record_id, property_id, target_record_id, sort_key, created_at) VALUES (?, ?, ?, 'a0', ?)",
                    (tid, rev_pid, rec_id, ts),
                )
                _patch_target_relation_json(conn, tid, rev_pid, add_id=rec_id)


def _patch_target_relation_json(
    conn: sqlite3.Connection, target_id: str, rev_pid: str, *, add_id: str | None = None, remove_id: str | None = None
) -> None:
    row = conn.execute("SELECT props_json FROM records WHERE id = ?", (target_id,)).fetchone()
    if not row:
        return
    pmap = json.loads(row["props_json"] or "{}")
    cur = list(pmap.get(rev_pid) or [])
    if add_id and add_id not in cur:
        cur.append(add_id)
    if remove_id and remove_id in cur:
        cur.remove(remove_id)
    pmap[rev_pid] = cur
    conn.execute("UPDATE records SET props_json = ? WHERE id = ?", (json.dumps(pmap, ensure_ascii=False), target_id))


def _assert_no_parent_cycle(conn: sqlite3.Connection, rec_id: str, parent_id: str | None) -> None:
    cur = parent_id
    while cur:
        if cur == rec_id:
            raise RecordError(f"Circular parent_record_id detected for {rec_id!r}")
        row = conn.execute("SELECT parent_record_id FROM records WHERE id = ?", (cur,)).fetchone()
        cur = row["parent_record_id"] if row else None


def _apply_props_patch(
    conn: sqlite3.Connection,
    base_props: dict[str, Any],
    patch: dict[str, Any],
    props_by_id: dict[str, dict[str, Any]],
    alias: dict[str, str],
    *,
    allow_system_write: bool = False,
) -> dict[str, Any]:
    merged = dict(base_props)
    for k, raw_val in patch.items():
        pid = alias.get(k)
        if not pid:
            raise RecordError(f"Unknown property {k!r}")
        pdef = props_by_id[pid]
        if pdef["type"] in SYSTEM_READONLY_TYPES and not allow_system_write:
            raise RecordError(f"Cannot directly write read-only property {pdef['key']!r}")
        try:
            val, mutated_cfg = normalize_cell_value(
                pdef["type"], pdef["config"], raw_val, allow_mutate_config=True
            )
        except PropertyValidationError as exc:
            raise RecordError(f"Property {pdef['key']!r}: {exc}") from exc
        if mutated_cfg is not None:
            pdef["config"] = mutated_cfg
            conn.execute(
                "UPDATE properties SET config_json = ?, updated_at = ? WHERE id = ?",
                (json.dumps(mutated_cfg, ensure_ascii=False), _now_ms(), pid),
            )
        merged[pid] = val
    return merged


def _check_constraints(
    conn: sqlite3.Connection, ds_id: str, rec_id: str | None, props_map: dict[str, Any], props_by_id: dict[str, dict[str, Any]]
) -> None:
    for pid, pdef in props_by_id.items():
        if pdef["archived"]:
            continue
        val = props_map.get(pid)
        if pdef["is_required"] and val in (None, "", []):
            raise RecordError(f"Required property {pdef['key']!r} cannot be empty")
        if pdef["is_unique"] and val not in (None, "", []):
            rows = expand_index_rows(pdef["type"], pdef["config"], val)
            if rows and rows[0][1] is not None:
                dup = conn.execute(
                    "SELECT record_id FROM record_prop_index WHERE data_source_id = ? AND property_id = ? AND val_text = ? AND record_id != ?",
                    (ds_id, pid, rows[0][1], rec_id or ""),
                ).fetchone()
                if dup:
                    raise RecordError(f"Unique constraint violated on {pdef['key']!r}={rows[0][1]!r}")


def _hydrate_record(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    props_by_id = {p["id"]: p for p in _load_ds_properties(conn, d["data_source_id"], include_archived=True)}
    raw_props = json.loads(d.pop("props_json") or "{}")
    computed = get_computed_values(conn, d["id"])
    merged = {**raw_props, **computed}
    d["props"] = merged
    d["props_by_key"] = {
        props_by_id[pid]["key"]: val for pid, val in merged.items() if pid in props_by_id
    }
    return d


def create_record(
    conn: sqlite3.Connection,
    ds_id_or_slug: str,
    *,
    title: str | None = None,
    props: dict[str, Any] | None = None,
    body_md: str | None = None,
    template_id: str | None = None,
    parent_record_id: str | None = None,
    icon: str = "",
    cover: str = "",
    source_ref: str = "",
    actor: str = "user",
) -> dict[str, Any]:
    ds = get_data_source(conn, ds_id_or_slug)
    ds_id = ds["id"]
    props_by_id, alias = _prop_lookup(ds["properties"])
    title_prop = next((p for p in ds["properties"] if p["type"] == "title"), None)

    # Apply template (explicit or default)
    tpl_id = template_id or ds.get("default_template_id")
    tpl_props: dict[str, Any] = {}
    final_body = body_md
    final_title = title
    if tpl_id:
        trow = conn.execute("SELECT * FROM templates WHERE id = ? AND data_source_id = ?", (tpl_id, ds_id)).fetchone()
        if trow:
            raw_preset = json.loads(trow["preset_props_json"] or "{}")
            tpl_props = {k: resolve_dynamic_token(v, actor=actor) for k, v in raw_preset.items()}
            if final_body is None:
                final_body = trow["body_md_skeleton"] or ""
            if final_title is None and trow["title_pattern"]:
                final_title = trow["title_pattern"].replace("{{@today}}", today_cn_str()).replace("{{@now}}", now_cn_iso())
            if not icon and trow["icon"]:
                icon = trow["icon"]

    # Apply property defaults (e.g. status default_option_id)
    base_props: dict[str, Any] = {}
    for pid, pdef in props_by_id.items():
        if pdef["type"] == "status" and pdef["config"].get("default_option_id"):
            base_props[pid] = pdef["config"]["default_option_id"]
        elif pdef["type"] == "checkbox":
            base_props[pid] = False

    combined_input = {**tpl_props, **(props or {})}
    if final_title is not None and title_prop:
        combined_input[title_prop["id"]] = final_title
    merged = _apply_props_patch(conn, base_props, combined_input, props_by_id, alias)

    # Allocate unique_id if configured
    for pid, pdef in props_by_id.items():
        if pdef["type"] == "unique_id":
            seq = int(pdef["config"].get("next_seq") or 1)
            merged[pid] = f"{pdef['config'].get('prefix', 'REC')}-{seq}"
            pdef["config"]["next_seq"] = seq + 1
            conn.execute("UPDATE properties SET config_json = ? WHERE id = ?", (json.dumps(pdef["config"]), pid))

    # Run declarative field automations
    auto_patch, _ = evaluate_field_automations(
        conn, ds_id, props_by_id, event_kind="created", old_props={}, new_props=merged, actor=actor
    )
    if auto_patch:
        merged = _apply_props_patch(conn, merged, auto_patch, props_by_id, alias)

    resolved_title = str(merged.get(title_prop["id"]) or "") if title_prop else str(final_title or "")
    _check_constraints(conn, ds_id, None, merged, props_by_id)

    rec_id = f"rec_{uuid.uuid4().hex[:10]}"
    ts = _now_ms()
    skey = _next_sort_key(conn, "records", "data_source_id = ?", (ds_id,))
    body_str = final_body or ""
    conn.execute(
        """
        INSERT INTO records(
            id, data_source_id, parent_record_id, sort_key, title, icon, cover,
            props_json, body_md, lifecycle, source_ref, created_by, updated_by, revision, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'active', ?, ?, ?, 1, ?, ?)
        """,
        (
            rec_id, ds_id, parent_record_id, skey, resolved_title, icon[:16], cover[:240],
            json.dumps(merged, ensure_ascii=False), body_str, source_ref[:120], actor, actor, ts, ts,
        ),
    )
    _sync_prop_index_and_fts(conn, rec_id, ds_id, resolved_title, body_str, merged, props_by_id)
    _sync_relations_for_record(conn, rec_id, {}, merged, props_by_id)
    _sync_backlinks(conn, rec_id, body_str)
    recompute_record(conn, rec_id, propagate_related=True)

    saved_row = conn.execute("SELECT * FROM records WHERE id = ?", (rec_id,)).fetchone()
    save_revision(conn, dict(saved_row), actor=actor, reason="created")
    conn.execute(
        "INSERT INTO db_events(event_id, data_source_id, record_id, actor, action, diff_json, event_date, created_at) VALUES (?, ?, ?, ?, 'record.create', ?, ?, ?)",
        (f"ev_{uuid.uuid4().hex[:12]}", ds_id, rec_id, actor, json.dumps({"title": resolved_title}, ensure_ascii=False), today_cn_str(), ts),
    )
    return _hydrate_record(conn, saved_row)


def update_record(
    conn: sqlite3.Connection,
    record_id: str,
    *,
    title: str | None = None,
    props: dict[str, Any] | None = None,
    body_md: str | None = None,
    parent_record_id: Any = _UNSET,
    lifecycle: str | None = None,
    archive_batch: str | None = None,
    sort_key: str | None = None,
    expected_revision: int | None = None,
    actor: str = "user",
    reason: str = "",
) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM records WHERE id = ?", (record_id,)).fetchone()
    if not row:
        raise RecordError(f"Record not found: {record_id!r}")
    if expected_revision is not None and int(row["revision"]) != int(expected_revision):
        raise RevisionConflictError(f"Revision conflict: expected {expected_revision}, actual {row['revision']}")

    ds_id = row["data_source_id"]
    props_list = _load_ds_properties(conn, ds_id, include_archived=True)
    props_by_id, alias = _prop_lookup(props_list)
    title_prop = next((p for p in props_list if p["type"] == "title"), None)
    old_props = json.loads(row["props_json"] or "{}")

    patch = dict(props or {})
    if title is not None and title_prop:
        patch[title_prop["id"]] = title
    merged = _apply_props_patch(conn, old_props, patch, props_by_id, alias) if patch else dict(old_props)

    auto_patch, _ = evaluate_field_automations(
        conn, ds_id, props_by_id, event_kind="updated", old_props=old_props, new_props=merged, actor=actor
    )
    if auto_patch:
        merged = _apply_props_patch(conn, merged, auto_patch, props_by_id, alias)

    new_parent = row["parent_record_id"] if parent_record_id is _UNSET else parent_record_id
    if new_parent != row["parent_record_id"]:
        _assert_no_parent_cycle(conn, record_id, new_parent)

    new_life = lifecycle if lifecycle is not None else row["lifecycle"]
    if new_life not in ("active", "archived", "trashed"):
        raise RecordError(f"Invalid lifecycle: {new_life!r}")
    new_title = str(merged.get(title_prop["id"]) or "") if title_prop else (title if title is not None else row["title"])
    new_body = body_md if body_md is not None else row["body_md"]
    _check_constraints(conn, ds_id, record_id, merged, props_by_id)

    ts = _now_ms()
    new_rev = int(row["revision"]) + 1
    trashed_at = ts if new_life == "trashed" and row["lifecycle"] != "trashed" else (None if new_life != "trashed" else row["trashed_at"])
    conn.execute(
        """
        UPDATE records
        SET parent_record_id = ?, sort_key = ?, title = ?, props_json = ?, body_md = ?,
            lifecycle = ?, archive_batch = ?, trashed_at = ?, updated_by = ?, revision = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            new_parent,
            sort_key if sort_key is not None else row["sort_key"],
            new_title,
            json.dumps(merged, ensure_ascii=False),
            new_body,
            new_life,
            archive_batch if archive_batch is not None else row["archive_batch"],
            trashed_at,
            actor,
            new_rev,
            ts,
            record_id,
        ),
    )
    _sync_prop_index_and_fts(conn, record_id, ds_id, new_title, new_body, merged, props_by_id)
    _sync_relations_for_record(conn, record_id, old_props, merged, props_by_id)
    if body_md is not None:
        _sync_backlinks(conn, record_id, new_body)
    recompute_record(conn, record_id, propagate_related=True)

    updated_row = conn.execute("SELECT * FROM records WHERE id = ?", (record_id,)).fetchone()
    save_revision(conn, dict(updated_row), actor=actor, reason=reason or "updated")
    conn.execute(
        "INSERT INTO db_events(event_id, data_source_id, record_id, actor, action, diff_json, event_date, created_at) VALUES (?, ?, ?, ?, 'record.update', ?, ?, ?)",
        (f"ev_{uuid.uuid4().hex[:12]}", ds_id, record_id, actor, json.dumps({"revision": new_rev}, ensure_ascii=False), today_cn_str(), ts),
    )
    return _hydrate_record(conn, updated_row)


def restore_record_revision(
    conn: sqlite3.Connection, record_id: str, target_revision: int, *, actor: str = "user"
) -> dict[str, Any]:
    snap = load_revision_snapshot(conn, record_id, target_revision)
    if not snap:
        raise RecordError(f"Revision {target_revision} not found for record {record_id!r}")
    row = conn.execute("SELECT * FROM records WHERE id = ?", (record_id,)).fetchone()
    if not row:
        raise RecordError(f"Record not found: {record_id!r}")
    ds_id = row["data_source_id"]
    props_list = _load_ds_properties(conn, ds_id, include_archived=True)
    props_by_id, _ = _prop_lookup(props_list)
    old_props = json.loads(row["props_json"] or "{}")
    restored_props = json.loads(snap["props_json"] or "{}")

    ts = _now_ms()
    new_rev = int(row["revision"]) + 1
    conn.execute(
        """
        UPDATE records
        SET parent_record_id = ?, title = ?, icon = ?, cover = ?, props_json = ?,
            body_md = ?, lifecycle = ?, archive_batch = ?, updated_by = ?, revision = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            snap["parent_record_id"], snap["title"], snap["icon"], snap["cover"], snap["props_json"],
            snap["body_md"], snap["lifecycle"], snap["archive_batch"], actor, new_rev, ts, record_id,
        ),
    )
    _sync_prop_index_and_fts(conn, record_id, ds_id, snap["title"], snap["body_md"], restored_props, props_by_id)
    _sync_relations_for_record(conn, record_id, old_props, restored_props, props_by_id)
    _sync_backlinks(conn, record_id, snap["body_md"])
    recompute_record(conn, record_id, propagate_related=True)
    updated_row = conn.execute("SELECT * FROM records WHERE id = ?", (record_id,)).fetchone()
    save_revision(conn, dict(updated_row), actor=actor, reason=f"restored_from_rev_{target_revision}")
    return _hydrate_record(conn, updated_row)


def get_record(conn: sqlite3.Connection, record_id: str) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM records WHERE id = ?", (record_id,)).fetchone()
    if not row:
        raise RecordError(f"Record not found: {record_id!r}")
    return _hydrate_record(conn, row)


def add_dependency(
    conn: sqlite3.Connection, blocking_id: str, blocked_id: str, *, lag_days: int = 0
) -> None:
    if blocking_id == blocked_id:
        raise RecordError("Record cannot block itself")
    # Cycle detection: ensure `blocked_id` cannot already reach `blocking_id`
    stack = [blocked_id]
    visited: set[str] = set()
    while stack:
        cur = stack.pop()
        if cur == blocking_id:
            raise RecordError(f"Circular dependency detected: {blocking_id} -> {blocked_id}")
        if cur in visited:
            continue
        visited.add(cur)
        for r in conn.execute("SELECT blocked_record_id FROM record_dependencies WHERE blocking_record_id = ?", (cur,)).fetchall():
            stack.append(r["blocked_record_id"])
    conn.execute(
        "INSERT OR REPLACE INTO record_dependencies(blocking_record_id, blocked_record_id, lag_days, created_at) VALUES (?, ?, ?, ?)",
        (blocking_id, blocked_id, int(lag_days), _now_ms()),
    )


def get_backlinks(conn: sqlite3.Connection, to_kind: str, to_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT from_kind, from_id, snippet, updated_at FROM record_backlinks WHERE to_kind = ? AND to_id = ? ORDER BY updated_at DESC",
        (to_kind, to_id),
    ).fetchall()
    return [dict(r) for r in rows]


def run_batch_ops(
    conn: sqlite3.Connection, ops: list[dict[str, Any]], *, actor: str = "agent", dry_run: bool = False
) -> dict[str, Any]:
    """Execute multiple record mutations atomically; `dry_run=True` rolls back via SAVEPOINT."""
    sp = f"sp_{uuid.uuid4().hex[:8]}"
    conn.execute(f"SAVEPOINT {sp}")
    results: list[dict[str, Any]] = []
    try:
        for item in ops:
            op = str(item.get("op") or "")
            if op == "create":
                rec = create_record(
                    conn,
                    str(item["data_source"]),
                    title=item.get("title"),
                    props=item.get("props"),
                    body_md=item.get("body_md"),
                    template_id=item.get("template_id"),
                    parent_record_id=item.get("parent_record_id"),
                    actor=actor,
                )
                results.append({"op": "create", "id": rec["id"], "title": rec["title"], "revision": rec["revision"]})
            elif op == "update":
                rec = update_record(
                    conn,
                    str(item["record_id"]),
                    title=item.get("title"),
                    props=item.get("props"),
                    body_md=item.get("body_md"),
                    lifecycle=item.get("lifecycle"),
                    expected_revision=item.get("expected_revision"),
                    actor=actor,
                )
                results.append({"op": "update", "id": rec["id"], "title": rec["title"], "revision": rec["revision"]})
            else:
                raise RecordError(f"Unsupported batch op: {op!r}")
        if dry_run:
            conn.execute(f"ROLLBACK TO SAVEPOINT {sp}")
            conn.execute(f"RELEASE SAVEPOINT {sp}")
        else:
            conn.execute(f"RELEASE SAVEPOINT {sp}")
    except Exception:
        conn.execute(f"ROLLBACK TO SAVEPOINT {sp}")
        conn.execute(f"RELEASE SAVEPOINT {sp}")
        raise
    return {"dry_run": dry_run, "count": len(results), "results": results}
