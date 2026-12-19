"""SQLite 连接管理 + 五类表建表（幂等）。双时间戳：business_time 来自样本，system_time 库生成。"""
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "agent.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    doc_id TEXT PRIMARY KEY,
    pack_id TEXT NOT NULL,
    doc_type TEXT NOT NULL,
    doc_no TEXT NOT NULL,
    payload TEXT NOT NULL,
    source_file TEXT NOT NULL,
    page_ref TEXT
);
CREATE TABLE IF NOT EXISTS versions (
    version_id TEXT PRIMARY KEY,
    doc_id TEXT NOT NULL,
    version_no TEXT NOT NULL,
    is_effective INTEGER NOT NULL DEFAULT 0,
    confirm_state TEXT NOT NULL DEFAULT 'unconfirmed',
    void_reason TEXT,
    valid_until TEXT,
    business_time TEXT NOT NULL,
    system_time TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(doc_id, version_no)
);
CREATE TABLE IF NOT EXISTS handovers (
    handover_id TEXT PRIMARY KEY,
    pack_id TEXT NOT NULL,
    node TEXT NOT NULL,
    from_role TEXT,
    to_role TEXT,
    version_no TEXT,
    open_items TEXT,
    deadline TEXT
);
CREATE TABLE IF NOT EXISTS audit_logs (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    actor TEXT NOT NULL,
    role_key TEXT NOT NULL,
    action TEXT NOT NULL,
    pack_id TEXT,
    doc_id TEXT,
    version_no TEXT,
    detail TEXT NOT NULL,
    system_time TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS manual_queue (
    queue_id TEXT PRIMARY KEY,
    pack_id TEXT NOT NULL,
    doc_id TEXT NOT NULL,
    reason TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open',
    resolved_by TEXT,
    resolved_at TEXT,
    detail TEXT NOT NULL,
    business_time TEXT NOT NULL,
    system_time TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(pack_id, doc_id, reason)
);
"""


def connect():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_db():
    conn = connect()
    try:
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()


def reset_db():
    DB_PATH.unlink(missing_ok=True)
    init_db()
