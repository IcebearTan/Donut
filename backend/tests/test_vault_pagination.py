from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app import auth, config, db, main, vault


class VaultPaginationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.db_path = self.root / "portal.db"
        self.vault_dir = self.root / "vault"
        self.generated_dir = self.root / "generated"
        self.vault_dir.mkdir(parents=True, exist_ok=True)
        self.generated_dir.mkdir(parents=True, exist_ok=True)

        self._patches = [
            patch.object(db, "DB_PATH", self.db_path),
            patch.object(config, "DB_PATH", self.db_path),
            patch.object(config, "VAULT_DIR", self.vault_dir),
            patch.object(vault, "VAULT_DIR", self.vault_dir),
            patch.object(vault, "GENERATED_DIR", self.generated_dir),
            patch.object(auth, "DEFAULT_SEED_USERS", "bear:123456:小熊"),
        ]
        for p in self._patches:
            p.start()
        db.init_db()

    def tearDown(self) -> None:
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def test_vault_page_endpoint_paginates_tabs_folders_and_search(self) -> None:
        with patch.dict(os.environ, {"PORTAL_EDITION": "donut", "PORTAL_VAULT_MODE": "data"}, clear=False):
            auth.seed_users()
            client = TestClient(main.app)
            login = client.post("/portal-api/auth/login", json={"name": "bear", "password": "123456"})
            self.assertEqual(login.status_code, 200)

            dirs = vault.ensure_user_vault("bear")
            sub = dirs["archive"] / "papers"
            sub.mkdir(parents=True, exist_ok=True)
            for idx in range(30):
                f = dirs["inbox"] / f"upload_{idx:02d}.txt"
                f.write_text(f"payload {idx}", encoding="utf-8")
                os.utime(f, (1700000000 + idx, 1700000000 + idx))
            for idx in range(5):
                f = sub / f"paper_{idx:02d}.pdf"
                f.write_bytes(b"%PDF-1.4")
                os.utime(f, (1700001000 + idx, 1700001000 + idx))

            # Page 1 of 'inbox' (page_size=12 -> 3 pages: 12, 12, 6)
            p1 = client.get("/portal-api/vault/page?tab=inbox&page=1&page_size=12")
            self.assertEqual(p1.status_code, 200, p1.text)
            d1 = p1.json()
            self.assertEqual(len(d1["files"]), 12)
            self.assertEqual(d1["files"][0]["name"], "upload_29.txt")
            self.assertEqual(d1["pagination"]["total_files"], 30)
            self.assertEqual(d1["pagination"]["total_pages"], 3)
            self.assertFalse(d1["pagination"]["has_prev"])
            self.assertTrue(d1["pagination"]["has_next"])

            # Page 3 returns remaining 6 items
            p3 = client.get("/portal-api/vault/page?tab=inbox&page=3&page_size=12")
            self.assertEqual(p3.status_code, 200)
            d3 = p3.json()
            self.assertEqual(len(d3["files"]), 6)
            self.assertEqual(d3["files"][-1]["name"], "upload_00.txt")
            self.assertTrue(d3["pagination"]["has_prev"])
            self.assertFalse(d3["pagination"]["has_next"])

            # Out-of-bounds page clamps cleanly to last page
            p99 = client.get("/portal-api/vault/page?tab=inbox&page=99&page_size=12")
            self.assertEqual(p99.status_code, 200)
            self.assertEqual(p99.json()["pagination"]["page"], 3)

            # 'all' tab shows folders on page 1 only, hides folders on page 2
            a1 = client.get("/portal-api/vault/page?tab=all&page=1&page_size=10").json()
            self.assertEqual(len(a1["folders"]), 1)
            self.assertEqual(a1["folders"][0]["name"], "papers")
            a2 = client.get("/portal-api/vault/page?tab=all&page=2&page_size=10").json()
            self.assertEqual(len(a2["folders"]), 0)
            self.assertEqual(a2["pagination"]["total_folders"], 1)

            # Subfolder browsing + pagination
            sf = client.get(
                "/portal-api/vault/page?tab=all&scope=archive&dir=papers&page=1&page_size=3"
            ).json()
            self.assertEqual(len(sf["files"]), 3)
            self.assertEqual(sf["pagination"]["total_files"], 5)
            self.assertEqual(sf["pagination"]["total_pages"], 2)

            # Search pagination
            sr = client.get("/portal-api/vault/page?q=upload_&page=2&page_size=10").json()
            self.assertEqual(len(sr["files"]), 10)
            self.assertEqual(sr["pagination"]["total_files"], 30)
            self.assertEqual(sr["pagination"]["total_pages"], 3)


if __name__ == "__main__":
    unittest.main()
