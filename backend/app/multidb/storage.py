"""Physical SQLite repository lifecycle & dual-scope isolation for Donut MultiDB.

Strictly isolates each user's private repository from the couple-shared repository:
- `private` -> VAULT_DIR / <user_id> / multidb / repo.sqlite
- `couple`  -> DATA_DIR / shared_multidb / repo.sqlite
"""
from __future__ import annotations

import re
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .. import config

PRIVATE_SCOPE = "private"
COUPLE_SCOPE = "couple"
VALID_SCOPES = (PRIVATE_SCOPE, COUPLE_SCOPE)
REPO_SCHEMA_VERSION = 1
_UID_RE = re.compile(r"^[a-zA-Z0-9_-]{1,32}$")

SCHEMA_DDL = """
CREATE TABLE IF NOT EXISTS repo_meta (
    key        TEXT PRIMARY KEY,
    value      TEXT NOT NULL,
    updated_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS nodes (
    id          TEXT PRIMARY KEY,
    parent_id   TEXT REFERENCES nodes(id) ON DELETE SET NULL,
    kind        TEXT NOT NULL CHECK (kind IN ('page', 'database', 'folder')),
    slug        TEXT NOT NULL UNIQUE,
    title       TEXT NOT NULL,
    icon        TEXT NOT NULL DEFAULT '',
    cover       TEXT NOT NULL DEFAULT '',
    body_md     TEXT NOT NULL DEFAULT '',
    sort_key    TEXT NOT NULL DEFAULT 'a0',
    lifecycle   TEXT NOT NULL DEFAULT 'active' CHECK (lifecycle IN ('active', 'archived', 'trashed')),
    created_by  TEXT NOT NULL DEFAULT 'user',
    created_at  INTEGER NOT NULL,
    updated_at  INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_nodes_parent ON nodes(parent_id, lifecycle, sort_key);

CREATE TABLE IF NOT EXISTS data_sources (
    id                  TEXT PRIMARY KEY,
    database_node_id    TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    slug                TEXT NOT NULL UNIQUE,
    name                TEXT NOT NULL,
    description         TEXT NOT NULL DEFAULT '',
    icon                TEXT NOT NULL DEFAULT '',
    subitems_enabled    INTEGER NOT NULL DEFAULT 0,
    deps_enabled        INTEGER NOT NULL DEFAULT 0,
    default_template_id TEXT,
    schema_version      INTEGER NOT NULL DEFAULT 1,
    lifecycle           TEXT NOT NULL DEFAULT 'active' CHECK (lifecycle IN ('active', 'archived', 'trashed')),
    created_at          INTEGER NOT NULL,
    updated_at          INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS properties (
    id             TEXT PRIMARY KEY,
    data_source_id TEXT NOT NULL REFERENCES data_sources(id) ON DELETE CASCADE,
    key            TEXT NOT NULL,
    name           TEXT NOT NULL,
    description    TEXT NOT NULL DEFAULT '',
    type           TEXT NOT NULL,
    config_json    TEXT NOT NULL DEFAULT '{}',
    is_required    INTEGER NOT NULL DEFAULT 0,
    is_unique      INTEGER NOT NULL DEFAULT 0,
    is_system      INTEGER NOT NULL DEFAULT 0,
    sort_key       TEXT NOT NULL DEFAULT 'a0',
    archived       INTEGER NOT NULL DEFAULT 0,
    created_at     INTEGER NOT NULL,
    updated_at     INTEGER NOT NULL,
    UNIQUE(data_source_id, key)
);
CREATE INDEX IF NOT EXISTS idx_props_ds ON properties(data_source_id, archived, sort_key);

CREATE TABLE IF NOT EXISTS templates (
    id                TEXT PRIMARY KEY,
    data_source_id    TEXT NOT NULL REFERENCES data_sources(id) ON DELETE CASCADE,
    name              TEXT NOT NULL,
    icon              TEXT NOT NULL DEFAULT '',
    title_pattern     TEXT NOT NULL DEFAULT '',
    preset_props_json TEXT NOT NULL DEFAULT '{}',
    body_md_skeleton  TEXT NOT NULL DEFAULT '',
    sort_key          TEXT NOT NULL DEFAULT 'a0',
    updated_at        INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS records (
    id               TEXT PRIMARY KEY,
    data_source_id   TEXT NOT NULL REFERENCES data_sources(id) ON DELETE CASCADE,
    parent_record_id TEXT REFERENCES records(id) ON DELETE SET NULL,
    sort_key         TEXT NOT NULL DEFAULT 'a0',
    title            TEXT NOT NULL DEFAULT '',
    icon             TEXT NOT NULL DEFAULT '',
    cover            TEXT NOT NULL DEFAULT '',
    props_json       TEXT NOT NULL DEFAULT '{}',
    body_md          TEXT NOT NULL DEFAULT '',
    lifecycle        TEXT NOT NULL DEFAULT 'active' CHECK (lifecycle IN ('active', 'archived', 'trashed')),
    archive_batch    TEXT NOT NULL DEFAULT '',
    trashed_at       INTEGER,
    source_ref       TEXT NOT NULL DEFAULT '',
    created_by       TEXT NOT NULL DEFAULT 'user',
    updated_by       TEXT NOT NULL DEFAULT 'user',
    revision         INTEGER NOT NULL DEFAULT 1,
    created_at       INTEGER NOT NULL,
    updated_at       INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_records_ds_life_sort ON records(data_source_id, lifecycle, sort_key);
CREATE INDEX IF NOT EXISTS idx_records_ds_updated   ON records(data_source_id, lifecycle, updated_at DESC);
CREATE INDEX IF NOT EXISTS idx_records_parent       ON records(parent_record_id, sort_key) WHERE parent_record_id IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS idx_records_source_ref ON records(data_source_id, source_ref) WHERE source_ref != '';

CREATE VIRTUAL TABLE IF NOT EXISTS records_fts USING fts5(
    record_id UNINDEXED,
    data_source_id UNINDEXED,
    title,
    props_text,
    body_md,
    tokenize = 'unicode61'
);

CREATE TABLE IF NOT EXISTS record_prop_index (
    record_id      TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE,
    data_source_id TEXT NOT NULL,
    property_id    TEXT NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    seq            INTEGER NOT NULL DEFAULT 0,
    val_text       TEXT,
    val_num        REAL,
    val_bool       INTEGER,
    val_date_start TEXT,
    val_date_end   TEXT,
    val_option_id  TEXT,
    PRIMARY KEY (record_id, property_id, seq)
);
CREATE INDEX IF NOT EXISTS idx_rpi_opt  ON record_prop_index(data_source_id, property_id, val_option_id);
CREATE INDEX IF NOT EXISTS idx_rpi_num  ON record_prop_index(data_source_id, property_id, val_num);
CREATE INDEX IF NOT EXISTS idx_rpi_bool ON record_prop_index(data_source_id, property_id, val_bool);
CREATE INDEX IF NOT EXISTS idx_rpi_date ON record_prop_index(data_source_id, property_id, val_date_start, val_date_end);
CREATE INDEX IF NOT EXISTS idx_rpi_text ON record_prop_index(data_source_id, property_id, val_text);

CREATE TABLE IF NOT EXISTS record_relations (
    source_record_id TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE,
    property_id      TEXT NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    target_record_id TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE,
    sort_key         TEXT NOT NULL DEFAULT 'a0',
    created_at       INTEGER NOT NULL,
    PRIMARY KEY (source_record_id, property_id, target_record_id)
);
CREATE INDEX IF NOT EXISTS idx_rel_target ON record_relations(target_record_id, property_id);

CREATE TABLE IF NOT EXISTS record_dependencies (
    blocking_record_id TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE,
    blocked_record_id  TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE,
    lag_days           INTEGER NOT NULL DEFAULT 0,
    created_at         INTEGER NOT NULL,
    PRIMARY KEY (blocking_record_id, blocked_record_id),
    CHECK (blocking_record_id != blocked_record_id)
);
CREATE INDEX IF NOT EXISTS idx_dep_blocked ON record_dependencies(blocked_record_id);

CREATE TABLE IF NOT EXISTS record_backlinks (
    from_kind   TEXT NOT NULL CHECK (from_kind IN ('record', 'node')),
    from_id     TEXT NOT NULL,
    to_kind     TEXT NOT NULL CHECK (to_kind IN ('record', 'node')),
    to_id       TEXT NOT NULL,
    snippet     TEXT NOT NULL DEFAULT '',
    updated_at  INTEGER NOT NULL,
    PRIMARY KEY (from_kind, from_id, to_kind, to_id)
);
CREATE INDEX IF NOT EXISTS idx_backlinks_to ON record_backlinks(to_kind, to_id);

CREATE TABLE IF NOT EXISTS record_computed_cache (
    record_id   TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE,
    property_id TEXT NOT NULL REFERENCES properties(id) ON DELETE CASCADE,
    value_json  TEXT NOT NULL,
    sort_text   TEXT,
    sort_num    REAL,
    computed_at INTEGER NOT NULL,
    PRIMARY KEY (record_id, property_id)
);
CREATE INDEX IF NOT EXISTS idx_rcc_num  ON record_computed_cache(property_id, sort_num);
CREATE INDEX IF NOT EXISTS idx_rcc_text ON record_computed_cache(property_id, sort_text);

CREATE TABLE IF NOT EXISTS views (
    id                TEXT PRIMARY KEY,
    data_source_id    TEXT NOT NULL REFERENCES data_sources(id) ON DELETE CASCADE,
    slug              TEXT NOT NULL,
    name              TEXT NOT NULL,
    view_type         TEXT NOT NULL CHECK (view_type IN ('table', 'board', 'cards', 'calendar', 'list', 'timeline')),
    filter_json       TEXT NOT NULL DEFAULT '{}',
    sort_json         TEXT NOT NULL DEFAULT '[]',
    group_json        TEXT NOT NULL DEFAULT '{}',
    aggregations_json TEXT NOT NULL DEFAULT '[]',
    format_json       TEXT NOT NULL DEFAULT '{}',
    is_default        INTEGER NOT NULL DEFAULT 0,
    sort_key          TEXT NOT NULL DEFAULT 'a0',
    updated_at        INTEGER NOT NULL,
    UNIQUE(data_source_id, slug)
);

CREATE TABLE IF NOT EXISTS view_embeds (
    id                   TEXT PRIMARY KEY,
    host_node_id         TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
    view_id              TEXT NOT NULL REFERENCES views(id) ON DELETE CASCADE,
    section_title        TEXT NOT NULL DEFAULT '',
    override_filter_json TEXT NOT NULL DEFAULT '{}',
    layout_hint_json     TEXT NOT NULL DEFAULT '{}',
    sort_key             TEXT NOT NULL DEFAULT 'a0'
);

CREATE TABLE IF NOT EXISTS automations (
    id              TEXT PRIMARY KEY,
    data_source_id  TEXT NOT NULL REFERENCES data_sources(id) ON DELETE CASCADE,
    name            TEXT NOT NULL,
    enabled         INTEGER NOT NULL DEFAULT 1,
    trigger_json    TEXT NOT NULL,
    condition_json  TEXT NOT NULL DEFAULT '{}',
    actions_json    TEXT NOT NULL,
    created_at      INTEGER NOT NULL,
    updated_at      INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS record_revisions (
    record_id     TEXT NOT NULL REFERENCES records(id) ON DELETE CASCADE,
    revision      INTEGER NOT NULL,
    actor         TEXT NOT NULL,
    reason        TEXT NOT NULL DEFAULT '',
    snapshot_json TEXT NOT NULL,
    created_at    INTEGER NOT NULL,
    PRIMARY KEY (record_id, revision)
);

CREATE TABLE IF NOT EXISTS db_events (
    seq            INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id       TEXT NOT NULL UNIQUE,
    data_source_id TEXT NOT NULL,
    record_id      TEXT NOT NULL DEFAULT '',
    actor          TEXT NOT NULL,
    action         TEXT NOT NULL,
    diff_json      TEXT NOT NULL DEFAULT '{}',
    event_date     TEXT NOT NULL,
    created_at     INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_ds_date ON db_events(data_source_id, event_date DESC);
CREATE INDEX IF NOT EXISTS idx_events_record  ON db_events(record_id, seq DESC);
"""


def get_repo_path(user_id: str, scope: str = PRIVATE_SCOPE) -> Path:
    """Resolve the physical SQLite path for a user's private or couple-shared repo."""
    if scope == COUPLE_SCOPE:
        root = config.DATA_DIR / "shared_multidb"
        root.mkdir(parents=True, exist_ok=True)
        return root / "repo.sqlite"
    if scope != PRIVATE_SCOPE:
        raise ValueError(f"Unsupported repository scope: {scope!r}")
    if not user_id or not _UID_RE.fullmatch(user_id):
        raise ValueError(f"Invalid user_id for private repository: {user_id!r}")
    root = config.get_user_vault_root(user_id) / "multidb"
    root.mkdir(parents=True, exist_ok=True)
    return root / "repo.sqlite"


def _configure_conn(conn: sqlite3.Connection, readonly: bool) -> None:
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    conn.execute("PRAGMA temp_store = MEMORY;")
    if not readonly:
        conn.execute("PRAGMA journal_mode = WAL;")
        conn.execute("PRAGMA synchronous = NORMAL;")


def ensure_repo(user_id: str, scope: str = PRIVATE_SCOPE) -> Path:
    """Create and initialize the physical SQLite database if it does not yet exist."""
    path = get_repo_path(user_id, scope=scope)
    conn = sqlite3.connect(str(path), timeout=5.0)
    try:
        _configure_conn(conn, readonly=False)
        conn.executescript(SCHEMA_DDL)
        conn.execute(
            """
            INSERT INTO repo_meta(key, value, updated_at)
            VALUES ('schema_version', ?, CAST(strftime('%s','now') AS INTEGER) * 1000)
            ON CONFLICT(key) DO NOTHING
            """,
            (str(REPO_SCHEMA_VERSION),),
        )
        conn.commit()
    finally:
        conn.close()
    return path


@contextmanager
def repo_session(
    user_id: str, scope: str = PRIVATE_SCOPE, *, readonly: bool = False
) -> Iterator[sqlite3.Connection]:
    """Transactional SQLite session for the requested repository scope."""
    path = ensure_repo(user_id, scope=scope)
    if readonly:
        uri = f"file:{path.as_posix()}?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=5.0)
    else:
        conn = sqlite3.connect(str(path), timeout=5.0)
    try:
        _configure_conn(conn, readonly=readonly)
        yield conn
        if not readonly:
            conn.commit()
    except Exception:
        if not readonly:
            conn.rollback()
        raise
    finally:
        conn.close()
