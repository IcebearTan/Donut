"""Unit tests for the official 时光简报 (Briefings) plugin:
default daily stream, per-user isolation, stream CRUD, 0-token local collector,
recursive prev_briefings, agent /notify/briefing delivery, and cron_bridge dedupe.
"""
from __future__ import annotations

import asyncio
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
from app import (  # noqa: E402
    auth,
    cron_bridge,
    db,
    main,
    workbench_briefings,
    workbench_briefings_collect,
    workbench_focus,
    workbench_modules,
    workbench_pomodoro,
)


class BriefingsPluginTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp_dir = tempfile.TemporaryDirectory()
        root = Path(cls._tmp_dir.name)
        vault = root / "vault"
        vault.mkdir(parents=True, exist_ok=True)

        cls._orig_db = db.DB_PATH
        cls._orig_vaults = {
            "briefings": workbench_briefings.VAULT_DIR,
            "collect": workbench_briefings_collect.VAULT_DIR,
            "focus": workbench_focus.VAULT_DIR,
            "pomodoro": workbench_pomodoro.VAULT_DIR,
            "modules": workbench_modules.VAULT_DIR,
        }
        db.DB_PATH = root / "portal.db"
        workbench_briefings.VAULT_DIR = vault
        workbench_briefings_collect.VAULT_DIR = vault
        workbench_focus.VAULT_DIR = vault
        workbench_pomodoro.VAULT_DIR = vault
        workbench_modules.VAULT_DIR = vault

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
        db.DB_PATH = cls._orig_db
        workbench_briefings.VAULT_DIR = cls._orig_vaults["briefings"]
        workbench_briefings_collect.VAULT_DIR = cls._orig_vaults["collect"]
        workbench_focus.VAULT_DIR = cls._orig_vaults["focus"]
        workbench_pomodoro.VAULT_DIR = cls._orig_vaults["pomodoro"]
        workbench_modules.VAULT_DIR = cls._orig_vaults["modules"]
        cls._tmp_dir.cleanup()
        _TMP.cleanup()

    def _login(self, account: str, password: str) -> TestClient:
        c = TestClient(main.app)
        r = c.post("/portal-api/auth/login", json={"name": account, "password": password})
        self.assertEqual(r.status_code, 200, r.text)
        return c

    def test_01_registered_in_modules_and_default_daily_stream(self) -> None:
        bear = self._login("bear", "pass1234")
        mods = bear.get("/portal-api/workbench/modules").json()["modules"]
        plugin = next((m for m in mods if m["id"] == "briefings"), None)
        self.assertIsNotNone(plugin)
        self.assertEqual(plugin["name"], "时光简报")
        self.assertTrue(plugin["enabled"])

        state = bear.get("/portal-api/workbench/briefings/state").json()
        self.assertEqual(len(state["streams"]), 1)
        self.assertEqual(state["streams"][0]["id"], "daily")
        self.assertTrue(state["streams"][0]["enabled"])
        self.assertEqual(state["streams"][0]["cron_expr"], "30 8 * * *")

    def test_02_stream_crud_and_two_user_isolation(self) -> None:
        bear = self._login("bear", "pass1234")
        her = self._login("her", "pass5678")

        created = bear.post(
            "/portal-api/workbench/briefings/streams",
            json={
                "id": "weekly",
                "name": "每周复盘",
                "cadence": "weekly",
                "schedule_time": "21:00",
                "weekday": 0,
                "sections": [{"id": "prev_briefings", "enabled": True}, {"id": "focus", "enabled": True}],
                "tone": "editorial",
                "length": "detailed",
                "deliver_chat_card": True,
                "deliver_banner": True,
            },
        )
        self.assertEqual(created.status_code, 200, created.text)
        self.assertEqual(created.json()["stream"]["cron_expr"], "0 21 * * 0")

        # Her must NOT see Bear's weekly stream
        her_streams = her.get("/portal-api/workbench/briefings/state").json()["streams"]
        self.assertEqual([s["id"] for s in her_streams], ["daily"])

        # Update settings
        up = bear.put(
            "/portal-api/workbench/briefings/settings",
            json={"default_city": "杭州", "default_deliver_chat_card": True},
        )
        self.assertEqual(up.status_code, 200)
        self.assertEqual(up.json()["settings"]["default_city"], "杭州")

    def test_03_agent_publish_main_chat_card_banner_and_isolation(self) -> None:
        bear = self._login("bear", "pass1234")
        her = self._login("her", "pass5678")

        res = self.client.post(
            "/portal-api/notify/briefing",
            headers={
                "Authorization": "Bearer test-gateway-secret-token",
                "X-OpenClaw-Agent-Id": "main",
            },
            json={
                "stream_id": "daily",
                "title": "11月28日 · 每日简报",
                "summary": "今日 2 项紧急焦点，昨日消费 ¥68。",
                "content": "## 今日焦点\n- 完成时光简报插件\n\n## 天气出行\n- 上海晴 16°C",
                "metrics": [{"label": "今日焦点", "value": "2 紧急"}],
                "dedupe_key": "test-daily-2026-11-28",
            },
        )
        self.assertEqual(res.status_code, 200, res.text)
        body = res.json()
        self.assertTrue(body["created"])
        self.assertTrue(body["delivery"]["chat_delivered"])
        self.assertTrue(body["delivery"]["banner_delivered"])
        issue_id = body["issue"]["id"]

        # Dedupe hit returns created=False
        dup = self.client.post(
            "/portal-api/notify/briefing",
            headers={
                "Authorization": "Bearer test-gateway-secret-token",
                "X-OpenClaw-Agent-Id": "main",
            },
            json={
                "stream_id": "daily",
                "title": "11月28日 · 每日简报",
                "content": "dup",
                "dedupe_key": "test-daily-2026-11-28",
            },
        )
        self.assertEqual(dup.status_code, 200)
        self.assertFalse(dup.json()["created"])

        # Bear can read & star the issue; Her gets 404
        detail = bear.get(f"/portal-api/workbench/briefings/issues/{issue_id}")
        self.assertEqual(detail.status_code, 200)
        self.assertIn("完成时光简报插件", detail.json()["issue"]["content"])
        self.assertEqual(her.get(f"/portal-api/workbench/briefings/issues/{issue_id}").status_code, 404)

        patched = bear.patch(
            f"/portal-api/workbench/briefings/issues/{issue_id}",
            json={"starred": True},
        )
        self.assertTrue(patched.json()["issue"]["starred"])

        # Main chat received compact briefing metadata + banner has briefing_issue_id
        sessions = bear.get("/portal-api/sessions").json()["sessions"]
        main_sess = next(s for s in sessions if s["is_main"] == 1)
        msgs = bear.get(f"/portal-api/sessions/{main_sess['id']}/messages").json()["messages"]
        card_msg = next((m for m in msgs if (m.get("usage") or {}).get("source") == "briefings"), None)
        self.assertIsNotNone(card_msg)
        self.assertEqual(card_msg["usage"]["briefing"]["issue_id"], issue_id)

        banners = bear.get("/portal-api/notifications").json()["notifications"]
        self.assertTrue(any((b.get("meta") or {}).get("briefing_issue_id") == issue_id for b in banners))

        # Weekly local collector picks up the daily issue via prev_briefings
        cfg = workbench_briefings.load_briefings_config("bear")
        weekly = next(s for s in cfg["streams"] if s["id"] == "weekly")
        collected = workbench_briefings_collect.collect_local_briefing_context("bear", weekly, cfg["settings"])
        self.assertIn("11月28日 · 每日简报", collected["local_markdown"])

    def test_04_cron_bridge_skips_managed_briefing_success(self) -> None:
        delivered = asyncio.run(
            cron_bridge.handle_cron_finished_event(
                {
                    "action": "finished",
                    "jobId": "job-brief-1",
                    "status": "ok",
                    "summary": "NO_REPLY",
                    "job": {
                        "id": "job-brief-1",
                        "name": "时光简报 · 每日简报",
                        "description": "时光简报自动出刊 · 每日简报 [managed-by=briefings stream=daily]",
                        "agentId": "main",
                    },
                }
            )
        )
        self.assertFalse(delivered)

    def test_05_capsule_hard_cap_agent_api_and_ai_metric_merge(self) -> None:
        bear = self._login("bear", "pass1234")
        her = self._login("her", "pass5678")

        # 1) Hard cap: >4 capsules MUST be rejected with 400/422
        too_many = bear.post(
            "/portal-api/workbench/briefings/streams",
            json={
                "id": "capped",
                "name": "超限测试",
                "cadence": "daily",
                "metrics_config": {
                    "max_count": 4,
                    "slots": [
                        {"id": f"s{i}", "label": f"指标{i}", "source": "ai", "hint": ""}
                        for i in range(5)
                    ],
                },
            },
        )
        self.assertIn(too_many.status_code, (400, 422), too_many.text)

        # 2) Agent loopback API can freely configure custom <=4 capsules for bear without touching her
        agent_res = self.client.post(
            "/portal-api/agent/briefings/streams",
            headers={
                "Authorization": "Bearer test-gateway-secret-token",
                "X-OpenClaw-Agent-Id": "main",
            },
            json={
                "id": "daily",
                "metrics_config": {
                    "max_count": 4,
                    "slots": [
                        {"id": "focus", "label": "待办焦点", "source": "focus", "hint": ""},
                        {"id": "weather", "label": "上海天气", "source": "ai", "hint": "晴 11~18°C"},
                    ],
                },
            },
        )
        self.assertEqual(agent_res.status_code, 200, agent_res.text)
        saved_slots = agent_res.json()["stream"]["metrics_config"]["slots"]
        self.assertEqual([s["label"] for s in saved_slots], ["待办焦点", "上海天气"])

        # Agent API also enforces <=4 cap
        agent_over = self.client.post(
            "/portal-api/agent/briefings/streams",
            headers={
                "Authorization": "Bearer test-gateway-secret-token",
                "X-OpenClaw-Agent-Id": "main",
            },
            json={
                "id": "daily",
                "metrics_config": {
                    "max_count": 4,
                    "slots": [{"label": f"k{i}", "source": "ai"} for i in range(5)],
                },
            },
        )
        self.assertEqual(agent_over.status_code, 400, agent_over.text)

        # Her's daily stream remains completely untouched
        her_daily = her.get("/portal-api/workbench/briefings/state").json()["streams"][0]
        self.assertNotEqual([s["label"] for s in her_daily["metrics_config"]["slots"]], ["待办焦点", "上海天气"])

        # 3) AI trailing comment metrics parser strips comment & merges cleanly within cap
        raw_md = "## 今日要点\n- 完成升级\n\n<!-- briefing-metrics: [{\"label\":\"上海天气\",\"value\":\"晴 11~18°C\"}] -->"
        clean_md, merged = workbench_briefings_collect.extract_ai_metrics_from_markdown(
            raw_md,
            [{"label": "待办焦点", "value": "2 紧急"}],
            max_count=4,
        )
        self.assertNotIn("briefing-metrics", clean_md)
        self.assertEqual(merged, [{"label": "待办焦点", "value": "2 紧急"}, {"label": "上海天气", "value": "晴 11~18°C"}])


if __name__ == "__main__":
    unittest.main()
