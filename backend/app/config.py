from __future__ import annotations

import json
import os
import re
import secrets
from pathlib import Path

from .edition import get_edition

_SAFE_UID_RE = re.compile(r"[^a-zA-Z0-9_-]+")

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = Path(
    os.environ.get("PORTAL_DATA_DIR")
    or os.environ.get("WILL_DATA_DIR")
    or str(BASE_DIR / "data")
)
UPLOAD_DIR = DATA_DIR / "uploads"
GENERATED_DIR = DATA_DIR / "generated"
VAULT_DIR = DATA_DIR / "vault"
AVATARS_DIR = DATA_DIR / "avatars"
MOBILE_RELEASES_DIR = DATA_DIR / "mobile-releases"
DB_PATH = DATA_DIR / "portal.db"
FRONTEND_DIST = BASE_DIR.parent / "frontend" / "dist"

DATA_DIR.mkdir(parents=True, exist_ok=True)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
GENERATED_DIR.mkdir(parents=True, exist_ok=True)
VAULT_DIR.mkdir(parents=True, exist_ok=True)
AVATARS_DIR.mkdir(parents=True, exist_ok=True)
MOBILE_RELEASES_DIR.mkdir(parents=True, exist_ok=True)

COOKIE_NAME = "portal_session"
COOKIE_SECURE = (
    os.environ.get("PORTAL_COOKIE_SECURE", "").strip().lower() in {"1", "true", "yes"}
    or os.environ.get("WILL_COOKIE_SECURE", "").strip().lower() in {"1", "true", "yes"}
)
COOKIE_MAX_AGE = 60 * 60 * 24 * 30  # 30 days
MAX_UPLOAD_MB = int(os.environ.get("PORTAL_MAX_UPLOAD_MB", "500"))
MAX_IMAGE_UPLOAD_MB = int(os.environ.get("PORTAL_MAX_IMAGE_MB", "50"))

# Persistent signing secret (auto-generated on first run inside data/.secret)
_secret_file = DATA_DIR / ".secret"
if os.environ.get("PORTAL_SECRET") or os.environ.get("WILL_SECRET_KEY"):
    SECRET_KEY = (
        os.environ.get("PORTAL_SECRET") or os.environ.get("WILL_SECRET_KEY") or ""
    ).strip()
elif _secret_file.exists():
    SECRET_KEY = _secret_file.read_text(encoding="utf-8").strip()
else:
    SECRET_KEY = secrets.token_hex(32)
    _secret_file.write_text(SECRET_KEY, encoding="utf-8")
    try:
        os.chmod(_secret_file, 0o600)
    except OSError:
        pass

# OpenClaw Gateway connection (strictly server-side, never exposed to browsers)
OPENCLAW_GATEWAY_URL = os.environ.get(
    "OPENCLAW_GATEWAY_URL", "http://127.0.0.1:18789"
).rstrip("/")


def load_openclaw_token() -> str:
    env_tok = os.environ.get("OPENCLAW_GATEWAY_TOKEN", "").strip()
    if env_tok:
        return env_tok
    openclaw_home = Path(os.environ.get("OPENCLAW_HOME", str(Path.home())))
    oc_cfg = openclaw_home / ".openclaw" / "openclaw.json"
    if oc_cfg.exists():
        try:
            data = json.loads(oc_cfg.read_text(encoding="utf-8"))
            tok = data.get("gateway", {}).get("auth", {}).get("token", "")
            if tok:
                return str(tok)
        except Exception:
            pass
    return ""


def get_invite_code() -> str:
    return (
        os.environ.get("PORTAL_INVITE_CODE")
        or os.environ.get("WILL_INVITE_CODE")
        or ""
    ).strip()


# Map Portal user identity key -> OpenClaw isolated agent ID
# 'bear' maps to 'main' (preserving existing Donut memory & Notion MCP)
# 'her'  maps to 'her'  (fully isolated workspace, memory, and DeepSeek models)
USER_AGENT_MAP: dict[str, str] = {
    "bear": os.environ.get("PORTAL_AGENT_BEAR", "main"),
    "her": os.environ.get("PORTAL_AGENT_HER", "her"),
}


def safe_user_slug(user_id: str) -> str:
    slug = _SAFE_UID_RE.sub("", (user_id or "").strip()).lower()
    if not slug:
        raise ValueError("Invalid user_id")
    return slug[:36]


def resolve_agent_id(user_id: str) -> str:
    """Resolve OpenClaw agent ID for `user_id` (preserves bear/her in donut; dynamic u_<id> in will)."""
    if user_id in USER_AGENT_MAP:
        return USER_AGENT_MAP[user_id]
    ed = get_edition()
    if ed.dynamic_agents:
        slug = safe_user_slug(user_id)
        return slug if slug.startswith("u_") else f"u_{slug}"
    return "main"


_SEQ_UID_AGENT_RE = re.compile(r"^u_(\d{7,10})$")


def resolve_user_id_for_agent(agent_id: str) -> str | None:
    """Reverse map OpenClaw agent_id -> Portal user_id."""
    for uid, mapped in USER_AGENT_MAP.items():
        if mapped == agent_id:
            return uid
    if agent_id:
        m = _SEQ_UID_AGENT_RE.match(agent_id)
        if m:
            return m.group(1)
        if agent_id.startswith("u_"):
            return agent_id
    return None


def resolve_agent_workspace(user_id: str) -> Path:
    """Resolve isolated OpenClaw workspace directory for `user_id`."""
    openclaw_home = Path(os.environ.get("OPENCLAW_HOME", str(Path.home())))
    if user_id in USER_AGENT_MAP or not get_edition().dynamic_agents:
        agent_id = USER_AGENT_MAP.get(user_id, "main")
        state_dir = openclaw_home / ".openclaw"
        ws = state_dir / ("workspace" if agent_id == "main" else f"workspace-{agent_id}")
        ws.mkdir(parents=True, exist_ok=True)
        return ws
    agent_id = resolve_agent_id(user_id)
    ws_root_env = os.environ.get("PORTAL_WORKSPACES_DIR", "").strip()
    ws_root = Path(ws_root_env) if ws_root_env else (openclaw_home / "will-workspaces")
    ws = ws_root / agent_id
    ws.mkdir(parents=True, exist_ok=True)
    return ws


def get_user_vault_root(user_id: str, *, vault_dir: Path | None = None) -> Path:
    """Resolve per-user vault directory (`VAULT_DIR/<uid>` in donut, or `<workspace>/vault` in Docker sandbox)."""
    if vault_dir is not None and vault_dir != VAULT_DIR:
        return vault_dir / user_id
    if get_edition().vault_in_workspace:
        root = resolve_agent_workspace(user_id) / "vault"
        root.mkdir(parents=True, exist_ok=True)
        return root
    return (vault_dir or VAULT_DIR) / user_id


# Seed users matching I-land defaults (override via PORTAL_SEED_USERS="bear:pw:小熊,her:pw:她")
DEFAULT_SEED_USERS = os.environ.get(
    "PORTAL_SEED_USERS", "bear:123456:小熊,her:123456:她"
)

# Extensible Portal App Registry — add future sub-apps here!
ILAND_URL = os.environ.get("PORTAL_ILAND_URL", "/island/")
SSO_SECRET = os.environ.get("PORTAL_SSO_SECRET", "").strip()


def get_registered_apps(user_key: str) -> list[dict]:
    ed = get_edition()
    apps = [
        {
            "id": ed.id,
            "name": f"{ed.brand_name} 空间" if ed.is_will else "Donut 陪伴",
            "shortName": ed.brand_name,
            "emoji": ed.default_assistant_emoji,
            "description": ed.tagline,
            "type": "internal",
            "path": "/",
            "badge": "默认",
        },
    ]
    if ed.show_iland:
        apps.append(
            {
                "id": "iland",
                "name": "I-land 小岛",
                "shortName": "登岛",
                "emoji": "🏝️",
                "description": "我们的双人像素小岛",
                "type": "link",
                "path": ILAND_URL,
                "badge": "双人空间",
            }
        )
    _ = user_key
    return apps
