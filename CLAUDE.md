# Donut (`D:\OpenClaw\portal`) — Claude Code Guide

> This file mirrors `AGENTS.md`. Always read **`AGENTS.md`** as the single source of truth for architecture, coding rules, Pre-ICP constraints, and verification commands, and read **`docs/HANDOFF.md`** for current maintenance status and roadmap.

## Quick Reminders for Claude Code
- **Git Bash / MSYS**: Always prefix `wsl` commands with `MSYS_NO_PATHCONV=1`.
- **Modularity**: Keep every new or rewritten file <= 260 lines; zero emojis in UI chrome (`lucide-react` only).
- **Pre-ICP**: Keep `PORTAL_COOKIE_SECURE` default `0` until ICP filing for `icebear-yearning.fun` clears.
- **Verification**:
  - Backend: `MSYS_NO_PATHCONV=1 wsl -d OpenClaw -- /home/openclaw/portal-venv/bin/python3 -m unittest discover -s /mnt/d/OpenClaw/portal/backend/tests -v`
  - Frontend: `MSYS_NO_PATHCONV=1 wsl -d OpenClaw -- bash /mnt/d/OpenClaw/portal/scripts/build_portal_bundle.sh`
- **Dual-Edition (`donut` | `will`)**: `D:\OpenClaw\portal` is the single upstream for both Donut (personal cloud) and Will (SYSU campus `PORTAL_EDITION=will`). Centralize all edition flags in `backend/app/edition.py` and `frontend/src/edition/index.ts`; keep Will-only UI under `frontend/src/edition/will/` and Donut-only modules behind `EDITION_CONFIG` + `React.lazy` so Vite tree-shakes across editions.
- **Deploy**: Do NOT run `scripts/publish_cloud.ps1` (Donut cloud), `scripts/publish_will_campus.ps1` (Will SYSU intranet), or `git commit` unless explicitly instructed by the prompt.
