from __future__ import annotations

import io
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient
from PIL import Image

from app import avatars, config, db, email_verification, main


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
        self.sent_codes: list[tuple[str, str, str]] = []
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
        email_verification.set_mail_sender(None)
        for lim in (
            main.login_ip_limiter,
            main.login_account_limiter,
            main.password_limiter,
            email_verification.email_code_ip_limiter,
        ):
            lim._events.clear() if hasattr(lim, "_events") else None
            lim._attempts.clear() if hasattr(lim, "_attempts") else None

    def tearDown(self) -> None:
        email_verification.set_mail_sender(None)
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def _capture_mail(self, to_email: str, code: str, purpose: str) -> None:
        self.sent_codes.append((to_email, code, purpose))

    def test_unconfigured_mail_returns_503_without_burning_cooldown(self) -> None:
        env = {"PORTAL_EDITION": "will", "PORTAL_INVITE_CODE": "SYSU2026", "PORTAL_MAIL_DEV_ECHO": ""}
        with patch.dict(os.environ, env, clear=False):
            client = TestClient(main.app)
            res = client.post(
                "/portal-api/auth/email-code/send",
                json={"purpose": "register", "email": "alice@mail2.sysu.edu.cn"},
            )
            self.assertEqual(res.status_code, 503)

            # Once mail pool sender is hooked up, immediate retry succeeds (no cooldown burned)
            email_verification.set_mail_sender(self._capture_mail)
            ok = client.post(
                "/portal-api/auth/email-code/send",
                json={"purpose": "register", "email": "alice@mail2.sysu.edu.cn"},
            )
            self.assertEqual(ok.status_code, 200, ok.text)
            self.assertEqual(len(self.sent_codes), 1)

    def test_will_email_verification_uid_login_rebind_password_and_avatars(self) -> None:
        email_verification.set_mail_sender(self._capture_mail)
        env = {"PORTAL_EDITION": "will", "PORTAL_INVITE_CODE": "SYSU2026"}
        with patch.dict(os.environ, env, clear=False):
            client = TestClient(main.app)

            # 1. Request register code
            send_res = client.post(
                "/portal-api/auth/email-code/send",
                json={"purpose": "register", "email": "Alice@Mail2.SYSU.edu.cn"},
            )
            self.assertEqual(send_res.status_code, 200, send_res.text)
            reg_code = self.sent_codes[-1][1]

            # Wrong code rejected
            bad_code = client.post(
                "/portal-api/auth/register",
                json={
                    "name": "alice",
                    "email": "Alice@Mail2.SYSU.edu.cn",
                    "email_code": "000000" if reg_code != "000000" else "999999",
                    "password": "Password123!",
                    "invite_code": "SYSU2026",
                },
            )
            self.assertEqual(bad_code.status_code, 400)

            # Register with valid code -> gets sequential 7-digit UID 0000001
            r = client.post(
                "/portal-api/auth/register",
                json={
                    "name": "alice",
                    "email": "Alice@Mail2.SYSU.edu.cn",
                    "email_code": reg_code,
                    "password": "Password123!",
                    "invite_code": "SYSU2026",
                },
            )
            self.assertEqual(r.status_code, 200, r.text)
            user = r.json()["user"]
            self.assertEqual(user["email"], "alice@mail2.sysu.edu.cn")
            self.assertEqual(user["id"], "0000001")
            self.assertEqual(config.resolve_agent_id(user["id"]), "u_0000001")
            self.assertEqual(config.resolve_user_id_for_agent("u_0000001"), "0000001")

            # Duplicate email rejected before sending code
            dup_send = client.post(
                "/portal-api/auth/email-code/send",
                json={"purpose": "register", "email": "alice@mail2.sysu.edu.cn"},
            )
            self.assertEqual(dup_send.status_code, 409)

            # 2. Nickname login strictly rejected in Will; email login works (case-insensitive)
            client.post("/portal-api/auth/logout")
            nick_login = client.post(
                "/portal-api/auth/login",
                json={"name": "alice", "password": "Password123!"},
            )
            self.assertEqual(nick_login.status_code, 400)

            login_res = client.post(
                "/portal-api/auth/login",
                json={"name": "ALICE@mail2.sysu.edu.cn", "password": "Password123!"},
            )
            self.assertEqual(login_res.status_code, 200, login_res.text)
            self.assertEqual(login_res.json()["user"]["id"], "0000001")

            # 3. Change email via email verification code only (no password required)
            send_rebind = client.post(
                "/portal-api/auth/email-code/send",
                json={"purpose": "change_email", "email": "alice.new@sysu.edu.cn"},
            )
            self.assertEqual(send_rebind.status_code, 200, send_rebind.text)
            rebind_code = self.sent_codes[-1][1]

            upd = client.patch(
                "/portal-api/auth/email",
                json={"email": "alice.new@sysu.edu.cn", "email_code": rebind_code},
            )
            self.assertEqual(upd.status_code, 200, upd.text)
            self.assertEqual(upd.json()["user"]["email"], "alice.new@sysu.edu.cn")

            # 4. Change password via email verification code only (no current_password required)
            send_pw = client.post(
                "/portal-api/auth/email-code/send",
                json={"purpose": "change_password"},
            )
            self.assertEqual(send_pw.status_code, 200, send_pw.text)
            self.assertEqual(self.sent_codes[-1][0], "alice.new@sysu.edu.cn")
            pw_code = self.sent_codes[-1][1]

            chg_pw = client.post(
                "/portal-api/auth/password",
                json={"email_code": pw_code, "new_password": "NewPassword456!"},
            )
            self.assertEqual(chg_pw.status_code, 200, chg_pw.text)

            # Verify login with new email & new password
            client.post("/portal-api/auth/logout")
            relogin = client.post(
                "/portal-api/auth/login",
                json={"name": "alice.new@sysu.edu.cn", "password": "NewPassword456!"},
            )
            self.assertEqual(relogin.status_code, 200, relogin.text)

            # 5. Second user gets UID 0000002
            client2 = TestClient(main.app)
            client2.post(
                "/portal-api/auth/email-code/send",
                json={"purpose": "register", "email": "bob@mail2.sysu.edu.cn"},
            )
            bob_code = self.sent_codes[-1][1]
            r2 = client2.post(
                "/portal-api/auth/register",
                json={
                    "name": "bob",
                    "email": "bob@mail2.sysu.edu.cn",
                    "email_code": bob_code,
                    "password": "Password123!",
                    "invite_code": "SYSU2026",
                },
            )
            self.assertEqual(r2.status_code, 200, r2.text)
            self.assertEqual(r2.json()["user"]["id"], "0000002")

            # 6. Upload user avatar & assistant avatar, then serve & reset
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

    def test_donut_disables_email_endpoints(self) -> None:
        with patch.dict(os.environ, {"PORTAL_EDITION": "donut"}, clear=False):
            from app import auth

            auth.seed_users()
            client = TestClient(main.app)
            send_res = client.post(
                "/portal-api/auth/email-code/send",
                json={"purpose": "register", "email": "test@example.com"},
            )
            self.assertEqual(send_res.status_code, 404)


if __name__ == "__main__":
    unittest.main()
