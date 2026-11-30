"""Stage 5b: Zero-quota read-only semantic SQL views (`mode=ro`) & open Markdown/CSV/JSON snapshot export."""
from __future__ import annotations

import csv
import json
import re
import sqlite3
from pathlib import Path
from typing import Any

from .schema_service import _load_ds_properties
from .storage import PRIVATE_SCOPE, repo_session

_SAFE_IDENT_RE = re.compile(r"[^a-zA-Z0-9_]+")
_SAFE_FNAME_RE = re.compile(r"[^\w\u4e00-\u9fff-]+")
_ALLOWED_SQL_PREFIX = re.compile(r"^\s*(SELECT|WITH)\b", re.IGNORECASE)


def _ident(raw: str) -> str:
    s = _SAFE_IDENT_RE.sub("_", (raw or "").strip()).strip("_")
    if not s or s[0].isdigit():
        s = f"c_{s}"
    return s[:48]


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _create_semantic_temp_views(conn: sqlite3.Connection) -> list[str]:
    """Create `TEMP VIEW v_<slug>` per active data source mapping `prop_id` -> readable `key`."""
    created: list[str] = []
    ds_rows = conn.execute(
        "SELECT id, slug FROM data_sources WHERE lifecycle = 'active' ORDER BY created_at ASC"
    ).fetchall()
    for ds in ds_rows:
        vname = f"v_{_ident(ds['slug'])}"
        props = _load_ds_properties(conn, ds["id"], include_archived=False)
        cols = [
            "r.id AS id",
            "r.title AS title",
            "r.lifecycle AS lifecycle",
            "r.parent_record_id AS parent_record_id",
            "r.created_at AS created_at",
            "r.updated_at AS updated_at",
        ]
        used = {"id", "title", "lifecycle", "parent_record_id", "created_at", "updated_at"}
        for p in props:
            if p["type"] == "title":
                continue
            cname = _ident(p["key"])
            if cname in used:
                cname = f"p_{cname}"
            used.add(cname)
            pid = p["id"]
            if p["type"] in ("rollup", "formula"):
                expr = f"(SELECT cc.value_json FROM record_computed_cache cc WHERE cc.record_id = r.id AND cc.property_id = '{pid}')"
            elif p["type"] in ("select", "status"):
                expr = f"(SELECT pi.val_text FROM record_prop_index pi WHERE pi.record_id = r.id AND pi.property_id = '{pid}' AND pi.seq = 0)"
            elif p["type"] == "date":
                expr = f"(SELECT pi.val_date_start FROM record_prop_index pi WHERE pi.record_id = r.id AND pi.property_id = '{pid}' AND pi.seq = 0)"
            elif p["type"] == "number":
                expr = f"(SELECT pi.val_num FROM record_prop_index pi WHERE pi.record_id = r.id AND pi.property_id = '{pid}' AND pi.seq = 0)"
            elif p["type"] == "checkbox":
                expr = f"COALESCE((SELECT pi.val_bool FROM record_prop_index pi WHERE pi.record_id = r.id AND pi.property_id = '{pid}' AND pi.seq = 0), 0)"
            else:
                expr = f"json_extract(r.props_json, '$.\"{pid}\"')"
            cols.append(f"{expr} AS {_quote_ident(cname)}")

        conn.execute(f"DROP VIEW IF EXISTS temp.{_quote_ident(vname)}")
        conn.execute(
            f"CREATE TEMP VIEW {_quote_ident(vname)} AS SELECT {', '.join(cols)} FROM records r WHERE r.data_source_id = '{ds['id']}'"
        )
        created.append(vname)
    return created


def run_readonly_sql(
    user_id: str,
    sql: str,
    *,
    params: list[Any] | None = None,
    scope: str = PRIVATE_SCOPE,
    max_rows: int = 500,
) -> dict[str, Any]:
    """Execute a zero-quota read-only SQL query against `mode=ro` repo with semantic `v_<slug>` views."""
    clean_sql = (sql or "").strip()
    if not _ALLOWED_SQL_PREFIX.match(clean_sql):
        raise ValueError("Read-only SQL only permits SELECT or WITH queries")
    with repo_session(user_id, scope=scope, readonly=True) as conn:
        views = _create_semantic_temp_views(conn)
        cur = conn.execute(clean_sql, params or [])
        cols = [d[0] for d in (cur.description or [])]
        fetched = cur.fetchmany(max(1, min(max_rows, 2000)) + 1)
        truncated = len(fetched) > max_rows
        rows = [dict(zip(cols, r)) for r in fetched[:max_rows]]
    return {
        "views": views,
        "columns": cols,
        "rows": rows,
        "row_count": len(rows),
        "truncated": truncated,
    }


def _yaml_scalar(val: Any) -> str:
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, (int, float)):
        return str(val)
    return json.dumps(val, ensure_ascii=False)


def export_snapshot_bundle(conn: sqlite3.Connection, out_dir: Path) -> dict[str, Any]:
    """Export the entire repository as open, lock-in-free JSON manifest + CSV + YAML-Markdown files."""
    out_dir.mkdir(parents=True, exist_ok=True)
    tables_to_dump = (
        "nodes", "data_sources", "properties", "templates", "views",
        "view_embeds", "automations", "records", "record_relations", "record_dependencies",
    )
    manifest: dict[str, Any] = {
        t: [dict(r) for r in conn.execute(f"SELECT * FROM {t}").fetchall()]
        for t in tables_to_dump
    }
    manifest_path = out_dir / "_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    total_records = 0
    for ds in manifest["data_sources"]:
        ds_id, slug = ds["id"], ds["slug"]
        ds_dir = out_dir / slug
        ds_dir.mkdir(parents=True, exist_ok=True)
        props = _load_ds_properties(conn, ds_id, include_archived=False)
        recs = [r for r in manifest["records"] if r["data_source_id"] == ds_id]
        total_records += len(recs)

        csv_cols = ["id", "title", "lifecycle", *[p["key"] for p in props if p["type"] != "title"]]
        with (ds_dir / "index.csv").open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(csv_cols)
            for rec in recs:
                pmap = json.loads(rec["props_json"] or "{}")
                row_vals = [rec["id"], rec["title"], rec["lifecycle"]]
                fm_lines = ["---", f"id: {rec['id']}", f"title: {_yaml_scalar(rec['title'])}", f"lifecycle: {rec['lifecycle']}"]
                for p in props:
                    if p["type"] == "title":
                        continue
                    v = pmap.get(p["id"])
                    row_vals.append(json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else ("" if v is None else str(v)))
                    fm_lines.append(f"{p['key']}: {_yaml_scalar(v)}")
                fm_lines.append("---")
                writer.writerow(row_vals)

                safe_title = _SAFE_FNAME_RE.sub("_", rec["title"] or "untitled").strip("_")[:40] or "untitled"
                md_text = "\n".join(fm_lines) + "\n\n" + (rec["body_md"] or "") + "\n"
                (ds_dir / f"{rec['id']}-{safe_title}.md").write_text(md_text, encoding="utf-8")

    return {
        "manifest_path": str(manifest_path),
        "data_sources": len(manifest["data_sources"]),
        "records": total_records,
    }
