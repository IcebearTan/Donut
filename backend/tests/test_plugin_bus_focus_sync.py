"""Phase 1 tests: plugin_bus + bidirectional Focus <-> MultiDB Tasks sync + Agent Focus API."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("OPENCLAW_GATEWAY_TOKEN", "test-gateway-token-phase1")

from fastapi.testclient import TestClient

from app import auth, config, db, main as app_main
from app.plugin_bus import (
    PluginEvent,
    emit_event,
    register_subscriber,
    unregister_subscriber,
)
from app.workbench_cockpit import complete_cockpit_task, delete_cockpit_task, upsert_cockpit_project, upsert_cockpit_task
from app.workbench_focus import add_focus_item, get_focus_state, update_focus_item
from app.workbench_focus_ocr import confirm_ocr_candidates


class PluginBusAndFocusSyncTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self._prev_vault = config.VAULT_DIR
        self._prev_data = config.DATA_DIR
        self._prev_db = db.DB_PATH
        config.VAULT_DIR = Path(self._tmp.name) / "vault"
        config.DATA_DIR = Path(self._tmp.name) / "data"
        db.DB_PATH = config.DATA_DIR / "portal.db"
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
        # Initialize HQ MultiDB preset for bear
        r = self.client.post("/portal-api/multidb/preset/hq", headers=self.user_headers)
        self.assertEqual(r.status_code, 200, r.text)

    def tearDown(self) -> None:
        config.VAULT_DIR = self._prev_vault
        config.DATA_DIR = self._prev_data
        db.DB_PATH = self._prev_db
        self._tmp.cleanup()

    def test_plugin_bus_loop_guard_and_warning_isolation(self) -> None:
        calls: list[str] = []

        def _reentrant(ev: PluginEvent):
            calls.append(ev.name)
            # Re-emitting with the same origin must be suppressed
            emit_event(PluginEvent(name="test.loop", user_id="bear", origin="loop_origin"))
            return {"module": "test", "action": "ok"}

        def _broken(ev: PluginEvent):
            raise RuntimeError("boom-subscriber")

        register_subscriber("test.loop", "t.reentrant", _reentrant)
        register_subscriber("test.loop", "t.broken", _broken)
        try:
            res = emit_event(PluginEvent(name="test.loop", user_id="bear", origin="loop_origin"))
            self.assertEqual(calls, ["test.loop"])
            self.assertEqual(len(res["auto_synced"]), 1)
            self.assertEqual(len(res["sync_warnings"]), 1)
            self.assertEqual(res["sync_warnings"][0]["handler"], "t.broken")
        finally:
            unregister_subscriber("test.loop", "t.reentrant")
            unregister_subscriber("test.loop", "t.broken")

    def test_multidb_task_completion_reopen_update_delete_syncs_focus(self) -> None:
        # 1. Create a MultiDB task
        r_task = self.client.post(
            "/portal-api/agent/multidb/data-sources/tasks/records",
            headers=self.agent_headers,
            json={"title": "核对职规赛交通报销材料", "props": {"status": "进行中"}},
        )
        self.assertEqual(r_task.status_code, 200, r_task.text)
        task_id = r_task.json()["id"]

        # 2. Add linked focus item + an unrelated manual focus item via Agent Focus API
        r_f1 = self.client.post(
            "/portal-api/agent/focus/items",
            headers=self.agent_headers,
            json={
                "title": "核对职规赛交通报销材料",
                "urgency": "must",
                "tag": "职规赛",
                "source_record_id": task_id,
            },
        )
        self.assertEqual(r_f1.status_code, 200, r_f1.text)
        f1 = r_f1.json()["item"]
        self.assertEqual(f1["source_kind"], "multidb_task")
        self.assertEqual(f1["source_record_id"], task_id)

        r_f2 = self.client.post(
            "/portal-api/agent/focus/items",
            headers=self.agent_headers,
            json={"title": "手工提醒买牛奶", "urgency": "plan"},
        )
        self.assertEqual(r_f2.status_code, 200, r_f2.text)
        f2_id = r_f2.json()["item"]["id"]

        # 3. Complete task in MultiDB -> linked focus item auto-marked done; manual item untouched
        r_done = self.client.patch(
            f"/portal-api/agent/multidb/records/{task_id}",
            headers=self.agent_headers,
            json={"props": {"status": "已完成"}},
        )
        self.assertEqual(r_done.status_code, 200, r_done.text)
        lc = r_done.json().get("linked_context") or {}
        self.assertTrue(
            any(x["module"] == "focus" and x["action"] == "marked_done" and x["id"] == f1["id"] for x in lc.get("auto_synced", [])),
            lc,
        )
        state = get_focus_state("bear")
        by_id = {x["id"]: x for x in state["items"]}
        self.assertTrue(by_id[f1["id"]]["done"])
        self.assertFalse(by_id[f2_id]["done"])

        # 4. Reopen task in MultiDB -> linked focus item auto-reopened
        r_reopen = self.client.patch(
            f"/portal-api/agent/multidb/records/{task_id}",
            headers=self.agent_headers,
            json={"props": {"status": "进行中", "progress_note": "还差一张发票"}},
        )
        self.assertEqual(r_reopen.status_code, 200, r_reopen.text)
        by_id = {x["id"]: x for x in get_focus_state("bear")["items"]}
        self.assertFalse(by_id[f1["id"]]["done"])

        # 5. Update title & progress -> synced to focus
        r_upd = self.client.patch(
            f"/portal-api/agent/multidb/records/{task_id}",
            headers=self.agent_headers,
            json={"title": "核对职规赛交通报销材料（终版）", "props": {"progress_note": "已齐 9/10"}},
        )
        self.assertEqual(r_upd.status_code, 200, r_upd.text)
        by_id = {x["id"]: x for x in get_focus_state("bear")["items"]}
        self.assertEqual(by_id[f1["id"]]["title"], "核对职规赛交通报销材料（终版）")
        self.assertEqual(by_id[f1["id"]]["progress"], "已齐 9/10")

        # 6. Trash task -> removed from focus
        r_del = self.client.patch(
            f"/portal-api/agent/multidb/records/{task_id}",
            headers=self.agent_headers,
            json={"lifecycle": "trashed"},
        )
        self.assertEqual(r_del.status_code, 200, r_del.text)
        ids_left = [x["id"] for x in get_focus_state("bear")["items"]]
        self.assertNotIn(f1["id"], ids_left)
        self.assertIn(f2_id, ids_left)

    def test_focus_toggle_writes_back_to_multidb_without_loop(self) -> None:
        r_task = self.client.post(
            "/portal-api/agent/multidb/data-sources/tasks/records",
            headers=self.agent_headers,
            json={"title": "提交论文终稿", "props": {"status": "进行中"}},
        )
        task_id = r_task.json()["id"]
        added = add_focus_item(
            "bear",
            {"title": "提交论文终稿", "urgency": "must", "source_record_id": task_id},
        )
        fid = added["item"]["id"]

        # Toggle done=True via user focus endpoint -> MultiDB task becomes 已完成 + completed_at set
        r_tog = self.client.patch(
            f"/portal-api/workbench/focus/items/{fid}",
            headers=self.user_headers,
            json={"done": True},
        )
        self.assertEqual(r_tog.status_code, 200, r_tog.text)
        synced = (r_tog.json().get("linked_context") or {}).get("auto_synced") or []
        self.assertTrue(any(x["module"] == "multidb" and x["record_id"] == task_id and x["action"] == "completed" for x in synced), synced)

        rec = self.client.get(f"/portal-api/multidb/records/{task_id}", headers=self.user_headers).json()
        self.assertTrue(rec["props_by_key"].get("completed_at"), rec["props_by_key"])

        # Toggle back done=False via agent focus endpoint -> MultiDB task reopened
        r_untog = self.client.patch(
            f"/portal-api/agent/focus/items/{fid}",
            headers=self.agent_headers,
            json={"done": False},
        )
        self.assertEqual(r_untog.status_code, 200, r_untog.text)
        synced2 = (r_untog.json().get("linked_context") or {}).get("auto_synced") or []
        self.assertTrue(any(x["module"] == "multidb" and x["action"] == "reopened" for x in synced2), synced2)

    def test_cockpit_complete_and_ocr_confirm_linkage(self) -> None:
        p = upsert_cockpit_project("bear", {"id": "p-demo", "name": "演示项目", "domain": "科研"})
        self.assertTrue(p["ok"])
        # OCR confirm creates linked cockpit task + focus item carrying source_record_id
        ocr_res = confirm_ocr_candidates(
            "bear",
            [{"title": "周五前提交实验报告", "urgency": "must", "tag": "DDL", "deadline": "2026-12-11"}],
            project_id="p-demo",
        )
        self.assertEqual(ocr_res["added_count"], 1)
        self.assertEqual(ocr_res["synced_cockpit_tasks"], 1)
        f_item = ocr_res["focus"]["items"][0]
        self.assertEqual(f_item["source_kind"], "multidb_task")
        self.assertTrue(f_item["source_record_id"].startswith("rec_"))

        # Complete via Cockpit -> Focus item automatically marked done
        t_res = upsert_cockpit_task("bear", "p-demo", {"id": "t-1", "title": "提交报销单", "status": "进行中"})
        t_rec_id = t_res["task"]["record_id"]
        f_manual_link = add_focus_item("bear", {"title": "提交报销单", "source_record_id": t_rec_id})["item"]
        done_res = complete_cockpit_task("bear", "p-demo", "t-1")
        self.assertTrue(
            any(x["module"] == "focus" and x["id"] == f_manual_link["id"] for x in done_res["linked_context"]["auto_synced"]),
            done_res["linked_context"],
        )
        by_id = {x["id"]: x for x in get_focus_state("bear")["items"]}
        self.assertTrue(by_id[f_manual_link["id"]]["done"])

        # Delete via Cockpit -> Focus item removed
        del_res = delete_cockpit_task("bear", "p-demo", "t-1")
        self.assertTrue(
            any(x["module"] == "focus" and x["action"] == "removed" for x in del_res["linked_context"]["auto_synced"])
        )
        self.assertNotIn(f_manual_link["id"], [x["id"] for x in get_focus_state("bear")["items"]])


if __name__ == "__main__":
    unittest.main()
