"""Agent 白名单准入：注册申请 + 管理员审批 + 吊销。

云端部署下，Agent 首次接入时提交自身身份与密钥摘要（sha256），状态为 pending；
只有管理员/超级管理员批准（approved）后才可通过 /api/v1/events 上报。
"""
import threading
import time
import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Header, HTTPException, Request

from ... import config, security
from ...db import connect
from ...schemas import (
    AgentEnrollRequest,
    AgentEnrollResponse,
    AgentListItem,
    AgentStatusResponse,
)
from ...services.audit import record_audit

router = APIRouter()

_lock = threading.Lock()
_enroll_attempts = defaultdict(list)


def reset_enroll_limiter():
    with _lock:
        _enroll_attempts.clear()


def _now():
    return datetime.now(timezone.utc).isoformat()


def _check_enroll_rate(request: Request):
    host = request.client.host if request.client else 'unknown'
    now = time.monotonic()
    window = config.enroll_window_seconds()
    with _lock:
        recent = [t for t in _enroll_attempts[host] if now - t < window]
        if len(recent) >= config.enroll_max_attempts():
            raise HTTPException(429, 'Too many enrollment attempts')
        recent.append(now)
        _enroll_attempts[host] = recent


def _agent_item(row) -> dict:
    return {
        'agent_id': row['agent_id'],
        'agent_name': row['agent_name'],
        'instance_label': row['instance_label'],
        'status': row['status'],
        'note': row['note'],
        'created_at': row['created_at'],
        'decided_by': row['decided_by'],
        'decided_at': row['decided_at'],
        'last_seen_at': row['last_seen_at'],
    }


@router.post('/agents/enroll', response_model=AgentEnrollResponse)
def enroll(req: AgentEnrollRequest, request: Request):
    """Agent 申请加入白名单（公开接口，只能创建 pending 记录）。"""
    _check_enroll_rate(request)
    name = req.agent_name.strip()
    if not name:
        raise HTTPException(422, 'agent_name is required')
    agent_id = str(uuid.uuid4())
    now = _now()
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        c.execute(
            "INSERT INTO agents(agent_id, agent_name, instance_label, secret_hash, status, note, created_at) "
            "VALUES(?,?,?,?, 'pending', ?, ?)",
            (agent_id, name, req.instance_label.strip(), req.secret_hash, req.note.strip(), now),
        )
        record_audit(c, None, name, None, 'agent_enroll', 'agent_enrolled',
                     f'agent_id={agent_id} label={req.instance_label.strip()}', None, now)
        c.execute('COMMIT')
    return {'agent_id': agent_id, 'status': 'pending', 'created_at': now}


@router.get('/agents/enroll/{agent_id}', response_model=AgentStatusResponse)
def enroll_status(agent_id: str, authorization: str = Header(default='')):
    """Agent 用自己的密钥查询审批状态（pending/approved/rejected/revoked 均可查）。"""
    token = security.bearer_token(authorization)
    rec = security.agent_enrollment_by_secret(token)
    if not rec or rec['agent_id'] != agent_id:
        raise HTTPException(401, 'Invalid enrollment credentials')
    return {
        'agent_id': rec['agent_id'],
        'agent_name': rec['agent_name'],
        'instance_label': rec['instance_label'],
        'status': rec['status'],
        'created_at': rec['created_at'],
        'decided_by': rec['decided_by'],
        'decided_at': rec['decided_at'],
        'last_seen_at': rec['last_seen_at'],
    }


@router.get('/agents/me', response_model=AgentStatusResponse)
def agent_me(who: security.Principal = Depends(security.require_agent)):
    """已通过鉴权的 Agent 查看自己的身份与准入状态（静态 Token 也会返回 approved）。"""
    if who.agent_id:
        with connect() as c:
            row = c.execute('SELECT * FROM agents WHERE agent_id=?', (who.agent_id,)).fetchone()
        if row:
            return {
                'agent_id': row['agent_id'],
                'agent_name': row['agent_name'],
                'instance_label': row['instance_label'],
                'status': row['status'],
                'created_at': row['created_at'],
                'decided_by': row['decided_by'],
                'decided_at': row['decided_at'],
                'last_seen_at': row['last_seen_at'],
            }
    return {
        'agent_id': '',
        'agent_name': who.name,
        'instance_label': 'static-token',
        'status': 'approved',
        'created_at': '',
        'decided_by': 'keys.json',
        'decided_at': None,
        'last_seen_at': None,
    }


@router.get('/admin/agents', response_model=list[AgentListItem])
def list_agents(status: Literal['pending', 'approved', 'rejected', 'revoked'] | None = None,
                who: security.Principal = Depends(security.require_admin)):
    with connect() as c:
        if status:
            rows = c.execute('SELECT * FROM agents WHERE status=? ORDER BY created_at DESC', (status,)).fetchall()
        else:
            rows = c.execute('SELECT * FROM agents ORDER BY created_at DESC').fetchall()
    return [_agent_item(r) for r in rows]


def _set_status(agent_id, expected, new_status, who, code):
    now = _now()
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('SELECT * FROM agents WHERE agent_id=?', (agent_id,)).fetchone()
        if not row:
            c.execute('ROLLBACK')
            raise HTTPException(404, 'Agent not found')
        if row['status'] not in expected:
            c.execute('ROLLBACK')
            raise HTTPException(409, f"Agent status is {row['status']}")
        c.execute('UPDATE agents SET status=?, decided_by=?, decided_at=? WHERE agent_id=?',
                  (new_status, who.name, now, agent_id))
        record_audit(c, None, who.name, None, 'agent_admin_action', code,
                     f"{row['status']} -> {new_status}", None, now)
        row = c.execute('SELECT * FROM agents WHERE agent_id=?', (agent_id,)).fetchone()
        c.execute('COMMIT')
    return _agent_item(row)


@router.post('/admin/agents/{agent_id}/approve', response_model=AgentListItem)
def approve_agent(agent_id: str, who: security.Principal = Depends(security.require_admin)):
    return _set_status(agent_id, ('pending',), 'approved', who, 'agent_approved')


@router.post('/admin/agents/{agent_id}/reject', response_model=AgentListItem)
def reject_agent(agent_id: str, who: security.Principal = Depends(security.require_admin)):
    return _set_status(agent_id, ('pending',), 'rejected', who, 'agent_rejected')


@router.post('/admin/agents/{agent_id}/revoke', response_model=AgentListItem)
def revoke_agent(agent_id: str, who: security.Principal = Depends(security.require_admin)):
    return _set_status(agent_id, ('approved',), 'revoked', who, 'agent_revoked')


@router.delete('/admin/agents/{agent_id}')
def delete_agent(agent_id: str, who: security.Principal = Depends(security.require_super_admin)):
    now = _now()
    with connect() as c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('SELECT * FROM agents WHERE agent_id=?', (agent_id,)).fetchone()
        if not row:
            c.execute('ROLLBACK')
            raise HTTPException(404, 'Agent not found')
        c.execute('DELETE FROM agents WHERE agent_id=?', (agent_id,))
        record_audit(c, None, who.name, None, 'agent_admin_action', 'agent_deleted',
                     f"agent_id={agent_id} name={row['agent_name']} status={row['status']}", None, now)
        c.execute('COMMIT')
    return {'ok': True, 'agent_id': agent_id}