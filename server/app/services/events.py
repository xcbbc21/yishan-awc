import json
import sqlite3
from datetime import datetime, timezone

from fastapi import HTTPException

from ..config import TERMINAL_STATUSES
from ..db import bump_data_revision, connect
from ..schemas import Event
from .audit import record_audit
from .indexing import extract_event_index_fields, extract_task_index_fields

ALLOWED_STATUS = {
    'started': ['running'],
    'progress': ['running'],
    'blocked': ['blocked'],
    'finished': ['completed', 'failed', 'cancelled'],
}


def transition_allowed(current_status, event_type, new_status):
    """State machine. Terminal states never transition back or accept new state events."""
    if current_status in TERMINAL_STATUSES:
        return False
    if event_type == 'started':
        return False
    if event_type in ('progress', 'blocked'):
        return current_status in ('running', 'blocked') and new_status in ('running', 'blocked')
    if event_type == 'finished':
        return current_status in ('running', 'blocked') and new_status in TERMINAL_STATUSES
    return False


def _merge_task_payload(prev_payload, new_payload):
    """合并任务快照：新事件未填 project/session_ref/parent_task_id 时沿用前序值，artifacts 增量去重保留。"""
    if not isinstance(prev_payload, dict):
        return dict(new_payload)
    merged = dict(new_payload)
    for field in ('project', 'session_ref', 'parent_task_id'):
        if merged.get(field) is None and prev_payload.get(field) is not None:
            merged[field] = prev_payload[field]
    prev_arts = prev_payload.get('artifacts') if isinstance(prev_payload.get('artifacts'), list) else []
    new_arts = new_payload.get('artifacts') if isinstance(new_payload.get('artifacts'), list) else []
    if prev_arts or new_arts:
        seen = set()
        combined = []
        for art in prev_arts + new_arts:
            key = json.dumps(art, sort_keys=True, ensure_ascii=False)
            if key not in seen:
                seen.add(key)
                combined.append(art)
                if len(combined) >= 20:
                    break
        merged['artifacts'] = combined
    return merged


def recompute_task_snapshot(c, tid, now):
    """Rebuild a task snapshot from remaining applied events after a deletion.

    Returns (task_exists, applied_event_count, remaining_event_count).
    If no applied event remains, the task and any leftover late events are removed.
    """
    applied = c.execute(
        'SELECT * FROM events WHERE task_id=? AND applied=1 ORDER BY occurred_at ASC, rowid ASC',
        (tid,),
    ).fetchall()
    remaining = c.execute('SELECT count(*) FROM events WHERE task_id=?', (tid,)).fetchone()[0]
    if not applied:
        c.execute('DELETE FROM events WHERE task_id=?', (tid,))
        c.execute('DELETE FROM tasks WHERE id=?', (tid,))
        return False, 0, 0
    first = applied[0]
    last = applied[-1]
    first_payload = json.loads(first['payload'])
    merged_payload = None
    for row in applied:
        cur_payload = json.loads(row['payload'])
        merged_payload = cur_payload if merged_payload is None else _merge_task_payload(merged_payload, cur_payload)
    created = first['occurred_at'] or first_payload.get('occurred_at')
    last_occ = last['occurred_at'] or merged_payload.get('occurred_at')
    status = merged_payload.get('status', 'running')
    finished = last_occ if status in TERMINAL_STATUSES else None
    updated = last['received_at'] or now
    merged_json = json.dumps(merged_payload, sort_keys=True, ensure_ascii=False)
    project, kind, title, search_text = extract_task_index_fields(merged_payload, last['agent'])
    c.execute(
        'UPDATE tasks SET status=?, occurred_at=?, payload=?, created_at=?, updated_at=?, finished_at=?, '
        'project=?, kind=?, title=?, search_text=? WHERE id=?',
        (status, last_occ, merged_json, created, updated, finished, project, kind, title, search_text, tid),
    )
    return True, len(applied), remaining


def serialize_event_row(r):
    item = dict(json.loads(r['payload']))
    item.update(agent=r['agent'], received_at=r['received_at'], applied=bool(r['applied']), late=bool(r['late']))
    return item


def report_event(e: Event, who: str):
    """接收一条 Agent 上报事件：幂等、状态机、迟到事件、任务快照与审计。"""
    if who == 'admin':
        raise HTTPException(403, 'Agent required')
    if e.status not in ALLOWED_STATUS[e.event_type] or (e.event_type == 'finished' and not e.outcome) or (e.event_type == 'blocked' and not (e.blocker and e.next_action)):
        raise HTTPException(422, 'Invalid event fields')
    d = e.model_dump(mode='json')
    d['occurred_at'] = e.occurred_at.astimezone(timezone.utc).isoformat()
    payload = json.dumps(d, sort_keys=True, ensure_ascii=False)
    tid = str(e.task_id)
    eid = str(e.event_id)
    occ = d['occurred_at']
    e_proj, e_type, e_status, e_day, e_hour, e_search = extract_event_index_fields(d, who, occ)
    c = connect()
    try:
        c.execute('BEGIN IMMEDIATE')
        old = c.execute('SELECT * FROM events WHERE id=?', (eid,)).fetchone()
        if old:
            if old['agent'] != who or old['payload'] != payload:
                c.execute('ROLLBACK')
                raise HTTPException(409, 'Event conflict')
            c.execute('ROLLBACK')
            return {'accepted': True, 'task_id': tid, 'event_id': eid, 'duplicate': True, 'received_at': old['received_at']}
        t = c.execute('SELECT * FROM tasks WHERE id=?', (tid,)).fetchone()
        if t and t['agent'] != who:
            c.execute('ROLLBACK')
            raise HTTPException(403, 'Not task owner')
        now = datetime.now(timezone.utc).isoformat()
        if not t:
            if e.event_type != 'started':
                record_audit(c, tid, who, eid, e.event_type, 'start_task_first', 'event rejected: task does not exist', payload, now)
                c.execute('COMMIT')
                raise HTTPException(409, 'Start task first')
            t_proj, t_kind, t_title, t_search = extract_task_index_fields(d, who)
            c.execute(
                'INSERT INTO tasks(id,agent,status,occurred_at,payload,created_at,updated_at,finished_at,'
                'project,kind,title,search_text) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                (tid, who, e.status, occ, payload, occ, now, None, t_proj, t_kind, t_title, t_search),
            )
            c.execute(
                'INSERT INTO events(id,task_id,agent,payload,received_at,occurred_at,applied,late,'
                'project,event_type,status,occurred_day,occurred_hour,search_text) '
                'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (eid, tid, who, payload, now, occ, 1, 0, e_proj, e_type, e_status, e_day, e_hour, e_search),
            )
            bump_data_revision(c)
            c.execute('COMMIT')
            return {'accepted': True, 'task_id': tid, 'event_id': eid, 'duplicate': False, 'received_at': now}

        is_late = occ < t['occurred_at']
        if is_late:
            # Late event: preserve raw history, never touch the newer snapshot.
            if e.event_type == 'started':
                record_audit(c, tid, who, eid, e.event_type, 'invalid_transition', f'started on existing task (status={t["status"]})', payload, now)
                c.execute('COMMIT')
                raise HTTPException(409, 'Invalid transition')
            c.execute(
                'INSERT INTO events(id,task_id,agent,payload,received_at,occurred_at,applied,late,'
                'project,event_type,status,occurred_day,occurred_hour,search_text) '
                'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                (eid, tid, who, payload, now, occ, 0, 1, e_proj, e_type, e_status, e_day, e_hour, e_search),
            )
            record_audit(c, tid, who, eid, e.event_type, 'late_event', f'late event not applied; snapshot status={t["status"]} at {t["occurred_at"]}', payload, now)
            bump_data_revision(c)
            c.execute('COMMIT')
            return {'accepted': True, 'task_id': tid, 'event_id': eid, 'duplicate': False, 'received_at': now, 'applied': False, 'late': True}

        if not transition_allowed(t['status'], e.event_type, e.status):
            record_audit(c, tid, who, eid, e.event_type, 'invalid_transition', f'{t["status"]} -> {e.event_type}/{e.status} rejected', payload, now)
            c.execute('COMMIT')
            raise HTTPException(409, 'Invalid transition')
        finished_at = occ if e.event_type == 'finished' else t['finished_at']
        prev_task_payload = json.loads(t['payload'])
        merged_dict = _merge_task_payload(prev_task_payload, d)
        merged_task_payload = json.dumps(merged_dict, sort_keys=True, ensure_ascii=False)
        t_proj, t_kind, t_title, t_search = extract_task_index_fields(merged_dict, who)
        c.execute(
            'UPDATE tasks SET status=?,occurred_at=?,payload=?,updated_at=?,finished_at=?,'
            'project=?,kind=?,title=?,search_text=? WHERE id=?',
            (e.status, occ, merged_task_payload, now, finished_at, t_proj, t_kind, t_title, t_search, tid),
        )
        c.execute(
            'INSERT INTO events(id,task_id,agent,payload,received_at,occurred_at,applied,late,'
            'project,event_type,status,occurred_day,occurred_hour,search_text) '
            'VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (eid, tid, who, payload, now, occ, 1, 0, e_proj, e_type, e_status, e_day, e_hour, e_search),
        )
        bump_data_revision(c)
        c.execute('COMMIT')
        return {'accepted': True, 'task_id': tid, 'event_id': eid, 'duplicate': False, 'received_at': now}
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


def list_events(task_id=None, agent=None, project=None, event_type=None, q=None,
                from_iso=None, to_iso=None, limit=None, offset=0):
    clauses = []
    params = []
    if task_id:
        clauses.append('task_id = ?')
        params.append(task_id)
    if agent:
        clauses.append('agent = ?')
        params.append(agent)
    if project:
        clauses.append('project = ?')
        params.append(project)
    if event_type:
        clauses.append('event_type = ?')
        params.append(event_type)
    if from_iso:
        clauses.append('occurred_at IS NOT NULL AND occurred_at >= ?')
        params.append(from_iso)
    if to_iso:
        clauses.append('occurred_at IS NOT NULL AND occurred_at <= ?')
        params.append(to_iso)
    if q and q.strip():
        clauses.append('INSTR(search_text, ?) > 0')
        params.append(q.strip().casefold())
    sql = 'SELECT agent, received_at, applied, late, payload FROM events'
    if clauses:
        sql += ' WHERE ' + ' AND '.join(clauses)
    sql += ' ORDER BY received_at DESC'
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
    return [serialize_event_row(r) for r in rows]


def delete_events(event_ids, who):
    """Delete multiple work-log events in one transaction and rebuild affected task snapshots."""
    ids = list(dict.fromkeys(str(x) for x in event_ids))
    placeholders = ','.join('?' * len(ids))
    c = connect()
    try:
        c.execute('BEGIN IMMEDIATE')
        rows = c.execute(f'SELECT * FROM events WHERE id IN ({placeholders})', ids).fetchall()
        if not rows:
            c.execute('ROLLBACK')
            raise HTTPException(404, 'Events not found')
        found = {r['id'] for r in rows}
        not_found = [i for i in ids if i not in found]
        task_ids = sorted({r['task_id'] for r in rows})
        now = datetime.now(timezone.utc).isoformat()
        for r in rows:
            c.execute('DELETE FROM events WHERE id=?', (r['id'],))
        removed_tasks = []
        remaining_tasks = []
        remaining_events = 0
        for tid in task_ids:
            exists, _applied, rem = recompute_task_snapshot(c, tid, now)
            remaining_events += rem
            (remaining_tasks if exists else removed_tasks).append(tid)
        for r in rows:
            event_type = r['event_type']
            if not event_type:
                try:
                    event_type = json.loads(r['payload']).get('event_type')
                except (ValueError, TypeError):
                    event_type = None
            record_audit(c, r['task_id'], who, r['id'], event_type, 'event_deleted',
                         f'batch event deletion; remaining_events_total={remaining_events}', r['payload'], now)
        bump_data_revision(c)
        c.execute('COMMIT')
        return {'deleted': True, 'deleted_events': len(rows),
                'deleted_event_ids': [r['id'] for r in rows],
                'task_ids': task_ids, 'removed_tasks': removed_tasks,
                'remaining_tasks': remaining_tasks, 'remaining_events': remaining_events,
                'not_found': not_found}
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


def delete_event(event_id, who):
    """Delete one work-log event and rebuild the task snapshot from remaining applied events."""
    eid = str(event_id)
    c = connect()
    try:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('SELECT * FROM events WHERE id=?', (eid,)).fetchone()
        if not row:
            c.execute('ROLLBACK')
            raise HTTPException(404, 'Event not found')
        tid = row['task_id']
        payload = row['payload']
        event_type = row['event_type']
        if not event_type:
            try:
                event_type = json.loads(payload).get('event_type')
            except (ValueError, TypeError):
                event_type = None
        now = datetime.now(timezone.utc).isoformat()
        c.execute('DELETE FROM events WHERE id=?', (eid,))
        exists, applied_count, remaining = recompute_task_snapshot(c, tid, now)
        record_audit(c, tid, who, eid, event_type, 'event_deleted',
                     f'manual event deletion; task_exists={exists}; remaining_events={remaining}', payload, now)
        bump_data_revision(c)
        c.execute('COMMIT')
        return {'deleted': True, 'event_id': eid, 'task_id': tid,
                'task_exists': exists, 'remaining_events': remaining, 'applied_events': applied_count}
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
