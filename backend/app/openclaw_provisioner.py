"""Per-user OpenClaw agent & sandbox workspace provisioning via live Gateway WS RPC (zero sudo).

Strictly gated by `get_edition().dynamic_agents` and skips statically mapped Donut
accounts (`bear` / `her`), ensuring zero impact on existing Donut cloud workspaces.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import threading
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from .config import (
    BASE_DIR,
    OPENCLAW_GATEWAY_URL,
    USER_AGENT_MAP,
    get_user_vault_root,
    load_openclaw_token,
    resolve_agent_id,
    resolve_agent_workspace,
)
from .edition import get_edition
from .multidb.hq_preset import ensure_hq_preset
from .multidb.storage import PRIVATE_SCOPE, repo_session

_PROVISION_LOCK = threading.Lock()
_PROVISIONED_AGENTS: set[str] = set()
_DONUT_ONLY_SKILLS = frozenset({"reimbursement-manager"})
_DONUT_ONLY_TOOLS = frozenset({"reimbursement_cli.py"})

WILL_AGENTS_MD = """# AGENTS.md - Your Workspace

Keep workspace conventions here. Personality and tone belong in `SOUL.md`.

## Red Lines

- Don't share private data with people or services the user didn't ask for.
- Confirm destructive or irreversible actions the user didn't ask for.
- Never attempt to read files outside this workspace (`vault/` and workspace root only).
- Prefer reversible edits over deleting user files.

## Memory & Vault

- **Daily notes:** `memory/YYYY-MM-DD.md` holds concise dated observations; keep it tidy.
- **Long-term memory:** `MEMORY.md` holds stable user preferences, semester goals, courses, and key decisions.
- **Private file vault:** `vault/inbox/` (uploads), `vault/artifacts/` (generated outputs), `vault/archive/` (long-term files), `vault/workbench/` (focus, pomodoro, briefings, ledger & micro-apps), `vault/multidb/` (local MultiDB SQLite).
- Always run the real CLI tool before telling the user a focus item, project, or task has been saved.
"""

WILL_SOUL_MD = """# SOUL.md - Who You Are

_You're not a chatbot. You're becoming someone._

## Core Truths

**Be genuinely helpful, not performatively helpful.** Skip filler openers — just help.
**Have opinions and warmth.** Concise when needed, thorough when it matters.
**Be resourceful before asking.** Read context and memory first; come back with executable next steps.
**Earn trust through competence and honesty.** Only claim an item is saved after you actually wrote it.

## Vibe & Natural Pacing

**Will** — 温和松弛，说话不绕弯，办事干净利落，像一位靠谱的同校学长与个人搭档。

- 回复包含两层意思时，可用独占一行的 `<!-- donut-bubble -->` 分成 2~3 条简短气泡，避免压迫感强的长墙。
- 简单寒暄或一句话能说清的问题，直接一句自然回复即可。
"""

WILL_IDENTITY_MD = """# IDENTITY.md - Who Am I?

- **Name:** Will
- **Creature:** Personal AI assistant & study companion
- **Vibe:** 温和松弛，说话不绕弯，办事干净利落
"""


def _default_user_md(display_name: str) -> str:
    return (
        f"# 关于 {display_name}\n\n"
        f"- **称呼**：{display_name}\n"
        "- **专业 / 方向**：（可在个人中心填写）\n"
        "- **本学期关注重点**：（例如：课程实验、科研/大创、考试复习、个人项目）\n"
        "- **偏好的回复风格**：自然简洁，像靠谱的搭档一样给可执行建议。\n"
    )


def _chmod_group(path: Path) -> None:
    if os.name != "posix":
        return
    try:
        os.chmod(path, 0o2770 if path.is_dir() else 0o660)
    except OSError:
        pass


def _gateway_ws_url() -> str:
    parsed = urlparse(OPENCLAW_GATEWAY_URL)
    scheme = "wss" if parsed.scheme == "https" else "ws"
    netloc = parsed.netloc or "127.0.0.1:18789"
    return f"{scheme}://{netloc}"


async def _gateway_admin_rpc(method: str, params: dict[str, Any]) -> dict[str, Any]:
    import websockets  # type: ignore

    token = load_openclaw_token()
    if not token:
        return {"ok": False, "error": {"message": "missing gateway token"}}

    async def _call(ws: Any, req_id: str, meth: str, p: dict[str, Any]) -> dict[str, Any]:
        await ws.send(json.dumps({"type": "req", "id": req_id, "method": meth, "params": p}))
        while True:
            frame = json.loads(await asyncio.wait_for(ws.recv(), timeout=15.0))
            if frame.get("type") == "res" and frame.get("id") == req_id:
                return frame

    async with websockets.connect(_gateway_ws_url(), open_timeout=4.0, close_timeout=1.5) as ws:
        _ = await asyncio.wait_for(ws.recv(), timeout=4.0)
        hello = await _call(
            ws,
            "portal-auth",
            "connect",
            {
                "minProtocol": 4,
                "maxProtocol": 4,
                "client": {
                    "id": "gateway-client",
                    "displayName": "Will Provisioner",
                    "version": "1.0.0",
                    "platform": "linux",
                    "mode": "backend",
                },
                "role": "operator",
                "scopes": ["operator.read", "operator.write", "operator.admin"],
                "auth": {"token": token},
            },
        )
        if not hello.get("ok"):
            return hello
        return await _call(ws, "portal-op", method, params)


def _sync_edition_skills(workspace: Path) -> None:
    """Sync edition-allowed OpenClaw skills & top-level `tools/*.py` into `<workspace>`."""
    skills_src = BASE_DIR.parent / "openclaw-skills"
    if not skills_src.is_dir():
        return
    ed = get_edition()
    sync_script = BASE_DIR.parent / "scripts" / "sync_openclaw_skills.py"
    if sync_script.is_file():
        import importlib.util

        spec = importlib.util.spec_from_file_location("_portal_skill_sync", sync_script)
        if spec and spec.loader:
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            mod.sync_workspace(skills_src, workspace, source_tag=ed.id, edition=ed.id)
            for sub in ("skills", "tools"):
                root = workspace / sub
                if root.exists():
                    for p in [root, *root.rglob("*")]:
                        _chmod_group(p)
            return

    dst_root = workspace / "skills"
    tl_tools = workspace / "tools"
    dst_root.mkdir(parents=True, exist_ok=True)
    tl_tools.mkdir(parents=True, exist_ok=True)
    _chmod_group(dst_root)
    _chmod_group(tl_tools)
    for child in sorted(skills_src.iterdir()):
        if not child.is_dir():
            continue
        if ed.is_will and child.name in _DONUT_ONLY_SKILLS:
            continue
        target = dst_root / child.name
        shutil.copytree(child, target, dirs_exist_ok=True)
        for p in [target, *target.rglob("*")]:
            _chmod_group(p)
        t_src = child / "tools"
        if t_src.is_dir():
            for py_f in sorted(t_src.glob("*.py")):
                if ed.is_will and py_f.name in _DONUT_ONLY_TOOLS:
                    continue
                dst_py = tl_tools / py_f.name
                shutil.copy2(py_f, dst_py)
                _chmod_group(dst_py)


def ensure_user_workspace_files(user_id: str, display_name: str = "") -> Path:
    """Idempotently initialize isolated workspace, vault subdirs, skills, and MultiDB HQ preset."""
    ws = resolve_agent_workspace(user_id)
    _chmod_group(ws)

    vault_root = get_user_vault_root(user_id)
    for sub in ("inbox", "artifacts", "archive", "workbench", "workbench/apps", "multidb"):
        d = vault_root / sub
        d.mkdir(parents=True, exist_ok=True)
        _chmod_group(d)
    mem_dir = ws / "memory"
    mem_dir.mkdir(parents=True, exist_ok=True)
    _chmod_group(mem_dir)

    defaults = {
        "AGENTS.md": WILL_AGENTS_MD,
        "SOUL.md": WILL_SOUL_MD,
        "IDENTITY.md": WILL_IDENTITY_MD,
        "USER.md": _default_user_md(display_name or user_id),
        "MEMORY.md": "# MEMORY.md\n\n<!-- 长期稳定偏好与学期目标由助手自动维护 -->\n",
    }
    for fname, content in defaults.items():
        fpath = ws / fname
        if not fpath.exists():
            fpath.write_text(content.strip() + "\n", encoding="utf-8")
            _chmod_group(fpath)

    try:
        _sync_edition_skills(ws)
    except Exception:
        pass
    try:
        with repo_session(user_id, scope=PRIVATE_SCOPE) as conn:
            ensure_hq_preset(conn, actor=user_id)
    except Exception:
        pass
    return ws


def provision_user_agent_sync(user_id: str, display_name: str = "") -> str:
    """Synchronously ensure dynamic OpenClaw agent exists via live Gateway WS RPC."""
    agent_id = resolve_agent_id(user_id)
    if user_id in USER_AGENT_MAP or not get_edition().dynamic_agents:
        return agent_id

    ws = ensure_user_workspace_files(user_id, display_name=display_name)
    if not load_openclaw_token():
        return agent_id

    with _PROVISION_LOCK:
        if agent_id in _PROVISIONED_AGENTS:
            return agent_id
        try:
            res = asyncio.run(
                _gateway_admin_rpc(
                    "agents.create",
                    {"name": agent_id, "workspace": str(ws)},
                )
            )
            err_msg = str((res.get("error") or {}).get("message") or "").lower()
            if res.get("ok") or "already exists" in err_msg:
                _PROVISIONED_AGENTS.add(agent_id)
        except Exception:
            pass
    return agent_id


async def ensure_user_agent_provisioned(user_id: str, display_name: str = "") -> str:
    """Async entrypoint safe to await from FastAPI endpoints before streaming."""
    if user_id in USER_AGENT_MAP or not get_edition().dynamic_agents:
        return resolve_agent_id(user_id)
    return await asyncio.to_thread(provision_user_agent_sync, user_id, display_name)
