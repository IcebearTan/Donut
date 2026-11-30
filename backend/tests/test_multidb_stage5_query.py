"""Stage 5 unit tests: Query AST (relative dates, cross-day windows, context filter, FTS5, groups), readonly SQL, export."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app import config  # noqa: E402
from app.multidb import PRIVATE_SCOPE, repo_session  # noqa: E402
from app.multidb.query_service import create_view, query_data_source, query_view  # noqa: E402
from app.multidb.records_service import create_record  # noqa: E402
from app.multidb.schema_service import add_property, create_data_source  # noqa: E402
from app.multidb.sql_and_export import export_snapshot_bundle, run_readonly_sql  # noqa: E402


class MultiDbStage5QueryTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._orig_data = config.DATA_DIR
        self._orig_vault = config.VAULT_DIR
        root = Path(self._tmp.name)
        config.DATA_DIR = root / "data"
        config.VAULT_DIR = root / "vault"
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        config.VAULT_DIR.mkdir(parents=True, exist_ok=True)

    def tearDown(self) -> None:
        config.DATA_DIR = self._orig_data
        config.VAULT_DIR = self._orig_vault
        self._tmp.cleanup()

    def test_saved_views_context_filter_fts_readonly_sql_and_export(self) -> None:
        with repo_session("bear", PRIVATE_SCOPE) as conn:
            proj_ds = create_data_source(
                conn,
                name="项目与领域",
                slug="projects",
                properties=[
                    {"key": "title", "name": "名称", "type": "title"},
                    {"key": "domain", "name": "分类", "type": "select", "config": {"options": ["科研", "项目"], "strict_options": True}},
                ],
            )
            task_ds = create_data_source(
                conn,
                name="任务与随手记",
                slug="tasks",
                properties=[
                    {"key": "title", "name": "内容", "type": "title"},
                    {
                        "key": "status", "name": "状态", "type": "status",
                        "config": {
                            "options": ["待办", "进行中", "已完成"],
                            "groups": {"to_do": ["待办"], "in_progress": ["进行中"], "complete": ["已完成"]},
                        },
                    },
                    {"key": "deadline", "name": "截止日期", "type": "date"},
                    {"key": "deadline_nature", "name": "截止性质", "type": "select", "config": {"options": ["已确认硬截止", "个人计划", "待确认"], "strict_options": True}},
                    {"key": "do_date", "name": "执行日期", "type": "date"},
                    {"key": "parked", "name": "日程停放", "type": "checkbox"},
                ],
            )
            add_property(
                conn, task_ds["id"], name="项目", key="project", prop_type="relation",
                config={"target_data_source_id": proj_ds["id"], "sync_type": "dual", "synced_property_key": "tasks"},
            )

            p_us = create_record(conn, "projects", title="可穿戴柔性超声", props={"domain": "科研"})
            p_will = create_record(conn, "projects", title="Will", props={"domain": "项目"})

            # Cross-day window covering 2026-11-30
            t1 = create_record(
                conn, "tasks", title="实测前端拖尾波形",
                props={"project": [p_us["id"]], "status": "进行中", "do_date": {"start": "2026-11-28", "end": "2026-12-02"}},
                body_md="检查 MD0101 与 C701 衰减",
            )
            # Hard overdue
            t2 = create_record(
                conn, "tasks", title="提交中期报告",
                props={"project": [p_us["id"]], "status": "待办", "deadline": "2026-11-29", "deadline_nature": "已确认硬截止"},
            )
            # Parked task should be excluded from today plan
            create_record(
                conn, "tasks", title="睡前停放的开票",
                props={"project": [p_will["id"]], "status": "待办", "do_date": "2026-11-30", "parked": True},
            )
            # Unclassified inbox task
            t4 = create_record(conn, "tasks", title="随手记买电池", props={"status": "待办"})

            # 1) Saved view: 今日计划 (cross-day window + not parked + not complete)
            create_view(
                conn, "tasks", name="今日计划", slug="today_plan", view_type="list",
                filter_ast={
                    "operator": "and",
                    "filters": [
                        {"property": "status", "op": "status_group_is_not", "value": "complete"},
                        {"property": "parked", "op": "checkbox_is", "value": False},
                        {"property": "do_date", "op": "date_window_contains", "value": "$today"},
                    ],
                },
            )
            res_plan = query_view(conn, "today_plan", "tasks", ref_today="2026-11-30")
            self.assertEqual([r["id"] for r in res_plan["records"]], [t1["id"]])

            # 2) Saved view with self-referential `$context_record_id`!
            create_view(
                conn, "tasks", name="当前项目任务", slug="project_tasks", view_type="table",
                filter_ast={"property": "project", "op": "relation_contains", "value": "$context_record_id"},
            )
            res_ctx = query_view(conn, "project_tasks", "tasks", context_record_id=p_us["id"])
            self.assertEqual({r["id"] for r in res_ctx["records"]}, {t1["id"], t2["id"]})

            # 3) Inbox (relation_is_empty) & FTS5 search
            res_inbox = query_data_source(conn, "tasks", filter_ast={"property": "project", "op": "relation_is_empty"})
            self.assertEqual([r["id"] for r in res_inbox["records"]], [t4["id"]])

            res_fts = query_data_source(conn, "tasks", search="MD0101")
            self.assertEqual([r["id"] for r in res_fts["records"]], [t1["id"]])

            # 4) Export lock-in-free snapshot bundle (manifest + CSV + YAML Markdown)
            snap_dir = Path(self._tmp.name) / "export"
            exp = export_snapshot_bundle(conn, snap_dir)
            self.assertEqual(exp["data_sources"], 2)
            self.assertEqual(exp["records"], 6)
            self.assertTrue((snap_dir / "_manifest.json").is_file())
            self.assertTrue((snap_dir / "tasks" / "index.csv").is_file())
            manifest = json.loads((snap_dir / "_manifest.json").read_text(encoding="utf-8"))
            self.assertEqual(len(manifest["records"]), 6)

        # 5) Zero-quota semantic read-only SQL views (`v_projects`, `v_tasks`)
        sql_res = run_readonly_sql("bear", "SELECT domain, COUNT(*) AS n FROM v_projects GROUP BY domain ORDER BY domain")
        self.assertEqual(sql_res["row_count"], 2)
        self.assertIn("v_tasks", sql_res["views"])

        with self.assertRaises(ValueError):
            run_readonly_sql("bear", "DELETE FROM records")


if __name__ == "__main__":
    unittest.main()
