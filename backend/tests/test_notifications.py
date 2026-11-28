"""Unit tests for Donut's two web notification channels (side banner + main chat push) & Cron Bridge."""
from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = tempfile.TemporaryDirectory()
os.environ["PORTAL_DATA_DIR"] = _TMP.name
os.environ["OPENCLAW_HOME"] = _TMP.name
os.environ["OPENCLAW_GATEWAY_TOKEN"] = "test-gateway-secret-token"
os.environ["PORTAL_DISABLE_CRON_BRIDGE"] = "1"
os.environ["PORTAL_SEED_USERS"] = "bear:pass1234:小熊,her:pass5678:她"

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from app import auth, cron_bridge, db, main, notifications  # noqa: E402


class NotificationsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._orig_db_path = db.DB_PATH
        cls._tmp_dir = tempfile.TemporaryDirectory()
        db.DB_PATH = Path(cls._tmp_dir.name) / "portal.db"
        cls.client_ctx = TestClient(main.app)
        cls.client = cls.client_ctx.__enter__()
        with db.db_session() as conn:
            conn.execute(
                "UPDATE users SET pass_hash = ?, token_version = 1 WHERE id = 'bear'",
                (auth.hash_password("pass1234"),),
            )
            conn.execute(
                "UPDATE users SET pass_hash = ?, token_version = 1 WHERE id = 'her'",
                (auth.hash_password("pass5678"),),
            )

    @classmethod
    def tearDownClass(cls) -> None:
        cls.client_ctx.__exit__(None, None, None)
        db.DB_PATH = cls._orig_db_path
        cls._tmp_dir.cleanup()
        _TMP.cleanup()

    def _login(self, account: str, password: str) -> TestClient:
        c = TestClient(main.app)
        r = c.post("/portal-api/auth/login", json={"name": account, "password": password})
        self.assertEqual(r.status_code, 200, r.text)
        return c

    def test_01_banner_and_chat_notify_user_isolation(self) -> None:
        bear = self._login("bear", "pass1234")
        her = self._login("her", "pass5678")

        # 1) Banner notification via user cookie
        r1 = bear.post(
            "/portal-api/notify/banner",
            json={"title": "喝水提醒", "body": "起来活动两分钟", "level": "info"},
        )
        self.assertEqual(r1.status_code, 200, r1.text)
        nid = r1.json()["notification"]["id"]

        bear_list = bear.get("/portal-api/notifications").json()["notifications"]
        her_list = her.get("/portal-api/notifications").json()["notifications"]
        self.assertTrue(any(n["id"] == nid for n in bear_list))
        self.assertEqual(her_list, [])

        # Her cannot dismiss Bear's notification
        self.assertFalse(her.post(f"/portal-api/notifications/{nid}/dismiss").json()["dismissed"])
        self.assertTrue(bear.post(f"/portal-api/notifications/{nid}/dismiss").json()["dismissed"])
        self.assertFalse(any(n["id"] == nid for n in bear.get("/portal-api/notifications").json()["notifications"]))

    def test_02_agent_token_notify_banner_and_chat_with_dedupe(self) -> None:
        bear = self._login("bear", "pass1234")
        her = self._login("her", "pass5678")

        # Bad token rejected
        bad = self.client.post(
            "/portal-api/notify/banner",
            headers={"Authorization": "Bearer wrong-token", "X-OpenClaw-Agent-Id": "main"},
            json={"title": "x"},
        )
        self.assertEqual(bad.status_code, 401)

        # Valid loopback agent token pushes long report to bear's main chat
        headers = {
            "Authorization": "Bearer test-gateway-secret-token",
            "X-OpenClaw-Agent-Id": "main",
        }
        r = self.client.post(
            "/portal-api/notify/chat",
            headers=headers,
            json={
                "title": "11-28 早报",
                "content": "11-28 早报\n\n- 今天要做：学籍核查",
                "dedupe_key": "daily-2026-11-28",
                "also_banner": True,
            },
        )
        self.assertEqual(r.status_code, 200, r.text)
        self.assertTrue(r.json()["created"])
        sid = r.json()["session_id"]
        self.assertEqual(sid, "main-bear")

        # Dedupe retry does not duplicate chat bubble
        r_dup = self.client.post(
            "/portal-api/notify/chat",
            headers=headers,
            json={
                "title": "11-28 早报",
                "content": "11-28 早报\n\n- 今天要做：学籍核查",
                "dedupe_key": "daily-2026-11-28",
                "also_banner": True,
            },
        )
        self.assertEqual(r_dup.status_code, 200)
        self.assertFalse(r_dup.json()["created"])

        msgs = bear.get("/portal-api/sessions/main-bear/messages").json()["messages"]
        self.assertEqual(sum(1 for m in msgs if "11-28 早报" in m["content"]), 1)
        # Her's main chat untouched
        her.get("/portal-api/sessions")
        her_msgs = her.get("/portal-api/sessions/main-her/messages").json()["messages"]
        self.assertEqual(her_msgs, [])

    def test_03_cron_bridge_auto_routing_and_prefs(self) -> None:
        self.assertEqual(
            cron_bridge.decide_cron_delivery_mode(
                configured_mode="auto",
                job_name="提醒下载年度人物比赛照片",
                summary="记得把年度人物比赛的照片下载一下。",
            ),
            "banner",
        )
        self.assertEqual(
            cron_bridge.decide_cron_delivery_mode(
                configured_mode="auto",
                job_name="每日焦点同步与日报",
                summary="今天焦点没变化。",
            ),
            "chat",
        )
        self.assertEqual(
            cron_bridge.decide_cron_delivery_mode(
                configured_mode="auto",
                job_name="自定义任务",
                summary="第一行\n第二行\n第三行\n第四行",
            ),
            "chat",
        )

        # Simulate short reminder cron finished event -> goes to side banner for `her`
        ok = asyncio.run(
            cron_bridge.handle_cron_finished_event(
                {
                    "action": "finished",
                    "jobId": "job-her-remind",
                    "runAtMs": 1795900000000,
                    "status": "ok",
                    "summary": "记得喝温水哦",
                    "job": {"id": "job-her-remind", "name": "喝水提醒", "agentId": "her"},
                }
            )
        )
        self.assertTrue(ok)
        her_banners = notifications.list_active_notifications("her")
        self.assertTrue(any(b["title"] == "喝水提醒" and b["body"] == "记得喝温水哦" for b in her_banners))

        # System dreaming job & NO_REPLY are silently ignored
        self.assertFalse(
            asyncio.run(
                cron_bridge.handle_cron_finished_event(
                    {
                        "action": "finished",
                        "jobId": "job-dream",
                        "runAtMs": 1795900000001,
                        "status": "ok",
                        "summary": "NO_REPLY",
                        "job": {"id": "job-dream", "name": "Memory Dreaming Promotion", "agentId": "main"},
                    }
                )
            )
        )

        # Respect explicit `silent` preference
        notifications.set_cron_notify_mode("her", "job-her-silent", "silent")
        self.assertFalse(
            asyncio.run(
                cron_bridge.handle_cron_finished_event(
                    {
                        "action": "finished",
                        "jobId": "job-her-silent",
                        "runAtMs": 1795900000002,
                        "status": "ok",
                        "summary": "静默测试",
                        "job": {"id": "job-her-silent", "name": "静默任务", "agentId": "her"},
                    }
                )
            )
        )


if __name__ == "__main__":
    unittest.main()
