import hashlib
import hmac
import json
import os
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from fastapi import Depends, Header, HTTPException

from . import config
from .config import auth_required
from .db import connect

PBKDF2_ITERATIONS = 200_000
LAST_SEEN_THROTTLE_SECONDS = 60


@dataclass(frozen=True)
class Principal:
    """请求认证后的身份主体。"""
    name: str
    role: str          # super_admin | admin | agent | local
    auth_type: str     # session | static | agent | local
    agent_id: str | None = None
    expires_at: str | None = None


def _now():
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.astimezone(timezone.utc).isoformat()


def hash_password(password, iterations=PBKDF2_ITERATIONS):
    """生成 pbkdf2_sha256$迭代次数$盐$哈希 格式的不可逆密码摘要。"""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, iterations)
    return f'pbkdf2_sha256${iterations}${salt.hex()}${digest.hex()}'


def verify_password(password, encoded):
    try:
        algo, iter_s, salt_hex, hash_hex = str(encoded).split('$')
        if algo != 'pbkdf2_sha256':
            return False
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
        digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, int(iter_s))
        return hmac.compare_digest(digest, expected)
    except (ValueError, TypeError):
        return False


def hash_token(token):
    return hashlib.sha256(token.encode('utf-8')).hexdigest()


def _create_user(c, username, password_hash, role):
    now = _iso(_now())
    c.execute(
        "INSERT INTO users(username, password_hash, role, is_active, created_at, updated_at) VALUES(?,?,?,1,?,?)",
        (username, password_hash, role, now, now),
    )


def ensure_bootstrap_users():
    """启动时按环境变量初始化超级管理员与普通管理员。

    - YISHAN_AWC_SUPERADMIN_USERNAME / YISHAN_AWC_SUPERADMIN_PASSWORD(_HASH) → role=super_admin
    - YISHAN_AWC_ADMIN_PASSWORD(_HASH) → admin 用户（role=admin），仅当该用户名不存在时创建
    已存在的用户不会被环境变量覆盖。
    """
    with connect() as c:
        existing = {r['username'] for r in c.execute('SELECT username FROM users')}
        sa_user = config.superadmin_username()
        sa_hash = config.superadmin_password_hash().strip()
        sa_pw = config.superadmin_password()
        if sa_user not in existing and (sa_hash or sa_pw):
            if not sa_hash:
                if len(sa_pw) < 8:
                    raise RuntimeError('YISHAN_AWC_SUPERADMIN_PASSWORD 至少需要 8 位')
                sa_hash = hash_password(sa_pw)
            _create_user(c, sa_user, sa_hash, 'super_admin')
            existing.add(sa_user)
        if 'admin' not in existing:
            ad_hash = config.admin_password_hash().strip()
            ad_pw = config.admin_password()
            if ad_hash or ad_pw:
                if not ad_hash:
                    if len(ad_pw) < 8:
                        raise RuntimeError('YISHAN_AWC_ADMIN_PASSWORD 至少需要 8 位')
                    ad_hash = hash_password(ad_pw)
                _create_user(c, 'admin', ad_hash, 'admin')


def verify_login(username, password):
    """校验用户名密码；成功返回 {'username', 'role'}，失败返回 None。"""
    with connect() as c:
        row = c.execute(
            'SELECT username, password_hash, role, is_active FROM users WHERE username=?', (username,)
        ).fetchone()
    if not row or not row['is_active']:
        # 即使未命中/已停用也做等迭代次数的哈希计算，避免通过响应时间枚举用户名。
        hash_password(password, iterations=PBKDF2_ITERATIONS)
        return None
    if not verify_password(password, row['password_hash']):
        return None
    return {'username': row['username'], 'role': row['role']}


def create_session(username, ttl_days=None):
    days = ttl_days if ttl_days is not None else config.session_ttl_days()
    token = secrets.token_urlsafe(32)
    now = _now()
    expires = now + timedelta(days=days)
    with connect() as c:
        c.execute('DELETE FROM sessions WHERE expires_at <= ?', (_iso(now),))
        c.execute(
            'INSERT INTO sessions(token_hash, username, created_at, expires_at) VALUES(?,?,?,?)',
            (hash_token(token), username, _iso(now), _iso(expires)),
        )
    return token, _iso(expires)


def _should_touch_last_seen(last_seen_iso, now_dt):
    if not last_seen_iso:
        return True
    try:
        prev = datetime.fromisoformat(str(last_seen_iso))
        if prev.tzinfo is None:
            prev = prev.replace(tzinfo=timezone.utc)
        return (now_dt - prev).total_seconds() >= LAST_SEEN_THROTTLE_SECONDS
    except (ValueError, TypeError):
        return True


def client_ip(request) -> str:
    """提取客户端真实 IP：在可信反向代理环境下优先读取 X-Real-IP / X-Forwarded-For。"""
    if config.trust_proxy_headers() and request is not None:
        real_ip = (request.headers.get('x-real-ip') or '').strip()
        if real_ip:
            return real_ip
        forwarded = (request.headers.get('x-forwarded-for') or '').strip()
        if forwarded:
            first = forwarded.split(',')[0].strip()
            if first:
                return first
    return request.client.host if (request is not None and request.client) else 'unknown'


def session_info(token):
    if not token:
        return None
    now_dt = _now()
    now_iso = _iso(now_dt)
    with connect() as c:
        row = c.execute(
            'SELECT s.username AS username, s.expires_at AS expires_at, s.last_seen_at AS last_seen_at, '
            'u.role AS role, u.is_active AS is_active '
            'FROM sessions s JOIN users u ON u.username = s.username '
            'WHERE s.token_hash=? AND s.expires_at > ?',
            (hash_token(token), now_iso),
        ).fetchone()
        if not row or not row['is_active']:
            return None
        if _should_touch_last_seen(row['last_seen_at'], now_dt):
            c.execute('UPDATE sessions SET last_seen_at=? WHERE token_hash=?', (now_iso, hash_token(token)))
    return dict(row)


def revoke_token(token):
    if not token:
        return False
    with connect() as c:
        cur = c.execute('DELETE FROM sessions WHERE token_hash=?', (hash_token(token),))
    return cur.rowcount > 0


def bearer_token(authorization):
    if authorization and authorization.startswith('Bearer '):
        return authorization[len('Bearer '):].strip()
    return ''


_static_keys_raw: str | None = None
_static_keys_parsed: dict[str, str] = {}


def _static_principal(token):
    global _static_keys_raw, _static_keys_parsed
    raw = os.environ.get('YISHAN_AWC_KEYS', '{}')
    if raw != _static_keys_raw:
        try:
            parsed = json.loads(raw)
            _static_keys_parsed = parsed if isinstance(parsed, dict) else {}
        except ValueError:
            _static_keys_parsed = {}
        _static_keys_raw = raw
    for name, key in _static_keys_parsed.items():
        if key and secrets.compare_digest(token, key):
            if name == 'admin':
                # 静态 admin 密钥作为超级管理员应急身份
                return Principal(name='admin', role='super_admin', auth_type='static')
            return Principal(name=name, role='agent', auth_type='static')
    return None


def _session_principal_on(c, digest, now_dt, now_iso):
    row = c.execute(
        'SELECT s.username AS username, s.expires_at AS expires_at, s.last_seen_at AS last_seen_at, '
        'u.role AS role, u.is_active AS is_active '
        'FROM sessions s JOIN users u ON u.username = s.username '
        'WHERE s.token_hash=? AND s.expires_at > ?',
        (digest, now_iso),
    ).fetchone()
    if not row or not row['is_active']:
        return None
    if _should_touch_last_seen(row['last_seen_at'], now_dt):
        c.execute('UPDATE sessions SET last_seen_at=? WHERE token_hash=?', (now_iso, digest))
    return Principal(name=row['username'], role=row['role'], auth_type='session', expires_at=row['expires_at'])


def _agent_principal_on(c, digest, now_dt):
    row = c.execute('SELECT * FROM agents WHERE secret_hash=?', (digest,)).fetchone()
    if not row:
        return None
    status = row['status']
    if status != 'approved':
        if status == 'pending':
            raise HTTPException(403, 'Agent pending approval')
        raise HTTPException(403, 'Agent not in allowlist')
    if _should_touch_last_seen(row['last_seen_at'], now_dt):
        c.execute('UPDATE agents SET last_seen_at=? WHERE agent_id=?', (_iso(now_dt), row['agent_id']))
    return Principal(name=row['agent_name'], role='agent', auth_type='agent', agent_id=row['agent_id'])


def _agent_principal(token):
    """按 sha256(token) 查询 agents 白名单。"""
    digest = hash_token(token)
    now_dt = _now()
    with connect() as c:
        return _agent_principal_on(c, digest, now_dt)


def agent_enrollment_by_secret(token):
    """注册状态查询：按密钥查 agents 记录（任何状态都可查自己的状态）。"""
    if not token:
        return None
    digest = hash_token(token)
    with connect() as c:
        row = c.execute('SELECT * FROM agents WHERE secret_hash=?', (digest,)).fetchone()
    return dict(row) if row else None


def identity(authorization: str = Header(default='')) -> Principal:
    token = bearer_token(authorization)
    if token:
        principal = _static_principal(token)
        if principal:
            return principal
        digest = hash_token(token)
        now_dt = _now()
        now_iso = _iso(now_dt)
        # 在同一次 SQLite 连接内先校验管理员会话、再校验 Agent 白名单，避免单请求双连库
        with connect() as c:
            principal = _session_principal_on(c, digest, now_dt, now_iso)
            if principal:
                return principal
            principal = _agent_principal_on(c, digest, now_dt)
            if principal:
                return principal
    if not auth_required():
        return Principal(name='local', role='local', auth_type='local')
    raise HTTPException(401, 'Invalid credentials')


def require_admin(who: Principal = Depends(identity)) -> Principal:
    if who.role not in ('super_admin', 'admin', 'local'):
        raise HTTPException(403, 'Admin required')
    return who


def require_super_admin(who: Principal = Depends(identity)) -> Principal:
    if who.role not in ('super_admin', 'local'):
        raise HTTPException(403, 'Super admin required')
    return who


def require_agent(who: Principal = Depends(identity)) -> Principal:
    if who.role != 'agent':
        raise HTTPException(403, 'Agent required')
    return who
