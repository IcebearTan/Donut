"""Stage 5a: Declarative View CRUD & parameterized Query AST compiler.

Compiles nested `and`/`or` filters (including UTC+8 relative dates, cross-day windows,
status workflow groups, `$context_record_id` self-referential filters, relations, FTS5,
and computed cache) into indexed SQLite queries with sorting, 2-level grouping, and aggregations.
"""
from __future__ import annotations

import datetime
import json
import sqlite3
import time
import uuid
from typing import Any

from .records_service import _hydrate_record, _prop_lookup
from .schema_service import _next_sort_key, get_data_source
from .types import today_cn_str


class QueryError(ValueError):
    """Raised when a saved view or query AST is malformed."""


def _now_ms() -> int:
    return int(time.time() * 1000)


def _resolve_relative_date(val: Any, ref_today: str) -> str:
    if isinstance(val, dict) and "relative" in val:
        token = str(val["relative"]).strip().lower()
    elif isinstance(val, str) and val.startswith("$"):
        token = val[1:].strip().lower()
    else:
        return str(val or "")[:10]
    base = datetime.date.fromisoformat(ref_today)
    if token == "today":
        return base.isoformat()
    if token == "tomorrow":
        return (base + datetime.timedelta(days=1)).isoformat()
    if token == "yesterday":
        return (base - datetime.timedelta(days=1)).isoformat()
    if token == "week_start":
        return (base - datetime.timedelta(days=base.weekday())).isoformat()
    if token == "week_end":
        return (base + datetime.timedelta(days=6 - base.weekday())).isoformat()
    if token == "next_7_days":
        return (base + datetime.timedelta(days=7)).isoformat()
    if token == "past_7_days":
        return (base - datetime.timedelta(days=7)).isoformat()
    raise QueryError(f"Unsupported relative date token: {token!r}")


def _resolve_option_id(pdef: dict[str, Any], token: Any) -> str:
    s = str(token or "")
    for o in (pdef.get("config") or {}).get("options") or []:
        if o["id"] == s or o["name"] == s:
            return o["id"]
    return s


def _compile_leaf(
    leaf: dict[str, Any],
    ds_id: str,
    props_by_id: dict[str, dict[str, Any]],
    alias: dict[str, str],
    ref_today: str,
    context_record_id: str | None,
) -> tuple[str, list[Any]]:
    prop_token = str(leaf.get("property") or "")
    op = str(leaf.get("op") or leaf.get("operator") or "eq").strip().lower()
    val = leaf.get("value")
    if val == "$context_record_id":
        val = context_record_id

    if prop_token in ("lifecycle", "parent_record_id", "title"):
        col = f"r.{prop_token}"
        if op in ("eq", "is"):
            return f"{col} = ?", [val]
        if op == "is_empty":
            return f"({col} IS NULL OR {col} = '')", []
        if op == "is_not_empty":
            return f"({col} IS NOT NULL AND {col} != '')", []

    pid = alias.get(prop_token)
    if not pid:
        raise QueryError(f"Unknown filter property: {prop_token!r}")
    pdef = props_by_id[pid]
    ptype = pdef["type"]

    # Relations
    if ptype == "relation":
        if op == "relation_is_empty" or op == "is_empty":
            return "NOT EXISTS (SELECT 1 FROM record_relations rr WHERE rr.source_record_id = r.id AND rr.property_id = ?)", [pid]
        if op == "relation_is_not_empty" or op == "is_not_empty":
            return "EXISTS (SELECT 1 FROM record_relations rr WHERE rr.source_record_id = r.id AND rr.property_id = ?)", [pid]
        if op in ("relation_contains", "contains", "eq"):
            return "EXISTS (SELECT 1 FROM record_relations rr WHERE rr.source_record_id = r.id AND rr.property_id = ? AND rr.target_record_id = ?)", [pid, str(val or "")]
        if op == "relation_not_contains":
            return "NOT EXISTS (SELECT 1 FROM record_relations rr WHERE rr.source_record_id = r.id AND rr.property_id = ? AND rr.target_record_id = ?)", [pid, str(val or "")]
        raise QueryError(f"Unsupported relation op: {op!r}")

    # Computed (rollup / formula)
    if ptype in ("rollup", "formula"):
        if op in ("eq", "computed_eq"):
            return "EXISTS (SELECT 1 FROM record_computed_cache cc WHERE cc.record_id = r.id AND cc.property_id = ? AND cc.sort_text = ?)", [pid, str(val)]
        if op in ("gt", "computed_gt"):
            return "EXISTS (SELECT 1 FROM record_computed_cache cc WHERE cc.record_id = r.id AND cc.property_id = ? AND cc.sort_num > ?)", [pid, float(val)]
        if op in ("lt", "computed_lt"):
            return "EXISTS (SELECT 1 FROM record_computed_cache cc WHERE cc.record_id = r.id AND cc.property_id = ? AND cc.sort_num < ?)", [pid, float(val)]
        raise QueryError(f"Unsupported computed op: {op!r}")

    # Status workflow groups
    if op in ("status_group_is", "status_group_is_not"):
        grp_ids = list(((pdef.get("config") or {}).get("groups") or {}).get(str(val), []))
        if not grp_ids:
            return ("1 = 0" if op == "status_group_is" else "1 = 1"), []
        ph = ",".join("?" for _ in grp_ids)
        clause = f"EXISTS (SELECT 1 FROM record_prop_index pi WHERE pi.record_id = r.id AND pi.data_source_id = ? AND pi.property_id = ? AND pi.val_option_id IN ({ph}))"
        return (clause if op == "status_group_is" else f"NOT {clause}"), [ds_id, pid, *grp_ids]

    # Empty / non-empty via shadow index
    if op == "is_empty":
        return "NOT EXISTS (SELECT 1 FROM record_prop_index pi WHERE pi.record_id = r.id AND pi.data_source_id = ? AND pi.property_id = ?)", [ds_id, pid]
    if op == "is_not_empty":
        return "EXISTS (SELECT 1 FROM record_prop_index pi WHERE pi.record_id = r.id AND pi.data_source_id = ? AND pi.property_id = ?)", [ds_id, pid]

    # Checkbox
    if ptype == "checkbox" or op == "checkbox_is":
        want = 1 if bool(val) else 0
        if want == 0:
            return "NOT EXISTS (SELECT 1 FROM record_prop_index pi WHERE pi.record_id = r.id AND pi.data_source_id = ? AND pi.property_id = ? AND pi.val_bool = 1)", [ds_id, pid]
        return "EXISTS (SELECT 1 FROM record_prop_index pi WHERE pi.record_id = r.id AND pi.data_source_id = ? AND pi.property_id = ? AND pi.val_bool = 1)", [ds_id, pid]

    # Select / Multi-select / Status option
    if ptype in ("select", "multi_select", "status") or op in ("enum_is", "enum_is_not", "enum_contains"):
        oid = _resolve_option_id(pdef, val)
        ex = "EXISTS (SELECT 1 FROM record_prop_index pi WHERE pi.record_id = r.id AND pi.data_source_id = ? AND pi.property_id = ? AND pi.val_option_id = ?)"
        if op in ("enum_is_not", "neq"):
            return f"NOT {ex}", [ds_id, pid, oid]
        return ex, [ds_id, pid, oid]

    # Date & Cross-day window
    if ptype == "date":
        d = _resolve_relative_date(val, ref_today)
        base = "EXISTS (SELECT 1 FROM record_prop_index pi WHERE pi.record_id = r.id AND pi.data_source_id = ? AND pi.property_id = ? AND "
        if op in ("date_is", "eq"):
            return base + "pi.val_date_start = ?)", [ds_id, pid, d]
        if op == "date_window_contains":
            return base + "pi.val_date_start <= ? AND pi.val_date_end >= ?)", [ds_id, pid, d, d]
        if op in ("date_before", "lt"):
            return base + "pi.val_date_end < ?)", [ds_id, pid, d]
        if op in ("date_on_or_before", "lte"):
            return base + "pi.val_date_start <= ?)", [ds_id, pid, d]
        if op in ("date_after", "gt"):
            return base + "pi.val_date_start > ?)", [ds_id, pid, d]
        if op in ("date_on_or_after", "gte"):
            return base + "pi.val_date_end >= ?)", [ds_id, pid, d]
        raise QueryError(f"Unsupported date op: {op!r}")

    # Numbers
    if ptype == "number":
        cmp_map = {"eq": "=", "neq": "!=", "gt": ">", "gte": ">=", "lt": "<", "lte": "<=", "num_gt": ">", "num_gte": ">=", "num_lt": "<", "num_lte": "<="}
        sql_op = cmp_map.get(op)
        if not sql_op:
            raise QueryError(f"Unsupported number op: {op!r}")
        return f"EXISTS (SELECT 1 FROM record_prop_index pi WHERE pi.record_id = r.id AND pi.data_source_id = ? AND pi.property_id = ? AND pi.val_num {sql_op} ?)", [ds_id, pid, float(val)]

    # Text fallback
    if op == "contains":
        return "EXISTS (SELECT 1 FROM record_prop_index pi WHERE pi.record_id = r.id AND pi.data_source_id = ? AND pi.property_id = ? AND pi.val_text LIKE ?)", [ds_id, pid, f"%{val}%"]
    if op in ("neq", "not_eq"):
        return "NOT EXISTS (SELECT 1 FROM record_prop_index pi WHERE pi.record_id = r.id AND pi.data_source_id = ? AND pi.property_id = ? AND pi.val_text = ?)", [ds_id, pid, str(val)]
    return "EXISTS (SELECT 1 FROM record_prop_index pi WHERE pi.record_id = r.id AND pi.data_source_id = ? AND pi.property_id = ? AND pi.val_text = ?)", [ds_id, pid, str(val)]


def _compile_filter(
    node: dict[str, Any] | None,
    ds_id: str,
    props_by_id: dict[str, dict[str, Any]],
    alias: dict[str, str],
    ref_today: str,
    context_record_id: str | None,
) -> tuple[str, list[Any]]:
    if not node:
        return "1 = 1", []
    if "filters" in node:
        logic = " OR " if str(node.get("operator") or "and").lower() == "or" else " AND "
        parts: list[str] = []
        params: list[Any] = []
        for child in node.get("filters") or []:
            sql, p = _compile_filter(child, ds_id, props_by_id, alias, ref_today, context_record_id)
            parts.append(f"({sql})")
            params.extend(p)
        return (logic.join(parts) if parts else "1 = 1"), params
    return _compile_leaf(node, ds_id, props_by_id, alias, ref_today, context_record_id)


def create_view(
    conn: sqlite3.Connection,
    ds_id_or_slug: str,
    *,
    name: str,
    slug: str,
    view_type: str = "table",
    filter_ast: dict[str, Any] | None = None,
    sorts: list[dict[str, Any]] | None = None,
    group_cfg: dict[str, Any] | None = None,
    aggregations: list[dict[str, Any]] | None = None,
    format_cfg: dict[str, Any] | None = None,
    is_default: bool = False,
) -> dict[str, Any]:
    ds = get_data_source(conn, ds_id_or_slug)
    vid = f"view_{uuid.uuid4().hex[:8]}"
    skey = _next_sort_key(conn, "views", "data_source_id = ?", (ds["id"],))
    conn.execute(
        """
        INSERT INTO views(
            id, data_source_id, slug, name, view_type, filter_json, sort_json,
            group_json, aggregations_json, format_json, is_default, sort_key, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            vid, ds["id"], slug.strip()[:48], name.strip()[:80], view_type,
            json.dumps(filter_ast or {}, ensure_ascii=False),
            json.dumps(sorts or [], ensure_ascii=False),
            json.dumps(group_cfg or {}, ensure_ascii=False),
            json.dumps(aggregations or [], ensure_ascii=False),
            json.dumps(format_cfg or {}, ensure_ascii=False),
            1 if is_default else 0, skey, _now_ms(),
        ),
    )
    return dict(conn.execute("SELECT * FROM views WHERE id = ?", (vid,)).fetchone())


def query_data_source(
    conn: sqlite3.Connection,
    ds_id_or_slug: str,
    *,
    filter_ast: dict[str, Any] | None = None,
    sorts: list[dict[str, Any]] | None = None,
    group_by: str | None = None,
    sub_group_by: str | None = None,
    aggregations: list[dict[str, Any]] | None = None,
    lifecycle: str = "active",
    search: str | None = None,
    context_record_id: str | None = None,
    ref_today: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    ds = get_data_source(conn, ds_id_or_slug)
    ds_id = ds["id"]
    props_by_id, alias = _prop_lookup(ds["properties"])
    today = ref_today or today_cn_str()

    where_clauses = ["r.data_source_id = ?"]
    params: list[Any] = [ds_id]
    if lifecycle != "all":
        where_clauses.append("r.lifecycle = ?")
        params.append(lifecycle)
    if search and search.strip():
        where_clauses.append("r.id IN (SELECT record_id FROM records_fts WHERE data_source_id = ? AND records_fts MATCH ?)")
        params.extend([ds_id, search.strip()])
    if filter_ast:
        f_sql, f_params = _compile_filter(filter_ast, ds_id, props_by_id, alias, today, context_record_id)
        where_clauses.append(f"({f_sql})")
        params.extend(f_params)

    order_parts: list[str] = []
    for s in sorts or []:
        ptok = str(s.get("property") or "")
        direction = "DESC" if str(s.get("direction") or "asc").lower().startswith("desc") else "ASC"
        if ptok in ("created_at", "updated_at", "sort_key", "title"):
            order_parts.append(f"r.{ptok} {direction}")
            continue
        pid = alias.get(ptok)
        if not pid:
            continue
        ptype = props_by_id[pid]["type"]
        if ptype == "number":
            order_parts.append(f"(SELECT pi.val_num FROM record_prop_index pi WHERE pi.record_id = r.id AND pi.property_id = '{pid}' AND pi.seq = 0) {direction} NULLS LAST")
        elif ptype == "date":
            order_parts.append(f"(SELECT pi.val_date_start FROM record_prop_index pi WHERE pi.record_id = r.id AND pi.property_id = '{pid}' AND pi.seq = 0) {direction} NULLS LAST")
        elif ptype in ("rollup", "formula"):
            order_parts.append(f"(SELECT cc.sort_num FROM record_computed_cache cc WHERE cc.record_id = r.id AND cc.property_id = '{pid}') {direction} NULLS LAST")
        else:
            order_parts.append(f"(SELECT pi.val_text FROM record_prop_index pi WHERE pi.record_id = r.id AND pi.property_id = '{pid}' AND pi.seq = 0) {direction} NULLS LAST")
    order_parts.append("r.sort_key ASC")

    where_sql = " AND ".join(where_clauses)
    total = int(conn.execute(f"SELECT COUNT(*) AS c FROM records r WHERE {where_sql}", params).fetchone()["c"])
    rows = conn.execute(
        f"SELECT r.* FROM records r WHERE {where_sql} ORDER BY {', '.join(order_parts)} LIMIT ? OFFSET ?",
        [*params, max(1, min(limit, 500)), max(0, offset)],
    ).fetchall()
    items = [_hydrate_record(conn, r) for r in rows]

    out: dict[str, Any] = {
        "data_source_id": ds_id,
        "total": total,
        "has_more": (offset + len(items)) < total,
        "records": items,
    }
    if group_by:
        groups: dict[str, Any] = {}
        for rec in items:
            gval = rec["props_by_key"].get(group_by)
            gkey = str(gval[0] if isinstance(gval, list) and gval else (gval if gval not in (None, "", []) else "_empty"))
            if sub_group_by:
                sval = rec["props_by_key"].get(sub_group_by)
                skey = str(sval[0] if isinstance(sval, list) and sval else (sval if sval not in (None, "", []) else "_empty"))
                groups.setdefault(gkey, {}).setdefault(skey, []).append(rec["id"])
            else:
                groups.setdefault(gkey, []).append(rec["id"])
        out["groups"] = groups
    if aggregations:
        agg_out: dict[str, Any] = {}
        for a in aggregations:
            pkey, fn = str(a.get("property") or ""), str(a.get("fn") or "count")
            vals = [rec["props_by_key"].get(pkey) for rec in items]
            if fn == "count":
                agg_out[f"{pkey}:count"] = len(items)
            elif fn == "sum":
                agg_out[f"{pkey}:sum"] = sum(float(v) for v in vals if isinstance(v, (int, float)) and not isinstance(v, bool))
            elif fn == "percent_checked":
                agg_out[f"{pkey}:percent_checked"] = round(sum(1 for v in vals if v is True) / len(items) * 100, 2) if items else 0.0
        out["aggregations"] = agg_out
    return out


def query_view(
    conn: sqlite3.Connection,
    view_id_or_slug: str,
    ds_id_or_slug: str | None = None,
    *,
    override_filter: dict[str, Any] | None = None,
    context_record_id: str | None = None,
    ref_today: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    if ds_id_or_slug:
        ds = get_data_source(conn, ds_id_or_slug)
        vrow = conn.execute(
            "SELECT * FROM views WHERE data_source_id = ? AND (id = ? OR slug = ?)",
            (ds["id"], view_id_or_slug, view_id_or_slug),
        ).fetchone()
    else:
        vrow = conn.execute("SELECT * FROM views WHERE id = ? OR slug = ?", (view_id_or_slug, view_id_or_slug)).fetchone()
    if not vrow:
        raise QueryError(f"View not found: {view_id_or_slug!r}")

    saved_filter = json.loads(vrow["filter_json"] or "{}")
    if saved_filter and override_filter:
        merged_filter: dict[str, Any] | None = {"operator": "and", "filters": [saved_filter, override_filter]}
    else:
        merged_filter = override_filter or saved_filter or None
    grp = json.loads(vrow["group_json"] or "{}")
    res = query_data_source(
        conn,
        vrow["data_source_id"],
        filter_ast=merged_filter,
        sorts=json.loads(vrow["sort_json"] or "[]"),
        group_by=grp.get("group_by"),
        sub_group_by=grp.get("sub_group_by"),
        aggregations=json.loads(vrow["aggregations_json"] or "[]"),
        context_record_id=context_record_id,
        ref_today=ref_today,
        limit=limit,
        offset=offset,
    )
    res["view"] = {"id": vrow["id"], "slug": vrow["slug"], "name": vrow["name"], "view_type": vrow["view_type"]}
    return res
