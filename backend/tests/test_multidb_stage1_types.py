"""Stage 1 unit tests: physical storage, dual-scope isolation, fractional indexing, and 21-type validator."""
from __future__ import annotations

import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app import config  # noqa: E402
from app.multidb import (  # noqa: E402
    COUPLE_SCOPE,
    PRIVATE_SCOPE,
    generate_n_keys_between,
    get_repo_path,
    key_between,
    repo_session,
)
from app.multidb.types import (  # noqa: E402
    PropertyValidationError,
    expand_index_rows,
    normalize_cell_value,
    normalize_property_config,
)


class MultiDbStage1Test(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._orig_data = config.DATA_DIR
        self._orig_vault = config.VAULT_DIR
        root = Path(self._tmp.name)
        config.DATA_DIR = root / "data"
        config.VAULT_DIR = root / "vault"
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        config.VAULT_DIR.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        config.DATA_DIR = self._orig_data
        config.VAULT_DIR = self._orig_vault
        self._tmp.cleanup()

    def test_fractional_indexing_order_and_density(self) -> None:
        keys = generate_n_keys_between(None, None, 25)
        self.assertEqual(keys, sorted(keys))
        self.assertEqual(len(set(keys)), 25)

        # Repeated midpoint insertions between two adjacent keys stay strictly ordered
        lo, hi = keys[5], keys[6]
        for _ in range(40):
            mid = key_between(lo, hi)
            self.assertTrue(lo < mid < hi, f"Broken order: {lo!r} < {mid!r} < {hi!r}")
            hi = mid

        # Prepend and append bounds
        self.assertLess(key_between(None, keys[0]), keys[0])
        self.assertGreater(key_between(keys[-1], None), keys[-1])

    def test_dual_scope_physical_isolation_and_readonly_guard(self) -> None:
        p_bear = get_repo_path("bear", PRIVATE_SCOPE)
        p_her = get_repo_path("her", PRIVATE_SCOPE)
        p_couple = get_repo_path("bear", COUPLE_SCOPE)
        self.assertNotEqual(p_bear, p_her)
        self.assertNotEqual(p_bear, p_couple)
        self.assertEqual(p_couple, get_repo_path("her", COUPLE_SCOPE))

        with self.assertRaises(ValueError):
            get_repo_path("../escape", PRIVATE_SCOPE)

        with repo_session("bear", PRIVATE_SCOPE) as conn:
            tables = {
                r["name"]
                for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
            }
            for expected in (
                "nodes", "data_sources", "properties", "templates", "records",
                "records_fts", "record_prop_index", "record_relations",
                "record_dependencies", "record_backlinks", "record_computed_cache",
                "views", "view_embeds", "automations", "record_revisions", "db_events",
            ):
                self.assertIn(expected, tables)

        # Read-only session rejects mutations at SQLite kernel level
        with self.assertRaises(sqlite3.OperationalError):
            with repo_session("bear", PRIVATE_SCOPE, readonly=True) as ro:
                ro.execute("INSERT INTO repo_meta(key, value, updated_at) VALUES ('x', '1', 1)")

    def test_enum_strict_options_lock_and_status_groups(self) -> None:
        cfg = normalize_property_config(
            "select",
            {"options": ["科研", "课程", "项目"], "strict_options": True},
        )
        oid, mutated = normalize_cell_value("select", cfg, "科研", allow_mutate_config=True)
        self.assertIsNone(mutated)
        self.assertTrue(oid.startswith("opt_"))

        # Strict lock blocks AI from inventing a 4th domain
        with self.assertRaises(PropertyValidationError):
            normalize_cell_value("select", cfg, "科学研究", allow_mutate_config=True)

        # Non-strict tag property auto-creates new option
        tag_cfg = normalize_property_config("multi_select", {"options": ["高频"], "strict_options": False})
        vals, upd = normalize_cell_value("multi_select", tag_cfg, ["高频", "新标签"], allow_mutate_config=True)
        self.assertEqual(len(vals), 2)
        self.assertIsNotNone(upd)
        self.assertEqual(len(upd["options"]), 2)

        # Status property preserves 3 workflow groups
        st_cfg = normalize_property_config(
            "status",
            {
                "options": ["待整理", "待办", "进行中", "已完成"],
                "groups": {"to_do": ["待整理", "待办"], "in_progress": ["进行中"], "complete": ["已完成"]},
                "default": "待整理",
            },
        )
        self.assertEqual(len(st_cfg["groups"]["to_do"]), 2)
        self.assertEqual(len(st_cfg["groups"]["complete"]), 1)

    def test_date_window_files_url_and_verification_index_expansion(self) -> None:
        # Single date unifies end=start in index for unified range queries
        d1, _ = normalize_cell_value("date", {}, "2026-11-30")
        idx1 = expand_index_rows("date", {}, d1)
        self.assertEqual(idx1[0][4], "2026-11-30")
        self.assertEqual(idx1[0][5], "2026-11-30")

        # Cross-day window
        d2, _ = normalize_cell_value("date", {}, {"start": "2026-11-28", "end": "2026-12-02"})
        idx2 = expand_index_rows("date", {}, d2)
        self.assertEqual((idx2[0][4], idx2[0][5]), ("2026-11-28", "2026-12-02"))

        with self.assertRaises(PropertyValidationError):
            normalize_cell_value("date", {}, {"start": "2026-12-02", "end": "2026-11-28"})

        # Vault files security guard
        f_val, _ = normalize_cell_value(
            "files", {}, [{"vault_scope": "archive", "path": "invoices/2026-11/a.pdf", "size": 1024}]
        )
        self.assertEqual(f_val[0]["name"], "a.pdf")
        with self.assertRaises(PropertyValidationError):
            normalize_cell_value("files", {}, [{"vault_scope": "archive", "path": "../secret.txt"}])

        # XSS URL blocked
        with self.assertRaises(PropertyValidationError):
            normalize_cell_value("url", {}, "javascript:alert(1)")

        # AI verification state
        v_val, _ = normalize_cell_value("verification", {}, {"state": "pending_confirm", "verified_by": "agent:main"})
        self.assertEqual(expand_index_rows("verification", {}, v_val)[0][6], "pending_confirm")


if __name__ == "__main__":
    unittest.main()
