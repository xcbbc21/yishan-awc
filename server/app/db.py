import os
import sqlite3
import threading

from . import config

_wal_lock = threading.Lock()
_wal_initialized: set[str] = set()


class _ClosingConnection(sqlite3.Connection):
    """在 with 上下文退出时自动关闭连接，避免高并发下 SQLite 连接与 WAL 读锁堆积。"""

    def __exit__(self, exc_type, exc_val, exc_tb):
        try:
            return super().__exit__(exc_type, exc_val, exc_tb)
        finally:
            self.close()


def connect(db=None):
    """打开一个配置好外键、WAL 并发模式、内存临时表与忙等待的 SQLite 连接。"""
    target = str(db) if db else config.db_path()
    c = sqlite3.connect(target, timeout=15, isolation_level=None, factory=_ClosingConnection)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    c.execute('PRAGMA busy_timeout=15000')
    c.execute('PRAGMA synchronous=NORMAL')
    c.execute('PRAGMA temp_store=MEMORY')
    c.execute('PRAGMA cache_size=-32000')
    norm = os.path.abspath(target) if target != ':memory:' else target
    if norm != ':memory:' and norm not in _wal_initialized:
        with _wal_lock:
            if norm not in _wal_initialized:
                c.execute('PRAGMA journal_mode=WAL')
                _wal_initialized.add(norm)
    return c


def get_data_revision(c) -> str:
    """读取轻量级数据版本号，供只读接口生成 ETag / 304。"""
    try:
        row = c.execute("SELECT value FROM meta WHERE key='data_rev'").fetchone()
        if row:
            return str(row['value'])
    except sqlite3.OperationalError:
        pass
    return '0'


def bump_data_revision(c) -> None:
    """在写事务内递增数据版本号，确保读接口 ETag 立即失效。"""
    try:
        c.execute(
            "INSERT INTO meta(key, value) VALUES('data_rev', '2') "
            "ON CONFLICT(key) DO UPDATE SET value = CAST(CAST(value AS INTEGER) + 1 AS TEXT)"
        )
    except sqlite3.OperationalError:
        pass
