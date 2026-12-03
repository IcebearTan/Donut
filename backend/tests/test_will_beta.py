"""Unit tests for Will beta-access application flow and Donut edition isolation."""
from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

import app.auth as auth_mod
import app.db as db_mod
import app.main as main_mod
import app.rate_limit as rate_limit_mod
import app.will_beta as will_beta_mod


class WillBetaApplicationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.db_path = Path(self._tmp.name) / "portal.db"
        self.enterContext(patch.object(db_mod, "DB_PATH", self.db_path))
        self.enterContext(patch.object(main_mod, "login_ip_limiter", rate_limit_mod.SlidingWindowLimiter()))
        self.enterContext(patch.object(main_mod, "login_account_limiter", rate_limit_mod.SlidingWindowLimiter()))
        self.enterContext(
            patch.object(
                will_beta_mod,
                "beta_apply_limiter",
                rate_limit_mod.SlidingWindowLimiter(max_failures=8, window=600.0, lock=600.0),
            )
        )
        self.enterContext(
            patch.object(
                will_beta_mod,
                "beta_status_limiter",
                rate_limit_mod.SlidingWindowLimiter(max_failures=12, window=600.0, lock=600.0),
            )
        )
        db_mod.init_db()

    def test_donut_mode_blocks_beta_endpoints_with_404(self) -> None:
        with patch.dict(os.environ, {"PORTAL_EDITION": "donut", "PORTAL_AUTH_MODE": "seed"}, clear=False):
            client = TestClient(main_mod.app)
            r1 = client.post(
                "/portal-api/will/beta-apply",
                json={"name": "张三", "email": "zs@mail2.sysu.edu.cn"},
            )
            self.assertEqual(r1.status_code, 404)
            r2 = client.post(
                "/portal-api/will/beta-status",
                json={"email": "zs@mail2.sysu.edu.cn", "receipt_code": "WILL-AAAA-11"},
            )
            self.assertEqual(r2.status_code, 404)

    def test_will_beta_full_lifecycle_and_admin_review(self) -> None:
        env = {
            "PORTAL_EDITION": "will",
            "PORTAL_AUTH_MODE": "invite",
            "PORTAL_INVITE_CODE": "SYSU-BETA-2026",
            "PORTAL_SEED_USERS": "",
            "PORTAL_MAIL_DEV_ECHO": "1",
        }
        with patch.dict(os.environ, env, clear=False), patch.object(
            auth_mod, "DEFAULT_SEED_USERS", ""
        ):
            admin_client = TestClient(main_mod.app)
            # First user becomes admin
            c_admin = admin_client.post(
                "/portal-api/auth/email-code/send",
                json={"purpose": "register", "email": "admin1@mail2.sysu.edu.cn"},
            ).json()["dev_code"]
            reg_admin = admin_client.post(
                "/portal-api/auth/register",
                json={
                    "name": "admin1",
                    "email": "admin1@mail2.sysu.edu.cn",
                    "email_code": c_admin,
                    "password": "password123",
                    "invite_code": "SYSU-BETA-2026",
                },
            )
            self.assertEqual(reg_admin.status_code, 200, reg_admin.text)
            self.assertEqual(reg_admin.json()["user"]["role"], "admin")

            # Second user is non-admin
            user_client = TestClient(main_mod.app)
            c_user = user_client.post(
                "/portal-api/auth/email-code/send",
                json={"purpose": "register", "email": "student1@mail2.sysu.edu.cn"},
            ).json()["dev_code"]
            reg_user = user_client.post(
                "/portal-api/auth/register",
                json={
                    "name": "student1",
                    "email": "student1@mail2.sysu.edu.cn",
                    "email_code": c_user,
                    "password": "password123",
                    "invite_code": "SYSU-BETA-2026",
                },
            )
            self.assertEqual(reg_user.status_code, 200, reg_user.text)
            self.assertEqual(reg_user.json()["user"]["role"], "user")

            # Public applicant submits beta application
            pub_client = TestClient(main_mod.app)
            apply_res = pub_client.post(
                "/portal-api/will/beta-apply",
                json={
                    "name": "林同学",
                    "email": "Lin@Mail2.SYSU.edu.cn",
                    "affiliation": "生物医学工程学院 2024 级硕士",
                    "role_type": "研究生",
                    "scenarios": ["科研论文", "课程与DDL"],
                    "platform_pref": "android",
                    "note": "希望用来整理课题组周报与文献笔记",
                },
            )
            self.assertEqual(apply_res.status_code, 200)
            data = apply_res.json()
            self.assertTrue(data["ok"])
            self.assertFalse(data["already_applied"])
            self.assertEqual(data["status"], "pending")
            code = data["receipt_code"]
            self.assertTrue(code.startswith("WILL-"))

            # Duplicate email returns existing receipt smoothly
            dup_res = pub_client.post(
                "/portal-api/will/beta-apply",
                json={"name": "林同学", "email": "lin@mail2.sysu.edu.cn"},
            )
            self.assertEqual(dup_res.status_code, 200)
            self.assertTrue(dup_res.json()["already_applied"])
            self.assertEqual(dup_res.json()["receipt_code"], code)

            # Public status check works with right receipt code, rejects wrong code
            bad_st = pub_client.post(
                "/portal-api/will/beta-status",
                json={"email": "lin@mail2.sysu.edu.cn", "receipt_code": "WILL-XXXX-99"},
            )
            self.assertEqual(bad_st.status_code, 404)

            ok_st = pub_client.post(
                "/portal-api/will/beta-status",
                json={"email": "lin@mail2.sysu.edu.cn", "receipt_code": code.lower()},
            )
            self.assertEqual(ok_st.status_code, 200)
            self.assertEqual(ok_st.json()["status"], "pending")

            # Non-admin cannot list beta applications
            self.assertEqual(user_client.get("/portal-api/admin/beta-applications").status_code, 403)

            # Admin lists, approves, and sees invite code
            listed = admin_client.get("/portal-api/admin/beta-applications?status=pending").json()
            self.assertEqual(listed["counts"]["pending"], 1)
            self.assertEqual(listed["invite_code"], "SYSU-BETA-2026")
            app_id = listed["items"][0]["id"]

            rev = admin_client.patch(
                f"/portal-api/admin/beta-applications/{app_id}",
                json={"status": "approved", "admin_note": "欢迎加入内测，邀请码已发送至邮箱"},
            )
            self.assertEqual(rev.status_code, 200)
            self.assertEqual(rev.json()["item"]["status"], "approved")

            # Public status now reflects approved + admin note
            after_st = pub_client.post(
                "/portal-api/will/beta-status",
                json={"email": "lin@mail2.sysu.edu.cn", "receipt_code": code},
            ).json()
            self.assertEqual(after_st["status"], "approved")
            self.assertIn("欢迎加入内测", after_st["admin_note"])

            # Admin can delete test entry
            deleted = admin_client.delete(f"/portal-api/admin/beta-applications/{app_id}")
            self.assertEqual(deleted.status_code, 200)
            self.assertEqual(
                admin_client.get("/portal-api/admin/beta-applications").json()["counts"]["all"], 0
            )

    def test_beta_emails_on_apply_approve_resend_and_test(self) -> None:
        sent_messages: list[dict[str, str]] = []

        def fake_send_smtp_email(*, to_email, subject, plain_body, html_body, cfg=None, timeout=12.0):
            sent_messages.append(
                {"to": to_email, "subject": subject, "plain": plain_body, "html": html_body}
            )
            return True, "sent"

        env = {
            "PORTAL_EDITION": "will",
            "PORTAL_AUTH_MODE": "invite",
            "PORTAL_INVITE_CODE": "SYSU-MAIL-2026",
            "PORTAL_SEED_USERS": "",
            "PORTAL_MAIL_DEV_ECHO": "1",
            "WILL_SMTP_HOST": "smtp.example.com",
            "WILL_SMTP_PORT": "465",
            "WILL_SMTP_USER": "will@example.com",
            "WILL_SMTP_PASS": "secret-auth-code",
        }
        with patch.dict(os.environ, env, clear=False), patch.object(
            auth_mod, "DEFAULT_SEED_USERS", ""
        ), patch.object(will_beta_mod, "send_smtp_email", side_effect=fake_send_smtp_email):
            import app.email_verification as ev_mod
            with patch.object(ev_mod, "send_smtp_email", side_effect=fake_send_smtp_email):
                admin_client = TestClient(main_mod.app)
                c_adm = admin_client.post(
                    "/portal-api/auth/email-code/send",
                    json={"purpose": "register", "email": "adminmail@mail2.sysu.edu.cn"},
                ).json()["dev_code"]
                sent_messages.clear()
                reg_adm = admin_client.post(
                    "/portal-api/auth/register",
                    json={
                        "name": "adminmail",
                        "email": "adminmail@mail2.sysu.edu.cn",
                        "email_code": c_adm,
                        "password": "password123",
                        "invite_code": "SYSU-MAIL-2026",
                    },
                )
                self.assertEqual(reg_adm.status_code, 200, reg_adm.text)

            pub_client = TestClient(main_mod.app)
            apply_res = pub_client.post(
                "/portal-api/will/beta-apply",
                json={"name": "陈同学", "email": "chen@mail2.sysu.edu.cn", "platform_pref": "android"},
            )
            self.assertEqual(apply_res.status_code, 200)
            self.assertTrue(apply_res.json()["email_queued"])
            code = apply_res.json()["receipt_code"]

            # Greeting email dispatched in background task
            self.assertEqual(len(sent_messages), 1)
            self.assertEqual(sent_messages[0]["to"], "chen@mail2.sysu.edu.cn")
            self.assertIn(code, sent_messages[0]["plain"])
            self.assertIn(code, sent_messages[0]["html"])

            listed = admin_client.get("/portal-api/admin/beta-applications").json()
            self.assertTrue(listed["smtp"]["configured"])
            item = listed["items"][0]
            self.assertEqual(item["apply_email_status"], "sent")

            # Approving triggers welcome + invite code email
            rev = admin_client.patch(
                f"/portal-api/admin/beta-applications/{item['id']}",
                json={"status": "approved", "admin_note": "欢迎体验 Will！"},
            )
            self.assertEqual(rev.status_code, 200)
            self.assertTrue(rev.json()["email_queued"])
            self.assertEqual(len(sent_messages), 2)
            self.assertIn("SYSU-MAIL-2026", sent_messages[1]["plain"])
            self.assertIn("SYSU-MAIL-2026", sent_messages[1]["html"])
            self.assertIn("欢迎体验 Will！", sent_messages[1]["html"])

            # Resend approval email works synchronously
            resend = admin_client.post(
                f"/portal-api/admin/beta-applications/{item['id']}/resend-email",
                json={"kind": "approve"},
            )
            self.assertEqual(resend.status_code, 200)
            self.assertEqual(resend.json()["item"]["approve_email_status"], "sent")
            self.assertEqual(len(sent_messages), 3)

            # Admin test-mail endpoint works
            test_mail = admin_client.post(
                "/portal-api/admin/beta-mail/test",
                json={"to_email": "admin@mail2.sysu.edu.cn"},
            )
            self.assertEqual(test_mail.status_code, 200)
            self.assertEqual(len(sent_messages), 4)
            self.assertIn("[发信测试]", sent_messages[3]["subject"])


if __name__ == "__main__":
    unittest.main()
