"""Stage 2 unit tests: nodes, data sources, dual relations, DAG cycle guard, soft-archive columns, templates, digest."""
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
from app.multidb.schema_service import (  # noqa: E402
    SchemaError,
    add_property,
    create_data_source,
    create_node,
    create_template,
    get_data_source,
    get_workspace_digest,
    list_nodes,
    update_property,
)


class MultiDbStage2SchemaTest(unittest.TestCase):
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

    def test_nodes_dual_relations_soft_archive_and_templates(self) -> None:
        with repo_session("bear", PRIVATE_SCOPE) as conn:
            hq_page = create_node(conn, kind="page", title="Icebear HQ", slug="hq")
            self.assertEqual(hq_page["kind"], "page")

            projects_ds = create_data_source(
                conn,
                name="项目与领域",
                slug="projects",
                properties=[
                    {"key": "title", "name": "名称", "type": "title"},
                    {
                        "key": "domain",
                        "name": "分类",
                        "type": "select",
                        "description": "六大固定领域",
                        "config": {"options": ["科研", "课程", "项目"], "strict_options": True},
                    },
                ],
            )
            tasks_ds = create_data_source(
                conn,
                name="任务与随手记",
                slug="tasks",
                subitems_enabled=True,
                deps_enabled=True,
                properties=[
                    {"key": "title", "name": "内容", "type": "title"},
                    {
                        "key": "status",
                        "name": "状态",
                        "type": "status",
                        "config": {
                            "options": ["待整理", "待办", "进行中", "已完成"],
                            "groups": {"to_do": ["待整理", "待办"], "in_progress": ["进行中"], "complete": ["已完成"]},
                        },
                    },
                ],
            )

            # Dual relation automatically creates reverse relation on projects_ds
            rel_prop = add_property(
                conn,
                tasks_ds["id"],
                name="项目",
                key="project",
                prop_type="relation",
                config={
                    "target_data_source_id": projects_ds["id"],
                    "sync_type": "dual",
                    "synced_property_name": "关联任务",
                    "synced_property_key": "tasks",
                },
            )
            rev_id = rel_prop["config"]["synced_property_id"]
            self.assertTrue(rev_id)

            proj_reloaded = get_data_source(conn, "projects")
            rev_prop = next((p for p in proj_reloaded["properties"] if p["id"] == rev_id), None)
            self.assertIsNotNone(rev_prop)
            self.assertEqual(rev_prop["config"]["synced_property_id"], rel_prop["id"])

            # Rename keeps immutable property_id; soft-archive hides & restore brings it back
            domain_p = next(p for p in proj_reloaded["properties"] if p["key"] == "domain")
            renamed = update_property(conn, domain_p["id"], name="所属领域")
            self.assertEqual(renamed["id"], domain_p["id"])
            self.assertEqual(renamed["name"], "所属领域")

            update_property(conn, domain_p["id"], archived=True)
            self.assertFalse(any(p["id"] == domain_p["id"] for p in get_data_source(conn, "projects")["properties"]))
            update_property(conn, domain_p["id"], archived=False)
            self.assertTrue(any(p["id"] == domain_p["id"] for p in get_data_source(conn, "projects")["properties"]))

            # Cannot archive primary title property
            title_p = next(p for p in proj_reloaded["properties"] if p["type"] == "title")
            with self.assertRaises(SchemaError):
                update_property(conn, title_p["id"], archived=True)

            # Template creation & default binding
            tpl = create_template(
                conn,
                projects_ds["id"],
                name="科研项目模板",
                title_pattern="{{@today}} 新科研项目",
                preset_props={"domain": "科研"},
                body_md_skeleton="## 目标\n## 现状快照",
                set_default=True,
            )
            self.assertEqual(get_data_source(conn, "projects")["default_template_id"], tpl["id"])

            # Compact AI digest & node listing
            digest = get_workspace_digest(conn)
            self.assertEqual(len(digest["data_sources"]), 2)
            self.assertGreaterEqual(len(list_nodes(conn)), 3)

    def test_formula_cycle_detection(self) -> None:
        with repo_session("bear", PRIVATE_SCOPE) as conn:
            ds = create_data_source(conn, name="计算表", slug="calc")
            f1 = add_property(conn, ds["id"], name="F1", key="f1", prop_type="formula", config={"expression": 'prop("title")'})
            f2 = add_property(conn, ds["id"], name="F2", key="f2", prop_type="formula", config={"expression": 'prop("f1")'})
            # Closing the loop f1 -> f2 -> f1 must be rejected!
            with self.assertRaises(SchemaError):
                update_property(conn, f1["id"], config={"expression": 'prop("f2")'})
            self.assertEqual(f2["key"], "f2")


if __name__ == "__main__":
    unittest.main()
