"""Tests for redesigned CompanionPanel status payload (routines + outputs, zero tool spam)."""
from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app import auth, db, persona, status, vault, workbench_briefings


class CompanionStatusTest(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.db_path = self.root / "portal.db"
        self.vault_dir = self.root / "vault"
        self.gen_dir = self.root / "generated"
        self.ws_bear = self.root / "ws-bear"
        self.ws_her = self.root / "ws-her"
        self.ws_bear.mkdir(parents=True, exist_ok=True)
        self.ws_her.mkdir(parents=True, exist_ok=True)

        self._patches = [
            mock.patch.object(db, "DB_PATH", self.db_path),
            mock.patch.object(vault, "VAULT_DIR", self.vault_dir),
            mock.patch.object(vault, "GENERATED_DIR", self.gen_dir),
            mock.patch.object(status, "VAULT_DIR", self.vault_dir),
            mock.patch.object(workbench_briefings, "VAULT_DIR", self.vault_dir),
            mock.patch.object(
                persona,
                "get_agent_workspace",
                side_effect=lambda uid: self.ws_her if uid == "her" else self.ws_bear,
            ),
            mock.patch.object(
                status,
                "get_agent_workspace",
                side_effect=lambda uid: self.ws_her if uid == "her" else self.ws_bear,
            ),
        ]
        for p in self._patches:
            p.start()
        db.init_db()
        auth.seed_users()
        status.clear_status_caches()

    def tearDown(self) -> None:
        status.clear_status_caches()
        for p in reversed(self._patches):
            p.stop()
        self._tmp.cleanup()

    def test_routines_and_outputs_replace_tool_spam_and_isolate_users(self) -> None:
        # Insert a noisy assistant message with tool calls to confirm it never appears
        with db.db_session() as conn:
            conn.execute(
                """
                INSERT INTO chat_sessions (id, user_id, space_type, title, project_id, is_main, created_at, updated_at)
                VALUES ('s-bear', 'bear', 'personal', '主对话', NULL, 1, 1000, 2000)
                """
            )
            conn.execute(
                """
                INSERT INTO chat_messages (id, session_id, role, content, thinking, tools_json, images_json, usage_json, created_at)
                VALUES ('m1', 's-bear', 'assistant', 'done', '', ?, '[]', '{}', 2000)
                """,
                (json.dumps([{"name": "exec"}, {"name": "web_fetch"}]),),
            )
            conn.execute(
                """
                INSERT INTO projects (id, user_id, slug, name, emoji, summary, created_at, updated_at)
                VALUES ('p-bear', 'bear', 'alpha', 'Alpha 计划', '🚀', 'desc', 1000, 2500)
                """
            )

        # Create bear outputs: briefing issue + vault artifact + project memory
        workbench_briefings.publish_briefing_issue(
            "bear",
            stream_id="daily",
            title="11月29日 · 每日简报",
            content="# 今日速览\n一切顺利",
        )
        art_dir = self.vault_dir / "bear" / "artifacts"
        art_dir.mkdir(parents=True, exist_ok=True)
        (art_dir / "深圳至广州-订单.pdf").write_bytes(b"%PDF-1.4 sample content" * 20)

        mem_path = self.ws_bear / "projects" / "alpha" / "MEMORY.md"
        mem_path.parent.mkdir(parents=True, exist_ok=True)
        mem_path.write_text("# Alpha Memory\n关键结论\n", encoding="utf-8")

        # Create her-only artifact to verify strict two-user isolation
        her_art = self.vault_dir / "her" / "artifacts"
        her_art.mkdir(parents=True, exist_ok=True)
        (her_art / "her-private-report.pdf").write_bytes(b"secret")

        fake_cron = {
            "scheduler": {"enabled": True},
            "jobs": [
                {
                    "id": "sys-1",
                    "name": "Internal GC",
                    "description": "[managed-by=system]",
                    "enabled": True,
                    "is_system": True,
                    "schedule": {"kind": "every", "everyMs": 3600_000},
                },
                {
                    "id": "job-1",
                    "name": "整理每周工作周报",
                    "description": "",
                    "enabled": False,
                    "is_system": False,
                    "schedule": {"kind": "cron", "expr": "0 18 * * 5"},
                    "last_run_at": 1_700_000_000_000,
                    "next_run_at": None,
                    "last_status": "ok",
                    "consecutive_errors": 0,
                },
                {
                    "id": "job-2",
                    "name": "时光简报 · 每日简报",
                    "description": "[managed-by=briefings stream=daily]",
                    "enabled": True,
                    "is_system": False,
                    "schedule": {"kind": "cron", "expr": "30 8 * * *"},
                    "last_run_at": 1_700_000_100_000,
                    "next_run_at": 1_700_086_500_000,
                    "last_status": "ok",
                    "consecutive_errors": 0,
                },
            ],
        }

        async def _run() -> tuple[dict, dict]:
            with (
                mock.patch.object(status, "_check_gateway_online", return_value=True),
                mock.patch.object(status, "list_user_cron_jobs", return_value=fake_cron),
            ):
                bear_st = await status.get_companion_status({"id": "bear"}, force_refresh=True)
            with (
                mock.patch.object(status, "_check_gateway_online", return_value=False),
                mock.patch.object(status, "list_user_cron_jobs", side_effect=AssertionError("offline")),
            ):
                her_st = await status.get_companion_status({"id": "her"}, force_refresh=True)
            return bear_st, her_st

        bear_st, her_st = asyncio.run(_run())

        # Routines: system job filtered out, active briefing job first, paused cron job second
        routines = bear_st["routines"]
        self.assertEqual([r["name"] for r in routines], ["每日简报", "整理每周工作周报"])
        self.assertEqual(routines[0]["source"], "briefings")
        self.assertEqual(routines[0]["status"], "active")
        self.assertEqual(routines[0]["schedule_label"], "每天 08:30")
        self.assertEqual(routines[1]["source"], "cron")
        self.assertEqual(routines[1]["status"], "paused")
        self.assertEqual(routines[1]["schedule_label"], "每周五 18:00")

        # Outputs: briefing + artifact + project_memory; zero tool-call spam; zero her files
        outputs = bear_st["outputs"]
        kinds = {o["kind"] for o in outputs}
        self.assertEqual(kinds, {"briefing", "artifact", "project_memory"})
        titles = [o["title"] for o in outputs]
        self.assertTrue(any("每日简报" in t for t in titles))
        self.assertTrue(any("深圳至广州-订单.pdf" in t for t in titles))
        self.assertTrue(any("Alpha 计划" in t for t in titles))
        self.assertFalse(any("exec" in t or "调用了" in t for t in titles))
        self.assertFalse(any("her-private" in t for t in titles))

        # Legacy activities also free of tool noise
        self.assertFalse(any("调用了" in a["text"] for a in bear_st["activities"]))

        # Her does not see bear outputs and does not auto-create briefings/config.json on status read
        self.assertEqual([o["title"] for o in her_st["outputs"]], ["her-private-report.pdf"])
        self.assertFalse((self.vault_dir / "her" / "workbench" / "briefings" / "config.json").exists())


if __name__ == "__main__":
    unittest.main()
