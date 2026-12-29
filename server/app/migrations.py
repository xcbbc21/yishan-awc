"""数据库版本化迁移（PRAGMA user_version）。

每次结构升级新增一个迁移函数并追加到 MIGRATIONS，旧库启动时自动补齐。
"""
import json
import sqlite3

from . import config
from .config import TERMINAL_STATUSES
from .services.indexing import extract_event_index_fields, extract_task_index_fields


def _migration_1_baseline(c):
    """Baseline schema. Uses IF NOT EXISTS so existing data is preserved."""
    c.execute('''CREATE TABLE IF NOT EXISTS tasks(
        id TEXT PRIMARY KEY,
        agent TEXT NOT NULL,
        status TEXT NOT NULL,
        occurred_at TEXT NOT NULL,
        payload TEXT NOT NULL
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS events(
        id TEXT PRIMARY KEY,
        task_id TEXT NOT NULL REFERENCES tasks(id),
        agent TEXT NOT NULL,
        payload TEXT NOT NULL,
        received_at TEXT NOT NULL
    )''')
    c.execute('CREATE INDEX IF NOT EXISTS events_task ON events(task_id)')


def _migration_2_timing_and_audit(c):
    """Explicit task timing columns, event apply flags and audit log."""
    cols = {r['name'] for r in c.execute('PRAGMA table_info(tasks)')}
    for col in ('created_at', 'updated_at', 'finished_at'):
        if col not in cols:
            c.execute(f'ALTER TABLE tasks ADD COLUMN {col} TEXT')
    ecols = {r['name'] for r in c.execute('PRAGMA table_info(events)')}
    for col, ddl in (('occurred_at', 'TEXT'), ('applied', 'INTEGER NOT NULL DEFAULT 1'), ('late', 'INTEGER NOT NULL DEFAULT 0')):
        if col not in ecols:
            c.execute(f'ALTER TABLE events ADD COLUMN {col} {ddl}')
    c.execute('''CREATE TABLE IF NOT EXISTS audit_log(
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        task_id TEXT,
        agent TEXT,
        event_id TEXT,
        event_type TEXT,
        code TEXT NOT NULL,
        detail TEXT,
        payload TEXT,
        received_at TEXT NOT NULL
    )''')
    c.execute('CREATE INDEX IF NOT EXISTS audit_task ON audit_log(task_id)')
    # Backfill timing columns from immutable raw event history.
    for t in c.execute('SELECT id, status, occurred_at FROM tasks WHERE created_at IS NULL OR updated_at IS NULL').fetchall():
        rows = c.execute('SELECT payload, occurred_at, received_at FROM events WHERE task_id=? ORDER BY rowid', (t['id'],)).fetchall()
        times = []
        for r in rows:
            try:
                times.append(json.loads(r['payload'])['occurred_at'])
            except (ValueError, KeyError, TypeError):
                pass
        if rows:
            occ = sorted(times) if times else [t['occurred_at']]
            created = occ[0]
        else:
            created = t['occurred_at']
        finished = t['occurred_at'] if t['status'] in TERMINAL_STATUSES else None
        c.execute('UPDATE tasks SET created_at=COALESCE(created_at, ?), updated_at=COALESCE(updated_at, ?), finished_at=COALESCE(finished_at, ?) WHERE id=?',
                  (created, t['occurred_at'], finished, t['id']))
    for e in c.execute("SELECT id, payload FROM events WHERE occurred_at IS NULL").fetchall():
        try:
            occ = json.loads(e['payload']).get('occurred_at')
        except (ValueError, TypeError):
            occ = None
        if occ:
            c.execute('UPDATE events SET occurred_at=? WHERE id=?', (occ, e['id']))


def _migration_3_event_occurred_index(c):
    c.execute('CREATE INDEX IF NOT EXISTS events_occurred ON events(occurred_at)')
    c.execute('CREATE INDEX IF NOT EXISTS events_received ON events(received_at)')


def _migration_4_auth(c):
    """Admin users + revocable login sessions."""
    c.execute('''CREATE TABLE IF NOT EXISTS users(
        username TEXT PRIMARY KEY,
        password_hash TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )''')
    c.execute('''CREATE TABLE IF NOT EXISTS sessions(
        token_hash TEXT PRIMARY KEY,
        username TEXT NOT NULL REFERENCES users(username) ON DELETE CASCADE,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        last_seen_at TEXT
    )''')
    c.execute('CREATE INDEX IF NOT EXISTS sessions_expires ON sessions(expires_at)')


def _migration_5_agents_and_roles(c):
    """User roles (super_admin / admin) + agent whitelist enrollment table."""
    cols = {r['name'] for r in c.execute('PRAGMA table_info(users)')}
    if 'role' not in cols:
        c.execute("ALTER TABLE users ADD COLUMN role TEXT NOT NULL DEFAULT 'admin'")
    if 'is_active' not in cols:
        c.execute('ALTER TABLE users ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1')
    c.execute('''CREATE TABLE IF NOT EXISTS agents(
        agent_id TEXT PRIMARY KEY,
        agent_name TEXT NOT NULL,
        instance_label TEXT NOT NULL DEFAULT '',
        secret_hash TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending',
        note TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        decided_by TEXT NOT NULL DEFAULT '',
        decided_at TEXT,
        last_seen_at TEXT
    )''')
    c.execute('CREATE INDEX IF NOT EXISTS agents_status ON agents(status)')
    c.execute('CREATE INDEX IF NOT EXISTS agents_secret ON agents(secret_hash)')


def _migration_6_perf_indexes_and_search(c):
    """性能索引、结构化筛选列、上海时区日期键与轻量数据版本号表。"""
    c.execute('''CREATE TABLE IF NOT EXISTS meta(
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )''')
    c.execute("INSERT OR IGNORE INTO meta(key, value) VALUES('data_rev', '1')")

    tcols = {r['name'] for r in c.execute('PRAGMA table_info(tasks)')}
    for col, ddl in (
        ('project', 'TEXT'),
        ('kind', "TEXT NOT NULL DEFAULT 'task'"),
        ('title', "TEXT NOT NULL DEFAULT ''"),
        ('search_text', "TEXT NOT NULL DEFAULT ''"),
    ):
        if col not in tcols:
            c.execute(f'ALTER TABLE tasks ADD COLUMN {col} {ddl}')

    ecols = {r['name'] for r in c.execute('PRAGMA table_info(events)')}
    for col, ddl in (
        ('project', 'TEXT'),
        ('event_type', 'TEXT'),
        ('status', 'TEXT'),
        ('occurred_day', 'TEXT'),
        ('occurred_hour', 'INTEGER'),
        ('search_text', "TEXT NOT NULL DEFAULT ''"),
    ):
        if col not in ecols:
            c.execute(f'ALTER TABLE events ADD COLUMN {col} {ddl}')

    # 从既有 payload JSON 一次性回填结构化列
    task_updates = []
    for r in c.execute('SELECT id, agent, payload FROM tasks').fetchall():
        try:
            d = json.loads(r['payload'])
        except (ValueError, TypeError):
            d = {}
        project, kind, title, search_text = extract_task_index_fields(d, r['agent'])
        task_updates.append((project, kind, title, search_text, r['id']))
    if task_updates:
        c.executemany(
            'UPDATE tasks SET project=?, kind=?, title=?, search_text=? WHERE id=?',
            task_updates,
        )

    event_updates = []
    for r in c.execute('SELECT id, agent, occurred_at, payload FROM events').fetchall():
        try:
            d = json.loads(r['payload'])
        except (ValueError, TypeError):
            d = {}
        project, event_type, status, day, hour, search_text = extract_event_index_fields(
            d, r['agent'], r['occurred_at'],
        )
        event_updates.append((project, event_type, status, day, hour, search_text, r['id']))
    if event_updates:
        c.executemany(
            'UPDATE events SET project=?, event_type=?, status=?, occurred_day=?, occurred_hour=?, search_text=? WHERE id=?',
            event_updates,
        )

    # 高频查询与按时间窗口聚合所需索引
    c.execute('CREATE INDEX IF NOT EXISTS idx_tasks_occurred ON tasks(occurred_at DESC)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_tasks_status_occurred ON tasks(status, occurred_at DESC)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_tasks_agent_occurred ON tasks(agent, occurred_at DESC)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_tasks_project_occurred ON tasks(project, occurred_at DESC)')

    c.execute('CREATE INDEX IF NOT EXISTS idx_events_task_time ON events(task_id, occurred_at ASC, received_at ASC)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_events_day_occurred ON events(occurred_day, occurred_at ASC)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_events_agent_day ON events(agent, occurred_day)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_events_project_day ON events(project, occurred_day)')
    c.execute('CREATE INDEX IF NOT EXISTS idx_events_type_received ON events(event_type, received_at DESC)')


def _migration_7_llm_providers(c):
    """自定义 LLM 模型厂商配置表（API Key 加密存储）。"""
    c.execute('''CREATE TABLE IF NOT EXISTS llm_providers(
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        protocol TEXT NOT NULL DEFAULT 'openai_compatible',
        base_url TEXT NOT NULL,
        model TEXT NOT NULL,
        api_key_enc TEXT NOT NULL DEFAULT '',
        api_key_hint TEXT NOT NULL DEFAULT '',
        extra_headers TEXT NOT NULL DEFAULT '{}',
        timeout_seconds INTEGER NOT NULL DEFAULT 35,
        is_default INTEGER NOT NULL DEFAULT 0,
        enabled INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )''')
    c.execute('CREATE INDEX IF NOT EXISTS idx_llm_providers_default ON llm_providers(is_default, enabled)')


MIGRATIONS = [
    (1, 'baseline schema', _migration_1_baseline),
    (2, 'task timing columns, event apply flags, audit_log', _migration_2_timing_and_audit),
    (3, 'event time indexes', _migration_3_event_occurred_index),
    (4, 'users and sessions for login auth', _migration_4_auth),
    (5, 'user roles and agent whitelist enrollment', _migration_5_agents_and_roles),
    (6, 'performance indexes, structured columns, shanghai day key, data revision', _migration_6_perf_indexes_and_search),
    (7, 'llm providers config table', _migration_7_llm_providers),
]


def latest_schema_version():
    return max(num for num, _, _ in MIGRATIONS)


def current_schema_version(c):
    return c.execute('PRAGMA user_version').fetchone()[0]


def migrate(db_path=None):
    """在单个 IMMEDIATE 事务中执行全部待迁移步骤，返回最终 schema 版本。"""
    target = str(db_path) if db_path is not None else config.db_path()
    c = sqlite3.connect(target, timeout=15, isolation_level=None)
    c.row_factory = sqlite3.Row
    try:
        c.execute('PRAGMA busy_timeout=15000')
        if target != ':memory:':
            c.execute('PRAGMA journal_mode=WAL')
        c.execute('BEGIN IMMEDIATE')
        version = c.execute('PRAGMA user_version').fetchone()[0]
        for num, _name, fn in MIGRATIONS:
            if num > version:
                fn(c)
                c.execute(f'PRAGMA user_version={int(num)}')
                version = num
        c.execute('COMMIT')
        return version
    except Exception:
        try:
            c.execute('ROLLBACK')
        except sqlite3.Error:
            pass
        raise
    finally:
        c.close()