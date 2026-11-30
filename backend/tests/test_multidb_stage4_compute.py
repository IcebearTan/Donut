"""Stage 4 unit tests: Formula 2.0 AST sandbox, Rollup aggregations, and cross-table cache propagation."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app import config  # noqa: E402
from app.multidb import PRIVATE_SCOPE, repo_session  # noqa: E402
from app.multidb.compute_service import (  # noqa: E402
    get_computed_values,
    recompute_data_source,
    recompute_record,
)
from app.multidb.formula_ast import FormulaError, evaluate_formula  # noqa: E402
from app.multidb.records_service import create_record, update_record  # noqa: E402
from app.multidb.schema_service import add_property, create_data_source  # noqa: E402


class MultiDbStage4ComputeTest(unittest.TestCase):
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

    def test_formula_ast_sop_schedule_badge_and_guardrails(self) -> None:
        # Reproduce user's real Notion `日程标识` logic cleanly in Formula 2.0!
        expr = """
        lets(
            st, prop("status"),
            ddl, prop("deadline"),
            nat, prop("deadline_nature"),
            do, prop("do_date"),
            ifs(
                st == "已完成", "",
                !empty(ddl) && nat == "已确认硬截止" && dateBetween(ddl, today()) < 0, "硬截止已逾期",
                !empty(do) && inDateWindow(do, today()), "今日计划",
                !empty(do) && dateBetween(dateEnd(do), today()) < 0, "旧计划待重排",
                ""
            )
        )
        """
        row_overdue = {
            "status": "进行中",
            "deadline": {"start": "2026-11-28", "end": None},
            "deadline_nature": "已确认硬截止",
            "do_date": None,
        }
        self.assertEqual(
            evaluate_formula(expr, lambda k: row_overdue.get(k), ref_today="2026-11-30"),
            "硬截止已逾期",
        )

        row_window = {
            "status": "待办",
            "deadline": None,
            "deadline_nature": "待确认",
            "do_date": {"start": "2026-11-28", "end": "2026-12-02"},
        }
        self.assertEqual(
            evaluate_formula(expr, lambda k: row_window.get(k), ref_today="2026-11-30"),
            "今日计划",
        )

        # Method chaining & unknown function guardrail
        self.assertEqual(evaluate_formula('prop("nums").sum()', lambda _: [10, 20, 5]), 35.0)
        with self.assertRaises(FormulaError):
            evaluate_formula('__import__("os")', lambda _: None)

    def test_rollups_formula_over_rollup_and_cross_table_propagation(self) -> None:
        with repo_session("bear", PRIVATE_SCOPE) as conn:
            proj_ds = create_data_source(
                conn,
                name="项目与领域",
                slug="projects",
                properties=[
                    {"key": "title", "name": "名称", "type": "title"},
                    {"key": "archived_wins", "name": "历史完成", "type": "number"},
                ],
            )
            task_ds = create_data_source(
                conn,
                name="任务与随手记",
                slug="tasks",
                properties=[
                    {"key": "title", "name": "内容", "type": "title"},
                    {
                        "key": "status",
                        "name": "状态",
                        "type": "status",
                        "config": {
                            "options": ["待办", "进行中", "已完成"],
                            "groups": {"to_do": ["待办"], "in_progress": ["进行中"], "complete": ["已完成"]},
                        },
                    },
                    {"key": "deadline", "name": "截止日期", "type": "date"},
                    {"key": "points", "name": "权重", "type": "number"},
                ],
            )
            rel = add_property(
                conn,
                task_ds["id"],
                name="项目",
                key="project",
                prop_type="relation",
                config={
                    "target_data_source_id": proj_ds["id"],
                    "sync_type": "dual",
                    "synced_property_key": "tasks",
                    "synced_property_name": "关联任务",
                },
            )
            rev_pid = rel["config"]["synced_property_id"]
            r_cnt = add_property(
                conn, proj_ds["id"], name="任务总数", key="task_count", prop_type="rollup",
                config={"relation_property_id": rev_pid, "target_property_id": "title", "aggregation": "count"},
            )
            r_pct = add_property(
                conn, proj_ds["id"], name="完成率", key="done_pct", prop_type="rollup",
                config={"relation_property_id": rev_pid, "target_property_id": "status", "aggregation": "percent_by_group"},
            )
            r_ddl = add_property(
                conn, proj_ds["id"], name="最近截止", key="nearest_ddl", prop_type="rollup",
                config={"relation_property_id": rev_pid, "target_property_id": "deadline", "aggregation": "earliest_date"},
            )
            f_total = add_property(
                conn, proj_ds["id"], name="总任务加历史", key="total_footprint", prop_type="formula",
                config={"expression": 'prop("task_count") + toNumber(prop("archived_wins"))'},
            )

            p1 = create_record(conn, "projects", title="可穿戴柔性超声", props={"archived_wins": 3})
            t1 = create_record(conn, "tasks", title="测波形", props={"project": [p1["id"]], "status": "进行中", "deadline": "2026-12-05"})
            create_record(conn, "tasks", title="改板", props={"project": [p1["id"]], "status": "已完成", "deadline": "2026-12-02"})

            recompute_data_source(conn, proj_ds["id"])
            vals = get_computed_values(conn, p1["id"])
            self.assertEqual(vals[r_cnt["id"]], 2)
            self.assertEqual(vals[r_pct["id"]], 50.0)
            self.assertEqual(vals[r_ddl["id"]], "2026-12-02")
            self.assertEqual(vals[f_total["id"]], 5.0)

            # Updating t1 to 已完成 and propagating updates p1's rollup cache to 100%!
            update_record(conn, t1["id"], props={"status": "已完成"})
            recompute_record(conn, t1["id"], propagate_related=True)
            vals2 = get_computed_values(conn, p1["id"])
            self.assertEqual(vals2[r_pct["id"]], 100.0)


if __name__ == "__main__":
    unittest.main()
