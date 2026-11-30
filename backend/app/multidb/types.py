"""21-type property registry, canonical value validation, and shadow-index expansion.

Supports dual ID/Name resolution for enums, `strict_options` anti-pollution locks,
UTC+8 date & cross-day windows, safe Vault `files` references, and B-Tree index rows.
"""
from __future__ import annotations

import datetime
import re
import uuid
from typing import Any

TZ_CN = datetime.timezone(datetime.timedelta(hours=8))
VALID_VAULT_SCOPES = ("inbox", "artifacts", "archive")
VALID_STATUS_GROUPS = ("to_do", "in_progress", "complete")
VALID_VERIFICATION_STATES = ("verified", "pending_confirm", "expired")
VALID_ROLLUP_AGGS = (
    "count", "count_values", "count_unique", "count_empty",
    "percent_checked", "percent_by_group",
    "sum", "avg", "min", "max", "earliest_date", "latest_date", "show_original",
)
SYSTEM_READONLY_TYPES = frozenset(
    {"unique_id", "created_time", "updated_time", "created_by", "updated_by", "rollup", "formula"}
)
PROPERTY_TYPES = frozenset({
    "title", "text", "number", "checkbox", "select", "multi_select", "status",
    "date", "url", "email", "phone", "place", "files", "person", "verification",
    "relation", "rollup", "formula",
    "unique_id", "created_time", "updated_time", "created_by", "updated_by",
})

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DATETIME_RE = re.compile(r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(:\d{2})?([+-]\d{2}:\d{2}|Z)?$")
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_SAFE_URL_RE = re.compile(r"^(https?://|mailto:|/)", re.IGNORECASE)


class PropertyValidationError(ValueError):
    """Raised when a property config or cell value violates schema rules."""


def today_cn_str() -> str:
    return datetime.datetime.now(TZ_CN).strftime("%Y-%m-%d")


def now_cn_iso() -> str:
    return datetime.datetime.now(TZ_CN).isoformat(timespec="seconds")


def _new_opt_id() -> str:
    return f"opt_{uuid.uuid4().hex[:8]}"


def _normalize_options(raw_opts: Any) -> list[dict[str, str]]:
    if not isinstance(raw_opts, list):
        return []
    out: list[dict[str, str]] = []
    seen_ids: set[str] = set()
    seen_names: set[str] = set()
    for item in raw_opts:
        if isinstance(item, str):
            name = item.strip()[:48]
            oid, color = _new_opt_id(), "slate"
        elif isinstance(item, dict):
            name = str(item.get("name") or "").strip()[:48]
            oid = str(item.get("id") or "").strip()[:32] or _new_opt_id()
            color = str(item.get("color") or "slate").strip()[:24] or "slate"
        else:
            continue
        if not name or name in seen_names:
            continue
        while oid in seen_ids:
            oid = _new_opt_id()
        seen_ids.add(oid)
        seen_names.add(name)
        out.append({"id": oid, "name": name, "color": color})
    return out


def normalize_property_config(prop_type: str, config: dict[str, Any] | None) -> dict[str, Any]:
    """Validate and canonicalize TypeOption metadata for a property definition."""
    if prop_type not in PROPERTY_TYPES:
        raise PropertyValidationError(f"Unsupported property type: {prop_type!r}")
    cfg = dict(config or {})

    if prop_type in ("select", "multi_select"):
        return {
            "options": _normalize_options(cfg.get("options")),
            "strict_options": bool(cfg.get("strict_options", False)),
            "default": cfg.get("default"),
        }
    if prop_type == "status":
        opts = _normalize_options(cfg.get("options"))
        opt_ids = {o["id"] for o in opts}
        name_to_id = {o["name"]: o["id"] for o in opts}
        raw_groups = cfg.get("groups") if isinstance(cfg.get("groups"), dict) else {}
        groups: dict[str, list[str]] = {g: [] for g in VALID_STATUS_GROUPS}
        assigned: set[str] = set()
        for g in VALID_STATUS_GROUPS:
            for ref in raw_groups.get(g) or []:
                oid = ref if ref in opt_ids else name_to_id.get(str(ref))
                if oid and oid not in assigned:
                    groups[g].append(oid)
                    assigned.add(oid)
        for o in opts:
            if o["id"] not in assigned:
                groups["to_do"].append(o["id"])
        default_ref = cfg.get("default_option_id") or cfg.get("default")
        default_id = (
            default_ref if default_ref in opt_ids
            else name_to_id.get(str(default_ref), opts[0]["id"] if opts else "")
        )
        return {
            "options": opts,
            "groups": groups,
            "strict_options": bool(cfg.get("strict_options", True)),
            "default_option_id": default_id,
        }
    if prop_type == "relation":
        target_ds = str(cfg.get("target_data_source_id") or "").strip()
        if not target_ds:
            raise PropertyValidationError("Relation property requires target_data_source_id")
        sync_type = str(cfg.get("sync_type") or "single").strip().lower()
        if sync_type not in ("single", "dual"):
            raise PropertyValidationError(f"Invalid relation sync_type: {sync_type!r}")
        max_links = cfg.get("max_links")
        if max_links is not None and (not isinstance(max_links, int) or max_links < 1):
            raise PropertyValidationError("max_links must be a positive integer or null")
        return {
            "target_data_source_id": target_ds,
            "sync_type": sync_type,
            "synced_property_id": str(cfg.get("synced_property_id") or "").strip() or None,
            "max_links": max_links,
        }
    if prop_type == "rollup":
        rel_pid = str(cfg.get("relation_property_id") or "").strip()
        tgt_pid = str(cfg.get("target_property_id") or "").strip()
        agg = str(cfg.get("aggregation") or "count").strip()
        if not rel_pid or not tgt_pid:
            raise PropertyValidationError("Rollup requires relation_property_id and target_property_id")
        if agg not in VALID_ROLLUP_AGGS:
            raise PropertyValidationError(f"Unsupported rollup aggregation: {agg!r}")
        return {"relation_property_id": rel_pid, "target_property_id": tgt_pid, "aggregation": agg}
    if prop_type == "formula":
        expr = str(cfg.get("expression") or "").strip()
        if not expr:
            raise PropertyValidationError("Formula property requires a non-empty expression")
        return {"expression": expr, "result_type": str(cfg.get("result_type") or "auto")}
    if prop_type == "unique_id":
        prefix = re.sub(r"[^A-Za-z0-9_-]", "", str(cfg.get("prefix") or "REC"))[:12] or "REC"
        next_seq = int(cfg.get("next_seq") or 1)
        return {"prefix": prefix, "next_seq": max(1, next_seq)}
    return cfg


def _parse_date_str(raw: str) -> tuple[str, bool]:
    s = raw.strip()
    if _DATE_RE.fullmatch(s):
        datetime.date.fromisoformat(s)
        return s, False
    if _DATETIME_RE.fullmatch(s):
        norm = s.replace(" ", "T")
        datetime.datetime.fromisoformat(norm.replace("Z", "+00:00"))
        return norm, True
    raise PropertyValidationError(f"Invalid ISO date/datetime: {raw!r}")


def _resolve_option(
    cfg: dict[str, Any], raw_token: Any, allow_mutate: bool
) -> tuple[str, dict[str, Any] | None]:
    token = str(raw_token or "").strip()
    if not token:
        raise PropertyValidationError("Empty option value")
    opts: list[dict[str, str]] = list(cfg.get("options") or [])
    for o in opts:
        if o["id"] == token or o["name"] == token:
            return o["id"], None
    if cfg.get("strict_options", False) or not allow_mutate:
        raise PropertyValidationError(f"Unknown option {token!r} (strict_options enabled)")
    new_opt = {"id": _new_opt_id(), "name": token[:48], "color": "slate"}
    new_cfg = {**cfg, "options": [*opts, new_opt]}
    return new_opt["id"], new_cfg


def normalize_cell_value(
    prop_type: str,
    config: dict[str, Any],
    raw: Any,
    *,
    allow_mutate_config: bool = False,
) -> tuple[Any, dict[str, Any] | None]:
    """Validate and canonicalize a single cell value. Returns `(value, updated_config)`."""
    if raw is None or raw == "":
        if prop_type == "checkbox":
            return False, None
        if prop_type in ("multi_select", "files", "person", "relation"):
            return [], None
        return None, None

    if prop_type in ("title", "text"):
        limit = 200 if prop_type == "title" else 4000
        return str(raw).strip()[:limit], None

    if prop_type == "number":
        if isinstance(raw, bool):
            raise PropertyValidationError("Boolean is not a valid number")
        try:
            num = float(raw)
        except (TypeError, ValueError) as exc:
            raise PropertyValidationError(f"Invalid number: {raw!r}") from exc
        if "min" in config and config["min"] is not None and num < float(config["min"]):
            raise PropertyValidationError(f"Number {num} below min {config['min']}")
        if "max" in config and config["max"] is not None and num > float(config["max"]):
            raise PropertyValidationError(f"Number {num} above max {config['max']}")
        return (int(num) if num.is_integer() and isinstance(raw, int) else num), None

    if prop_type == "checkbox":
        if isinstance(raw, bool):
            return raw, None
        if isinstance(raw, (int, float)) and raw in (0, 1):
            return bool(raw), None
        s = str(raw).strip().lower()
        if s in ("true", "1", "yes", "__yes__"):
            return True, None
        if s in ("false", "0", "no", "__no__"):
            return False, None
        raise PropertyValidationError(f"Invalid checkbox value: {raw!r}")

    if prop_type in ("select", "status"):
        oid, updated = _resolve_option(config, raw, allow_mutate_config and prop_type == "select")
        return oid, updated

    if prop_type == "multi_select":
        items = raw if isinstance(raw, list) else [raw]
        cur_cfg = config
        mutated: dict[str, Any] | None = None
        out: list[str] = []
        for it in items:
            if it is None or str(it).strip() == "":
                continue
            oid, upd = _resolve_option(cur_cfg, it, allow_mutate_config)
            if upd is not None:
                cur_cfg = upd
                mutated = upd
            if oid not in out:
                out.append(oid)
        return out, mutated

    if prop_type == "date":
        if isinstance(raw, str):
            start, is_dt = _parse_date_str(raw)
            return {"start": start, "end": None, "is_datetime": is_dt, "tz": "Asia/Shanghai"}, None
        if isinstance(raw, dict):
            raw_start = str(raw.get("start") or "").strip()
            if not raw_start:
                return None, None
            start, is_dt = _parse_date_str(raw_start)
            raw_end = str(raw.get("end") or "").strip()
            end: str | None = None
            if raw_end:
                end, end_dt = _parse_date_str(raw_end)
                is_dt = is_dt or end_dt
                if end[:10] < start[:10]:
                    raise PropertyValidationError(f"Date end {end!r} precedes start {start!r}")
            return {
                "start": start,
                "end": end,
                "is_datetime": bool(raw.get("is_datetime", is_dt)),
                "tz": str(raw.get("tz") or "Asia/Shanghai"),
            }, None
        raise PropertyValidationError(f"Invalid date payload: {raw!r}")

    if prop_type == "url":
        s = str(raw).strip()[:1000]
        if not _SAFE_URL_RE.match(s):
            raise PropertyValidationError(f"Unsafe or unsupported URL scheme: {s!r}")
        return s, None

    if prop_type == "email":
        s = str(raw).strip()[:200]
        if not _EMAIL_RE.fullmatch(s):
            raise PropertyValidationError(f"Invalid email: {s!r}")
        return s, None

    if prop_type == "phone":
        return str(raw).strip()[:40], None

    if prop_type == "place":
        if isinstance(raw, str):
            return {"name": raw.strip()[:120], "address": "", "lat": None, "lng": None}, None
        if isinstance(raw, dict):
            return {
                "name": str(raw.get("name") or "").strip()[:120],
                "address": str(raw.get("address") or "").strip()[:240],
                "lat": float(raw["lat"]) if raw.get("lat") is not None else None,
                "lng": float(raw["lng"]) if raw.get("lng") is not None else None,
            }, None
        raise PropertyValidationError("Invalid place value")

    if prop_type == "files":
        items = raw if isinstance(raw, list) else [raw]
        out_files: list[dict[str, Any]] = []
        for f in items:
            if not isinstance(f, dict):
                raise PropertyValidationError("Each file item must be an object")
            scope = str(f.get("vault_scope") or "").strip()
            rel = str(f.get("path") or "").strip()
            if scope not in VALID_VAULT_SCOPES:
                raise PropertyValidationError(f"Invalid vault_scope: {scope!r}")
            if not rel or ".." in rel or rel.startswith("/") or "\\" in rel:
                raise PropertyValidationError(f"Unsafe Vault file path: {rel!r}")
            out_files.append({
                "vault_scope": scope,
                "path": rel,
                "name": str(f.get("name") or rel.rsplit("/", 1)[-1])[:120],
                "size": int(f.get("size") or 0),
                "mime": str(f.get("mime") or "")[:80],
            })
        return out_files, None

    if prop_type == "person":
        items = raw if isinstance(raw, list) else [raw]
        return list(dict.fromkeys(str(x).strip()[:40] for x in items if str(x).strip())), None

    if prop_type == "verification":
        if isinstance(raw, str):
            state, by, at = raw.strip(), "", ""
        elif isinstance(raw, dict):
            state = str(raw.get("state") or "pending_confirm").strip()
            by = str(raw.get("verified_by") or "").strip()[:40]
            at = str(raw.get("verified_at") or "").strip()[:40]
        else:
            raise PropertyValidationError("Invalid verification value")
        if state not in VALID_VERIFICATION_STATES:
            raise PropertyValidationError(f"Invalid verification state: {state!r}")
        return {"state": state, "verified_by": by, "verified_at": at}, None

    if prop_type == "relation":
        items = raw if isinstance(raw, list) else [raw]
        ids = list(dict.fromkeys(str(x).strip() for x in items if str(x).strip()))
        max_links = config.get("max_links")
        if max_links is not None and len(ids) > int(max_links):
            raise PropertyValidationError(f"Relation exceeds max_links={max_links}")
        return ids, None

    return raw, None


def expand_index_rows(
    prop_type: str, config: dict[str, Any], value: Any
) -> list[tuple[int, str | None, float | None, int | None, str | None, str | None, str | None]]:
    """Expand a canonical cell value into `record_prop_index` tuples:
    `(seq, val_text, val_num, val_bool, val_date_start, val_date_end, val_option_id)`.
    """
    if value is None:
        return []
    if prop_type in ("title", "text", "url", "email", "phone", "unique_id"):
        s = str(value)
        return [(0, s, None, None, None, None, None)] if s else []
    if prop_type == "number":
        return [(0, None, float(value), None, None, None, None)]
    if prop_type == "checkbox":
        return [(0, None, None, 1 if value else 0, None, None, None)]
    if prop_type in ("select", "status"):
        name_map = {o["id"]: o["name"] for o in (config.get("options") or [])}
        oid = str(value)
        return [(0, name_map.get(oid, oid), None, None, None, None, oid)]
    if prop_type == "multi_select":
        name_map = {o["id"]: o["name"] for o in (config.get("options") or [])}
        return [
            (i, name_map.get(str(oid), str(oid)), None, None, None, None, str(oid))
            for i, oid in enumerate(value)
        ]
    if prop_type == "date" and isinstance(value, dict) and value.get("start"):
        start = str(value["start"])
        end = str(value.get("end") or start)
        return [(0, start, None, None, start[:10], end[:10], None)]
    if prop_type == "place" and isinstance(value, dict):
        label = value.get("name") or value.get("address") or ""
        return [(0, str(label), None, None, None, None, None)] if label else []
    if prop_type == "person":
        return [(i, str(p), None, None, None, None, str(p)) for i, p in enumerate(value)]
    if prop_type == "files":
        return [(i, f"{f['vault_scope']}:{f['path']}", None, None, None, None, None) for i, f in enumerate(value)]
    if prop_type == "verification" and isinstance(value, dict):
        st = str(value.get("state") or "")
        return [(0, st, None, None, None, None, st)] if st else []
    return []
