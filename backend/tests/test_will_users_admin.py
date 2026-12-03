"""Contract & security tests for Will admin user management panel APIs."""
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
from app.usage_guard import check_daily_quota, record_usage

WILL_ENV = {
    "PORTAL_EDITION": "will",
    "PORTAL_AUTH_MODE": "invite",
    "PORTAL_VAULT_MODE": "data",
    "WILL_DAILY_TURNS_LIMIT": "5",
    "WILL_DAILY_TOKENS_LIMIT": "10000",
}


class WillUsersAdminTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.vault_dir = self.root / "vault"
        self.vault_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.root / "portal.db"

        self.enterContext(patch.object(db_mod, "DB_PATH", self.db_path))
        self.enterContext(patch.object(config, "VAULT_DIR", self.vault_dir))
        self.enterContext(patch.object(main_mod, "login_ip_limiter", rate_limit_mod.SlidingWindowLimiter()))
        self.enterContext(patch.object(main_mod, "login_account_limiter", rate_limit_mod.SlidingWindowLimiter()))
        auth_mod._last_active_cache.clear()
        db_mod.init_db()

    def _seed_user(self, uid: str, name: str, email: str, password: str, role: str = "user") -> None:
        with db_mod.db_session() as conn:
            conn.execute(
                """
                INSERT INTO users (id, display_name, email, pass_hash, role, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (uid, name, email, auth_mod.hash_password(password), role, db_mod.now_ms()),
            )

    def _login(self, client: TestClient, email: str, password: str) -> None:
        res = client.post("/portal-api/auth/login", json={"name": email, "password": password})
        self.assertEqual(res.status_code, 200, res.text)

    def test_donut_mode_returns_404(self) -> None:
        self._seed_user("bear", "小熊", "bear@example.com", "pass12345", role="admin")
        with patch.dict(os.environ, {"PORTAL_EDITION": "donut", "PORTAL_AUTH_MODE": "seed"}, clear=False):
            client = TestClient(main_mod.app)
            r = client.post("/portal-api/auth/login", json={"name": "bear", "password": "pass12345"})
            self.assertEqual(r.status_code, 200)
            res = client.get("/portal-api/admin/users")
            self.assertEqual(res.status_code, 404)

    def test_non_admin_forbidden_in_will(self) -> None:
        self._seed_user("0000001", "Admin", "admin@sysu.edu.cn", "pass12345", role="admin")
        self._seed_user("0000002", "Alice", "alice@sysu.edu.cn", "pass12345", role="user")
        with patch.dict(os.environ, WILL_ENV, clear=False):
            client = TestClient(main_mod.app)
            self._login(client, "alice@sysu.edu.cn", "pass12345")
            res = client.get("/portal-api/admin/users")
            self.assertEqual(res.status_code, 403)

    def test_list_detail_quota_override_and_lifecycle(self) -> None:
        self._seed_user("0000001", "Admin", "admin@sysu.edu.cn", "adminpass1", role="admin")
        self._seed_user("0000002", "Alice", "alice@sysu.edu.cn", "alicepass1", role="user")
        self._seed_user("0000003", "Bob", "bob@sysu.edu.cn", "bobpass123", role="user")

        # Seed usage for Alice (2 turns, 1500 tokens)
        record_usage(user_id="0000002", usage={"total_tokens": 800})
        record_usage(user_id="0000002", usage={"total_tokens": 700})

        with patch.dict(os.environ, WILL_ENV, clear=False):
            admin_client = TestClient(main_mod.app)
            alice_client = TestClient(main_mod.app)
            self._login(admin_client, "admin@sysu.edu.cn", "adminpass1")
            self._login(alice_client, "alice@sysu.edu.cn", "alicepass1")

            # List & summary
            listed = admin_client.get("/portal-api/admin/users")
            self.assertEqual(listed.status_code, 200)
            payload = listed.json()
            self.assertEqual(payload["summary"]["total_users"], 3)
            self.assertEqual(payload["summary"]["today_turns"], 2)
            self.assertEqual(payload["summary"]["today_tokens"], 1500)
            self.assertEqual(payload["users"][0]["id"], "0000002")

            # Detail 7-day series
            detail = admin_client.get("/portal-api/admin/users/0000002")
            self.assertEqual(detail.status_code, 200)
            self.assertEqual(len(detail.json()["daily_series"]), 7)
            self.assertEqual(detail.json()["daily_series"][-1]["tokens"], 1500)

            # Custom quota override: cap Alice at 2 turns -> immediately hits quota
            upd = admin_client.patch(
                "/portal-api/admin/users/0000002",
                json={"daily_turns_limit": 2, "admin_note": "种子体验用户"},
            )
            self.assertEqual(upd.status_code, 200)
            self.assertEqual(upd.json()["user"]["quota_state"], "exceeded")
            self.assertIsNotNone(check_daily_quota({"id": "0000002", "role": "user"}))

            # Unlimited VIP override (-1) clears quota block
            upd_vip = admin_client.patch(
                "/portal-api/admin/users/0000002",
                json={"daily_turns_limit": -1, "daily_tokens_limit": -1},
            )
            self.assertEqual(upd_vip.status_code, 200)
            self.assertEqual(upd_vip.json()["user"]["quota_state"], "unlimited")
            self.assertIsNone(check_daily_quota({"id": "0000002", "role": "user"}))

            # Admin cannot disable self
            self_dis = admin_client.patch("/portal-api/admin/users/0000001", json={"status": "disabled"})
            self.assertEqual(self_dis.status_code, 400)

            # Disabling Alice immediately invalidates her session and blocks login
            dis = admin_client.patch(
                "/portal-api/admin/users/0000002",
                json={"status": "disabled", "disabled_reason": "测试停用"},
            )
            self.assertEqual(dis.status_code, 200)
            self.assertEqual(alice_client.get("/portal-api/auth/me").status_code, 403)
            re_login = alice_client.post(
                "/portal-api/auth/login", json={"name": "alice@sysu.edu.cn", "password": "alicepass1"}
            )
            self.assertEqual(re_login.status_code, 403)
            self.assertIn("测试停用", re_login.json()["detail"])

            # Broadcast skips disabled Alice (hits Admin + Bob = 2)
            bc = admin_client.post(
                "/portal-api/admin/users/broadcast",
                json={"title": "维护通知", "body": "今晚升级", "level": "info", "include_admins": True},
            )
            self.assertEqual(bc.status_code, 200)
            self.assertEqual(bc.json()["recipients_count"], 2)

            # Restore Alice & reset password
            self.assertEqual(
                admin_client.patch("/portal-api/admin/users/0000002", json={"status": "active"}).status_code,
                200,
            )
            rp = admin_client.post("/portal-api/admin/users/0000002/reset-password", json={})
            self.assertEqual(rp.status_code, 200)
            temp_pw = rp.json()["temp_password"]
            self.assertGreaterEqual(len(temp_pw), 12)
            self.assertEqual(
                alice_client.post(
                    "/portal-api/auth/login", json={"name": "alice@sysu.edu.cn", "password": "alicepass1"}
                ).status_code,
                401,
            )
            self._login(alice_client, "alice@sysu.edu.cn", temp_pw)

            # Force logout revokes Alice's fresh cookie
            self.assertEqual(admin_client.post("/portal-api/admin/users/0000002/force-logout").status_code, 200)
            self.assertEqual(alice_client.get("/portal-api/auth/me").status_code, 401)

            # Delete Bob requires exact display_name
            bad_del = admin_client.request(
                "DELETE", "/portal-api/admin/users/0000003", json={"confirm_name": "Wrong"}
            )
            self.assertEqual(bad_del.status_code, 400)
            ok_del = admin_client.request(
                "DELETE", "/portal-api/admin/users/0000003", json={"confirm_name": "Bob"}
            )
            self.assertEqual(ok_del.status_code, 200)
            self.assertEqual(admin_client.get("/portal-api/admin/users").json()["summary"]["total_users"], 2)
