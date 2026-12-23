"""超级管理员接口：管理员账号管理、会话吊销、系统状态。"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException

from ... import config, security
from ...db import connect
from ...migrations import latest_schema_version
from ...schemas import AdminUserCreate, AdminUserItem, AdminUserPatch, SystemStatus
from ...services.audit import record_audit

router = APIRouter()

ACTIVE_ROLES = ('super_admin', 'admin')


def _now():
    return datetime.now(timezone.utc).isoformat()


def _user_item(row) -> dict:
    return {
        'username': row['username'],
        'role': row['role'],
        'is_active': bool(row['is_active']),
        'created_at': row['created_at'],
        'updated_at': row['updated_at'],
    }


def _active_super_admins(c):
    return c.execute("SELECT COUNT(*) FROM users WHERE role='super_admin' AND is_active=1").fetchone()[0]


@router.get('/admin/users', response_model=list[AdminUserItem])
def list_users(who: security.Principal = Depends(security.require_super_admin)):
    with connect() as c:
        rows = c.execute('SELECT * FROM users ORDER BY created_at ASC').fetchall()
    return [_user_item(r) for r in rows]


@router.post('/admin/users', response_model=AdminUserItem, status_code=201)
def create_user(req: AdminUserCreate, who: security.Principal = Depends(security.require_super_admin)):
    username = req.username.strip()
    if not username or any(ch.isspace() for ch in username):
        raise HTTPException(422, 'Invalid username')
    now = _now()
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        if c.execute('SELECT 1 FROM users WHERE username=?', (username,)).fetchone():
            c.execute('ROLLBACK')
            raise HTTPException(409, 'Username already exists')
        c.execute(
            'INSERT INTO users(username, password_hash, role, is_active, created_at, updated_at) VALUES(?,?,?,1,?,?)',
            (username, security.hash_password(req.password), req.role, now, now),
        )
        record_audit(c, None, who.name, None, 'admin_action', 'admin_user_created',
                     f'username={username} role={req.role}', None, now)
        row = c.execute('SELECT * FROM users WHERE username=?', (username,)).fetchone()
        c.execute('COMMIT')
    return _user_item(row)


@router.patch('/admin/users/{username}', response_model=AdminUserItem)
def patch_user(username: str, req: AdminUserPatch, who: security.Principal = Depends(security.require_super_admin)):
    if req.role is None and req.is_active is None and req.password is None:
        raise HTTPException(422, 'Nothing to update')
    now = _now()
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('SELECT * FROM users WHERE username=?', (username,)).fetchone()
        if not row:
            c.execute('ROLLBACK')
            raise HTTPException(404, 'User not found')
        new_role = req.role if req.role is not None else row['role']
        new_active = int(bool(req.is_active)) if req.is_active is not None else int(row['is_active'])
        losing_super = row['role'] == 'super_admin' and row['is_active'] and (new_role != 'super_admin' or not new_active)
        if losing_super and _active_super_admins(c) <= 1:
            c.execute('ROLLBACK')
            raise HTTPException(409, 'At least one active super_admin is required')
        fields, params, changes = [], [], []
        if req.role is not None and req.role != row['role']:
            fields.append('role=?'); params.append(req.role); changes.append(f"role:{row['role']}->{req.role}")
        if req.is_active is not None and int(bool(req.is_active)) != int(row['is_active']):
            fields.append('is_active=?'); params.append(new_active); changes.append(f"active:{int(row['is_active'])}->{new_active}")
        if req.password is not None:
            fields.append('password_hash=?'); params.append(security.hash_password(req.password)); changes.append('password_changed')
        fields.append('updated_at=?'); params.append(now)
        params.append(username)
        c.execute(f"UPDATE users SET {', '.join(fields)} WHERE username=?", params)
        if not new_active or req.password is not None:
            # 停用或改密后强制下线该用户全部会话
            c.execute('DELETE FROM sessions WHERE username=?', (username,))
        record_audit(c, None, who.name, None, 'admin_action', 'admin_user_updated',
                     f'username={username} ' + ','.join(changes), None, now)
        row = c.execute('SELECT * FROM users WHERE username=?', (username,)).fetchone()
        c.execute('COMMIT')
    return _user_item(row)


@router.delete('/admin/users/{username}')
def delete_user(username: str, who: security.Principal = Depends(security.require_super_admin)):
    if username == who.name:
        raise HTTPException(409, 'Cannot delete yourself')
    now = _now()
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('SELECT * FROM users WHERE username=?', (username,)).fetchone()
        if not row:
            c.execute('ROLLBACK')
            raise HTTPException(404, 'User not found')
        if row['role'] == 'super_admin' and row['is_active'] and _active_super_admins(c) <= 1:
            c.execute('ROLLBACK')
            raise HTTPException(409, 'At least one active super_admin is required')
        c.execute('DELETE FROM sessions WHERE username=?', (username,))
        c.execute('DELETE FROM users WHERE username=?', (username,))
        record_audit(c, None, who.name, None, 'admin_action', 'admin_user_deleted',
                     f'username={username}', None, now)
        c.execute('COMMIT')
    return {'ok': True, 'username': username}


@router.post('/admin/sessions/revoke-all')
def revoke_all_sessions(authorization: str = '', who: security.Principal = Depends(security.require_super_admin)):
    now = _now()
    current = security.hash_token(security.bearer_token(authorization)) if authorization else ''
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        if current:
            cur = c.execute('DELETE FROM sessions WHERE token_hash<>?', (current,))
        else:
            cur = c.execute('DELETE FROM sessions')
        record_audit(c, None, who.name, None, 'admin_action', 'sessions_revoked',
                     f'revoked={cur.rowcount}', None, now)
        c.execute('COMMIT')
    return {'ok': True, 'revoked': cur.rowcount}


@router.get('/admin/system', response_model=SystemStatus)
def system_status(who: security.Principal = Depends(security.require_super_admin)):
    with connect() as c:
        users = c.execute('SELECT COUNT(*) FROM users').fetchone()[0]
        tasks = c.execute('SELECT COUNT(*) FROM tasks').fetchone()[0]
        events = c.execute('SELECT COUNT(*) FROM events').fetchone()[0]
        agents = {r['status']: r['n'] for r in c.execute('SELECT status, COUNT(*) AS n FROM agents GROUP BY status')}
    return {
        'version': config.APP_VERSION,
        'schema_version': latest_schema_version(),
        'auth_required': config.auth_required(),
        'users': users,
        'agents': agents,
        'tasks': tasks,
        'events': events,
    }