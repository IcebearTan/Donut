"""Contract tests guaranteeing strict Donut <-> Will dual-edition isolation.

Verifies:
1. Default (zero-config) mode is 100% native Donut (`seed` auth, no register, I-land & reimbursements enabled).
2. `PORTAL_EDITION=will` enables invite-code self-registration, first-user admin, zero bear/her seeding,
   zero user enumeration on `/auth/users`, blocks `reimbursements` and `cron` with 404, exposes campus
   6-domain taxonomy, enforces daily quota for non-admin users, and supports Focus OCR confirm + Cockpit sync.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import app.auth as auth_mod
import app.config as config
import app.db as db_mod
import app.main as main_mod
import app.rate_limit as rate_limit_mod
import app.workbench_apps as apps_mod
import app.workbench_cockpit as cockpit_mod
import app.workbench_focus as focus_mod
import app.workbench_ledger as ledger_mod
import app.workbench_modules as modules_mod
import app.workbench_pomodoro as pomodoro_mod
from app.usage_guard import check_daily_quota, record_usage


class EditionIsolationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.vault_dir = self.root / "vault"
        self.vault_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.root / "portal.db"

        self.enterContext(patch.object(db_mod, "DB_PATH", self.db_path))
        self.enterContext(patch.object(config, "VAULT_DIR", self.vault_dir))
        self.enterContext(patch.object(apps_mod, "VAULT_DIR", self.vault_dir))
        self.enterContext(patch.object(focus_mod, "VAULT_DIR", self.vault_dir))
        self.enterContext(patch.object(ledger_mod, "VAULT_DIR", self.vault_dir))
        self.enterContext(patch.object(modules_mod, "VAULT_DIR", self.vault_dir))
        self.enterContext(patch.object(cockpit_mod, "VAULT_DIR", self.vault_dir))
        self.enterContext(patch.object(pomodoro_mod, "VAULT_DIR", self.vault_dir))
        self.enterContext(patch.object(main_mod, "login_ip_limiter", rate_limit_mod.SlidingWindowLimiter()))
        self.enterContext(patch.object(main_mod, "login_account_limiter", rate_limit_mod.SlidingWindowLimiter()))
        db_mod.init_db()

    def test_donut_default_mode_preserves_native_contract(self) -> None:
        env = {
            "PORTAL_EDITION": "donut",
            "PORTAL_AUTH_MODE": "seed",
            "PORTAL_VAULT_MODE": "data",
        }
        with patch.dict(os.environ, env, clear=False), patch.object(
            auth_mod, "DEFAULT_SEED_USERS", "bear:123456:小熊,her:123456:她"
        ):
            main_mod.seed_users()
            client = TestClient(main_mod.app)

            pub = client.get("/portal-api/public-config").json()
            self.assertEqual(pub["edition"], "donut")
            self.assertFalse(pub["allow_register"])
            self.assertTrue(pub["features"]["iland"])
            self.assertTrue(pub["features"]["reimbursements"])
            self.assertTrue(pub["features"]["cron"])

            # Registration must be disabled in Donut mode
            reg = client.post(
                "/portal-api/auth/register",
                json={
                    "name": "stranger",
                    "email": "stranger@example.com",
                    "email_code": "123456",
                    "password": "password123",
                    "invite_code": "",
                },
            )
            self.assertEqual(reg.status_code, 404)

            # Seed users visible as quick-pick hints
            hints = client.get("/portal-api/auth/users").json()["users"]
            self.assertGreaterEqual(len(hints), 2)

            # Login as bear and check Donut apps & modules
            r = client.post("/portal-api/auth/login", json={"name": "bear", "password": "123456"})
            self.assertEqual(r.status_code, 200)
            me = client.get("/portal-api/auth/me").json()
            app_ids = [a["id"] for a in me["apps"]]
            self.assertIn("iland", app_ids)

            mods = client.get("/portal-api/workbench/modules").json()
            core_ids = [m["id"] for m in mods["core"]]
            mod_ids = [m["id"] for m in mods["modules"]]
            self.assertIn("cron", core_ids)
            self.assertIn("reimbursements", mod_ids)

    def test_will_mode_isolates_auth_modules_domains_quota_and_ocr(self) -> None:
        env = {
            "PORTAL_EDITION": "will",
            "PORTAL_AUTH_MODE": "invite",
            "PORTAL_INVITE_CODE": "sysu2026",
            "PORTAL_VAULT_MODE": "data",
            "PORTAL_SEED_USERS": "",
            "PORTAL_MAIL_DEV_ECHO": "1",
            "WILL_DAILY_TURNS_LIMIT": "1",
        }
        with patch.dict(os.environ, env, clear=False), patch.object(
            auth_mod, "DEFAULT_SEED_USERS", "bear:123456:小熊,her:123456:她"
        ):
            main_mod.seed_users()
            client = TestClient(main_mod.app)

            # No seed users & no user enumeration leak
            self.assertEqual(client.get("/portal-api/auth/users").json()["users"], [])

            pub = client.get("/portal-api/public-config").json()
            self.assertEqual(pub["edition"], "will")
            self.assertTrue(pub["allow_register"])
            self.assertFalse(pub["features"]["iland"])
            self.assertFalse(pub["features"]["reimbursements"])
            self.assertFalse(pub["features"]["cron"])
            self.assertTrue(pub["features"]["focus_ocr"])
            self.assertIn("学生工作", pub["cockpit_domains"])
            self.assertNotIn("恋爱", pub["cockpit_domains"])

            # Wrong invite code rejected
            bad = client.post(
                "/portal-api/auth/register",
                json={
                    "name": "alice",
                    "email": "alice@mail2.sysu.edu.cn",
                    "email_code": "123456",
                    "password": "password123",
                    "invite_code": "wrong",
                },
            )
            self.assertEqual(bad.status_code, 403)

            # First user becomes admin with sequential UID 0000001
            c1 = client.post(
                "/portal-api/auth/email-code/send",
                json={"purpose": "register", "email": "alice@mail2.sysu.edu.cn"},
            ).json()["dev_code"]
            ok1 = client.post(
                "/portal-api/auth/register",
                json={
                    "name": "alice",
                    "email": "alice@mail2.sysu.edu.cn",
                    "email_code": c1,
                    "password": "password123",
                    "invite_code": "sysu2026",
                },
            )
            self.assertEqual(ok1.status_code, 200, ok1.text)
            u1 = ok1.json()["user"]
            self.assertEqual(u1["role"], "admin")
            self.assertEqual(u1["id"], "0000001")

            me = client.get("/portal-api/auth/me").json()
            self.assertNotIn("iland", [a["id"] for a in me["apps"]])

            # Donut-only endpoints return 404 in Will mode (including Phase 2/3 agent & convert routes)
            self.assertEqual(client.get("/portal-api/workbench/reimbursements").status_code, 404)
            self.assertEqual(client.get("/portal-api/agent/reimbursements").status_code, 404)
            self.assertEqual(
                client.post("/portal-api/workbench/ledger/entries/le_dummy/convert-to-reimbursement").status_code,
                404,
            )
            self.assertEqual(client.get("/portal-api/cron/jobs").status_code, 404)

            mods = client.get("/portal-api/workbench/modules").json()
            core_ids = [m["id"] for m in mods["core"]]
            mod_ids = [m["id"] for m in mods["modules"]]
            self.assertNotIn("cron", core_ids)
            self.assertNotIn("reimbursements", mod_ids)
            for expected in ("cockpit", "pomodoro", "briefings", "ledger"):
                self.assertIn(expected, mod_ids)

            # Focus OCR confirm -> writes Focus & syncs Cockpit project
            proj = cockpit_mod.upsert_cockpit_project(
                u1["id"], {"name": "操作系统实验", "domain": "学业", "status": "推进中"}
            )
            pid = proj["project"]["id"]
            conf = client.post(
                "/portal-api/workbench/focus/ocr-confirm",
                json={
                    "project_id": pid,
                    "items": [
                        {
                            "title": "周五前提交 Lab3 报告",
                            "urgency": "must",
                            "tag": "DDL",
                            "countdown": "明天 23:59",
                            "deadline": "2026-12-05",
                        }
                    ],
                },
            )
            self.assertEqual(conf.status_code, 200)
            self.assertEqual(conf.json()["added_count"], 1)
            self.assertEqual(conf.json()["synced_cockpit_tasks"], 1)

            # Phase 1 plugin_bus in Will: toggling OCR-created Focus item syncs back to Cockpit/MultiDB task
            focus_items = conf.json()["focus"]["items"]
            self.assertEqual(len(focus_items), 1)
            self.assertEqual(focus_items[0]["source_kind"], "multidb_task")
            self.assertTrue(focus_items[0]["source_record_id"])
            tog = client.patch(
                f"/portal-api/workbench/focus/items/{focus_items[0]['id']}",
                json={"done": True},
            )
            self.assertEqual(tog.status_code, 200)
            proj_detail = cockpit_mod.get_cockpit_project(u1["id"], pid)
            self.assertEqual(proj_detail["project"]["tasks"][0]["status"], "已完成")

            # Phase 4 micro-app controlled capability bridge in Will
            app_dir = self.vault_dir / u1["id"] / "workbench" / "apps" / "will_demo"
            app_dir.mkdir(parents=True, exist_ok=True)
            (app_dir / "manifest.json").write_text(
                '{"id":"will_demo","name":"学习看板","type":"html","permissions":["focus:read"]}\n',
                encoding="utf-8",
            )
            (app_dir / "index.html").write_text("<html><body>ok</body></html>", encoding="utf-8")
            cap_ok = client.post(
                "/portal-api/workbench/apps/will_demo/capabilities/focus.list",
                json={"params": {}},
            )
            self.assertEqual(cap_ok.status_code, 200)
            self.assertEqual(len(cap_ok.json()["data"]["items"]), 1)
            cap_denied = client.post(
                "/portal-api/workbench/apps/will_demo/capabilities/ledger.summary",
                json={"params": {}},
            )
            self.assertEqual(cap_denied.status_code, 403)

            # Second user gets role='user' and sequential UID 0000002, subject to daily quota guard
            client2 = TestClient(main_mod.app)
            c2 = client2.post(
                "/portal-api/auth/email-code/send",
                json={"purpose": "register", "email": "bob@mail2.sysu.edu.cn"},
            ).json()["dev_code"]
            ok2 = client2.post(
                "/portal-api/auth/register",
                json={
                    "name": "bob",
                    "email": "bob@mail2.sysu.edu.cn",
                    "email_code": c2,
                    "password": "password123",
                    "invite_code": "sysu2026",
                },
            )
            self.assertEqual(ok2.status_code, 200, ok2.text)
            u2 = ok2.json()["user"]
            self.assertEqual(u2["role"], "user")
            self.assertEqual(u2["id"], "0000002")
            self.assertIsNone(check_daily_quota(u2))
            record_usage(user_id=u2["id"], usage={"total_tokens": 500})
            self.assertIsNotNone(check_daily_quota(u2))
            # Admin remains exempt
            record_usage(user_id=u1["id"], usage={"total_tokens": 500})
            self.assertIsNone(check_daily_quota(u1))


if __name__ == "__main__":
    unittest.main()
