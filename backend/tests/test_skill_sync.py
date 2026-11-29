import importlib.util
import pathlib
import tempfile
import unittest

SCRIPT_PATH = pathlib.Path(__file__).resolve().parents[2] / "scripts" / "sync_openclaw_skills.py"
_SPEC = importlib.util.spec_from_file_location("sync_openclaw_skills", SCRIPT_PATH)
assert _SPEC and _SPEC.loader
sync_mod = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(sync_mod)


class SkillSyncTests(unittest.TestCase):
    def _write(self, path: pathlib.Path, content: str) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def test_fresh_install_and_idempotent_rerun(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            src = root / "openclaw-skills"
            ws = root / "workspace"
            ws.mkdir()
            self._write(src / "ledger-bookkeeping" / "SKILL.md", "---\nname: ledger\n---\n\n# V1\n")
            self._write(src / "ledger-bookkeeping" / "tools" / "ledger_entry.py", "#!/usr/bin/env python3\nprint('v1')\n")

            rep1 = sync_mod.sync_workspace(src, ws, source_tag="portal")
            self.assertEqual(rep1["skills"]["ledger-bookkeeping"], "installed")
            self.assertEqual(rep1["tools"]["ledger_entry.py"], "installed")
            installed = (ws / "skills" / "ledger-bookkeeping" / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn(sync_mod.USER_START, installed)
            self.assertIn(sync_mod.USER_END, installed)

            rep2 = sync_mod.sync_workspace(src, ws, source_tag="portal")
            self.assertEqual(rep2["skills"]["ledger-bookkeeping"], "up-to-date")
            self.assertEqual(rep2["tools"]["ledger_entry.py"], "up-to-date")

    def test_official_upgrade_preserves_user_rules_block_verbatim(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            src = root / "openclaw-skills"
            ws = root / "workspace"
            ws.mkdir()
            self._write(src / "ledger-bookkeeping" / "SKILL.md", "---\nname: ledger\n---\n\n# Official V1\n")
            sync_mod.sync_workspace(src, ws, source_tag="portal")

            # Donut adds personal bookkeeping rules inside the safe zone
            dst = ws / "skills" / "ledger-bookkeeping" / "SKILL.md"
            text = dst.read_text(encoding="utf-8")
            custom_rules = (
                f"{sync_mod.USER_START}\n"
                "## 个人分类规则\n- 默认支付方式：微信\n- 东方树叶归入饮品零食\n"
                f"{sync_mod.USER_END}"
            )
            dst.write_text(text.split(sync_mod.USER_START)[0] + custom_rules + "\n", encoding="utf-8")

            # Official skill upgrades to V2
            self._write(src / "ledger-bookkeeping" / "SKILL.md", "---\nname: ledger\n---\n\n# Official V2\n- 支持收入\n")
            rep = sync_mod.sync_workspace(src, ws, source_tag="portal")
            self.assertEqual(rep["skills"]["ledger-bookkeeping"], "upgraded-preserving-user-rules")

            merged = dst.read_text(encoding="utf-8")
            self.assertIn("# Official V2", merged)
            self.assertIn("支持收入", merged)
            self.assertIn("默认支付方式：微信", merged)
            self.assertIn("东方树叶归入饮品零食", merged)

    def test_legacy_unmodified_skill_gets_safe_zone_without_conflict(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            src = root / "openclaw-skills"
            ws = root / "workspace"
            base = "---\nname: cron-guard\n---\n\n# Official V1\n"
            # Existing workspace file from before state tracking existed
            self._write(ws / "skills" / "cron-guard" / "SKILL.md", base)
            self._write(
                src / "cron-guard" / "SKILL.md",
                base + "\n" + sync_mod.DEFAULT_USER_BLOCK + "\n",
            )

            rep = sync_mod.sync_workspace(src, ws, source_tag="portal")
            self.assertEqual(rep["skills"]["cron-guard"], "added-safe-zone")
            self.assertFalse((ws / "skills" / "cron-guard" / "SKILL.official-latest.md").exists())

    def test_custom_edits_outside_markers_are_never_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            src = root / "openclaw-skills"
            ws = root / "workspace"
            # Simulate Donut's 18:10 customized ledger SKILL.md (no markers, no state file yet)
            donut_custom = "---\nname: ledger\n---\n\n# Official V1\n\n## 3. 分类判定规则\n- 支付方式默认微信\n"
            self._write(ws / "skills" / "ledger-bookkeeping" / "SKILL.md", donut_custom)
            self._write(
                src / "ledger-bookkeeping" / "SKILL.md",
                "---\nname: ledger\n---\n\n# Official V1\n\n" + sync_mod.DEFAULT_USER_BLOCK + "\n",
            )

            rep1 = sync_mod.sync_workspace(src, ws, source_tag="portal")
            self.assertEqual(rep1["skills"]["ledger-bookkeeping"], "conflict-preserved")
            # User file MUST remain byte-for-byte identical
            self.assertEqual(
                (ws / "skills" / "ledger-bookkeeping" / "SKILL.md").read_text(encoding="utf-8"),
                donut_custom,
            )
            self.assertTrue((ws / "skills" / "ledger-bookkeeping" / "SKILL.official-latest.md").is_file())

            # Subsequent deploy with same official template is a pure no-op
            rep2 = sync_mod.sync_workspace(src, ws, source_tag="portal")
            self.assertEqual(rep2["skills"]["ledger-bookkeeping"], "preserved-custom")
            self.assertEqual(
                (ws / "skills" / "ledger-bookkeeping" / "SKILL.md").read_text(encoding="utf-8"),
                donut_custom,
            )

    def test_custom_tools_and_unrelated_skills_are_preserved(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            src = root / "openclaw-skills"
            ws = root / "workspace"
            self._write(ws / "skills" / "invoice-organizer" / "SKILL.md", "# Private custom skill\n")
            self._write(ws / "skills" / "ledger-bookkeeping" / "LOCAL.md", "# Extra local rules\n")
            self._write(src / "workbench-builder" / "tools" / "ledger_entry.py", "# v1\n")
            sync_mod.sync_workspace(src, ws, source_tag="portal")

            # User patches tool locally
            (ws / "tools" / "ledger_entry.py").write_text("# user patched\n", encoding="utf-8")
            # Deploy with unchanged official tool -> preserved
            rep_same = sync_mod.sync_workspace(src, ws, source_tag="portal")
            self.assertEqual(rep_same["tools"]["ledger_entry.py"], "preserved-custom")
            self.assertEqual((ws / "tools" / "ledger_entry.py").read_text(encoding="utf-8"), "# user patched\n")

            # Deploy with changed official tool -> still preserved + .official-latest written
            self._write(src / "workbench-builder" / "tools" / "ledger_entry.py", "# v2\n")
            rep_diff = sync_mod.sync_workspace(src, ws, source_tag="portal")
            self.assertEqual(rep_diff["tools"]["ledger_entry.py"], "conflict-preserved")
            self.assertEqual((ws / "tools" / "ledger_entry.py").read_text(encoding="utf-8"), "# user patched\n")
            self.assertEqual((ws / "tools" / ".official-latest" / "ledger_entry.py").read_text(encoding="utf-8"), "# v2\n")
            # Private skill and LOCAL.md completely untouched
            self.assertEqual((ws / "skills" / "invoice-organizer" / "SKILL.md").read_text(encoding="utf-8"), "# Private custom skill\n")
            self.assertEqual((ws / "skills" / "ledger-bookkeeping" / "LOCAL.md").read_text(encoding="utf-8"), "# Extra local rules\n")


if __name__ == "__main__":
    unittest.main()
