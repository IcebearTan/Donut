"""Unit tests for the official 项目驾驶舱 (Project Cockpit) plugin:
built-in registration, per-user isolation, DDL countdowns, UTC+8 completion & today_resolved,
parking semantics, snapshot updates, and loopback OpenClaw Agent API authentication.
"""
from __future__ import annotations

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
from app import auth, db, main, workbench_cockpit, workbench_modules  # noqa: E402


class CockpitPluginTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._tmp_dir = tempfile.TemporaryDirectory()
        root = Path(cls._tmp_dir.name)
        vault = root / "vault"
        vault.mkdir(parents=True, exist_ok=True)

        cls._orig_db = db.DB_PATH
        cls._orig_cockpit_vault = workbench_cockpit.VAULT_DIR
        cls._orig_modules_vault = workbench_modules.VAULT_DIR

        db.DB_PATH = root / "portal.db"
        workbench_cockpit.VAULT_DIR = vault
        workbench_modules.VAULT_DIR = vault
        db.init_db()
        auth.seed_users()
        cls.client = TestClient(main.app)

    @classmethod
    def tearDownClass(cls) -> None:
        db.DB_PATH = cls._orig_db
        workbench_cockpit.VAULT_DIR = cls._orig_cockpit_vault
        workbench_modules.VAULT_DIR = cls._orig_modules_vault
        cls._tmp_dir.cleanup()

    def _cookie_headers(self, uid: str) -> dict[str, str]:
        with db.db_session() as conn:
            row = conn.execute("SELECT token_version FROM users WHERE id = ?", (uid,)).fetchone()
        assert row is not None
        tok = auth.create_session_token(uid, int(row["token_version"] or 1))
        return {"cookie": f"{auth.COOKIE_NAME}={tok}"}

    def _agent_headers(self, agent_id: str = "main", token: str = "test-gateway-secret-token") -> dict[str, str]:
        return {
            "authorization": f"Bearer {token}",
            "x-openclaw-agent-id": agent_id,
        }

    def test_builtin_module_registered(self) -> None:
        res = self.client.get("/portal-api/workbench/modules", headers=self._cookie_headers("bear"))
        self.assertEqual(res.status_code, 200)
        mods = res.json()["modules"]
        cockpit = next((m for m in mods if m["id"] == "cockpit"), None)
        self.assertIsNotNone(cockpit)
        self.assertEqual(cockpit["name"], "项目驾驶舱")
        self.assertTrue(cockpit["enabled"])

    def test_agent_auth_rejects_bad_token(self) -> None:
        res = self.client.get(
            "/portal-api/agent/cockpit/state",
            headers=self._agent_headers(token="wrong-token"),
        )
        self.assertEqual(res.status_code, 401)

    def test_full_copilot_lifecycle_and_user_isolation(self) -> None:
        hdr = self._agent_headers("main")  # maps to bear

        # 1) Create project via Agent API
        r1 = self.client.post(
            "/portal-api/agent/cockpit/projects",
            headers=hdr,
            json={
                "id": "ultrasound",
                "name": "可穿戴柔性超声",
                "domain": "科研",
                "north_star": "定位收发链路衰减并完成新板联调",
                "ddl": {"label": "中期检查", "date": "2099-12-31"},
                "next_node": {"date": "12-01", "label": "实测前端拖尾影响"},
                "phases": [
                    {"name": "供电降噪", "state": "done"},
                    {"name": "信号排查", "state": "active"},
                    {"name": "新板联调", "state": "next"},
                ],
                "archived_wins": 3,
            },
        )
        self.assertEqual(r1.status_code, 200, r1.text)
        self.assertEqual(r1.json()["project"]["counts"]["resolved_total"], 3)
        self.assertIsNotNone(r1.json()["project"]["ddl"]["days_left"])

        # 2) Upsert two tasks
        r2 = self.client.post(
            "/portal-api/agent/cockpit/projects/ultrasound/tasks",
            headers=hdr,
            json={
                "id": "u1",
                "group": "信号链路排查",
                "title": "测试前端拖尾对探头激励的影响",
                "status": "进行中",
                "note": "实测波形",
            },
        )
        self.assertEqual(r2.status_code, 200)
        r3 = self.client.post(
            "/portal-api/agent/cockpit/projects/ultrasound/tasks",
            headers=hdr,
            json={
                "id": "u2",
                "group": "采购与报销",
                "title": "新探头核对开票",
                "status": "待办",
            },
        )
        self.assertEqual(r3.status_code, 200)

        # 3) Park u2 -> active count drops to 1, status stays 待办 (not faked as 完成)
        r_park = self.client.post(
            "/portal-api/agent/cockpit/projects/ultrasound/tasks/u2/park",
            headers=hdr,
            json={"parked": True, "note": "睡前安心停放"},
        )
        self.assertEqual(r_park.status_code, 200)
        self.assertTrue(r_park.json()["task"]["parked"])
        self.assertEqual(r_park.json()["task"]["status"], "待办")
        self.assertEqual(r_park.json()["state"]["summary"]["active_todos_count"], 1)

        # 4) Complete u1 -> lands in today_resolved, increments resolved_total to 4, updates next_node
        r_done = self.client.post(
            "/portal-api/agent/cockpit/projects/ultrasound/tasks/u1/complete",
            headers=hdr,
            json={
                "note": "实测不影响激励",
                "next_node": {"date": "12-03", "label": "排查 MD0101 衰减"},
            },
        )
        self.assertEqual(r_done.status_code, 200)
        st = r_done.json()["state"]
        self.assertEqual(st["summary"]["today_resolved_count"], 1)
        self.assertEqual(st["today_resolved"][0]["task_id"], "u1")
        self.assertEqual(st["projects"][0]["counts"]["resolved_total"], 4)
        self.assertEqual(st["projects"][0]["next_node"]["date"], "12-03")

        # 5) Update snapshot
        r_snap = self.client.patch(
            "/portal-api/agent/cockpit/projects/ultrasound/snapshot",
            headers=hdr,
            json={
                "facts": ["电池供电降噪有效", "拖尾不影响探头激励"],
                "blockers": ["MD0101 与 C701 小信号衰减"],
                "decisions": ["新板加 ADC 与 BNC 转接头"],
                "append_history": "确认前端拖尾不影响探头激励",
            },
        )
        self.assertEqual(r_snap.status_code, 200)
        proj = r_snap.json()["project"]
        self.assertEqual(len(proj["snapshot"]["facts"]), 2)
        self.assertEqual(len(proj["history"]), 1)

        # 6) Bear sees project via user route; Her sees empty isolated cockpit!
        bear_res = self.client.get("/portal-api/workbench/cockpit/state", headers=self._cookie_headers("bear"))
        self.assertEqual(bear_res.status_code, 200)
        self.assertEqual(len(bear_res.json()["projects"]), 1)

        her_res = self.client.get("/portal-api/workbench/cockpit/state", headers=self._cookie_headers("her"))
        self.assertEqual(her_res.status_code, 200)
        self.assertEqual(len(her_res.json()["projects"]), 0)
        self.assertEqual(her_res.json()["summary"]["today_resolved_count"], 0)


if __name__ == "__main__":
    unittest.main()
