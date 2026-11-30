"""Tests for Notion HQ -> Donut MultiDB idempotent importer and 5-table HQ preset."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app import config
from app.multidb.notion_importer import import_notion_hq_snapshot
from app.multidb.query_service import query_view
from app.multidb.records_service import get_backlinks, get_record
from app.multidb.schema_service import get_data_source
from app.multidb.storage import PRIVATE_SCOPE, repo_session


class TestNotionHQImporter(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._old_vault = config.VAULT_DIR
        self._old_data = config.DATA_DIR
        config.VAULT_DIR = Path(self._tmp.name) / "vault"
        config.DATA_DIR = Path(self._tmp.name) / "data"

    def tearDown(self) -> None:
        config.VAULT_DIR = self._old_vault
        config.DATA_DIR = self._old_data
        self._tmp.cleanup()

    def test_import_idempotency_formulas_and_backlinks(self) -> None:
        p_id = "4050b48e057d817f81a9ebd1de7bf108"
        t_id = "4090b48e057d81f4b95bd428221b0105"
        snapshot = {
            "projects": [
                {
                    "url": f"https://app.notion.com/p/{p_id}",
                    "名称": "训练营平台",
                    "分类": "项目",
                    "body_md": f'已完成 <mention url="https://app.notion.com/p/{t_id}">优化成果分类</mention>',
                }
            ],
            "tasks": [
                {
                    "url": f"https://app.notion.com/p/{t_id}",
                    "内容": "优化成果分类",
                    "状态": "进行中",
                    "项目": [f"https://app.notion.com/p/{p_id}"],
                    "执行日期": "2026-11-28",
                    "计划窗口结束日": "2026-12-02",
                    "已归档": False,
                },
                {
                    "url": "https://app.notion.com/p/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
                    "内容": "已周归档旧任务",
                    "状态": "已完成",
                    "已归档": "__YES__",
                },
            ],
            "supplements": [
                {
                    "url": "https://app.notion.com/p/bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
                    "记录": "2026-11-30",
                    "日期": "2026-11-30",
                    "PS+DHA ①": "__YES__",
                    "复合维生素 B": True,
                    "维生素 C": False,
                }
            ],
            "reimbursements": [
                {
                    "url": "https://app.notion.com/p/cccccccccccccccccccccccccccccccc",
                    "商品": "11 月 GLM Max",
                    "消费金额": 469.0,
                    "报单状态": "已完成",
                    "平台": "智谱",
                    "标签": ["材料已备齐", "已交经办人"],
                    "消费日期": "2026-11-02",
                    "闭环日期": "2026-11-25",
                },
                {
                    "url": "https://app.notion.com/p/dddddddddddddddddddddddddddddddd",
                    "商品": "超声探头",
                    "消费金额": 320.5,
                    "报单状态": "已报销-未结款",
                    "平台": "淘宝",
                    "消费日期": "2026-11-05",
                },
            ],
            "knowledge": [
                {
                    "url": "https://app.notion.com/p/eeeeeeeeeeeeeeeeeeeeeeeeeeeeeeee",
                    "title": "2026-11-21—11-27 工作周报",
                    "category": "工作周报",
                    "body_md": f'本周完成了 <mention url="https://app.notion.com/p/{t_id}">优化成果分类</mention>',
                }
            ],
        }

        with repo_session("bear", scope=PRIVATE_SCOPE) as conn:
            res1 = import_notion_hq_snapshot(conn, snapshot, actor="bear")
            self.assertEqual(res1["counts"]["projects"]["created"], 1)
            self.assertEqual(res1["counts"]["tasks"]["created"], 2)
            self.assertEqual(res1["counts"]["reimbursements"]["created"], 2)
            self.assertEqual(res1["counts"]["supplements"]["created"], 1)
            self.assertEqual(res1["counts"]["knowledge"]["created"], 1)

            # Re-run must be 100% idempotent (0 created, all updated)
            res2 = import_notion_hq_snapshot(conn, snapshot, actor="bear")
            for k, c in res2["counts"].items():
                self.assertEqual(c["created"], 0, f"{k} duplicated on rerun")

            # Verify reimbursements Formula 2.0 spend_month / archive_month & views
            reimb_ds = get_data_source(conn, "reimbursements")
            active_view = query_view(conn, "reimb_active", reimb_ds["id"])
            self.assertEqual(active_view["total"], 1)
            self.assertEqual(active_view["records"][0]["title"], "超声探头")
            self.assertEqual(active_view["records"][0]["props_by_key"]["spend_month"], "2026-11")
            self.assertEqual(active_view["records"][0]["props_by_key"]["archive_month"], "")

            closed_view = query_view(conn, "reimb_closed", reimb_ds["id"])
            self.assertEqual(closed_view["total"], 1)
            self.assertEqual(closed_view["records"][0]["props_by_key"]["archive_month"], "2026-11")

            # Verify backlinks from project + weekly report -> task
            task_row = conn.execute(
                "SELECT id FROM records WHERE source_ref = ?", (f"notion:{t_id}",)
            ).fetchone()
            task_rec = get_record(conn, task_row["id"])
            self.assertEqual(task_rec["props_by_key"]["do_date"]["start"], "2026-11-28")
            self.assertEqual(task_rec["props_by_key"]["do_date"]["end"], "2026-12-02")
            bl = get_backlinks(conn, "record", task_row["id"])
            self.assertEqual(len(bl), 2)


if __name__ == "__main__":
    unittest.main()
