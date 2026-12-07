#!/usr/bin/env python3
"""Non-destructive sync of official OpenClaw skills & CLI tools into user workspaces.

Guarantees:
1. Never overwrites user/agent customizations in SKILL.md or tools/*.py.
2. Preserves content inside `<!-- USER-RULES-START -->` ... `<!-- USER-RULES-END -->`
   verbatim whenever the official section above it is upgraded.
3. If the user/agent edited *outside* the safe-zone markers:
   - Official template unchanged -> leaves file untouched (0 bytes written).
   - Official template changed -> leaves user file untouched, writes the new
     official template to `SKILL.official-latest.md` (or `.official-latest` for tools),
     and prints a clear [WARN] line so nothing is silently lost.
4. Tracks per-workspace official hashes in `skills/.official-sync-state.json`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import pathlib
import stat
import sys
from typing import Any

USER_START = "<!-- USER-RULES-START -->"
USER_END = "<!-- USER-RULES-END -->"
DEFAULT_USER_BLOCK = (
    f"{USER_START}\n"
    "<!-- 在此区块内补充个人细化规则、习惯口径或偏好；官方技能升级会自动保留本区块，也可将长篇规则写入同目录 LOCAL.md。 -->\n"
    f"{USER_END}"
)
STATE_FILENAME = ".official-sync-state.json"
DONUT_ONLY_SKILLS = frozenset({"reimbursement-manager"})
DONUT_ONLY_TOOLS = frozenset({"reimbursement_cli.py"})
WILL_ONLY_SKILLS: frozenset[str] = frozenset()
WILL_ONLY_TOOLS: frozenset[str] = frozenset()


def _tool_allowed_in_edition(tname: str, edition: str) -> bool:
    ed = (edition or "donut").strip().lower()
    if ed == "will" and tname in DONUT_ONLY_TOOLS:
        return False
    if ed == "donut" and tname in WILL_ONLY_TOOLS:
        return False
    return True


def _skill_allowed_in_edition(sname: str, src_skill: pathlib.Path, edition: str) -> bool:
    ed = (edition or "donut").strip().lower()
    if ed == "will" and sname in DONUT_ONLY_SKILLS:
        return False
    if ed == "donut" and sname in WILL_ONLY_SKILLS:
        return False
    if src_skill.is_file():
        head = src_skill.read_text(encoding="utf-8", errors="ignore")[:400]
        if "edition: will" in head and ed != "will":
            return False
        if "edition: donut" in head and ed != "donut":
            return False
    return True


def _norm_text(raw: str) -> str:
    return raw.replace("\r\n", "\n").replace("\r", "\n")


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def split_skill_sections(raw_text: str) -> tuple[str, str | None]:
    """Split SKILL.md into (official_part, user_block_or_None).

    If valid markers exist AND nothing non-whitespace follows USER_END,
    returns (official_part_ending_with_newline, exact_user_block_with_markers).
    Otherwise returns (full_normalized_text_ending_with_newline, None).
    """
    text = _norm_text(raw_text)
    s_idx = text.find(USER_START)
    e_idx = text.find(USER_END)
    if s_idx != -1 and e_idx != -1 and s_idx < e_idx:
        end_pos = e_idx + len(USER_END)
        trailing = text[end_pos:].strip()
        if not trailing:
            official_part = text[:s_idx].rstrip("\n") + "\n"
            user_block = text[s_idx:end_pos]
            return official_part, user_block
    return text.rstrip("\n") + "\n", None


def _compose_skill(official_part: str, user_block: str | None) -> str:
    base = official_part.rstrip("\n") + "\n"
    if not user_block:
        return base
    return f"{base}\n{user_block.strip()}\n"


def _load_state(ws: pathlib.Path) -> dict[str, Any]:
    state_path = ws / "skills" / STATE_FILENAME
    if state_path.is_file():
        try:
            data = json.loads(state_path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("version", 1)
                data.setdefault("skills", {})
                data.setdefault("tools", {})
                return data
        except Exception:
            pass
    return {"version": 1, "skills": {}, "tools": {}}


def _save_state(ws: pathlib.Path, state: dict[str, Any]) -> None:
    state_path = ws / "skills" / STATE_FILENAME
    state_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = state_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(state_path)


def _sync_one_skill(
    sname: str,
    src_skill: pathlib.Path,
    ws: pathlib.Path,
    state: dict[str, Any],
    source_tag: str,
) -> str:
    src_raw = _norm_text(src_skill.read_text(encoding="utf-8"))
    src_official, src_user_default = split_skill_sections(src_raw)
    if src_user_default is None:
        src_user_default = DEFAULT_USER_BLOCK
    new_hash = _sha256_text(src_official)

    dst_dir = ws / "skills" / sname
    dst_skill = dst_dir / "SKILL.md"
    latest_ref = dst_dir / "SKILL.official-latest.md"
    skill_rec: dict[str, Any] = state["skills"].get(sname, {})
    prev_hash: str | None = skill_rec.get("official_part_sha256")
    last_seen_hash: str | None = skill_rec.get("last_official_sha256_seen")

    if not dst_skill.is_file():
        dst_dir.mkdir(parents=True, exist_ok=True)
        dst_skill.write_text(_compose_skill(src_official, src_user_default), encoding="utf-8")
        state["skills"][sname] = {"official_part_sha256": new_hash, "source": source_tag}
        return "installed"

    dst_raw = _norm_text(dst_skill.read_text(encoding="utf-8"))
    dst_official, dst_user_block = split_skill_sections(dst_raw)
    cur_hash = _sha256_text(dst_official)

    if cur_hash == new_hash:
        state["skills"][sname] = {"official_part_sha256": new_hash, "source": source_tag}
        if latest_ref.exists():
            latest_ref.unlink(missing_ok=True)
        if dst_user_block is None:
            dst_skill.write_text(_compose_skill(src_official, src_user_default), encoding="utf-8")
            return "added-safe-zone"
        return "up-to-date"

    if prev_hash is not None and cur_hash == prev_hash:
        preserved_block = dst_user_block if dst_user_block is not None else src_user_default
        dst_skill.write_text(_compose_skill(src_official, preserved_block), encoding="utf-8")
        state["skills"][sname] = {"official_part_sha256": new_hash, "source": source_tag}
        if latest_ref.exists():
            latest_ref.unlink(missing_ok=True)
        has_custom = dst_user_block is not None and dst_user_block.strip() != DEFAULT_USER_BLOCK.strip()
        return "upgraded-preserving-user-rules" if has_custom else "upgraded"

    # Customized outside safe-zone markers (or pre-existing diverged file on first run)
    if prev_hash == new_hash or last_seen_hash == new_hash:
        return "preserved-custom"

    latest_ref.write_text(_compose_skill(src_official, src_user_default), encoding="utf-8")
    rec = dict(skill_rec)
    rec["source"] = source_tag
    rec["last_official_sha256_seen"] = new_hash
    state["skills"][sname] = rec
    return "conflict-preserved"


def _sync_one_tool(
    src_tool: pathlib.Path,
    ws: pathlib.Path,
    state: dict[str, Any],
    source_tag: str,
) -> str:
    fname = src_tool.name
    src_text = _norm_text(src_tool.read_text(encoding="utf-8"))
    new_hash = _sha256_text(src_text)

    tools_dir = ws / "tools"
    tools_dir.mkdir(parents=True, exist_ok=True)
    dst_tool = tools_dir / fname
    tool_rec: dict[str, Any] = state["tools"].get(fname, {})
    prev_hash: str | None = tool_rec.get("sha256")
    last_seen_hash: str | None = tool_rec.get("last_official_sha256_seen")

    def _write_exec(path: pathlib.Path, content: str) -> None:
        path.write_text(content, encoding="utf-8")
        try:
            mode = path.stat().st_mode
            path.chmod(mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        except OSError:
            pass

    if not dst_tool.is_file():
        _write_exec(dst_tool, src_text)
        state["tools"][fname] = {"sha256": new_hash, "source": source_tag}
        return "installed"

    cur_text = _norm_text(dst_tool.read_text(encoding="utf-8"))
    cur_hash = _sha256_text(cur_text)

    if cur_hash == new_hash:
        state["tools"][fname] = {"sha256": new_hash, "source": source_tag}
        return "up-to-date"

    if prev_hash is not None and cur_hash == prev_hash:
        _write_exec(dst_tool, src_text)
        state["tools"][fname] = {"sha256": new_hash, "source": source_tag}
        return "upgraded"

    if prev_hash == new_hash or last_seen_hash == new_hash:
        return "preserved-custom"

    backup_dir = tools_dir / ".official-latest"
    backup_dir.mkdir(parents=True, exist_ok=True)
    (backup_dir / fname).write_text(src_text, encoding="utf-8")
    rec = dict(tool_rec)
    rec["source"] = source_tag
    rec["last_official_sha256_seen"] = new_hash
    state["tools"][fname] = rec
    return "conflict-preserved"


def sync_workspace(
    skills_src_dir: pathlib.Path,
    ws: pathlib.Path,
    source_tag: str = "official",
    edition: str = "donut",
) -> dict[str, dict[str, str]]:
    """Sync all edition-allowed skills and tools under skills_src_dir into one user workspace."""
    report: dict[str, dict[str, str]] = {"skills": {}, "tools": {}}
    if not skills_src_dir.is_dir() or not ws.is_dir():
        return report

    (ws / "skills").mkdir(parents=True, exist_ok=True)
    (ws / "tools").mkdir(parents=True, exist_ok=True)
    state = _load_state(ws)

    for sdir in sorted(skills_src_dir.iterdir()):
        if not sdir.is_dir() or sdir.name.startswith("."):
            continue
        src_skill = sdir / "SKILL.md"
        if not _skill_allowed_in_edition(sdir.name, src_skill, edition):
            continue
        if src_skill.is_file():
            action = _sync_one_skill(sdir.name, src_skill, ws, state, source_tag)
            report["skills"][sdir.name] = action
        tools_src = sdir / "tools"
        if tools_src.is_dir():
            for py_file in sorted(tools_src.glob("*.py")):
                if not _tool_allowed_in_edition(py_file.name, edition):
                    continue
                action = _sync_one_tool(py_file, ws, state, source_tag)
                report["tools"][py_file.name] = action

    # Prune edition-disallowed official tools from existing workspaces (e.g. reimbursement_cli.py in Will)
    ed_norm = (edition or "donut").strip().lower()
    disallowed_tools = DONUT_ONLY_TOOLS if ed_norm == "will" else WILL_ONLY_TOOLS
    for tname in disallowed_tools:
        stale = ws / "tools" / tname
        if stale.is_file():
            try:
                stale.unlink()
                state.get("tools", {}).pop(tname, None)
                report["tools"][tname] = "pruned-edition-disallowed"
            except OSError:
                pass

    _save_state(ws, state)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Non-destructive OpenClaw skill/tool sync")
    parser.add_argument("--source", required=True, help="Path to official openclaw-skills dir")
    parser.add_argument("--source-tag", default="official", help="Origin tag (e.g. portal, will)")
    parser.add_argument("--edition", default="donut", choices=["donut", "will"], help="Target edition filter")
    parser.add_argument("--workspace", action="append", required=True, help="Target workspace path (repeatable)")
    args = parser.parse_args(argv)

    src_dir = pathlib.Path(args.source)
    if not src_dir.is_dir():
        print(f"[sync-skills] source dir not found, skipping: {src_dir}")
        return 0

    for ws_str in args.workspace:
        ws = pathlib.Path(ws_str)
        if not ws.is_dir():
            continue
        rep = sync_workspace(src_dir, ws, source_tag=args.source_tag, edition=args.edition)
        for sname, act in rep["skills"].items():
            prefix = "[WARN]" if act == "conflict-preserved" else "[sync]"
            extra = " (local edits outside USER-RULES markers preserved; latest template in SKILL.official-latest.md)" if act == "conflict-preserved" else ""
            print(f"{prefix} {ws.name}/skills/{sname}: {act}{extra}")
        for tname, act in rep["tools"].items():
            prefix = "[WARN]" if act == "conflict-preserved" else "[sync]"
            extra = " (local edits preserved; latest tool in tools/.official-latest/)" if act == "conflict-preserved" else ""
            print(f"{prefix} {ws.name}/tools/{tname}: {act}{extra}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
