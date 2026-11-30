"""Donut Multidimensional Database Repository (Notion-grade SQLite engine).

Pure backend engine with dual physical isolation scopes:
- `private` -> VAULT_DIR / <user_id> / multidb / repo.sqlite
- `couple`  -> DATA_DIR / shared_multidb / repo.sqlite
"""
from __future__ import annotations

from .fractional import DEFAULT_KEY, generate_n_keys_between, key_between
from .storage import (
    COUPLE_SCOPE,
    PRIVATE_SCOPE,
    REPO_SCHEMA_VERSION,
    ensure_repo,
    get_repo_path,
    repo_session,
)

__all__ = [
    "COUPLE_SCOPE",
    "DEFAULT_KEY",
    "PRIVATE_SCOPE",
    "REPO_SCHEMA_VERSION",
    "ensure_repo",
    "generate_n_keys_between",
    "get_repo_path",
    "key_between",
    "repo_session",
]
