# Donut — Cross-Harness Engineering Constitution (`AGENTS.md`)

> Single source of truth for any AI coding agent / harness (Claude Code, Codex, Cursor, OpenCode, Antigravity, etc.) working on **Donut** (`D:\OpenClaw\portal`). For historical milestones, cloud layout, and pending roadmap items, read `docs/HANDOFF.md`.

## 1. Architecture Overview

- **Backend**: FastAPI + Uvicorn + SQLite (`backend/app/`), Python 3.12.
  - **Strict two-user isolation (`bear`, `her`)**: Every authenticated route MUST use `Depends(get_current_user)` and derive storage paths exclusively from `user["id"]` (`VAULT_DIR / user["id"] / ...`). Never accept `user_id` from request bodies or query strings.
  - **Security layer**:
    - `auth.py` + `db.py`: signed HMAC session cookies with `token_version` & `exp` revocation (`POST /portal-api/auth/logout-all`), 8-char min password length.
    - `rate_limit.py`: in-memory sliding-window rate limiter (`429`) on login & password change.
    - `security_middleware.py`: pure-ASGI CSRF Origin/Referer guard on mutating `/portal-api/*` calls + defensive headers (`X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`).
  - **Workbench routers** (`backend/app/workbench_routes.py`, prefix `/portal-api/workbench`):
    - Core: `workbench_focus.py` (Focus), `cron_service.py` (Cron).
    - Plugin registry & micro-app dual engine: `workbench_modules.py`, `workbench_apps.py` (Engine A declarative templates; Engine B sandboxed HTML iframe without `allow-same-origin`).
    - Official built-in plugins:
      - `ledger` (`workbench_ledger.py`, `workbench_ledger_routes.py`, `workbench_ledger_ocr.py`, `workbench_ledger_bill.py`, `workbench_ledger_import.py`): isolated per-user SQLite (`vault/<uid>/workbench/ledger.db`), 0-token Chinese quick parser, memory-only offline `RapidOCR` subprocess (`-I`, `OMP_NUM_THREADS=1`, `asyncio.Semaphore(1)`), WeChat/Alipay CSV/XLSX importer with fingerprint dedup.
      - `reimbursements` (`reimbursement.py`, `reimbursement_routes.py`).
  - **OpenClaw skills & CLI tools** (`openclaw-skills/workbench-builder/`):
    - `tools/focus_sync.py`, `tools/workbench_app.py`, `tools/ledger_summary.py`.
    - All CLI tools MUST resolve `vault` relative to `Path(__file__).resolve().parent.parent / "vault"` first so cron jobs running from arbitrary `cwd` cannot cross user boundaries.

- **Frontend**: React 19 + TypeScript + Vite 6 + Tailwind CSS v4 (`frontend/src/`).
  - **API client**: `frontend/src/api/client.ts` (includes FastAPI 422 array `detail` formatting).
  - **URL Hash routing**: `frontend/src/utils/portalRoute.ts` (`#chat`, `#workbench`, `#workbench/<moduleId>`, `#vault`, `#settings/<section>`, `#app/<id>`, plus `LEDGER_UPDATED_EVENT`). Refreshing on any view MUST preserve the active route.
  - **Two-mode Workbench**: `WorkbenchView.tsx` renders `WorkbenchHub.tsx` (Bento overview + tool tile grid) when `activeModule === null`, and `WorkbenchBreadcrumb.tsx` + full-width module when a module is active.
  - **Global 0-token quick ledger**: `QuickLedgerModal.tsx` (triggered via `ChatComposer` Wallet icon or `Alt+L`), supports text multi-item parsing, `Ctrl+V` screenshot offline OCR, and manual entry.
  - **Design tokens & motion**: `frontend/src/styles/themes.css` (`--bg-page`, `--bg-sidebar`, `--bg-surface`, `--bg-elevated`, `--bg-hover`, `--text-primary`, `--text-secondary`, `--text-muted`, `--border-subtle`, `--border-strong`, `--accent`, `--accent-contrast`, `--danger`, `--success`). Support BOTH Light and Dark themes via CSS variables; never hardcode raw colors; always respect `prefers-reduced-motion: reduce`.
  - **PWA Service Worker**: `frontend/public/sw.js` (`CACHE_NAME = 'donut-portal-shell-vXX'`). Bump version on user-facing UI releases.

## 2. Mandatory Coding & Design Rules

1. **Modularity & file size limit**: Keep every new or rewritten file concise (**150–260 lines max**). Split complex screens into shell + sub-panels + modals + helper hooks. Make minimal targeted edits on large legacy files (`App.tsx`, `ChatView.tsx`, `main.py`).
2. **Zero Emoji in UI chrome**: Titles, tabs, buttons, badges, cards, modals, and empty states MUST use `lucide-react` vector icons (`frontend/src/components/workbench/iconMap.tsx`). Reserve emojis solely for playful user/assistant avatars or I-land game accents.
3. **Chinese IME safety**: Guard Enter-to-submit inputs with `!(e.nativeEvent.isComposing || e.keyCode === 229)` (reuse `isPlainEnter` / `guardImeEnter`).
4. **Atomic writes**: When writing JSON/CSV files in backend or CLI tools, write `.tmp` then `os.replace()`.
5. **Privacy & zero main-chat pollution**:
   - Workbench plugins MUST NOT write into `chat_sessions` / `chat_messages` or depend on main chat history.
   - Payment screenshot OCR MUST stay strictly in-memory (no `UploadFile` disk spooling, no persisting raw screenshots, no external LLM calls).
6. **Clean checkpoints**: Run build/tests before committing; remove any stray local artifacts (`portal-release.tar.gz`, `backend/.secret`, `backend/vault`, etc.) before `git commit`.

## 2.5 Official Plugin vs. Micro-App Interconnection Constitution (MANDATORY)

Every new or refactored workbench capability MUST strictly respect the architectural boundary between **Official Plugins** (platform core OS) and **Micro-Apps** (sandboxed vertical extensions):

1. **Clear Boundary (Official Plugin vs. Micro-App)**:
   - **Official Plugins** (`focus`, `cockpit`, `multidb`, `reimbursements`, `ledger`, `pomodoro`, `briefings`, `cron`): Core domain data with long-term accumulation or cross-module relevance. They MUST share a unified entity spine, expose reusable internal & Agent capability interfaces, and stay interconnected by design.
   - **Micro-Apps** (`vault/<uid>/workbench/apps/<app-id>/`): Lightweight, vertical, self-contained tools. Default to 100% sandbox isolation (`data.json` + 1-to-1 bidirectional sync with Agent via `workbench_app.py` / `window.DonutApp`). If a micro-app ever needs official plugin data or actions, it MUST declare minimal `permissions` in `manifest.json` and call the host-brokered official capability API — never read/write official files directly.
2. **Single Source of Truth (No Dual-Write, No Detached Snapshots)**:
   - Never maintain two competing primary stores for the same domain entity (e.g., `ledger.csv` + MultiDB `reimbursements`). Any view/projection/cache (such as `focus.json`) MUST retain the canonical `source_record_id` (`rec_xxx`) so state changes stay bidirectionally synchronized.
3. **Single Write Path (No Direct Disk Bypass by CLI or Cron)**:
   - All mutating operations on official plugins — from Web/Android UI, OpenClaw Agent CLIs, and Cron jobs — MUST flow through Portal's backend Domain Services / loopback Agent APIs (`/portal-api/agent/*` with `_resolve_notify_caller_uid`), never raw direct writes to SQLite/CSV/JSON files on disk. This guarantees schema validation, auditability, and cross-plugin event propagation.
4. **Relation-First & Event-Driven Interconnection**:
   - Before implementing or upgrading an official plugin, explicitly define: (a) its `record_relations` / foreign keys to core entities (`projects`, `tasks`, `focus`, `briefings`), and (b) the domain events it emits and subscribes to via the in-process event bus (`backend/app/plugin_bus.py`, guarded against re-entrant loops).
   - **100% deterministic consistency** (e.g., task completed ↔ focus synced) MUST execute automatically in backend code, never rely on Agent memory.
5. **Context-Rich Tool Responses (`linked_context`)**:
   - Official plugin mutation APIs and CLIs MUST return a compact `linked_context` envelope listing affected/related open entities (`auto_synced`, `linked_open_tasks`, `linked_focus_items`, `linked_projects`) so the Agent has structural awareness to close the loop on judgment-based cross-plugin updates without blind full-DB searches.
6. **Zero Band-Aid Glue in `MEMORY.md` / `SKILL.md`**:
   - Official `SKILL.md` files describe semantic rules and unified capability calls — NEVER add "remember to also manually update B and C after editing A" band-aid patches into `MEMORY.md` or `USER-RULES`. Whenever multi-place manual syncing is discovered, treat it as an underlying architecture bug and push the linkage down into backend code.

## 3. Dual-Edition Governance (`donut` Personal Cloud vs `will` SYSU Campus)

This repository is the **single unified upstream** for both **Donut** (`PORTAL_EDITION=donut`, default zero-config) and **Will** (`PORTAL_EDITION=will`, SYSU intranet multi-user edition).

1. **Zero-Config = Donut**: When `PORTAL_EDITION` / `VITE_EDITION` are unset, backend & frontend MUST behave 100% as native Donut (`seed` auth, `bear`/`her` static OpenClaw mapping, Donut theme & logo).
2. **No Scattered `if edition == ...` Checks**:
   - **Single Backend Source**: `backend/app/edition.py` (`get_edition()`).
   - **Single Frontend Source**: `frontend/src/edition/index.ts` (`EDITION`, `IS_WILL`, `EDITION_CONFIG`).
3. **Three-Tier Feature Classification (Confirm Scope on New Features)**:
   - **Shared Core (Default)**: Main chat, MultiDB, Today Focus, Project Cockpit, Pomodoro, Briefings, Ledger, Vault, and generic consent-based cross-account protocols -> implement once in shared modules so both editions benefit automatically.
   - **Donut-Only (`donut`)**: Couple-specific UI (`I-land` link/SSO, couple cards), `reimbursements`, personal cron routines -> gate backend routers via `get_edition()` (`404` in Will), gate frontend views via `EDITION_CONFIG.*` + `React.lazy(...)` (physically tree-shaken out of `VITE_EDITION=will` builds), and tag skills with `edition: donut` in `SKILL.md` frontmatter.
   - **Will-Only (`will`)**: Invite registration (`WillAuthView`), daily token quota (`usage_guard.py`), dynamic WS agent provisioning (`openclaw_provisioner.py`), Focus screenshot OCR (`workbench_focus_ocr.py` / `FocusOcrModal.tsx`), or future campus/clinical DB plugins -> place backend code in `app/plugins_will/` (lazy-imported only when `get_edition().is_will`), place frontend code under `src/edition/will/` (tree-shaken out of `donut` builds), and tag skills with `edition: will`.
4. **Physically Isolated Publish Pipelines (NEVER run either unless explicitly instructed by user)**:
   - **Personal Cloud (`Donut`)**: `scripts/build_portal_bundle.sh` + `scripts/publish_cloud.ps1` (`root@43.139.111.113`, `/var/lib/couple-space/portal`).
   - **SYSU Intranet (`Will`)**: `scripts/build_will_bundle.sh` + `scripts/publish_will_campus.ps1` (`sysu@172.25.56.83:2222`, `/opt/will`, `https://ameii-will.top:18760`).

## 3.5 Web × Android (`mobile/`) Boundary & Release Matrix

Both **Web/PWA** and **Android Capacitor Apps** live on the **single `main` trunk** (NEVER create a long-lived `app` branch that would split Donut/Will × Web/App into a 2×2 merge matrix):

1. **Strict Directory & Bridge Isolation**:
   - All Android/Capacitor native shell code, Gradle flavors (`donut` = `fun.icebear.donut`, `will` = `top.ameii.will`), icons, splash, and network security configs live exclusively in `mobile/`.
   - All frontend-to-native interactions MUST go through the single adapter module `frontend/src/utils/nativeBridge.ts` (`isNativeApp()`, `useBackHandler()`, `syncStatusBarTheme()`, `downloadBlobNative()`, `setKeepScreenOn()`). **Zero scattered `if (isAndroid)` / `window.Capacitor` checks in UI components.**
2. **Release Cadence (Remote-URL Shell)**:
   - **UI / Business / I-land updates**: Deploy Web (`publish_cloud.ps1` / `publish_will_campus.ps1`) -> installed Android APKs pick up updates immediately without reinstalling.
   - **Native Shell updates** (icons, permissions, `MainActivity.java`, Gradle/Capacitor plugins, URL/HTTPS cutover): Rebuild dual-flavor APKs from `mobile/android` (`assembleDonutDebug assembleWillDebug` or tagged `android-v*` release builds).

## 4. Cloud Constraints & Production HTTPS Rules (CRITICAL)

- **Host**: `root@43.139.111.113` (2 vCPU / 4 GB RAM; OpenClaw Gateway already uses ~1.9 GB RAM — keep Portal idle RAM lean and never load heavy ML models into the main Uvicorn process).
- **Production HTTPS (ICP approved)**: Donut is served exclusively over HTTPS at `https://icebear-yearning.fun` via Caddy automatic Let's Encrypt TLS (`www.icebear-yearning.fun` and legacy `http://:8443` permanently 301-redirect to `https://icebear-yearning.fun`).
  - Cloud `couple-portal.service` runs with `PORTAL_COOKIE_SECURE=1`; keep code-level default driven by env (`PORTAL_COOKIE_SECURE`) so local `http://localhost` development & unit tests keep working.
- **Deployment**: Never run `scripts/publish_cloud.ps1` or `scripts/publish_will_campus.ps1` unless explicitly requested. Never touch or overwrite `/var/lib/couple-space/portal` or `/opt/will/data` real user data.

## 5. Verification Commands

> **Git Bash / MSYS path rule**: When invoking `wsl` from Git Bash, ALWAYS prefix with `MSYS_NO_PATHCONV=1` so `/mnt/d/...` and `/home/...` are not rewritten to Windows paths.

- **Backend syntax & unit tests (WSL2 Python 3.12 venv, includes `test_edition_isolation.py`)**:
  ```bash
  MSYS_NO_PATHCONV=1 wsl -d OpenClaw -- /home/openclaw/portal-venv/bin/python3 -m compileall -q /mnt/d/OpenClaw/portal/backend/app
  MSYS_NO_PATHCONV=1 wsl -d OpenClaw -- /home/openclaw/portal-venv/bin/python3 -m unittest discover -s /mnt/d/OpenClaw/portal/backend/tests -v
  ```
- **Frontend typecheck & production builds**:
  ```bash
  # Donut edition (default):
  MSYS_NO_PATHCONV=1 wsl -d OpenClaw -- bash /mnt/d/OpenClaw/portal/scripts/build_portal_bundle.sh
  # Will Campus edition (`VITE_EDITION=will`, isolated build dir):
  MSYS_NO_PATHCONV=1 wsl -d OpenClaw -- bash /mnt/d/OpenClaw/portal/scripts/build_will_bundle.sh /tmp/will-verify.tar.gz
  ```
  *(Delete temporary `.tar.gz` bundles afterwards if only verifying build.)*
- **Explicit Deploy Commands (only when explicitly requested by user)**:
  ```powershell
  # Deploy Donut to personal cloud:
  powershell -ExecutionPolicy Bypass -File D:\OpenClaw\portal\scripts\publish_cloud.ps1
  # Deploy Will to SYSU campus intranet:
  powershell -ExecutionPolicy Bypass -File D:\OpenClaw\portal\scripts\publish_will_campus.ps1
  ```
