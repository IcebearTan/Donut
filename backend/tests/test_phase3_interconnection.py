"""Phase 3 tests: Ledger budget_tag/project_id + convert-to-reimbursement + Pomodoro linkage + Briefings shared collectors."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("OPENCLAW_GATEWAY_TOKEN", "test-gateway-token-phase3")

from fastapi.testclient import TestClient

from app import auth, config, db, main as app_main, workbench_briefings, workbench_briefings_collect
from app.plugin_bus import PluginEvent, register_subscriber, unregister_subscriber


class Phase3InterconnectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._prev_vault = config.VAULT_DIR
        self._prev_data = config.DATA_DIR
        self._prev_db = db.DB_PATH
        self._prev_b_vault = workbench_briefings.VAULT_DIR
        self._prev_bc_vault = workbench_briefings_collect.VAULT_DIR
        config.VAULT_DIR = Path(self._tmp.name) / "vault"
        config.DATA_DIR = Path(self._tmp.name) / "data"
        db.DB_PATH = config.DATA_DIR / "portal.db"
        workbench_briefings.VAULT_DIR = config.VAULT_DIR
        workbench_briefings_collect.VAULT_DIR = config.VAULT_DIR
        config.VAULT_DIR.mkdir(parents=True, exist_ok=True)
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        db.init_db()
        auth.seed_users()
        self.client = TestClient(app_main.app)
        with db.db_session() as conn:
            row = conn.execute("SELECT token_version FROM users WHERE id = 'bear'").fetchone()
        tv = int(row["token_version"] or 1) if row else 1
        self.user_headers = {"cookie": f"{auth.COOKIE_NAME}={auth.create_session_token('bear', tv)}"}
        self.agent_headers = {
            "Authorization": f"Bearer {config.load_openclaw_token()}",
            "X-OpenClaw-Agent-Id": "main",
        }
        self.client.post("/portal-api/agent/multidb/preset/hq", headers=self.agent_headers)

    def tearDown(self) -> None:
        config.VAULT_DIR = self._prev_vault
        config.DATA_DIR = self._prev_data
        db.DB_PATH = self._prev_db
        workbench_briefings.VAULT_DIR = self._prev_b_vault
        workbench_briefings_collect.VAULT_DIR = self._prev_bc_vault
        self._tmp.cleanup()

    def test_ledger_budget_tags_and_convert_to_reimbursement(self) -> None:
        proj = self.client.post(
            "/portal-api/agent/multidb/data-sources/projects/records",
            headers=self.agent_headers,
            json={"title": "恋爱与纪念日", "props": {"domain": "恋爱"}},
        ).json()

        r_add = self.client.post(
            "/portal-api/agent/ledger/entries",
            headers=self.agent_headers,
            json={
                "items": [
                    {
                        "occurred_date": "2026-12-06",
                        "amount": 168.0,
                        "category": "餐饮",
                        "merchant": "小馆晚餐",
                        "budget_tag": "恋爱专项",
                        "project_id": proj["id"],
                    },
                    {
                        "occurred_date": "2026-12-06",
                        "amount": 59.5,
                        "category": "交通",
                        "merchant": "12306",
                        "note": "出差高铁票垫付",
                        "project_id": proj["id"],
                    },
                ]
            },
        )
        self.assertEqual(r_add.status_code, 200, r_add.text)
        entries = r_add.json()["inserted"]
        self.assertEqual(len(entries), 2)

        # Query special budget tag summary
        r_tags = self.client.get(
            "/portal-api/agent/ledger/budget-tags?month=2026-12&budget_tag=恋爱专项",
            headers=self.agent_headers,
        )
        self.assertEqual(r_tags.status_code, 200, r_tags.text)
        self.assertEqual(r_tags.json()["budget_tags"][0]["expense"], 168.0)

        # Convert misclassified advance entry into Reimbursement -> removes personal ledger row
        ticket_id = entries[1]["id"]
        with patch.dict(os.environ, {"PORTAL_EDITION": "will"}, clear=False):
            r_will = self.client.post(
                f"/portal-api/agent/ledger/entries/{ticket_id}/convert-to-reimbursement",
                headers=self.agent_headers,
                json={},
            )
            self.assertEqual(r_will.status_code, 404)

        r_conv = self.client.post(
            f"/portal-api/agent/ledger/entries/{ticket_id}/convert-to-reimbursement",
            headers=self.agent_headers,
            json={"title": "出差高铁票", "project_id": proj["id"]},
        )
        self.assertEqual(r_conv.status_code, 200, r_conv.text)
        conv = r_conv.json()
        self.assertEqual(conv["reimbursement"]["amount"], 59.5)
        self.assertEqual(conv["reimbursement"]["project_ids"], [proj["id"]])
        self.assertTrue(
            any(x["module"] == "ledger" and x["action"] == "removed_converted_entry" for x in conv["linked_context"]["auto_synced"])
        )

        # Personal ledger now only has the 168.0 dinner
        ov = self.client.get("/portal-api/agent/ledger?month=2026-12", headers=self.agent_headers).json()
        self.assertEqual(ov["summary"]["month_total"], 168.0)

        # Reimbursement table has the converted 59.5 ticket
        reimb = self.client.get("/portal-api/agent/reimbursements", headers=self.agent_headers).json()
        self.assertEqual(len(reimb["items"]), 1)
        self.assertEqual(reimb["items"][0]["title"], "出差高铁票")

    def test_pomodoro_project_linkage_event_and_briefings_collect(self) -> None:
        seen_events: list[dict] = []

        def _on_pom(ev: PluginEvent):
            seen_events.append(ev.payload)
            return {"module": "test", "action": "observed"}

        register_subscriber("pomodoro.completed", "t.pom_obs", _on_pom)
        try:
            r_pom = self.client.post(
                "/portal-api/agent/pomodoro/sessions",
                headers=self.agent_headers,
                json={
                    "duration_minutes": 45,
                    "tag": "科研",
                    "note": "写论文实验章节",
                    "project_id": "rec_proj_demo",
                    "task_record_id": "rec_task_demo",
                },
            )
            self.assertEqual(r_pom.status_code, 200, r_pom.text)
            self.assertEqual(len(seen_events), 1)
            self.assertEqual(seen_events[0]["project_id"], "rec_proj_demo")
            self.assertEqual(seen_events[0]["task_record_id"], "rec_task_demo")

            r_sum = self.client.get("/portal-api/agent/pomodoro/summary", headers=self.agent_headers)
            self.assertEqual(r_sum.status_code, 200, r_sum.text)
            self.assertEqual(r_sum.json()["total_minutes"], 45)
            self.assertEqual(r_sum.json()["by_project"][0]["project_id"], "rec_proj_demo")
            self.assertEqual(r_sum.json()["by_project"][0]["minutes"], 45)
        finally:
            unregister_subscriber("pomodoro.completed", "t.pom_obs")

        # Briefings collector reads both ledger and pomodoro cleanly via shared summary interfaces
        self.client.post(
            "/portal-api/agent/ledger/entries",
            headers=self.agent_headers,
            json={"items": [{"amount": 32.0, "category": "餐饮", "merchant": "食堂"}]},
        )
        cfg = workbench_briefings.load_briefings_config("bear")
        ctx = workbench_briefings_collect.collect_local_briefing_context("bear", cfg["streams"][0], cfg["settings"])
        self.assertIn("45 分钟", ctx["local_markdown"])
        self.assertIn("32.00", ctx["local_markdown"])


if __name__ == "__main__":
    unittest.main()
