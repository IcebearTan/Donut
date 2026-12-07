"""Tests for Briefings MultiDB lifecycle, unified Agent collect API, historical backfill, and cron builder."""
from __future__ import annotations

import os
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from fastapi.testclient import TestClient


class BriefingsInterconnectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="donut_briefings_test_"))
        self.vault_dir = self.tmp / "vault"
        self.vault_dir.mkdir(parents=True, exist_ok=True)
        self._orig_env_token = os.environ.get("OPENCLAW_GATEWAY_TOKEN")
        os.environ["OPENCLAW_GATEWAY_TOKEN"] = "test-gw-token-briefings"

        from app import config, main, workbench_cockpit, workbench_focus, workbench_ledger, workbench_modules, workbench_pomodoro

        self._orig_vault = config.VAULT_DIR
        config.VAULT_DIR = self.vault_dir
        workbench_focus.VAULT_DIR = self.vault_dir
        workbench_cockpit.VAULT_DIR = self.vault_dir
        workbench_ledger.VAULT_DIR = self.vault_dir
        workbench_pomodoro.VAULT_DIR = self.vault_dir
        workbench_modules.VAULT_DIR = self.vault_dir

        self.token_patch = mock.patch("app.notify_routes.load_openclaw_token", return_value="test-gw-token-briefings")
        self.agent_patch = mock.patch(
            "app.notify_routes._resolve_agent_user",
            side_effect=lambda aid: "bear" if aid == "main" else ("her" if aid == "her" else None),
        )
        self.chat_patch = mock.patch(
            "app.workbench_briefings_runner.push_chat_notification",
            return_value=({"message": {"id": "msg_1"}, "banner": {"id": "ban_1"}}, True),
        )
        self.token_patch.start()
        self.agent_patch.start()
        self.mock_chat = self.chat_patch.start()
        self.client = TestClient(main.app)
        self.headers = {
            "Authorization": "Bearer test-gw-token-briefings",
            "X-OpenClaw-Agent-Id": "main",
        }

    def tearDown(self) -> None:
        from app import config, workbench_cockpit, workbench_focus, workbench_ledger, workbench_modules, workbench_pomodoro

        self.token_patch.stop()
        self.agent_patch.stop()
        self.chat_patch.stop()
        if self._orig_env_token is None:
            os.environ.pop("OPENCLAW_GATEWAY_TOKEN", None)
        else:
            os.environ["OPENCLAW_GATEWAY_TOKEN"] = self._orig_env_token
        config.VAULT_DIR = self._orig_vault
        workbench_focus.VAULT_DIR = self._orig_vault
        workbench_cockpit.VAULT_DIR = self._orig_vault
        workbench_ledger.VAULT_DIR = self._orig_vault
        workbench_pomodoro.VAULT_DIR = self._orig_vault
        workbench_modules.VAULT_DIR = self._orig_vault
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_default_stream_has_empty_cron_until_activated(self) -> None:
        res = self.client.get("/portal-api/agent/briefings/state", headers=self.headers)
        self.assertEqual(res.status_code, 200)
        streams = res.json()["streams"]
        self.assertEqual(len(streams), 1)
        self.assertEqual(streams[0]["id"], "daily")
        self.assertEqual(streams[0]["cron_job_id"], "")

    def test_agent_collect_and_delete_lifecycle_trashed(self) -> None:
        from app.reimbursement import create_reimbursement
        from app.workbench_cockpit import upsert_cockpit_project, upsert_cockpit_task
        from app.workbench_briefings import delete_briefing_issue, list_briefing_issues

        # Seed cockpit project + colliding tasks + reimbursement
        upsert_cockpit_project("bear", {"id": "p1", "name": "赢在中大", "domain": "科研", "status": "推进中"})
        upsert_cockpit_task(
            "bear", "p1",
            {"id": "t1", "title": "完成 PPT 定稿", "status": "进行中", "deadline": "2026-12-08", "deadline_nature": "已确认硬截止"},
        )
        upsert_cockpit_task(
            "bear", "p1",
            {"id": "t2", "title": "传感器电路联调", "status": "待办", "deadline": "2026-12-08", "deadline_nature": "已确认硬截止"},
        )
        create_reimbursement("bear", {"title": "高铁票", "amount": 120.0, "spend_date": "2026-12-01", "status": "审批中"})

        # Configure Plan A daily stream
        with mock.patch("app.workbench_briefings_runner.sync_stream_cron_job", return_value=(True, None)):
            up = self.client.post(
                "/portal-api/agent/briefings/streams",
                headers=self.headers,
                json={
                    "id": "daily",
                    "name": "每日早报",
                    "cadence": "daily",
                    "enabled": True,
                    "schedule_time": "08:00",
                    "sections": [{"id": "focus", "enabled": True}, {"id": "hq_multidb", "enabled": True}],
                    "metrics_config": {
                        "max_count": 3,
                        "slots": [
                            {"id": "focus", "label": "今日焦点", "source": "focus", "hint": ""},
                            {"id": "hq", "label": "HQ 动态", "source": "hq_multidb", "hint": ""},
                        ],
                    },
                },
            )
            self.assertEqual(up.status_code, 200)

        col = self.client.post("/portal-api/agent/briefings/collect", headers=self.headers, json={"stream_id": "daily"})
        self.assertEqual(col.status_code, 200)
        body = col.json()
        self.assertIn("完成 PPT 定稿", body["local_markdown"])
        self.assertIn("报销台账", body["local_markdown"])
        self.assertTrue(any(m["label"] == "HQ 动态" for m in body["metrics"]))

        # Historical silent backfill + chronological ordering + delete ('trashed' CHECK safe)
        p1 = self.client.post(
            "/portal-api/notify/briefing",
            headers=self.headers,
            json={
                "stream_id": "daily",
                "title": "12-05 早报",
                "content": "昨天完成\n- 期中报告",
                "period_label": "2026-12-05",
                "dedupe_key": "backfill:2026-12-05",
                "created_at_ms": 1796428800000,
                "deliver_chat_card": False,
                "deliver_banner": False,
            },
        )
        self.assertEqual(p1.status_code, 200)
        self.assertFalse(p1.json()["delivery"]["chat_delivered"])

        p2 = self.client.post(
            "/portal-api/notify/briefing",
            headers=self.headers,
            json={
                "stream_id": "daily",
                "title": "12-06 早报",
                "content": "昨天完成\n- 无",
                "period_label": "2026-12-06",
                "dedupe_key": "backfill:2026-12-06",
                "created_at_ms": 1796515200000,
                "deliver_chat_card": False,
                "deliver_banner": False,
            },
        )
        self.assertEqual(p2.status_code, 200)

        issues = list_briefing_issues("bear")
        self.assertEqual([x["title"] for x in issues[:2]], ["12-06 早报", "12-05 早报"])

        # Weekly collect sees prev_briefings from MultiDB knowledge!
        with mock.patch("app.workbench_briefings_runner.sync_stream_cron_job", return_value=(True, None)):
            self.client.post(
                "/portal-api/agent/briefings/streams",
                headers=self.headers,
                json={
                    "id": "weekly",
                    "name": "每周复盘",
                    "cadence": "weekly",
                    "enabled": False,
                    "sections": [{"id": "prev_briefings", "enabled": True}],
                },
            )
        wcol = self.client.post("/portal-api/agent/briefings/collect", headers=self.headers, json={"stream_id": "weekly"}).json()
        self.assertIn("12-06 早报", wcol["local_markdown"])

        # Delete issue must succeed without SQLite CHECK('trashed') error
        self.assertTrue(delete_briefing_issue("bear", p2.json()["issue"]["id"]))
        after = list_briefing_issues("bear")
        self.assertEqual([x["title"] for x in after], ["12-05 早报"])

    def test_daily_cron_instruction_includes_focus_sync_and_custom_prompt(self) -> None:
        from app.workbench_briefings_runner import build_stream_cron_instruction

        msg = build_stream_cron_instruction(
            {
                "id": "daily",
                "name": "每日早报",
                "cadence": "daily",
                "sections": [{"id": "focus", "enabled": True}, {"id": "hq_multidb", "enabled": True}],
                "custom_prompt": "三段式精简早报：昨天完成 / 今天要做 / 盯着点",
            }
        )
        self.assertIn("focus_daily.py", msg)
        self.assertIn("briefing_tool.py collect --stream daily", msg)
        self.assertIn("briefing_tool.py publish --stream daily", msg)
        self.assertIn("三段式精简早报", msg)
        self.assertIn("NO_REPLY", msg)


if __name__ == "__main__":
    unittest.main()
