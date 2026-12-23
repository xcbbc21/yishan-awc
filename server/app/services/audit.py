from ..db import connect


def record_audit(c, task_id, agent, event_id, event_type, code, detail, payload, now):
    c.execute(
        'INSERT INTO audit_log(task_id,agent,event_id,event_type,code,detail,payload,received_at) VALUES(?,?,?,?,?,?,?,?)',
        (task_id, agent, event_id, event_type, code, detail, payload, now),
    )


def list_audit(limit=200):
    with connect() as c:
        return [dict(r) for r in c.execute('SELECT * FROM audit_log ORDER BY id DESC LIMIT ?', (limit,))]