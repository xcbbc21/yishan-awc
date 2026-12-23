import sqlite3

from . import config


def connect(db=None):
    """打开一个配置好外键、WAL 并发模式与忙等待的 SQLite 连接。"""
    c = sqlite3.connect(str(db) if db else config.db_path(), timeout=15, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute('PRAGMA foreign_keys=ON')
    c.execute('PRAGMA busy_timeout=15000')
    c.execute('PRAGMA journal_mode=WAL')
    c.execute('PRAGMA synchronous=NORMAL')
    return c