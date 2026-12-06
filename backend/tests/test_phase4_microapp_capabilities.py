"""Phase 4 tests: Micro-App controlled capability bridge (`manifest.permissions` allowlist)."""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("OPENCLAW_GATEWAY_TOKEN", "test-gateway-token-phase4")

from fastapi.testclient import TestClient

from app import auth, config, db, main as app_main


class MicroAppCapabilityBridgeTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._prev_vault = config.VAULT_DIR
        self._prev_data = config.DATA_DIR
        self._prev_db = db.DB_PATH
        config.VAULT_DIR = Path(self._tmp.name) / "vault"
        config.DATA_DIR = Path(self._tmp.name) / "data"
        db.DB_PATH = config.DATA_DIR / "portal.db"
        config.VAULT_DIR.mkdir(parents=True, exist_ok=True)
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        db.init_db()
        auth.seed_users()
        self.client = TestClient(app_main.app)
        with db.db_session() as conn:
            row = conn.execute("SELECT token_version FROM users WHERE id = 'bear'").fetchone()
        tv = int(row["token_version"] or 1) if row else 1
        self.user_headers = {"cookie": f"{auth.COOKIE_NAME}={auth.create_session_token('bear', tv)}"}
        self.client.post("/portal-api/multidb/preset/hq", headers=self.user_headers)

    def tearDown(self) -> None:
        config.VAULT_DIR = self._prev_vault
        config.DATA_DIR = self._prev_data
        db.DB_PATH = self._prev_db
        self._tmp.cleanup()

    def _create_microapp(self, app_id: str, permissions: list[str] | None = None) -> None:
        app_dir = config.VAULT_DIR / "bear" / "workbench" / "apps" / app_id
        app_dir.mkdir(parents=True, exist_ok=True)
        manifest = {
            "name": f"测试微应用-{app_id}",
            "description": "沙箱测试",
            "engine": "html",
            "entry": "index.html",
            "data_file": "data.json",
        }
        if permissions is not None:
            manifest["permissions"] = permissions
        (app_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
        (app_dir / "index.html").write_text("<html><body>hello</body></html>", encoding="utf-8")

    def test_sandbox_default_denies_all_capabilities(self) -> None:
        self._create_microapp("isolated-app")
        r_mods = self.client.get("/portal-api/workbench/modules", headers=self.user_headers)
        mod = next(m for m in r_mods.json()["modules"] if m["id"] == "isolated-app")
        self.assertEqual(mod["permissions"], [])

        r_deny = self.client.post(
            "/portal-api/workbench/apps/isolated-app/capabilities/focus.list",
            headers=self.user_headers,
            json={"params": {}},
        )
        self.assertEqual(r_deny.status_code, 403)

    def test_declared_permissions_allow_scoped_official_capabilities(self) -> None:
        # Unknown/dangerous permission names are stripped automatically
        self._create_microapp(
            "planner-widget",
            permissions=["focus:read", "focus:write", "projects:read", "pomodoro:read", "ledger:read", "root:exec"],
        )
        r_html = self.client.get("/portal-api/workbench/apps/planner-widget/html", headers=self.user_headers)
        self.assertEqual(r_html.status_code, 200, r_html.text)
        perms = r_html.json()["app"]["permissions"]
        self.assertNotIn("root:exec", perms)
        self.assertIn("focus:write", perms)

        # focus.add & focus.list work through the bridge
        r_add = self.client.post(
            "/portal-api/workbench/apps/planner-widget/capabilities/focus.add",
            headers=self.user_headers,
            json={"params": {"title": "微应用推送的今日事项", "urgency": "soon"}},
        )
        self.assertEqual(r_add.status_code, 200, r_add.text)
        fid = r_add.json()["data"]["item"]["id"]

        r_list = self.client.post(
            "/portal-api/workbench/apps/planner-widget/capabilities/focus.list",
            headers=self.user_headers,
            json={"params": {}},
        )
        self.assertEqual(r_list.status_code, 200)
        self.assertEqual(r_list.json()["data"]["items"][0]["id"], fid)

        # focus.toggle works
        r_tog = self.client.post(
            "/portal-api/workbench/apps/planner-widget/capabilities/focus.toggle",
            headers=self.user_headers,
            json={"params": {"id": fid, "done": True}},
        )
        self.assertEqual(r_tog.status_code, 200)
        self.assertTrue(r_tog.json()["data"]["item"]["done"])

        # projects.list, pomodoro.summary, ledger.summary work
        for action in ("projects.list", "pomodoro.summary", "ledger.summary"):
            r = self.client.post(
                f"/portal-api/workbench/apps/planner-widget/capabilities/{action}",
                headers=self.user_headers,
                json={"params": {}},
            )
            self.assertEqual(r.status_code, 200, f"{action}: {r.text}")

        # Unsupported action returns 400
        r_bad = self.client.post(
            "/portal-api/workbench/apps/planner-widget/capabilities/db.drop_all",
            headers=self.user_headers,
            json={"params": {}},
        )
        self.assertEqual(r_bad.status_code, 400)


if __name__ == "__main__":
    unittest.main()
