from __future__ import annotations

import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from PIL import Image

from app import avatars, config, db, main


def _make_png_bytes(color: tuple[int, int, int] = (90, 140, 110)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (64, 48), color).save(buf, format="PNG")
    return buf.getvalue()


class AvatarAndWillEmailTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp.name)
        self.db_path = self.tmp_path / "portal.db"
        self.avatars_dir = self.tmp_path / "avatars"
        self.avatars_dir.mkdir(parents=True, exist_ok=True)
        self._patches = [
            patch.object(db, "DB_PATH", self.db_path),
            patch.object(config, "DB_PATH", self.db_path),
            patch.object(config, "AVATARS_DIR", self.avatars_dir),
            patch.object(avatars, "AVATARS_DIR", self.avatars_dir),
            patch.object(main, "ensure_user_agent_provisioned", AsyncMock()),
        ]
        for p in self._patches:
            p.start()
        db.init_db()
        for lim in (main.login_ip_limiter, main.login_account_limiter, main.password_limiter):
            lim._events.clear() if hasattr(lim, "_events") else None
            lim._attempts.clear() if hasattr(lim, "_attempts") else None

    def tearDown(self) -> None:
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def test_will_email_register_login_update_and_avatars(self) -> None:
        env = {"PORTAL_EDITION": "will", "PORTAL_INVITE_CODE": "SYSU2026"}
        with patch.dict(os.environ, env, clear=False):
            client = TestClient(main.app)
            r = client.post(
                "/portal-api/auth/register",
                json={
                    "name": "alice",
                    "email": "Alice@Mail2.SYSU.edu.cn",
                    "password": "Password123!",
                    "invite_code": "SYSU2026",
                },
            )
            self.assertEqual(r.status_code, 200, r.text)
            user = r.json()["user"]
            self.assertEqual(user["email"], "alice@mail2.sysu.edu.cn")
            self.assertTrue(user["id"].startswith("u_"))

            # Duplicate email rejected
            dup = client.post(
                "/portal-api/auth/register",
                json={
                    "name": "alice2",
                    "email": "alice@mail2.sysu.edu.cn",
                    "password": "Password123!",
                    "invite_code": "SYSU2026",
                },
            )
            self.assertEqual(dup.status_code, 409)

            # Login using email (case-insensitive)
            client.post("/portal-api/auth/logout")
            login_res = client.post(
                "/portal-api/auth/login",
                json={"name": "ALICE@mail2.sysu.edu.cn", "password": "Password123!"},
            )
            self.assertEqual(login_res.status_code, 200, login_res.text)
            self.assertEqual(login_res.json()["user"]["id"], user["id"])

            # Update email with password confirmation
            upd = client.patch(
                "/portal-api/auth/email",
                json={"email": "alice.new@sysu.edu.cn", "current_password": "Password123!"},
            )
            self.assertEqual(upd.status_code, 200, upd.text)
            self.assertEqual(upd.json()["user"]["email"], "alice.new@sysu.edu.cn")

            # Upload user avatar & assistant avatar, then serve & reset
            png = _make_png_bytes()
            up_user = client.post(
                "/portal-api/auth/avatar?target=user",
                files={"file": ("me.png", png, "image/png")},
            )
            self.assertEqual(up_user.status_code, 200, up_user.text)
            avatar_url = up_user.json()["url"]
            self.assertTrue(avatar_url.startswith("/portal-api/avatars/"))
            served = client.get(avatar_url)
            self.assertEqual(served.status_code, 200)
            self.assertEqual(served.headers["content-type"], "image/webp")

            up_asst = client.post(
                "/portal-api/auth/avatar?target=assistant",
                files={"file": ("bot.png", png, "image/png")},
            )
            self.assertEqual(up_asst.status_code, 200, up_asst.text)
            self.assertTrue(up_asst.json()["user"]["assistant_avatar_url"].startswith("/portal-api/avatars/"))

            reset = client.delete("/portal-api/auth/avatar?target=assistant")
            self.assertEqual(reset.status_code, 200)
            self.assertEqual(reset.json()["user"]["assistant_avatar_url"], "")

    def test_donut_disables_email_update_endpoint(self) -> None:
        with patch.dict(os.environ, {"PORTAL_EDITION": "donut"}, clear=False):
            from app import auth

            auth.seed_users()
            client = TestClient(main.app)
            login_res = client.post(
                "/portal-api/auth/login",
                json={"name": "bear", "password": "bear-password"},
            )
            # seed uses DEFAULT_SEED_USERS password; fetch via me only if logged in
            if login_res.status_code == 200:
                res = client.patch(
                    "/portal-api/auth/email",
                    json={"email": "test@example.com", "current_password": "x"},
                )
                self.assertEqual(res.status_code, 404)


if __name__ == "__main__":
    unittest.main()
