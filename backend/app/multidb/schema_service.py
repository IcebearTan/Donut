"""Stage 2: Workspace nodes, Data Sources, dynamic Properties, Templates, and DAG cycle guard.

Guarantees immutable `property_id` / `option_id`, atomic dual-property relation pairing,
soft-archive & lossless restore of columns, and compact AI workspace digests.
"""
from __future__ import annotations

import json
import re
import sqlite3
import time
import uuid
from typing import Any

from .fractional import key_between
from .types import (
    PropertyValidationError,
    normalize_property_config,
    today_cn_str,
)

_SLUG_RE = re.compile(r"[^a-zA-Z0-9\u4e00-\u9fff_-]+")
_PROP_REF_RE = re.compile(r'prop\(\s*["\']([^"\']+)["\']\s*\)')


class SchemaError(ValueError):
    """Raised when a node, data source, property, or template violates schema invariants."""


def _now_ms() -> int:
    return int(time.time() * 1000)


def _slugify(raw: str, prefix: str) -> str:
    s = _SLUG_RE.sub("-", (raw or "").strip().lower()).strip("-")[:48]
    return s or f"{prefix}-{uuid.uuid4().hex[:6]}"


def _next_sort_key(conn: sqlite3.Connection, table: str, where_sql: str, params: tuple[Any, ...]) -> str:
    row = conn.execute(
        f"SELECT sort_key FROM {table} WHERE {where_sql} ORDER BY sort_key DESC LIMIT 1", params
    ).fetchone()
    return key_between(row["sort_key"] if row else None, None)


def _record_event(
    conn: sqlite3.Connection, ds_id: str, action: str, diff: dict[str, Any], actor: str = "user"
) -> None:
    conn.execute(
        """
        INSERT INTO db_events(event_id, data_source_id, record_id, actor, action, diff_json, event_date, created_at)
        VALUES (?, ?, '', ?, ?, ?, ?, ?)
        """,
        (
            f"ev_{uuid.uuid4().hex[:12]}",
            ds_id,
            actor,
            action,
            json.dumps(diff, ensure_ascii=False),
            today_cn_str(),
            _now_ms(),
        ),
    )


def create_node(
    conn: sqlite3.Connection,
    *,
    kind: str,
    title: str,
    slug: str | None = None,
    parent_id: str | None = None,
    icon: str = "",
    body_md: str = "",
    actor: str = "user",
) -> dict[str, Any]:
    if kind not in ("page", "database", "folder"):
        raise SchemaError(f"Invalid node kind: {kind!r}")
    clean_title = (title or "").strip()[:120]
    if not clean_title:
        raise SchemaError("Node title cannot be empty")
    nid = f"node_{uuid.uuid4().hex[:10]}"
    clean_slug = _slugify(slug or clean_title, "node")
    if conn.execute("SELECT 1 FROM nodes WHERE slug = ?", (clean_slug,)).fetchone():
        clean_slug = f"{clean_slug}-{uuid.uuid4().hex[:4]}"
    ts = _now_ms()
    skey = _next_sort_key(
        conn, "nodes", "parent_id IS ?" if parent_id is None else "parent_id = ?", (parent_id,)
    )
    conn.execute(
        """
        INSERT INTO nodes(id, parent_id, kind, slug, title, icon, body_md, sort_key, created_by, created_at, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (nid, parent_id, kind, clean_slug, clean_title, icon[:16], body_md, skey, actor, ts, ts),
    )
    return dict(conn.execute("SELECT * FROM nodes WHERE id = ?", (nid,)).fetchone())


def list_nodes(conn: sqlite3.Connection, *, lifecycle: str = "active") -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM nodes WHERE lifecycle = ? ORDER BY sort_key ASC", (lifecycle,)
    ).fetchall()
    return [dict(r) for r in rows]


def _load_ds_properties(
    conn: sqlite3.Connection, ds_id: str, include_archived: bool = False
) -> list[dict[str, Any]]:
    sql = "SELECT * FROM properties WHERE data_source_id = ?"
    if not include_archived:
        sql += " AND archived = 0"
    sql += " ORDER BY sort_key ASC"
    rows = conn.execute(sql, (ds_id,)).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        d = dict(r)
        d["config"] = json.loads(d.pop("config_json") or "{}")
        out.append(d)
    return out


def _resolve_prop_ref(props: list[dict[str, Any]], token: str) -> dict[str, Any] | None:
    for p in props:
        if p["id"] == token or p["key"] == token or p["name"] == token:
            return p
    return None


def _extract_dependencies(
    conn: sqlite3.Connection, ds_id: str, prop_type: str, cfg: dict[str, Any]
) -> list[tuple[str, str]]:
    """Return list of `(target_ds_id, target_prop_id)` edges referenced by a rollup or formula."""
    ds_props = _load_ds_properties(conn, ds_id, include_archived=True)
    edges: list[tuple[str, str]] = []
    if prop_type == "rollup":
        rel_p = _resolve_prop_ref(ds_props, str(cfg.get("relation_property_id") or ""))
        if not rel_p or rel_p["type"] != "relation":
            raise SchemaError(f"Rollup references non-relation property: {cfg.get('relation_property_id')!r}")
        tgt_ds = str(rel_p["config"].get("target_data_source_id") or "")
        tgt_props = _load_ds_properties(conn, tgt_ds, include_archived=True)
        tgt_p = _resolve_prop_ref(tgt_props, str(cfg.get("target_property_id") or ""))
        if not tgt_p:
            raise SchemaError(f"Rollup target property not found: {cfg.get('target_property_id')!r}")
        edges.append((ds_id, rel_p["id"]))
        edges.append((tgt_ds, tgt_p["id"]))
    elif prop_type == "formula":
        expr = str(cfg.get("expression") or "")
        for ref in _PROP_REF_RE.findall(expr):
            p = _resolve_prop_ref(ds_props, ref)
            if p:
                edges.append((ds_id, p["id"]))
    return edges


def _assert_no_dependency_cycle(
    conn: sqlite3.Connection, ds_id: str, prop_id: str, prop_type: str, cfg: dict[str, Any]
) -> None:
    """DFS cycle detector across formula & rollup property dependencies."""
    if prop_type not in ("rollup", "formula"):
        return
    start = (ds_id, prop_id)
    stack = list(_extract_dependencies(conn, ds_id, prop_type, cfg))
    visited: set[tuple[str, str]] = set()
    while stack:
        cur = stack.pop()
        if cur == start:
            raise SchemaError(f"Circular dependency detected involving property {prop_id!r}")
        if cur in visited:
            continue
        visited.add(cur)
        row = conn.execute(
            "SELECT data_source_id, type, config_json FROM properties WHERE id = ?", (cur[1],)
        ).fetchone()
        if row and row["type"] in ("rollup", "formula"):
            stack.extend(
                _extract_dependencies(
                    conn, row["data_source_id"], row["type"], json.loads(row["config_json"] or "{}")
                )
            )


def add_property(
    conn: sqlite3.Connection,
    ds_id: str,
    *,
    name: str,
    prop_type: str,
    key: str | None = None,
    description: str = "",
    config: dict[str, Any] | None = None,
    is_required: bool = False,
    is_unique: bool = False,
    is_system: bool = False,
    actor: str = "user",
    _skip_dual_pair: bool = False,
) -> dict[str, Any]:
    ds = conn.execute("SELECT * FROM data_sources WHERE id = ?", (ds_id,)).fetchone()
    if not ds:
        raise SchemaError(f"Data source not found: {ds_id!r}")
    clean_name = (name or "").strip()[:60]
    if not clean_name:
        raise SchemaError("Property name cannot be empty")
    try:
        norm_cfg = normalize_property_config(prop_type, config)
    except PropertyValidationError as exc:
        raise SchemaError(str(exc)) from exc

    if prop_type == "title":
        existing_title = conn.execute(
            "SELECT id FROM properties WHERE data_source_id = ? AND type = 'title' AND archived = 0",
            (ds_id,),
        ).fetchone()
        if existing_title:
            raise SchemaError("Data source already has an active title property")

    pid = f"prop_{uuid.uuid4().hex[:8]}"
    clean_key = _slugify(key or clean_name, "prop")
    if conn.execute(
        "SELECT 1 FROM properties WHERE data_source_id = ? AND key = ?", (ds_id, clean_key)
    ).fetchone():
        clean_key = f"{clean_key}_{uuid.uuid4().hex[:4]}"

    # Validate relation target and rollup/formula DAG before inserting
    if prop_type == "relation":
        tgt_ds = conn.execute(
            "SELECT id, name FROM data_sources WHERE id = ?", (norm_cfg["target_data_source_id"],)
        ).fetchone()
        if not tgt_ds:
            raise SchemaError(f"Target data source not found: {norm_cfg['target_data_source_id']!r}")
    _assert_no_dependency_cycle(conn, ds_id, pid, prop_type, norm_cfg)

    ts = _now_ms()
    skey = _next_sort_key(conn, "properties", "data_source_id = ?", (ds_id,))
    conn.execute(
        """
        INSERT INTO properties(
            id, data_source_id, key, name, description, type, config_json,
            is_required, is_unique, is_system, sort_key, archived, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?)
        """,
        (
            pid, ds_id, clean_key, clean_name, (description or "").strip()[:400],
            prop_type, json.dumps(norm_cfg, ensure_ascii=False),
            1 if is_required else 0, 1 if is_unique else 0, 1 if is_system else 0,
            skey, ts, ts,
        ),
    )

    # Atomic dual-property relation pairing
    if prop_type == "relation" and norm_cfg.get("sync_type") == "dual" and not _skip_dual_pair:
        rev_name = str((config or {}).get("synced_property_name") or ds["name"])
        rev_key = str((config or {}).get("synced_property_key") or f"rel_{ds['slug']}")
        rev_prop = add_property(
            conn,
            norm_cfg["target_data_source_id"],
            name=rev_name,
            prop_type="relation",
            key=rev_key,
            config={
                "target_data_source_id": ds_id,
                "sync_type": "dual",
                "synced_property_id": pid,
            },
            actor=actor,
            _skip_dual_pair=True,
        )
        norm_cfg["synced_property_id"] = rev_prop["id"]
        conn.execute(
            "UPDATE properties SET config_json = ? WHERE id = ?",
            (json.dumps(norm_cfg, ensure_ascii=False), pid),
        )

    conn.execute(
        "UPDATE data_sources SET schema_version = schema_version + 1, updated_at = ? WHERE id = ?",
        (ts, ds_id),
    )
    _record_event(conn, ds_id, "schema.property_added", {"property_id": pid, "key": clean_key, "type": prop_type}, actor)
    row = dict(conn.execute("SELECT * FROM properties WHERE id = ?", (pid,)).fetchone())
    row["config"] = json.loads(row.pop("config_json") or "{}")
    return row


def update_property(
    conn: sqlite3.Connection,
    prop_id: str,
    *,
    name: str | None = None,
    description: str | None = None,
    config: dict[str, Any] | None = None,
    is_required: bool | None = None,
    is_unique: bool | None = None,
    archived: bool | None = None,
    sort_key: str | None = None,
    actor: str = "user",
) -> dict[str, Any]:
    row = conn.execute("SELECT * FROM properties WHERE id = ?", (prop_id,)).fetchone()
    if not row:
        raise SchemaError(f"Property not found: {prop_id!r}")
    if row["type"] == "title" and archived is True:
        raise SchemaError("Cannot archive the primary title property")

    cur_cfg = json.loads(row["config_json"] or "{}")
    new_cfg = cur_cfg
    if config is not None:
        try:
            new_cfg = normalize_property_config(row["type"], config)
        except PropertyValidationError as exc:
            raise SchemaError(str(exc)) from exc
        _assert_no_dependency_cycle(conn, row["data_source_id"], prop_id, row["type"], new_cfg)

    ts = _now_ms()
    conn.execute(
        """
        UPDATE properties
        SET name = ?, description = ?, config_json = ?, is_required = ?, is_unique = ?,
            archived = ?, sort_key = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            (name.strip()[:60] if name is not None else row["name"]),
            (description.strip()[:400] if description is not None else row["description"]),
            json.dumps(new_cfg, ensure_ascii=False),
            (1 if is_required else 0) if is_required is not None else row["is_required"],
            (1 if is_unique else 0) if is_unique is not None else row["is_unique"],
            (1 if archived else 0) if archived is not None else row["archived"],
            sort_key if sort_key is not None else row["sort_key"],
            ts,
            prop_id,
        ),
    )
    conn.execute(
        "UPDATE data_sources SET schema_version = schema_version + 1, updated_at = ? WHERE id = ?",
        (ts, row["data_source_id"]),
    )
    action = "schema.property_archived" if archived is True else ("schema.property_restored" if archived is False else "schema.property_updated")
    _record_event(conn, row["data_source_id"], action, {"property_id": prop_id}, actor)
    out = dict(conn.execute("SELECT * FROM properties WHERE id = ?", (prop_id,)).fetchone())
    out["config"] = json.loads(out.pop("config_json") or "{}")
    return out


def create_data_source(
    conn: sqlite3.Connection,
    *,
    name: str,
    slug: str | None = None,
    database_node_id: str | None = None,
    description: str = "",
    icon: str = "",
    subitems_enabled: bool = False,
    deps_enabled: bool = False,
    properties: list[dict[str, Any]] | None = None,
    actor: str = "user",
) -> dict[str, Any]:
    clean_name = (name or "").strip()[:80]
    if not clean_name:
        raise SchemaError("Data source name cannot be empty")
    node_id = database_node_id
    if not node_id:
        node = create_node(conn, kind="database", title=clean_name, slug=slug, icon=icon, actor=actor)
        node_id = node["id"]
    ds_id = f"ds_{uuid.uuid4().hex[:10]}"
    clean_slug = _slugify(slug or clean_name, "ds")
    if conn.execute("SELECT 1 FROM data_sources WHERE slug = ?", (clean_slug,)).fetchone():
        clean_slug = f"{clean_slug}-{uuid.uuid4().hex[:4]}"
    ts = _now_ms()
    conn.execute(
        """
        INSERT INTO data_sources(
            id, database_node_id, slug, name, description, icon,
            subitems_enabled, deps_enabled, schema_version, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
        """,
        (
            ds_id, node_id, clean_slug, clean_name, (description or "").strip()[:400], icon[:16],
            1 if subitems_enabled else 0, 1 if deps_enabled else 0, ts, ts,
        ),
    )
    prop_specs = list(properties or [])
    if not any(p.get("type") == "title" for p in prop_specs):
        prop_specs.insert(0, {"key": "title", "name": "名称", "type": "title", "is_system": True})
    for spec in prop_specs:
        add_property(
            conn,
            ds_id,
            name=str(spec.get("name") or spec.get("key") or "未命名"),
            prop_type=str(spec["type"]),
            key=spec.get("key"),
            description=str(spec.get("description") or ""),
            config=spec.get("config"),
            is_required=bool(spec.get("is_required", False)),
            is_unique=bool(spec.get("is_unique", False)),
            is_system=bool(spec.get("is_system", False)),
            actor=actor,
        )
    return get_data_source(conn, ds_id)


def get_data_source(
    conn: sqlite3.Connection, ds_id_or_slug: str, *, include_archived_props: bool = False
) -> dict[str, Any]:
    row = conn.execute(
        "SELECT * FROM data_sources WHERE id = ? OR slug = ?", (ds_id_or_slug, ds_id_or_slug)
    ).fetchone()
    if not row:
        raise SchemaError(f"Data source not found: {ds_id_or_slug!r}")
    out = dict(row)
    out["properties"] = _load_ds_properties(conn, row["id"], include_archived=include_archived_props)
    out["templates"] = list_templates(conn, row["id"])
    return out


def create_template(
    conn: sqlite3.Connection,
    ds_id: str,
    *,
    name: str,
    title_pattern: str = "",
    preset_props: dict[str, Any] | None = None,
    body_md_skeleton: str = "",
    icon: str = "",
    set_default: bool = False,
) -> dict[str, Any]:
    if not conn.execute("SELECT 1 FROM data_sources WHERE id = ?", (ds_id,)).fetchone():
        raise SchemaError(f"Data source not found: {ds_id!r}")
    tid = f"tpl_{uuid.uuid4().hex[:8]}"
    ts = _now_ms()
    skey = _next_sort_key(conn, "templates", "data_source_id = ?", (ds_id,))
    conn.execute(
        """
        INSERT INTO templates(id, data_source_id, name, icon, title_pattern, preset_props_json, body_md_skeleton, sort_key, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            tid, ds_id, (name or "").strip()[:80], icon[:16], title_pattern[:160],
            json.dumps(preset_props or {}, ensure_ascii=False), body_md_skeleton, skey, ts,
        ),
    )
    if set_default:
        conn.execute(
            "UPDATE data_sources SET default_template_id = ?, updated_at = ? WHERE id = ?", (tid, ts, ds_id)
        )
    row = dict(conn.execute("SELECT * FROM templates WHERE id = ?", (tid,)).fetchone())
    row["preset_props"] = json.loads(row.pop("preset_props_json") or "{}")
    return row


def list_templates(conn: sqlite3.Connection, ds_id: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT * FROM templates WHERE data_source_id = ? ORDER BY sort_key ASC", (ds_id,)
    ).fetchall()
    out: list[dict[str, Any]] = []
    for r in rows:
        d = dict(r)
        d["preset_props"] = json.loads(d.pop("preset_props_json") or "{}")
        out.append(d)
    return out


def get_workspace_digest(conn: sqlite3.Connection) -> dict[str, Any]:
    """Return a compact, AI-friendly summary of all active data sources, schemas, and views."""
    ds_rows = conn.execute(
        "SELECT id, slug, name, description, subitems_enabled, deps_enabled FROM data_sources WHERE lifecycle = 'active' ORDER BY created_at ASC"
    ).fetchall()
    digest_sources: list[dict[str, Any]] = []
    for ds in ds_rows:
        props = _load_ds_properties(conn, ds["id"], include_archived=False)
        compact_props = []
        for p in props:
            item: dict[str, Any] = {"key": p["key"], "name": p["name"], "type": p["type"]}
            if p["description"]:
                item["desc"] = p["description"]
            if p["type"] in ("select", "multi_select", "status"):
                item["options"] = [o["name"] for o in p["config"].get("options") or []]
                if p["config"].get("strict_options"):
                    item["strict"] = True
            elif p["type"] == "relation":
                item["target_ds"] = p["config"].get("target_data_source_id")
            compact_props.append(item)
        views = [
            {"slug": v["slug"], "name": v["name"], "type": v["view_type"]}
            for v in conn.execute(
                "SELECT slug, name, view_type FROM views WHERE data_source_id = ? ORDER BY sort_key ASC",
                (ds["id"],),
            ).fetchall()
        ]
        digest_sources.append({
            "id": ds["id"],
            "slug": ds["slug"],
            "name": ds["name"],
            "description": ds["description"],
            "properties": compact_props,
            "views": views,
        })
    return {"data_sources": digest_sources}
