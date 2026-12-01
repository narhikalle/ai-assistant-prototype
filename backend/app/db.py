"""SQLite storage. Every table that holds customer data carries org_id, and
personal data also carries user_id, so queries can always be scoped to one
tenant (see DECISIONS.md D3)."""

import json
import os
import sqlite3
import time
from contextlib import contextmanager

DB_PATH = os.environ.get("DB_PATH", os.path.join(os.path.dirname(__file__), "..", "prototype.db"))

SCHEMA = """
-- sandbox: NULL for the seeded template orgs; a visitor's own copy otherwise.
CREATE TABLE IF NOT EXISTS orgs (
    id INTEGER PRIMARY KEY, name TEXT NOT NULL, sandbox INTEGER
);
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL REFERENCES orgs(id),
    name TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'member', sandbox INTEGER
);
CREATE TABLE IF NOT EXISTS brands (
    id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL REFERENCES orgs(id),
    name TEXT NOT NULL, description TEXT NOT NULL DEFAULT ''
);
-- Organisation knowledge, organised in tabs. Shared across the org.
CREATE TABLE IF NOT EXISTS knowledge (
    id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL, brand_id INTEGER NOT NULL,
    tab TEXT NOT NULL, title TEXT NOT NULL, body TEXT NOT NULL,
    updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
    brand_id INTEGER NOT NULL, name TEXT NOT NULL, goal TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL
);
-- One row per saved setting. level = brand | personal | project.
-- scope_id points to brands.id, users.id or projects.id.
CREATE TABLE IF NOT EXISTS settings (
    id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL, user_id INTEGER,
    level TEXT NOT NULL, scope_id INTEGER NOT NULL,
    key TEXT NOT NULL, value TEXT NOT NULL, origin TEXT NOT NULL DEFAULT 'manual',
    updated_at REAL NOT NULL,
    UNIQUE(level, scope_id, key)
);
CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
    brand_id INTEGER NOT NULL, project_id INTEGER,
    title TEXT NOT NULL DEFAULT 'New chat',
    task_preset TEXT NOT NULL DEFAULT 'write', preset_manual INTEGER NOT NULL DEFAULT 0,
    overrides TEXT NOT NULL DEFAULT '{}', last_request TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL, updated_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY, conversation_id INTEGER NOT NULL,
    role TEXT NOT NULL, content TEXT NOT NULL, meta TEXT NOT NULL DEFAULT '{}',
    created_at REAL NOT NULL
);
-- Log of preference changes made from chat, so the user is told and can undo.
CREATE TABLE IF NOT EXISTS changes (
    id INTEGER PRIMARY KEY, org_id INTEGER NOT NULL, user_id INTEGER NOT NULL,
    level TEXT NOT NULL, scope_id INTEGER NOT NULL, key TEXT NOT NULL,
    before TEXT, after TEXT, undone INTEGER NOT NULL DEFAULT 0, created_at REAL NOT NULL
);
"""


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def db():
    conn = connect()
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def now():
    return time.time()


def row(r):
    if r is None:
        return None
    d = dict(r)
    for k in ("value", "meta", "overrides", "before", "after"):
        if k in d and isinstance(d[k], str):
            try:
                d[k] = json.loads(d[k])
            except (ValueError, TypeError):
                pass
    return d


def rows(rs):
    return [row(r) for r in rs]


def init_db():
    with db() as c:
        c.executescript(SCHEMA)
        for table in ("orgs", "users"):
            cols = [r[1] for r in c.execute(f"PRAGMA table_info({table})")]
            if "sandbox" not in cols:
                c.execute(f"ALTER TABLE {table} ADD COLUMN sandbox INTEGER")
        if c.execute("SELECT COUNT(*) FROM orgs").fetchone()[0] == 0:
            from .seed import seed
            seed(c)
