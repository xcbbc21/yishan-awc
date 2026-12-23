#!/usr/bin/env python3
"""Yishan_AWC · 管理员命令行（标准库，无第三方依赖）。

用于审批 Agent 白名单（admin / super_admin）以及超级管理员管理账号。
默认连接本机 http://127.0.0.1:8765（或 ~/.yishan_awc/config.json / YISHAN_AWC_ENDPOINT 推导的地址），
也可用 --endpoint 指定云端地址。

用法示例：
  python3 scripts/admin_cli.py login --username superadmin
  python3 scripts/admin_cli.py pending
  python3 scripts/admin_cli.py approve <agent_id>
  python3 scripts/admin_cli.py agents --status approved
  python3 scripts/admin_cli.py revoke <agent_id>
  python3 scripts/admin_cli.py users list
  python3 scripts/admin_cli.py users create ops --role admin
"""
import argparse
import getpass
import json
import os
import pathlib
import sys
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

DEFAULT_SESSION_FILE = '~/.yishan_awc/admin_session.json'


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def normalize_base(url):
    url = (url or '').strip().rstrip('/')
    for suffix in ('/api/v1/events', '/api/v1'):
        if url.endswith(suffix):
            url = url[:-len(suffix)]
    if '://' not in url:
        url = 'http://' + url
    parts = urlsplit(url)
    return f'{parts.scheme}://{parts.netloc}'


def default_base():
    env = os.environ.get('YISHAN_AWC_ADMIN_ENDPOINT')
    if env:
        return normalize_base(env)
    cfg_path = pathlib.Path(os.environ.get('YISHAN_AWC_CONFIG', '~/.yishan_awc/config.json')).expanduser()
    try:
        cfg = json.loads(cfg_path.read_text(encoding='utf-8'))
        if isinstance(cfg, dict) and cfg.get('endpoint'):
            return normalize_base(cfg['endpoint'])
    except (OSError, ValueError):
        pass
    env_ep = os.environ.get('YISHAN_AWC_ENDPOINT')
    if env_ep:
        return normalize_base(env_ep)
    return 'http://127.0.0.1:8765'


def session_file():
    return pathlib.Path(os.environ.get('YISHAN_AWC_ADMIN_SESSION', DEFAULT_SESSION_FILE)).expanduser()


def load_sessions():
    try:
        data = json.loads(session_file().read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_sessions(data):
    path = session_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(path.parent, 0o700)
    except OSError:
        pass
    tmp = path.with_name(f'.{path.name}.{os.getpid()}.tmp')
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write('\n')
    os.replace(tmp, path)
    os.chmod(path, 0o600)


def api(method, url, token=None, payload=None, timeout=10):
    headers = {'Accept': 'application/json'}
    data = None
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode('utf-8')
        headers['Content-Type'] = 'application/json'
    if token:
        headers['Authorization'] = 'Bearer ' + token
    opener = build_opener(ProxyHandler({}), NoRedirect())
    req = Request(url, data=data, headers=headers, method=method)
    try:
        with opener.open(req, timeout=timeout) as resp:
            raw = resp.read().decode('utf-8', 'replace')
            try:
                body = json.loads(raw)
            except ValueError:
                body = raw
            return resp.status, body
    except HTTPError as err:
        raw = err.read().decode('utf-8', 'replace')
        try:
            body = json.loads(raw)
        except ValueError:
            body = raw
        return err.code, body
    except (OSError, HTTPException, ValueError) as err:
        return None, str(err)


def detail_of(body):
    if isinstance(body, dict):
        return str(body.get('detail') or body.get('error') or body)
    return str(body)[:300]


class Client:
    def __init__(self, base, token):
        self.base = base
        self.token = token

    def call(self, method, path, payload=None):
        return api(method, self.base + path, token=self.token, payload=payload)


def read_secret(args, prompt):
    if getattr(args, 'password', None):
        return args.password
    if getattr(args, 'password_stdin', False):
        return sys.stdin.readline().rstrip('\n')
    if sys.stdin.isatty():
        return getpass.getpass(prompt)
    return None


def current_token(base):
    env = os.environ.get('YISHAN_AWC_ADMIN_TOKEN')
    if env:
        return env.strip()
    sessions = load_sessions()
    entry = sessions.get(base)
    if isinstance(entry, dict):
        return entry.get('token')
    return None


def emit(args, ok, data, text=None):
    if args.json:
        print(json.dumps({'ok': ok, 'data': data}, ensure_ascii=False))
    else:
        if text:
            print(text)
        elif isinstance(data, str):
            print(data)
        else:
            print(json.dumps(data, ensure_ascii=False, indent=2))
    return 0 if ok else 2


def need_auth(args, base):
    token = args.token or current_token(base)
    if not token:
        print('未登录：请先运行 admin_cli.py login（或设置 YISHAN_AWC_ADMIN_TOKEN）', file=sys.stderr)
        return None
    return Client(base, token)


def main(argv=None):
    parser = argparse.ArgumentParser(description='Yishan_AWC · 管理员命令行')
    parser.add_argument('--endpoint', help='服务端地址（默认取 YISHAN_AWC_ADMIN_ENDPOINT / ~/.yishan_awc/config.json / 本机 127.0.0.1:8765）')
    parser.add_argument('--token', help='直接指定会话 Token（默认读登录后保存的会话）')
    parser.add_argument('--json', action='store_true')
    sub = parser.add_subparsers(dest='cmd')

    p = sub.add_parser('login', help='管理员/超级管理员登录')
    p.add_argument('--username', default='admin')
    p.add_argument('--password')
    p.add_argument('--password-stdin', action='store_true')

    sub.add_parser('whoami', help='查看当前登录身份')
    sub.add_parser('pending', help='查看待审批的 Agent 白名单申请')
    p = sub.add_parser('agents', help='查看 Agent 列表')
    p.add_argument('--status', choices=['pending', 'approved', 'rejected', 'revoked'])
    for name in ('approve', 'reject', 'revoke', 'delete-agent'):
        p = sub.add_parser(name, help={'approve': '批准 Agent 加入白名单', 'reject': '拒绝申请',
                                       'revoke': '吊销已批准的 Agent', 'delete-agent': '彻底删除 Agent（仅超级管理员）'}[name])
        p.add_argument('agent_id')

    p = sub.add_parser('users', help='管理员账号管理（仅超级管理员）')
    usub = p.add_subparsers(dest='users_cmd')
    usub.add_parser('list')
    p2 = usub.add_parser('create')
    p2.add_argument('username'); p2.add_argument('--role', choices=['admin', 'super_admin'], default='admin')
    p2.add_argument('--password'); p2.add_argument('--password-stdin', action='store_true')
    p2 = usub.add_parser('set-password')
    p2.add_argument('username'); p2.add_argument('--password'); p2.add_argument('--password-stdin', action='store_true')
    p2 = usub.add_parser('set-role')
    p2.add_argument('username'); p2.add_argument('--role', choices=['admin', 'super_admin'], required=True)
    for name in ('enable', 'disable', 'delete'):
        p2 = usub.add_parser(name); p2.add_argument('username')

    sub.add_parser('revoke-sessions', help='吊销全部会话（仅超级管理员）')
    sub.add_parser('system', help='系统状态（仅超级管理员）')

    args = parser.parse_args(argv)
    base = normalize_base(args.endpoint) if args.endpoint else default_base()

    if args.cmd == 'login':
        password = read_secret(args, f'{args.username} 密码：')
        if password is None:
            return emit(args, False, '缺少密码：使用 --password-stdin 或交互输入')
        status, body = api('POST', base + '/api/v1/auth/login', payload={'username': args.username, 'password': password})
        if status != 200 or not isinstance(body, dict) or not body.get('token'):
            return emit(args, False, detail_of(body), f'登录失败：{detail_of(body)}')
        sessions = load_sessions()
        sessions[base] = {'token': body['token'], 'username': body.get('name', args.username),
                          'role': body.get('role'), 'expires_at': body.get('expires_at')}
        save_sessions(sessions)
        return emit(args, True, body, f"已登录：{body.get('name', args.username)}（角色 {body.get('role')}）→ {base}")

    client = need_auth(args, base)
    if client is None:
        return 2

    if args.cmd == 'whoami':
        status, body = client.call('GET', '/api/v1/auth/me')
        return emit(args, status == 200, body, None if args.json else
                    (f"身份：{body.get('name')} 角色：{body.get('role')} 认证方式：{body.get('auth_type')}" if status == 200 else f'失败：{detail_of(body)}'))

    if args.cmd in ('pending', 'agents'):
        q = '?status=pending' if args.cmd == 'pending' else (f'?status={args.status}' if getattr(args, 'status', None) else '')
        status, body = client.call('GET', '/api/v1/admin/agents' + q)
        if status != 200:
            return emit(args, False, body, f'失败：{detail_of(body)}')
        if args.json:
            return emit(args, True, body)
        if not body:
            print('（无记录）')
            return 0
        for a in body:
            print(f"{a['agent_id']}  {a['status']:<9} {a['agent_name']}  label={a['instance_label'] or '-'}  created={a['created_at']}  by={a['decided_by'] or '-'}")
        return 0

    if args.cmd in ('approve', 'reject', 'revoke'):
        status, body = client.call('POST', f"/api/v1/admin/agents/{args.agent_id}/{args.cmd}")
        return emit(args, status == 200, body, f'{args.cmd} 成功：{args.agent_id} → {body.get("status")}' if status == 200 else f'失败：{detail_of(body)}')

    if args.cmd == 'delete-agent':
        status, body = client.call('DELETE', f'/api/v1/admin/agents/{args.agent_id}')
        return emit(args, status == 200, body, '已删除' if status == 200 else f'失败：{detail_of(body)}')

    if args.cmd == 'users':
        uc = args.users_cmd
        if uc == 'list':
            status, body = client.call('GET', '/api/v1/admin/users')
            if status != 200:
                return emit(args, False, body, f'失败：{detail_of(body)}')
            if args.json:
                return emit(args, True, body)
            for u in body:
                print(f"{u['username']}  role={u['role']}  active={'yes' if u['is_active'] else 'no'}  updated={u['updated_at']}")
            return 0
        if uc == 'create':
            password = read_secret(args, '新用户密码（至少 8 位）：')
            if not password:
                return emit(args, False, '缺少密码')
            status, body = client.call('POST', '/api/v1/admin/users', {'username': args.username, 'password': password, 'role': args.role})
            return emit(args, status == 201, body, f"已创建用户 {args.username}（{args.role}）" if status == 201 else f'失败：{detail_of(body)}')
        if uc == 'set-password':
            password = read_secret(args, '新密码（至少 8 位）：')
            if not password:
                return emit(args, False, '缺少密码')
            status, body = client.call('PATCH', f'/api/v1/admin/users/{args.username}', {'password': password})
            return emit(args, status == 200, body, f'已重置 {args.username} 的密码' if status == 200 else f'失败：{detail_of(body)}')
        if uc == 'set-role':
            status, body = client.call('PATCH', f'/api/v1/admin/users/{args.username}', {'role': args.role})
            return emit(args, status == 200, body, f'已设置 {args.username} 角色为 {args.role}' if status == 200 else f'失败：{detail_of(body)}')
        if uc in ('enable', 'disable'):
            status, body = client.call('PATCH', f'/api/v1/admin/users/{args.username}', {'is_active': uc == 'enable'})
            return emit(args, status == 200, body, f'已{("启用" if uc == "enable" else "停用")} {args.username}' if status == 200 else f'失败：{detail_of(body)}')
        if uc == 'delete':
            status, body = client.call('DELETE', f'/api/v1/admin/users/{args.username}')
            return emit(args, status == 200, body, f'已删除用户 {args.username}' if status == 200 else f'失败：{detail_of(body)}')
        parser.print_help()
        return 2

    if args.cmd == 'revoke-sessions':
        status, body = client.call('POST', '/api/v1/admin/sessions/revoke-all')
        return emit(args, status == 200, body, f"已吊销 {body.get('revoked')} 个会话" if status == 200 else f'失败：{detail_of(body)}')

    if args.cmd == 'system':
        status, body = client.call('GET', '/api/v1/admin/system')
        return emit(args, status == 200, body, None if args.json else
                    (json.dumps(body, ensure_ascii=False, indent=2) if status == 200 else f'失败：{detail_of(body)}'))

    parser.print_help()
    return 2


if __name__ == '__main__':
    sys.exit(main())