"""Stage 4b: Rollup SQL aggregator, topological Formula evaluation, and materialized compute cache."""
from __future__ import annotations

import json
import sqlite3
import time
from typing import Any

from .formula_ast import FormulaError, evaluate_formula
from .schema_service import _load_ds_properties, _resolve_prop_ref


def _now_ms() -> int:
    return int(time.time() * 1000)


def _display_prop_value(pdef: dict[str, Any], raw_val: Any) -> Any:
    """Resolve `select`/`status`/`multi_select` option IDs to human names for formulas & rollups."""
    if raw_val is None:
        return None
    ptype = pdef["type"]
    if ptype in ("select", "status"):
        nmap = {o["id"]: o["name"] for o in (pdef["config"].get("options") or [])}
        return nmap.get(str(raw_val), raw_val)
    if ptype == "multi_select" and isinstance(raw_val, list):
        nmap = {o["id"]: o["name"] for o in (pdef["config"].get("options") or [])}
        return [nmap.get(str(x), x) for x in raw_val]
    return raw_val


def _eval_rollup(
    conn: sqlite3.Connection,
    rec_id: str,
    pdef: dict[str, Any],
    ds_props: list[dict[str, Any]],
) -> Any:
    cfg = pdef["config"]
    rel_p = _resolve_prop_ref(ds_props, str(cfg.get("relation_property_id") or ""))
    if not rel_p or rel_p["type"] != "relation":
        return None
    tgt_ds = str(rel_p["config"].get("target_data_source_id") or "")
    tgt_props = _load_ds_properties(conn, tgt_ds, include_archived=True)
    tgt_p = _resolve_prop_ref(tgt_props, str(cfg.get("target_property_id") or ""))
    if not tgt_p:
        return None

    rel_rows = conn.execute(
        """
        SELECT r.id, r.props_json, r.lifecycle
        FROM record_relations rr
        JOIN records r ON r.id = rr.target_record_id
        WHERE rr.source_record_id = ? AND rr.property_id = ? AND r.lifecycle = 'active'
        ORDER BY rr.sort_key ASC
        """,
        (rec_id, rel_p["id"]),
    ).fetchall()

    agg = str(cfg.get("aggregation") or "count")
    if agg == "count":
        return len(rel_rows)

    raw_vals: list[Any] = []
    for r in rel_rows:
        pmap = json.loads(r["props_json"] or "{}")
        raw_vals.append(pmap.get(tgt_p["id"]))

    non_empty = [v for v in raw_vals if v not in (None, "", [])]
    if agg == "count_values":
        return len(non_empty)
    if agg == "count_empty":
        return len(raw_vals) - len(non_empty)
    if agg == "count_unique":
        return len({json.dumps(v, sort_keys=True, ensure_ascii=False) for v in non_empty})
    if agg == "percent_checked":
        if not raw_vals:
            return 0.0
        checked = sum(1 for v in raw_vals if v is True)
        return round((checked / len(raw_vals)) * 100.0, 2)
    if agg == "percent_by_group" and tgt_p["type"] == "status":
        if not raw_vals:
            return 0.0
        comp_ids = set((tgt_p["config"].get("groups") or {}).get("complete") or [])
        done = sum(1 for v in raw_vals if v in comp_ids)
        return round((done / len(raw_vals)) * 100.0, 2)
    if agg in ("sum", "avg", "min", "max"):
        nums = [float(v) for v in non_empty if isinstance(v, (int, float)) and not isinstance(v, bool)]
        if not nums:
            return 0 if agg == "sum" else None
        if agg == "sum":
            return sum(nums)
        if agg == "avg":
            return round(sum(nums) / len(nums), 4)
        return min(nums) if agg == "min" else max(nums)
    if agg in ("earliest_date", "latest_date"):
        dates = []
        for v in non_empty:
            if isinstance(v, dict) and v.get("start"):
                dates.append(str(v["start"])[:10])
            elif isinstance(v, str) and len(v) >= 10:
                dates.append(v[:10])
        if not dates:
            return None
        return min(dates) if agg == "earliest_date" else max(dates)
    if agg == "show_original":
        return [_display_prop_value(tgt_p, v) for v in non_empty]
    return None


def _sort_projections(val: Any) -> tuple[str | None, float | None]:
    if val is None:
        return None, None
    if isinstance(val, bool):
        return ("1" if val else "0"), (1.0 if val else 0.0)
    if isinstance(val, (int, float)):
        return str(val), float(val)
    if isinstance(val, dict) and val.get("start"):
        return str(val["start"]), None
    if isinstance(val, list):
        return ", ".join(str(x) for x in val), float(len(val))
    return str(val), None


def recompute_record(
    conn: sqlite3.Connection,
    record_id: str,
    *,
    propagate_related: bool = True,
    ref_today: str | None = None,
) -> dict[str, Any]:
    """Recompute all rollup & formula properties for `record_id` and update `record_computed_cache`."""
    row = conn.execute("SELECT id, data_source_id, title, props_json FROM records WHERE id = ?", (record_id,)).fetchone()
    if not row:
        return {}
    ds_id = row["data_source_id"]
    ds_props = _load_ds_properties(conn, ds_id, include_archived=True)
    raw_props = json.loads(row["props_json"] or "{}")

    computed: dict[str, Any] = {}
    ts = _now_ms()

    # Pass 1: Rollups first
    for p in ds_props:
        if p["archived"] or p["type"] != "rollup":
            continue
        val = _eval_rollup(conn, record_id, p, ds_props)
        computed[p["id"]] = val

    # Pass 2: Formulas (iterative pass to respect intra-table formula-to-formula references)
    formula_props = [p for p in ds_props if not p["archived"] and p["type"] == "formula"]
    by_alias: dict[str, dict[str, Any]] = {}
    for p in ds_props:
        by_alias[p["id"]] = p
        by_alias[p["key"]] = p
        by_alias[p["name"]] = p

    def _resolve(token: str) -> Any:
        p = by_alias.get(token)
        if not p:
            return None
        if p["id"] in computed:
            return computed[p["id"]]
        return _display_prop_value(p, raw_props.get(p["id"]))

    for _ in range(max(1, len(formula_props))):
        changed = False
        for p in formula_props:
            expr = str(p["config"].get("expression") or "")
            try:
                val = evaluate_formula(expr, _resolve, ref_today=ref_today)
            except FormulaError:
                val = None
            if computed.get(p["id"]) != val or p["id"] not in computed:
                computed[p["id"]] = val
                changed = True
        if not changed:
            break

    # Persist to record_computed_cache
    conn.execute("DELETE FROM record_computed_cache WHERE record_id = ?", (record_id,))
    for pid, val in computed.items():
        st, sn = _sort_projections(val)
        conn.execute(
            """
            INSERT INTO record_computed_cache(record_id, property_id, value_json, sort_text, sort_num, computed_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (record_id, pid, json.dumps(val, ensure_ascii=False), st, sn, ts),
        )

    # Propagate 1 hop to related records (e.g. Task -> Project rollup)
    if propagate_related:
        linked = conn.execute(
            """
            SELECT DISTINCT source_record_id AS rid FROM record_relations WHERE target_record_id = ?
            UNION
            SELECT DISTINCT target_record_id AS rid FROM record_relations WHERE source_record_id = ?
            """,
            (record_id, record_id),
        ).fetchall()
        for lr in linked:
            if lr["rid"] != record_id:
                recompute_record(conn, lr["rid"], propagate_related=False, ref_today=ref_today)

    return computed


def recompute_data_source(
    conn: sqlite3.Connection, ds_id: str, *, ref_today: str | None = None
) -> int:
    rows = conn.execute(
        "SELECT id FROM records WHERE data_source_id = ? AND lifecycle = 'active'", (ds_id,)
    ).fetchall()
    for r in rows:
        recompute_record(conn, r["id"], propagate_related=False, ref_today=ref_today)
    return len(rows)


def get_computed_values(conn: sqlite3.Connection, record_id: str) -> dict[str, Any]:
    rows = conn.execute(
        "SELECT property_id, value_json FROM record_computed_cache WHERE record_id = ?", (record_id,)
    ).fetchall()
    return {r["property_id"]: json.loads(r["value_json"]) for r in rows}
