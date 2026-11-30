"""Integration tests verifying Project Cockpit & Briefings share MultiDB as Single Source of Truth."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config, workbench_briefings, workbench_briefings_collect, workbench_cockpit
from app.multidb.hq_preset import ensure_hq_preset
from app.multidb.records_service import create_record, get_record
from app.multidb.schema_service import get_data_source
from app.multidb.storage import PRIVATE_SCOPE, repo_session


class MultiDbPluginsBridgeTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        vault = Path(self._tmp.name) / "vault"
        vault.mkdir(parents=True, exist_ok=True)
        self._orig = (
            config.VAULT_DIR,
            workbench_cockpit.VAULT_DIR,
            workbench_briefings.VAULT_DIR,
            workbench_briefings_collect.VAULT_DIR,
        )
        config.VAULT_DIR = vault
        workbench_cockpit.VAULT_DIR = vault
        workbench_briefings.VAULT_DIR = vault
        workbench_briefings_collect.VAULT_DIR = vault

    def tearDown(self) -> None:
        (
            config.VAULT_DIR,
            workbench_cockpit.VAULT_DIR,
            workbench_briefings.VAULT_DIR,
            workbench_briefings_collect.VAULT_DIR,
        ) = self._orig
        self._tmp.cleanup()

    def test_cockpit_and_briefings_share_multidb_truth(self) -> None:
        # 1) Seed directly in MultiDB
        with repo_session("bear", scope=PRIVATE_SCOPE) as conn:
            ensure_hq_preset(conn, actor="bear")
            p_ds = get_data_source(conn, "projects")
            t_ds = get_data_source(conn, "tasks")
            r_ds = get_data_source(conn, "reimbursements")
            k_ds = get_data_source(conn, "knowledge")

            proj = create_record(conn, p_ds["id"], title="可穿戴柔性超声", props={"domain": "科研"}, actor="bear")
            task = create_record(
                conn, t_ds["id"], title="排查 MD0101 衰减",
                props={"status": "进行中", "project": [proj["id"]], "deadline": {"start": "2026-12-16"}, "deadline_nature": "已确认硬截止"},
                actor="bear",
            )
            create_record(
                conn, r_ds["id"], title="超声探头",
                props={"status": "已报销-未结款", "amount": 320.5},
                actor="bear",
            )
            create_record(
                conn, k_ds["id"], title="2026-11-21—11-27 工作周报",
                props={"category": "工作周报", "doc_date": {"start": "2026-11-27"}},
                body_md="本周完成了原理图定稿与 11 笔发票归档。",
                actor="bear",
            )

        # 2) Project Cockpit immediately sees the MultiDB project & task, and completion writes back!
        c_state = workbench_cockpit.get_cockpit_state("bear")
        self.assertEqual(len(c_state["projects"]), 1)
        self.assertEqual(c_state["projects"][0]["name"], "可穿戴柔性超声")
        self.assertEqual(c_state["projects"][0]["tasks"][0]["title"], "排查 MD0101 衰减")

        workbench_cockpit.complete_cockpit_task("bear", proj["id"], task["id"], note="定位完成")
        with repo_session("bear", scope=PRIVATE_SCOPE) as conn:
            t_ds = get_data_source(conn, "tasks")
            st_opts = {
                o["id"]: o["name"]
                for p in t_ds["properties"] if p["key"] == "status"
                for o in p["config"]["options"]
            }
            t_after = get_record(conn, task["id"])
            self.assertEqual(st_opts.get(t_after["props_by_key"]["status"]), "已完成")
            self.assertEqual(t_after["props_by_key"]["progress_note"], "定位完成")

        # 3) Briefings sees imported MultiDB weekly report + publishes new issue into MultiDB knowledge
        issues = workbench_briefings.list_briefing_issues("bear")
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0]["cadence"], "weekly")
        self.assertIn("工作周报", issues[0]["title"])

        published, created = workbench_briefings.publish_briefing_issue(
            "bear",
            stream_id="daily",
            title="今日简报测试",
            content="## 今日总结\n已完成 MD0101 衰减定位。",
            dedupe_key="test-dedupe-1",
        )
        self.assertTrue(created)
        _, created_again = workbench_briefings.publish_briefing_issue(
            "bear", stream_id="daily", title="重复", content="重复", dedupe_key="test-dedupe-1"
        )
        self.assertFalse(created_again)

        # 4) Briefings local collector pulls MultiDB tasks & reimbursements automatically
        cfg = workbench_briefings.load_briefings_config("bear")
        ctx = workbench_briefings_collect.collect_local_briefing_context("bear", cfg["streams"][0], cfg["settings"])
        self.assertIn("HQ 多维库", ctx["local_markdown"])
        self.assertIn("排查 MD0101 衰减", ctx["local_markdown"])
        self.assertIn("320.50", ctx["local_markdown"])


if __name__ == "__main__":
    unittest.main()
