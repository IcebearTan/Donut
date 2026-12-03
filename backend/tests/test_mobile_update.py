from __future__ import annotations

import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from app import config, edition, mobile_update


class MobileUpdateTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.releases_dir = Path(self._tmp.name)
        self._patch = patch.object(config, "MOBILE_RELEASES_DIR", self.releases_dir)
        self._patch.start()

    def tearDown(self) -> None:
        self._patch.stop()
        self._tmp.cleanup()

    def test_missing_manifest_returns_unavailable(self) -> None:
        res = mobile_update.get_latest_mobile_release()
        self.assertFalse(res["available"])
        self.assertEqual(res["edition"], "donut")

    def test_valid_manifest_and_apk_download(self) -> None:
        apk_bytes = b"PK\x03\x04fake-signed-apk-content"
        apk_file = self.releases_dir / "Donut-v1.2.0.apk"
        apk_file.write_bytes(apk_bytes)
        (self.releases_dir / "latest.json").write_text(
            json.dumps(
                {
                    "edition": "donut",
                    "version_name": "1.2.0",
                    "version_code": 10200,
                    "filename": "Donut-v1.2.0.apk",
                    "sha256": "abc123",
                    "release_notes": ["应用内自动更新", "全新设置页"],
                    "published_at": "2026-12-03T14:30:00Z",
                }
            ),
            encoding="utf-8",
        )

        res = mobile_update.get_latest_mobile_release()
        self.assertTrue(res["available"])
        self.assertEqual(res["version_name"], "1.2.0")
        self.assertEqual(res["version_code"], 10200)
        self.assertEqual(res["size_bytes"], len(apk_bytes))
        self.assertEqual(res["apk_url"], "/portal-api/mobile/apk/Donut-v1.2.0.apk")
        self.assertEqual(res["release_notes"], ["应用内自动更新", "全新设置页"])

        dl = mobile_update.download_mobile_apk("Donut-v1.2.0.apk")
        self.assertEqual(Path(dl.path), apk_file.resolve())
        self.assertEqual(dl.media_type, "application/vnd.android.package-archive")

    def test_edition_mismatch_is_rejected(self) -> None:
        (self.releases_dir / "Will-v1.2.0.apk").write_bytes(b"will-apk")
        (self.releases_dir / "latest.json").write_text(
            json.dumps(
                {
                    "edition": "will",
                    "version_name": "1.2.0",
                    "version_code": 10200,
                    "filename": "Will-v1.2.0.apk",
                }
            ),
            encoding="utf-8",
        )
        # Running as default donut must ignore a will manifest
        res_donut = mobile_update.get_latest_mobile_release()
        self.assertFalse(res_donut["available"])

        with patch.dict(os.environ, {"PORTAL_EDITION": "will"}):
            res_will = mobile_update.get_latest_mobile_release()
            self.assertTrue(res_will["available"])
            self.assertEqual(res_will["edition"], "will")

    def test_path_traversal_and_invalid_ext_blocked(self) -> None:
        for bad in ["../secret.apk", "notes.txt", ".hidden.apk", "sub/a.apk"]:
            with self.assertRaises(HTTPException) as ctx:
                mobile_update.download_mobile_apk(bad)
            self.assertEqual(ctx.exception.status_code, 400)

        with self.assertRaises(HTTPException) as ctx:
            mobile_update.download_mobile_apk("NonExistent-v9.9.9.apk")
        self.assertEqual(ctx.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
