import json
import sqlite3
from datetime import datetime, timezone

from fastapi import HTTPException

from ..db import connect
from .audit import record_audit
from .events import serialize_event_row


def serialize_task_row(r):
    item = dict(json.loads(r['payload']))
    item.update(agent=r['agent'], created_at=r['created_at'], updated_at=r['updated_at'], finished_at=r['finished_at'])
    return item


def _matches_query(item, q):
    if not q:
        return True
    needle = q.casefold()
    fields = ('title', 'summary', 'outcome', 'blocker', 'next_action')
    return any(needle in str(item.get(f) or '').casefold() for f in fields)


def list_tasks(agent=None, project=None, status=None, q=None, from_iso=None, to_iso=None, limit=None, offset=0):
    clauses = []
    params = []
    if agent:
        clauses.append('agent = ?')
        params.append(agent)
    if status:
        clauses.append('status = ?')
        params.append(status)
    if from_iso:
        clauses.append('occurred_at >= ?')
        params.append(from_iso)
    if to_iso:
        clauses.append('occurred_at <= ?')
        params.append(to_iso)
    sql = 'SELECT * FROM tasks'
    if clauses:
        sql += ' WHERE ' + ' AND '.join(clauses)
    sql += ' ORDER BY occurred_at DESC'
    needs_python_filter = bool(project or q)
    if not needs_python_filter:
        if limit is not None:
            sql += ' LIMIT ?'
            params.append(int(limit))
            if offset:
                sql += ' OFFSET ?'
                params.append(int(offset))
        elif offset:
            sql += ' LIMIT -1 OFFSET ?'
            params.append(int(offset))
    with connect() as c:
        rows = c.execute(sql, params).fetchall()
    out = []
    for r in rows:
        item = serialize_task_row(r)
        if project and item.get('project') != project:
            continue
        if not _matches_query(item, q):
            continue
        out.append(item)
    if needs_python_filter:
        if offset:
            out = out[offset:]
        if limit is not None:
            out = out[:limit]
    return out


def get_task(task_id):
    """返回单个任务快照及完整事件时间轴（含迟到事件）。"""
    tid = str(task_id)
    with connect() as c:
        row = c.execute('SELECT * FROM tasks WHERE id=?', (tid,)).fetchone()
        if not row:
            raise HTTPException(404, 'Task not found')
        event_rows = c.execute(
            'SELECT * FROM events WHERE task_id=? ORDER BY occurred_at ASC, received_at ASC, rowid ASC',
            (tid,),
        ).fetchall()
    item = serialize_task_row(row)
    item['events'] = [serialize_event_row(r) for r in event_rows]
    return item


def delete_task(task_id, who):
    """Delete a task together with all of its events."""
    tid = str(task_id)
    c = connect()
    try:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('SELECT * FROM tasks WHERE id=?', (tid,)).fetchone()
        if not row:
            c.execute('ROLLBACK')
            raise HTTPException(404, 'Task not found')
        count = c.execute('SELECT count(*) FROM events WHERE task_id=?', (tid,)).fetchone()[0]
        now = datetime.now(timezone.utc).isoformat()
        c.execute('DELETE FROM events WHERE task_id=?', (tid,))
        c.execute('DELETE FROM tasks WHERE id=?', (tid,))
        record_audit(c, tid, who, None, 'task', 'task_deleted',
                     f'manual task deletion; deleted_events={count}', row['payload'], now)
        c.execute('COMMIT')
        return {'deleted': True, 'task_id': tid, 'deleted_events': count}
    except HTTPException:
        raise
    except Exception:
        try:
            c.execute('ROLLBACK')
        except sqlite3.Error:
            pass
        raise
    finally:
        c.close()