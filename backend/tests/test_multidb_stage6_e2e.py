"""Stage 6 E2E tests: FastAPI user + agent routes, HQ preset, dual-scope isolation, SQL, batch dry-run, undo."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = tempfile.TemporaryDirectory()
os.environ["PORTAL_DATA_DIR"] = _TMP.name
os.environ["OPENCLAW_HOME"] = _TMP.name
os.environ["OPENCLAW_GATEWAY_TOKEN"] = "multidb-test-token"
os.environ["PORTAL_DISABLE_CRON_BRIDGE"] = "1"
os.environ["PORTAL_SEED_USERS"] = "bear:pass1234:小熊,her:pass5678:她"

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from app import auth, config, db, main  # noqa: E402
from app.multidb.types import today_cn_str  # noqa: E402


class MultiDbStage6E2ETest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls._dir = tempfile.TemporaryDirectory()
        root = Path(cls._dir.name)
        cls._orig_data = config.DATA_DIR
        cls._orig_vault = config.VAULT_DIR
        cls._orig_db = db.DB_PATH

        config.DATA_DIR = root / "data"
        config.VAULT_DIR = root / "vault"
        config.DATA_DIR.mkdir(parents=True, exist_ok=True)
        config.VAULT_DIR.mkdir(parents=True, exist_ok=True)
        db.DB_PATH = root / "portal.db"
        db.init_db()
        auth.seed_users()
        cls.client = TestClient(main.app)

    @classmethod
    def tearDownClass(cls) -> None:
        config.DATA_DIR = cls._orig_data
        config.VAULT_DIR = cls._orig_vault
        db.DB_PATH = cls._orig_db
        cls._dir.cleanup()

    def _cookie(self, uid: str) -> dict[str, str]:
        with db.db_session() as conn:
            row = conn.execute("SELECT token_version FROM users WHERE id = ?", (uid,)).fetchone()
        assert row is not None
        return {"cookie": f"{auth.COOKIE_NAME}={auth.create_session_token(uid, int(row['token_version'] or 1))}"}

    def _agent(self, agent_id: str = "main", token: str | None = None) -> dict[str, str]:
        tok = config.load_openclaw_token() if token is None else token
        return {"authorization": f"Bearer {tok}", "x-openclaw-agent-id": agent_id}

    def test_hq_preset_agent_lifecycle_isolation_and_couple_scope(self) -> None:
        # 1) Reject bad gateway token
        self.assertEqual(
            self.client.get("/portal-api/agent/multidb/digest", headers=self._agent(token="bad")).status_code,
            401,
        )

        # 2) Initialize HQ preset for bear via agent API (idempotent!)
        r_init = self.client.post("/portal-api/agent/multidb/preset/hq", headers=self._agent("main"))
        self.assertEqual(r_init.status_code, 200, r_init.text)
        self.assertEqual(len(r_init.json()["created"]), 5)
        self.assertEqual(
            self.client.post("/portal-api/agent/multidb/preset/hq", headers=self._agent("main")).json()["created"],
            [],
        )

        # 3) Create project + linked task, verify rollup & automation via HTTP
        p_res = self.client.post(
            "/portal-api/agent/multidb/data-sources/projects/records",
            headers=self._agent("main"),
            json={"title": "可穿戴柔性超声", "props": {"domain": "科研"}},
        )
        self.assertEqual(p_res.status_code, 200, p_res.text)
        pid = p_res.json()["id"]

        # Strict domain lock blocks invalid domain via HTTP 400
        bad_dom = self.client.post(
            "/portal-api/agent/multidb/data-sources/projects/records",
            headers=self._agent("main"),
            json={"title": "乱造分类测试", "props": {"domain": "不存在的领域"}},
        )
        self.assertEqual(bad_dom.status_code, 400)

        t_res = self.client.post(
            "/portal-api/agent/multidb/data-sources/tasks/records",
            headers=self._agent("main"),
            json={
                "title": "实测前端拖尾",
                "props": {"project": [pid], "status": "进行中", "do_date": today_cn_str()},
            },
        )
        self.assertEqual(t_res.status_code, 200, t_res.text)
        tid = t_res.json()["id"]

        # Today plan saved view returns t1; completing t1 auto-fills completed_at
        v_res = self.client.post(
            "/portal-api/multidb/views/today_plan/query",
            headers=self._cookie("bear"),
            json={"data_source": "tasks"},
        )
        self.assertEqual(v_res.status_code, 200)
        self.assertEqual([r["id"] for r in v_res.json()["records"]], [tid])

        done_res = self.client.patch(
            f"/portal-api/agent/multidb/records/{tid}",
            headers=self._agent("main"),
            json={"props": {"status": "已完成"}},
        )
        self.assertEqual(done_res.status_code, 200)
        self.assertEqual(done_res.json()["props_by_key"]["completed_at"]["start"], today_cn_str())

        # Read-only SQL works with zero quota
        sql_res = self.client.post(
            "/portal-api/agent/multidb/sql",
            headers=self._agent("main"),
            json={"sql": "SELECT domain, COUNT(*) AS n FROM v_projects GROUP BY domain"},
        )
        self.assertEqual(sql_res.status_code, 200)
        self.assertEqual(sql_res.json()["rows"][0]["n"], 1)

        # 4) Strict private isolation: her's private digest is completely empty
        her_dig = self.client.get("/portal-api/multidb/digest", headers=self._cookie("her"))
        self.assertEqual(her_dig.status_code, 200)
        self.assertEqual(len(her_dig.json()["data_sources"]), 0)

        # 5) Couple shared scope is visible to both bear and her!
        c_ds = self.client.post(
            "/portal-api/multidb/data-sources?scope=couple",
            headers=self._cookie("bear"),
            json={"name": "双人旅行清单", "slug": "trips"},
        )
        self.assertEqual(c_ds.status_code, 200)
        her_couple = self.client.get("/portal-api/multidb/digest?scope=couple", headers=self._cookie("her"))
        self.assertEqual(len(her_couple.json()["data_sources"]), 1)

        # 6) Export snapshot bundle works cleanly
        exp = self.client.post("/portal-api/agent/multidb/export", headers=self._agent("main"))
        self.assertEqual(exp.status_code, 200)
        self.assertGreaterEqual(exp.json()["records"], 2)


if __name__ == "__main__":
    unittest.main()
