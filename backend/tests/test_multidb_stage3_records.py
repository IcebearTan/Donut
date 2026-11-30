"""Stage 3 unit tests: record CRUD, dual-relation sync, automations, undo revisions, dependencies, backlinks, dry-run batch."""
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
from app.multidb.automations_revisions import create_automation, list_revisions  # noqa: E402
from app.multidb.records_service import (  # noqa: E402
    RecordError,
    RevisionConflictError,
    add_dependency,
    create_record,
    get_backlinks,
    get_record,
    restore_record_revision,
    run_batch_ops,
    update_record,
)
from app.multidb.schema_service import add_property, create_data_source, create_template  # noqa: E402
from app.multidb.types import today_cn_str  # noqa: E402


class MultiDbStage3RecordsTest(unittest.TestCase):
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

    def test_dual_relation_automations_backlinks_undo_and_dependencies(self) -> None:
        with repo_session("bear", PRIVATE_SCOPE) as conn:
            proj_ds = create_data_source(conn, name="项目与领域", slug="projects")
            task_ds = create_data_source(
                conn,
                name="任务与随手记",
                slug="tasks",
                subitems_enabled=True,
                deps_enabled=True,
                properties=[
                    {"key": "title", "name": "内容", "type": "title"},
                    {"key": "code", "name": "编号", "type": "unique_id", "config": {"prefix": "TSK"}},
                    {
                        "key": "status",
                        "name": "状态",
                        "type": "status",
                        "config": {
                            "options": ["待整理", "待办", "进行中", "已完成"],
                            "groups": {"to_do": ["待整理", "待办"], "in_progress": ["进行中"], "complete": ["已完成"]},
                            "default": "待整理",
                        },
                    },
                    {"key": "completed_at", "name": "完成日期", "type": "date"},
                ],
            )
            add_property(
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
            # Automations: entering complete sets completed_at=$today; leaving clears it!
            create_automation(
                conn,
                task_ds["id"],
                name="完成自动填日期",
                trigger={"on": "status.group_entered", "property": "status", "group": "complete"},
                actions=[{"do": "set_prop", "property": "completed_at", "value": "$today", "only_if_empty": True}],
            )
            create_automation(
                conn,
                task_ds["id"],
                name="重开清空完成日",
                trigger={"on": "status.group_left", "property": "status", "group": "complete"},
                actions=[{"do": "clear_prop", "property": "completed_at"}],
            )
            create_template(conn, proj_ds["id"], name="默认项目", body_md_skeleton="## 目标", set_default=True)

            p1 = create_record(conn, "projects", title="可穿戴柔性超声")
            self.assertEqual(p1["body_md"], "## 目标")

            t1 = create_record(
                conn,
                "tasks",
                title="实测前端拖尾",
                props={"project": [p1["id"]], "status": "进行中"},
                body_md=f"关联项目 [[rec:{p1['id']}]] 的关键实验",
            )
            self.assertEqual(t1["props_by_key"]["code"], "TSK-1")

            # Dual relation automatically synced to p1.tasks!
            self.assertEqual(get_record(conn, p1["id"])["props_by_key"]["tasks"], [t1["id"]])
            # Backlinks indexed automatically!
            bls = get_backlinks(conn, "record", p1["id"])
            self.assertEqual(len(bls), 1)
            self.assertEqual(bls[0]["from_id"], t1["id"])

            # Automation #1: completing sets completed_at = today (UTC+8)
            t1_done = update_record(conn, t1["id"], props={"status": "已完成"}, expected_revision=1)
            self.assertEqual(t1_done["props_by_key"]["completed_at"]["start"], today_cn_str())

            # Optimistic lock rejects stale revision=1
            with self.assertRaises(RevisionConflictError):
                update_record(conn, t1["id"], title="stale", expected_revision=1)

            # Automation #2: reopening clears completed_at
            t1_reopen = update_record(conn, t1["id"], props={"status": "进行中"})
            self.assertIsNone(t1_reopen["props_by_key"]["completed_at"])

            # Undo back to revision 2 (completed state)
            revs = list_revisions(conn, t1["id"])
            self.assertEqual(len(revs), 3)
            restored = restore_record_revision(conn, t1["id"], target_revision=2)
            self.assertEqual(restored["props_by_key"]["completed_at"]["start"], today_cn_str())

            # Dependencies cycle guard
            t2 = create_record(conn, "tasks", title="新板联调", parent_record_id=t1["id"])
            add_dependency(conn, t1["id"], t2["id"])
            with self.assertRaises(RecordError):
                add_dependency(conn, t2["id"], t1["id"])

            # Dry-run batch transaction leaves DB untouched
            preview = run_batch_ops(
                conn,
                [{"op": "create", "data_source": "tasks", "title": "预演任务"}],
                dry_run=True,
            )
            self.assertTrue(preview["dry_run"])
            self.assertEqual(preview["count"], 1)
            with self.assertRaises(RecordError):
                get_record(conn, preview["results"][0]["id"])


if __name__ == "__main__":
    unittest.main()
