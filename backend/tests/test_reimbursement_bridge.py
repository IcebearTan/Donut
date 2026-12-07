"""Phase 2 tests: MultiDB Single-Source-of-Truth reimbursements bridge, CSV dedup migration, Relations, linked_context, ZIP export, and Will isolation."""
from __future__ import annotations

import io
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

os.environ.setdefault("OPENCLAW_GATEWAY_TOKEN", "test-gateway-token-phase2")

from fastapi.testclient import TestClient

from app import auth, config, db, main as app_main
from app.multidb.hq_preset import ensure_hq_preset
from app.multidb.hq_preset_extra import ensure_reimbursements_schema_v2
from app.multidb.records_service import create_record
from app.multidb.reimbursement_bridge import migrate_legacy_reimbursement_csv
from app.multidb.storage import PRIVATE_SCOPE, repo_session
from app.workbench_focus import add_focus_item


class ReimbursementBridgeTests(unittest.TestCase):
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

    def tearDown(self) -> None:
        config.VAULT_DIR = self._prev_vault
        config.DATA_DIR = self._prev_data
        db.DB_PATH = self._prev_db
        self._tmp.cleanup()

    def test_csv_dedup_migration_and_idempotency(self) -> None:
        # Seed 1 existing MultiDB reimbursement (mirrors cloud bear 12306 ticket)
        with repo_session("bear", scope=PRIVATE_SCOPE) as conn:
            ensure_hq_preset(conn, actor="bear")
            ensure_reimbursements_schema_v2(conn, actor="bear")
            create_record(
                conn,
                "reimbursements",
                title="出差深圳-广州高铁票",
                props={"amount": 59.5, "spend_date": {"start": "2026-12-01"}, "status": "未整理"},
                actor="bear",
            )

        # Create legacy ledger.csv with 1 duplicate + 1 new item
        reimb_dir = config.VAULT_DIR / "bear" / "archive" / "报销"
        reimb_dir.mkdir(parents=True, exist_ok=True)
        csv_path = reimb_dir / "ledger.csv"
        csv_path.write_text(
            "消费日期,项目,平台,金额,发票,订单,支付记录,材料状态,报单状态,备注,附件路径\n"
            "2026-12-01,出差深圳-广州高铁票,12306,59.50,待开,有,有,待补,待整理,电子票待开,报销/2026-12/12306.pdf\n"
            "2026-12-02,打印海报费,线下,48.00,有,有,有,齐全,已结款,校赛物料,报销/2026-12/poster.pdf\n",
            encoding="utf-8-sig",
        )
        # Put a real invoice file for ZIP test later
        inv_file = reimb_dir / "2026-12" / "poster.pdf"
        inv_file.parent.mkdir(parents=True, exist_ok=True)
        inv_file.write_bytes(b"%PDF-1.4 fake poster invoice")

        # Dry-run first: must NOT mutate CSV or create records
        with repo_session("bear", scope=PRIVATE_SCOPE) as conn:
            dry = migrate_legacy_reimbursement_csv(conn, "bear", dry_run=True)
        self.assertEqual(dry["matched"], 1)
        self.assertEqual(dry["created"], 1)
        self.assertTrue(csv_path.is_file())

        # Listing triggers real idempotent migration
        res = self.client.get("/portal-api/workbench/reimbursements", headers=self.user_headers)
        self.assertEqual(res.status_code, 200, res.text)
        data = res.json()
        self.assertEqual(data["storage"], "multidb")
        self.assertEqual(len(data["items"]), 2)  # zero duplicate!
        self.assertFalse(csv_path.exists())
        self.assertTrue((reimb_dir / "ledger.csv.migrated.bak").is_file())

        by_title = {it["title"]: it for it in data["items"]}
        self.assertEqual(by_title["出差深圳-广州高铁票"]["has_invoice"], "待开")
        self.assertEqual(by_title["出差深圳-广州高铁票"]["attachment_path"], "报销/2026-12/12306.pdf")
        self.assertEqual(by_title["打印海报费"]["claim_status"], "已完成")

        # On-the-fly ZIP export contains CSV + invoice attachment without recreating ledger.csv
        zip_res = self.client.post(
            "/portal-api/workbench/reimbursements/export-zip",
            headers=self.user_headers,
            json={"row_indices": []},
        )
        self.assertEqual(zip_res.status_code, 200, zip_res.text)
        self.assertFalse(csv_path.exists())
        with zipfile.ZipFile(io.BytesIO(zip_res.content), "r") as zf:
            names = zf.namelist()
            self.assertIn("报销汇总表.csv", names)
            self.assertIn("凭证原件/报销/2026-12/poster.pdf", names)
            csv_body = zf.read("报销汇总表.csv").decode("utf-8-sig")
            self.assertIn("打印海报费", csv_body)
            self.assertIn("107.50", csv_body)

    def test_relations_linked_context_and_crud_via_agent_api(self) -> None:
        # Init HQ + create project + task + focus item
        self.client.post("/portal-api/agent/multidb/preset/hq", headers=self.agent_headers)
        proj = self.client.post(
            "/portal-api/agent/multidb/data-sources/projects/records",
            headers=self.agent_headers,
            json={"title": "职业规划大赛", "props": {"domain": "辅导员"}},
        ).json()
        task = self.client.post(
            "/portal-api/agent/multidb/data-sources/tasks/records",
            headers=self.agent_headers,
            json={"title": "核对职规赛交通报销材料", "props": {"status": "进行中", "project": [proj["id"]]}},
        ).json()
        add_focus_item("bear", {"title": "核对职规赛交通报销材料", "urgency": "must", "source_record_id": task["id"]})

        # Create reimbursement linked to project & task
        r_add = self.client.post(
            "/portal-api/agent/reimbursements",
            headers=self.agent_headers,
            json={
                "spend_date": "2026-12-06",
                "title": "职规赛评委交通费",
                "platform": "滴滴",
                "amount": 128.5,
                "has_invoice": "有",
                "material_status": "核对中",
                "claim_status": "待整理",  # alias normalized to 未整理
                "project_id": proj["id"],
                "task_ids": [task["id"]],
            },
        )
        self.assertEqual(r_add.status_code, 200, r_add.text)
        body = r_add.json()
        item = body["item"]
        self.assertEqual(item["claim_status"], "未整理")
        self.assertEqual(item["project_ids"], [proj["id"]])
        self.assertEqual(item["task_ids"], [task["id"]])

        # linked_context surfaces linked project AND open task flagged in_focus=True
        lc = body["linked_context"]
        self.assertEqual(lc["linked_projects"][0]["record_id"], proj["id"])
        self.assertEqual(len(lc["linked_open_tasks"]), 1)
        self.assertEqual(lc["linked_open_tasks"][0]["record_id"], task["id"])
        self.assertTrue(lc["linked_open_tasks"][0]["in_focus"])

        # Update by record_id + fingerprint conflict protection
        r_upd = self.client.patch(
            f"/portal-api/agent/reimbursements/{item['record_id']}",
            headers=self.agent_headers,
            json={"material_status": "齐全", "claim_status": "已结款"},
        )
        self.assertEqual(r_upd.status_code, 200, r_upd.text)
        self.assertEqual(r_upd.json()["item"]["claim_status"], "已完成")
        self.assertEqual(len(r_upd.json()["linked_context"]["linked_open_tasks"]), 1)

        # Stale fingerprint returns 409
        r_stale = self.client.patch(
            f"/portal-api/workbench/reimbursements/{item['row_index']}",
            headers=self.user_headers,
            json={"expected_fingerprint": item["fingerprint"], "note": "stale"},
        )
        self.assertEqual(r_stale.status_code, 409)

        # Soft-delete via record_id
        r_del = self.client.delete(
            f"/portal-api/agent/reimbursements/{item['record_id']}",
            headers=self.agent_headers,
        )
        self.assertEqual(r_del.status_code, 200, r_del.text)
        self.assertEqual(len(self.client.get("/portal-api/agent/reimbursements", headers=self.agent_headers).json()["items"]), 0)

    def test_csv_multitier_dedup_excel_legacy_and_status_advance(self) -> None:
        """Legacy MultiDB rows lacking spend_date match via raw_date_text/path/platform without duplicates."""
        with repo_session("bear", scope=PRIVATE_SCOPE) as conn:
            ensure_hq_preset(conn, actor="test")
            ensure_reimbursements_schema_v2(conn, actor="test")
            r_aug = create_record(
                conn, "reimbursements", title="Coding Plan Max",
                props={"amount": 469.0, "status": "已完成", "platform": "智谱",
                       "local_receipt_path": "vault/archive/报销/2026-08/8月GLM/"},
                actor="test",
            )
            r_sep = create_record(
                conn, "reimbursements", title="Coding Plan Max",
                props={"amount": 469.0, "status": "已完成", "platform": "智谱",
                       "local_receipt_path": "vault/archive/报销/2026-09/9月GLM/"},
                actor="test",
            )
            r_bus = create_record(
                conn, "reimbursements", title="如约巴士车票（深圳 → 广州）",
                props={"amount": 61.0, "status": "已整理-未报销", "platform": "如约",
                       "local_receipt_path": "vault/archive/报销/2026-11/20261120如约/"},
                actor="test",
            )
            r_pen = create_record(
                conn, "reimbursements", title="绿联翻页笔",
                props={"amount": 66.5, "status": "已报销-未结款", "platform": "京东"},
                actor="test",
            )

        csv_dir = config.VAULT_DIR / "bear" / "archive" / "报销"
        csv_dir.mkdir(parents=True, exist_ok=True)
        (csv_dir / "ledger.csv").write_text(
            "消费日期,项目,平台,金额,发票,订单,支付记录,材料状态,报单状态,备注,附件路径\n"
            "2026-08-01,GLM Coding Plan Max,智谱,469.00,有,有,有,齐全,已结款,回款,\n"
            "2026-09-02,GLM Coding Plan Max,智谱,469.00,有,有,有,齐全,已结款,回款,\n"
            "2026-11-20,如约巴士（深圳至广州）,如约,61.00,有,有,有,齐全,已结款,12-03 已回款,\n"
            "2026-11-06,京东绿联翻页笔,京东,66.50,有,有,有,齐全,已结款,12-03 已回款,\n",
            encoding="utf-8-sig",
        )

        with repo_session("bear", scope=PRIVATE_SCOPE) as conn:
            res = migrate_legacy_reimbursement_csv(conn, "bear", dry_run=False)
            self.assertEqual(res["matched"], 4)
            self.assertEqual(res["created"], 0)
            by_id = {d["record_id"]: d for d in res["details"]}
            self.assertIn(r_aug["id"], by_id)
            self.assertIn(r_sep["id"], by_id)
            self.assertIn(r_bus["id"], by_id)
            self.assertIn(r_pen["id"], by_id)

        items = self.client.get("/portal-api/agent/reimbursements", headers=self.agent_headers).json()["items"]
        self.assertEqual(len(items), 4)
        item_map = {it["record_id"]: it for it in items}
        self.assertEqual(item_map[r_aug["id"]]["spend_date"], "2026-08-01")
        self.assertEqual(item_map[r_sep["id"]]["spend_date"], "2026-09-02")
        self.assertEqual(item_map[r_bus["id"]]["claim_status"], "已完成")
        self.assertEqual(item_map[r_pen["id"]]["claim_status"], "已完成")
        self.assertIn("12-03 已回款", item_map[r_bus["id"]]["note"])

    def test_will_edition_blocks_agent_reimbursements_with_404(self) -> None:
        with patch.dict(os.environ, {"PORTAL_EDITION": "will"}, clear=False):
            r = self.client.get("/portal-api/agent/reimbursements", headers=self.agent_headers)
            self.assertEqual(r.status_code, 404)


if __name__ == "__main__":
    unittest.main()
