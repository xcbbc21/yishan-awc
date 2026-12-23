import threading
import time
from collections import defaultdict

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response

from ... import config, security
from ...schemas import LoginRequest, LoginResponse, LogoutResponse, MeResponse

router = APIRouter()

_lock = threading.Lock()
_failures = defaultdict(list)  # client key -> [monotonic timestamps]


def reset_login_limiter():
    with _lock:
        _failures.clear()


def _client_key(request, username):
    host = request.client.host if request.client else 'unknown'
    return f'{host}|{username}'


def _check_rate(key):
    now = time.monotonic()
    window = config.login_window_seconds()
    with _lock:
        recent = [t for t in _failures[key] if now - t < window]
        if recent:
            _failures[key] = recent
        else:
            _failures.pop(key, None)
        if len(recent) >= config.login_max_attempts():
            retry_after = max(1, int(window - (now - recent[0])) + 1)
            raise HTTPException(429, 'Too many login attempts', headers={'Retry-After': str(retry_after)})


def _record_failure(key):
    with _lock:
        _failures[key].append(time.monotonic())


def _clear_failures(key):
    with _lock:
        _failures.pop(key, None)


@router.post('/auth/login', response_model=LoginResponse)
def login(req: LoginRequest, request: Request):
    username = (req.username or 'admin').strip()
    key = _client_key(request, username)
    _check_rate(key)
    info = security.verify_login(username, req.password)
    if not info:
        _record_failure(key)
        raise HTTPException(401, 'Invalid credentials')
    _clear_failures(key)
    token, expires_at = security.create_session(info['username'])
    return {'token': token, 'expires_at': expires_at, 'role': info['role'], 'name': info['username']}


@router.post('/auth/logout', response_model=LogoutResponse)
def logout(authorization: str = Header(default='')):
    security.revoke_token(security.bearer_token(authorization))
    return {'ok': True}


@router.get('/auth/me', response_model=MeResponse)
def me(who: security.Principal = Depends(security.identity)):
    role = who.role
    if role == 'local':
        # 本地免认证模式：拥有管理权限
        role = 'admin'
    return {
        'username': who.name,
        'name': who.name,
        'role': role,
        'auth_type': who.auth_type,
        'expires_at': who.expires_at,
        'agent_id': who.agent_id,
    }
