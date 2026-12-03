from __future__ import annotations

import sqlite3
import time
from contextlib import contextmanager
from typing import Iterator

from .config import DB_PATH


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


@contextmanager
def db_session() -> Iterator[sqlite3.Connection]:
    conn = get_conn()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with db_session() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id TEXT PRIMARY KEY,
                display_name TEXT NOT NULL UNIQUE,
                pass_hash TEXT NOT NULL,
                avatar_emoji TEXT NOT NULL DEFAULT '🐻',
                assistant_name TEXT NOT NULL DEFAULT 'Donut',
                assistant_emoji TEXT NOT NULL DEFAULT '🍩',
                created_at INTEGER NOT NULL,
                token_version INTEGER NOT NULL DEFAULT 1
            );

            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                slug TEXT NOT NULL,
                name TEXT NOT NULL,
                emoji TEXT NOT NULL DEFAULT '📁',
                summary TEXT NOT NULL DEFAULT '',
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL,
                UNIQUE(user_id, slug),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_projects_user_updated
                ON projects(user_id, updated_at DESC);

            CREATE TABLE IF NOT EXISTS chat_sessions (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                space_type TEXT NOT NULL DEFAULT 'personal',
                title TEXT NOT NULL DEFAULT '新对话',
                project_id TEXT DEFAULT NULL,
                is_main INTEGER NOT NULL DEFAULT 0,
                context_gen INTEGER NOT NULL DEFAULT 1,
                carryover_summary TEXT NOT NULL DEFAULT '',
                compacted_at INTEGER DEFAULT NULL,
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE SET NULL
            );

            CREATE INDEX IF NOT EXISTS idx_chat_sessions_user_updated
                ON chat_sessions(user_id, updated_at DESC);

            CREATE TABLE IF NOT EXISTS chat_messages (
                id TEXT PRIMARY KEY,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL DEFAULT '',
                thinking TEXT NOT NULL DEFAULT '',
                tools_json TEXT NOT NULL DEFAULT '[]',
                images_json TEXT NOT NULL DEFAULT '[]',
                usage_json TEXT NOT NULL DEFAULT '{}',
                created_at INTEGER NOT NULL,
                FOREIGN KEY (session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_chat_messages_session_created
                ON chat_messages(session_id, created_at ASC);

            CREATE TABLE IF NOT EXISTS user_integrations (
                user_id TEXT NOT NULL,
                provider TEXT NOT NULL,
                secret_token TEXT NOT NULL DEFAULT '',
                config_json TEXT NOT NULL DEFAULT '{}',
                updated_at INTEGER NOT NULL,
                PRIMARY KEY (user_id, provider),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS user_notifications (
                id TEXT PRIMARY KEY,
                user_id TEXT NOT NULL,
                kind TEXT NOT NULL DEFAULT 'banner',
                title TEXT NOT NULL,
                body TEXT NOT NULL DEFAULT '',
                level TEXT NOT NULL DEFAULT 'info',
                source TEXT NOT NULL DEFAULT 'system',
                action_route TEXT NOT NULL DEFAULT '',
                action_label TEXT NOT NULL DEFAULT '',
                meta_json TEXT NOT NULL DEFAULT '{}',
                dedupe_key TEXT DEFAULT NULL,
                dismissed_at INTEGER DEFAULT NULL,
                created_at INTEGER NOT NULL,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_user_notifications_active
                ON user_notifications(user_id, dismissed_at, created_at DESC);

            CREATE UNIQUE INDEX IF NOT EXISTS idx_user_notifications_dedupe
                ON user_notifications(user_id, dedupe_key)
                WHERE dedupe_key IS NOT NULL;

            CREATE TABLE IF NOT EXISTS cron_notify_prefs (
                user_id TEXT NOT NULL,
                job_id TEXT NOT NULL,
                notify_mode TEXT NOT NULL DEFAULT 'both',
                updated_at INTEGER NOT NULL,
                PRIMARY KEY (user_id, job_id),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS portal_kv (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL DEFAULT '',
                updated_at INTEGER NOT NULL
            );

            CREATE TABLE IF NOT EXISTS llm_usage_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id TEXT NOT NULL,
                source TEXT NOT NULL DEFAULT 'openclaw',
                prompt_tokens INTEGER NOT NULL DEFAULT 0,
                completion_tokens INTEGER NOT NULL DEFAULT 0,
                total_tokens INTEGER NOT NULL DEFAULT 0,
                latency_ms INTEGER NOT NULL DEFAULT 0,
                status TEXT NOT NULL DEFAULT 'ok',
                created_at INTEGER NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_llm_usage_user_created
                ON llm_usage_logs(user_id, created_at DESC);

            CREATE TABLE IF NOT EXISTS beta_applications (
                id TEXT PRIMARY KEY,
                receipt_code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                email TEXT NOT NULL,
                affiliation TEXT NOT NULL DEFAULT '',
                role_type TEXT NOT NULL DEFAULT '',
                scenarios_json TEXT NOT NULL DEFAULT '[]',
                platform_pref TEXT NOT NULL DEFAULT 'web',
                note TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                admin_note TEXT NOT NULL DEFAULT '',
                apply_email_status TEXT NOT NULL DEFAULT '',
                approve_email_status TEXT NOT NULL DEFAULT '',
                last_email_error TEXT NOT NULL DEFAULT '',
                reviewed_by TEXT DEFAULT NULL,
                reviewed_at INTEGER DEFAULT NULL,
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_beta_apps_status_created
                ON beta_applications(status, created_at DESC);

            CREATE INDEX IF NOT EXISTS idx_beta_apps_email_lower
                ON beta_applications(LOWER(email));

            CREATE TABLE IF NOT EXISTS email_verification_codes (
                id TEXT PRIMARY KEY,
                email TEXT NOT NULL,
                purpose TEXT NOT NULL,
                user_id TEXT DEFAULT NULL,
                code_hash TEXT NOT NULL,
                attempts INTEGER NOT NULL DEFAULT 0,
                expires_at INTEGER NOT NULL,
                used_at INTEGER DEFAULT NULL,
                created_at INTEGER NOT NULL
            );

            CREATE INDEX IF NOT EXISTS idx_email_codes_lookup
                ON email_verification_codes(LOWER(email), purpose, created_at DESC);
            """
        )
        # Idempotent schema migrations for existing SQLite databases
        user_cols = {
            r["name"]
            for r in conn.execute("PRAGMA table_info(users)").fetchall()
        }
        if "assistant_emoji" not in user_cols:
            conn.execute(
                "ALTER TABLE users ADD COLUMN assistant_emoji TEXT NOT NULL DEFAULT '🍩'"
            )
        # Bumped on password change / logout-all to revoke every previously issued session cookie.
        if "token_version" not in user_cols:
            conn.execute(
                "ALTER TABLE users ADD COLUMN token_version INTEGER NOT NULL DEFAULT 1"
            )
        if "role" not in user_cols:
            conn.execute(
                "ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'user'"
            )
        if "avatar_url" not in user_cols:
            conn.execute(
                "ALTER TABLE users ADD COLUMN avatar_url TEXT NOT NULL DEFAULT ''"
            )
        if "assistant_avatar_url" not in user_cols:
            conn.execute(
                "ALTER TABLE users ADD COLUMN assistant_avatar_url TEXT NOT NULL DEFAULT ''"
            )
        if "email" not in user_cols:
            conn.execute("ALTER TABLE users ADD COLUMN email TEXT DEFAULT NULL")
        if "status" not in user_cols:
            conn.execute(
                "ALTER TABLE users ADD COLUMN status TEXT NOT NULL DEFAULT 'active'"
            )
        if "disabled_reason" not in user_cols:
            conn.execute(
                "ALTER TABLE users ADD COLUMN disabled_reason TEXT NOT NULL DEFAULT ''"
            )
        if "daily_turns_limit" not in user_cols:
            conn.execute(
                "ALTER TABLE users ADD COLUMN daily_turns_limit INTEGER DEFAULT NULL"
            )
        if "daily_tokens_limit" not in user_cols:
            conn.execute(
                "ALTER TABLE users ADD COLUMN daily_tokens_limit INTEGER DEFAULT NULL"
            )
        if "admin_note" not in user_cols:
            conn.execute(
                "ALTER TABLE users ADD COLUMN admin_note TEXT NOT NULL DEFAULT ''"
            )
        if "last_active_at" not in user_cols:
            conn.execute(
                "ALTER TABLE users ADD COLUMN last_active_at INTEGER DEFAULT NULL"
            )
        conn.execute(
            """
            CREATE UNIQUE INDEX IF NOT EXISTS idx_users_email_lower
                ON users(LOWER(email))
                WHERE email IS NOT NULL AND email != ''
            """
        )

        sess_cols = {
            r["name"]
            for r in conn.execute("PRAGMA table_info(chat_sessions)").fetchall()
        }
        if "project_id" not in sess_cols:
            conn.execute(
                "ALTER TABLE chat_sessions ADD COLUMN project_id TEXT DEFAULT NULL"
            )
        if "is_main" not in sess_cols:
            conn.execute(
                "ALTER TABLE chat_sessions ADD COLUMN is_main INTEGER NOT NULL DEFAULT 0"
            )
        if "context_gen" not in sess_cols:
            conn.execute(
                "ALTER TABLE chat_sessions ADD COLUMN context_gen INTEGER NOT NULL DEFAULT 1"
            )
        if "carryover_summary" not in sess_cols:
            conn.execute(
                "ALTER TABLE chat_sessions ADD COLUMN carryover_summary TEXT NOT NULL DEFAULT ''"
            )
        if "compacted_at" not in sess_cols:
            conn.execute(
                "ALTER TABLE chat_sessions ADD COLUMN compacted_at INTEGER DEFAULT NULL"
            )
        conn.execute(
            """
            CREATE INDEX IF NOT EXISTS idx_chat_sessions_user_project
                ON chat_sessions(user_id, project_id, updated_at DESC)
            """
        )

        beta_cols = {
            r["name"]
            for r in conn.execute("PRAGMA table_info(beta_applications)").fetchall()
        }
        if "apply_email_status" not in beta_cols:
            conn.execute(
                "ALTER TABLE beta_applications ADD COLUMN apply_email_status TEXT NOT NULL DEFAULT ''"
            )
        if "approve_email_status" not in beta_cols:
            conn.execute(
                "ALTER TABLE beta_applications ADD COLUMN approve_email_status TEXT NOT NULL DEFAULT ''"
            )
        if "last_email_error" not in beta_cols:
            conn.execute(
                "ALTER TABLE beta_applications ADD COLUMN last_email_error TEXT NOT NULL DEFAULT ''"
            )


def now_ms() -> int:
    return int(time.time() * 1000)
