from __future__ import annotations

from pathlib import Path

from .config import resolve_agent_workspace
from .edition import DONUT_PERSONA_PRESETS, get_edition


# Map OpenClaw agent ID -> workspace directory (100% isolated per user)
def get_agent_workspace(user_id: str) -> Path:
    return resolve_agent_workspace(user_id)


PERSONA_PRESETS: list[dict[str, str]] = [dict(p) for p in DONUT_PERSONA_PRESETS]


def get_persona_presets() -> list[dict[str, str]]:
    return [dict(p) for p in get_edition().persona_presets]


def read_persona_files(user_id: str) -> dict[str, str]:
    ws = get_agent_workspace(user_id)
    soul_path = ws / "SOUL.md"
    user_path = ws / "USER.md"
    return {
        "soul_md": soul_path.read_text(encoding="utf-8") if soul_path.exists() else "",
        "user_md": user_path.read_text(encoding="utf-8") if user_path.exists() else "",
    }


def write_persona_files(user_id: str, soul_md: str, user_md: str) -> None:
    ws = get_agent_workspace(user_id)
    (ws / "SOUL.md").write_text(soul_md.strip() + "\n" if soul_md.strip() else "", encoding="utf-8")
    (ws / "USER.md").write_text(user_md.strip() + "\n" if user_md.strip() else "", encoding="utf-8")
