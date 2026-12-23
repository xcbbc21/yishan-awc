#!/usr/bin/env python3
"""Yishan_AWC · Agent 上报 CLI（标准库，无第三方依赖）。

入口事件：started / progress / blocked / finished。
能力：回执核对、本机脱敏 outbox、幂等重放、有限退避；读取 ~/.yishan_awc/config.json
统一配置（本地免认证 / 云端白名单 Agent 密钥 / 静态 Token），支持 `verify` 自检与
`show-config` 查看脱敏配置，环境变量与 keys.json 用法保持可用。

不读取/输出密钥值；仅通过环境变量、配置文件与凭据文件获取凭据。
"""
import argparse
import json
try:
    import fcntl
except ImportError:
    fcntl = None
try:
    import msvcrt
except ImportError:
    msvcrt = None
import os
import pathlib
import socket
import sys
import time
import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

DEFAULT_ENDPOINT = 'http://127.0.0.1:8765/api/v1/events'
DEFAULT_KEY_FILE = str(pathlib.Path(__file__).resolve().parent / 'keys.json')
DEFAULT_OUTBOX_DIR = '~/.yishan_awc/outbox'
DEFAULT_CONFIG_FILE = '~/.yishan_awc/config.json'
DEFAULT_CREDENTIALS_FILE = '~/.yishan_awc/credentials.json'
LOOPBACK_HOSTS = {'127.0.0.1', 'localhost', '::1'}
# 有限退避：5s, 30s, 2min, 10min, 30min, 1h 封顶
BACKOFF_SECONDS = [5, 30, 120, 600, 1800, 3600]
STALE_INFLIGHT_SECONDS = 60
TIMEOUT_SECONDS = 5


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def utcnow():
    return datetime.now(timezone.utc)


def iso(dt):
    return dt.astimezone(timezone.utc).isoformat()


def parse_iso(text):
    try:
        dt = datetime.fromisoformat(str(text))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except (ValueError, TypeError):
        return None


def backoff_seconds(attempts):
    idx = max(0, min(int(attempts) - 1, len(BACKOFF_SECONDS) - 1))
    return BACKOFF_SECONDS[idx]


def allowed_https_hosts():
    raw = os.environ.get('YISHAN_AWC_ALLOWED_HOSTS', '')
    return {h.strip().lower() for h in raw.split(',') if h.strip()}


def validate_endpoint(endpoint, configured_host=None, insecure_http=False):
    parts = urlsplit(endpoint)
    host = (parts.hostname or '').lower()
    if parts.username or parts.password:
        raise ValueError('endpoint must not contain credentials')
    if parts.scheme not in ('http', 'https') or not host:
        raise ValueError('endpoint must be http(s) with a host')
    if host not in LOOPBACK_HOSTS:
        configured = (configured_host or '').lower()
        if parts.scheme == 'https':
            if host not in allowed_https_hosts() and host != configured:
                raise ValueError('only loopback endpoint is allowed unless the https host is allowlisted (YISHAN_AWC_ALLOWED_HOSTS or onboard config)')
        elif parts.scheme == 'http':
            # 非回环 http 仅允许由引导脚本显式写入配置（insecure_http=true）后使用
            if not (insecure_http and host == configured):
                raise ValueError('only https endpoints are allowed for non-loopback hosts (run scripts/onboard.py or set YISHAN_AWC_ALLOWED_HOSTS)')
    if not parts.path:
        raise ValueError('endpoint path is required')
    return endpoint


def config_path():
    return pathlib.Path(os.environ.get('YISHAN_AWC_CONFIG', DEFAULT_CONFIG_FILE)).expanduser()


def credentials_path(cfg_path=None):
    if os.environ.get('YISHAN_AWC_CREDENTIALS_FILE'):
        return pathlib.Path(os.environ['YISHAN_AWC_CREDENTIALS_FILE']).expanduser()
    if cfg_path is not None:
        return pathlib.Path(cfg_path).expanduser().with_name('credentials.json')
    return config_path().with_name('credentials.json')


def load_client_config():
    data = None
    try:
        data = json.loads(config_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def load_credentials(profile='default', cfg_path=None):
    try:
        data = json.loads(credentials_path(cfg_path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    profiles = data.get('profiles') if isinstance(data.get('profiles'), dict) else {}
    prof = profiles.get(profile) or profiles.get('default') or {}
    return prof if isinstance(prof, dict) else {}


def active_profile():
    return os.environ.get('YISHAN_AWC_PROFILE') or 'default'


def resolve_config():
    """解析端点、outbox、Agent 与统一配置。优先级：环境变量 > ~/.yishan_awc/config.json > 内置默认值。"""
    cfg = load_client_config()
    cfg_path = config_path() if cfg is not None else None
    if 'YISHAN_AWC_ENDPOINT' in os.environ:
        endpoint = validate_endpoint(os.environ['YISHAN_AWC_ENDPOINT'])
    elif cfg and cfg.get('endpoint'):
        endpoint = validate_endpoint(cfg['endpoint'], configured_host=cfg.get('host'),
                                     insecure_http=bool(cfg.get('insecure_http')))
    else:
        endpoint = validate_endpoint(DEFAULT_ENDPOINT)
    raw_outbox = os.environ.get('YISHAN_AWC_OUTBOX_DIR') or (cfg or {}).get('outbox_dir') or DEFAULT_OUTBOX_DIR
    outbox_dir = pathlib.Path(raw_outbox).expanduser()
    agent = os.environ.get('YISHAN_AWC_AGENT') or (cfg or {}).get('agent') or 'Codex'
    return endpoint, outbox_dir, agent, cfg, cfg_path


def resolve_auth(agent, cfg=None, cfg_path=None):
    """返回 (token_or_None, auth_type)。"""
    env_key_file = os.environ.get('YISHAN_AWC_KEYS_FILE')
    if env_key_file:
        return read_token(pathlib.Path(env_key_file).expanduser(), agent), 'static'
    cfg_auth = (cfg or {}).get('auth') if isinstance((cfg or {}).get('auth'), dict) else {}
    auth_type = cfg_auth.get('type')
    if cfg is not None:
        cred = load_credentials(active_profile(), cfg_path)
        secret = cred.get('secret')
        if auth_type in ('agent', 'token'):
            if not secret:
                raise ValueError('credentials missing; run scripts/onboard.py or --verify')
            return secret, auth_type
        if auth_type == 'none':
            return None, 'none'
    key_file = pathlib.Path(DEFAULT_KEY_FILE).expanduser()
    if not key_file.exists():
        sibling = pathlib.Path(__file__).resolve().parent / 'keys.json'
        if sibling.exists():
            key_file = sibling
    if not key_file.exists():
        raise FileNotFoundError('keys file not found')
    return read_token(key_file, agent), 'static'


def read_token(key_file, agent):
    data = json.loads(pathlib.Path(key_file).read_text(encoding='utf-8'))
    token = data[agent]
    if not isinstance(token, str) or not token:
        raise ValueError('empty token')
    return token


def send_report(payload, token, endpoint, opener, auth_headers=None):
    """返回 dict: {'outcome': 'accepted'|'rejected'|'uncertain', 'receipt':..., 'error':..., 'http_status':...}"""
    expected_task = str(payload['task_id'])
    expected_event = str(payload['event_id'])
    headers = {'Content-Type': 'application/json'}
    if auth_headers:
        headers.update(auth_headers)
    elif token:
        headers['Authorization'] = 'Bearer ' + token
    request = Request(
        endpoint,
        data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
        headers=headers,
        method='POST',
    )
    try:
        response = opener.open(request, timeout=TIMEOUT_SECONDS)
    except HTTPError as error:
        response = error
    except (OSError, HTTPException, ValueError):
        return {'outcome': 'uncertain', 'error': 'network error or timeout'}
    try:
        with response:
            status = response.status
            try:
                body = json.loads(response.read().decode('utf-8'))
            except (OSError, HTTPException, ValueError, UnicodeDecodeError):
                body = None
            if 200 <= status < 300:
                if isinstance(body, dict) and body.get('accepted') is True:
                    if str(body.get('task_id')) != expected_task or str(body.get('event_id')) != expected_event:
                        return {'outcome': 'uncertain', 'http_status': status, 'error': 'report outcome uncertain; receipt UUID mismatch'}
                    receipt = {'task_id': expected_task, 'event_id': expected_event, 'accepted': True}
                    if 'duplicate' in body:
                        receipt['duplicate'] = bool(body['duplicate'])
                    if 'received_at' in body:
                        receipt['received_at'] = body['received_at']
                    return {'outcome': 'accepted', 'receipt': receipt, 'http_status': status}
                if isinstance(body, dict) and body.get('accepted') is False:
                    return {'outcome': 'rejected', 'http_status': status, 'error': 'report rejected'}
                return {'outcome': 'uncertain', 'http_status': status, 'error': 'invalid response body'}
            if 400 <= status < 500:
                # 4xx 是服务端明确拒绝（401/403/409/422 等），不自动重放。
                detail = ''
                if isinstance(body, dict):
                    detail = str(body.get('detail') or body.get('error') or '')
                return {'outcome': 'rejected', 'http_status': status, 'error': 'report rejected' + ((': ' + detail) if detail else '')}
            return {'outcome': 'uncertain', 'http_status': status, 'error': f'unexpected HTTP status {status}'}
    except (OSError, HTTPException, ValueError, RecursionError):
        return {'outcome': 'uncertain', 'error': 'error reading response'}


class Outbox:
    def __init__(self, root):
        self.root = pathlib.Path(root).expanduser()
        self.rejected_dir = self.root / 'rejected'
        self.lock_path = self.root / '.lock'
        self._ensure_dirs()

    def _ensure_dirs(self):
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        try:
            os.chmod(self.root, 0o700)
        except OSError:
            pass
        self.rejected_dir.mkdir(parents=True, exist_ok=True, mode=0o700)

    @contextmanager
    def locked(self):
        fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            if fcntl is not None:
                fcntl.flock(fd, fcntl.LOCK_EX)
            elif msvcrt is not None:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_LOCK, 1)
            yield
        finally:
            try:
                if fcntl is not None:
                    fcntl.flock(fd, fcntl.LOCK_UN)
                elif msvcrt is not None:
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            finally:
                os.close(fd)

    def item_path(self, event_id):
        return self.root / f'{event_id}.json'

    def atomic_write(self, path, data):
        tmp = path.with_name(f'.{path.name}.{os.getpid()}.{uuid.uuid4().hex}.tmp')
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, sort_keys=True, indent=1)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
        finally:
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass
        try:
            dfd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(dfd)
            finally:
                os.close(dfd)
        except OSError:
            pass

    def read_item(self, path):
        try:
            return json.loads(path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            return None

    def queue_new(self, payload, agent, endpoint):
        """发送前落盘，返回 item path。相同 event_id 已存在时校验内容一致后复用。"""
        event_id = str(payload['event_id'])
        path = self.item_path(event_id)
        now = utcnow()
        item = {
            'schema_version': 1,
            'task_id': str(payload['task_id']),
            'event_id': event_id,
            'agent': agent,
            'endpoint': endpoint,
            'payload': payload,
            'status': 'inflight',
            'attempts': 1,
            'created_at': iso(now),
            'last_attempt_at': iso(now),
            'next_attempt_at': iso(now),
            'last_error': None,
        }
        with self.locked():
            existing = self.read_item(path) if path.exists() else None
            if existing is not None:
                if existing.get('payload') != payload:
                    raise ValueError('event_id already queued with different payload')
                if existing.get('status') == 'rejected':
                    raise ValueError('event_id was already rejected')
                existing['status'] = 'inflight'
                existing['attempts'] = int(existing.get('attempts', 0)) + 1
                existing['last_attempt_at'] = iso(now)
                self.atomic_write(path, existing)
            else:
                self.atomic_write(path, item)
        return path

    def finalize(self, path, event_id, result):
        """根据发送结果更新/删除 outbox 条目。"""
        now = utcnow()
        outcome = result['outcome']
        with self.locked():
            if outcome == 'accepted':
                if path.exists():
                    path.unlink()
                return
            item = self.read_item(path) if path.exists() else None
            if item is None:
                return
            item['last_error'] = result.get('error')
            if outcome == 'rejected':
                item['status'] = 'rejected'
                item['http_status'] = result.get('http_status')
                item['rejected_at'] = iso(now)
                dest = self.rejected_dir / path.name
                self.atomic_write(dest, item)
                if path.exists():
                    path.unlink()
            else:
                item['status'] = 'pending'
                attempts = int(item.get('attempts', 1))
                item['next_attempt_at'] = iso(now + timedelta(seconds=backoff_seconds(attempts)))
                self.atomic_write(path, item)

    def claim_due_items(self, force=False):
        """领取可补报条目（到期的 pending 或崩溃遗留的 inflight），标记为 inflight。"""
        now = utcnow()
        claimed = []
        with self.locked():
            for path in sorted(self.root.glob('*.json')):
                item = self.read_item(path)
                if not item or not isinstance(item.get('payload'), dict):
                    continue
                status = item.get('status')
                due = False
                if status == 'pending':
                    next_at = parse_iso(item.get('next_attempt_at'))
                    due = force or next_at is None or next_at <= now
                elif status == 'inflight':
                    last_at = parse_iso(item.get('last_attempt_at')) or parse_iso(item.get('created_at'))
                    due = force or last_at is None or (now - last_at).total_seconds() >= STALE_INFLIGHT_SECONDS
                if not due:
                    continue
                item['status'] = 'inflight'
                item['attempts'] = int(item.get('attempts', 0)) + 1
                item['last_attempt_at'] = iso(now)
                self.atomic_write(path, item)
                claimed.append((path, item))
        return claimed

    def pending_count(self):
        with self.locked():
            count = 0
            for path in self.root.glob('*.json'):
                item = self.read_item(path)
                if item and item.get('status') in ('pending', 'inflight'):
                    count += 1
            return count

    def list_items(self):
        out = []
        with self.locked():
            for path in sorted(self.root.glob('*.json')):
                item = self.read_item(path)
                if item:
                    out.append(item)
        return out


def flush_pending(outbox, opener, force=False, default_agent='Codex', auth_resolver=None, cfg=None):
    """补报所有待发条目；每条目按自身 agent 解析凭据（统一配置或静态 keys.json）。"""
    stats = {'sent': 0, 'rejected': 0, 'uncertain': 0}
    cfg_host = (cfg or {}).get('host')
    cfg_insecure = bool((cfg or {}).get('insecure_http'))
    for path, item in outbox.claim_due_items(force=force):
        item_agent = item.get('agent') or default_agent
        try:
            token = auth_resolver(item_agent) if auth_resolver else read_token(pathlib.Path(DEFAULT_KEY_FILE).expanduser(), item_agent)
            endpoint = validate_endpoint(item.get('endpoint') or DEFAULT_ENDPOINT, configured_host=cfg_host, insecure_http=cfg_insecure)
            result = send_report(item['payload'], token, endpoint, opener)
        except (OSError, ValueError, KeyError, TypeError):
            result = {'outcome': 'uncertain', 'error': f'credentials or endpoint unavailable for agent {item_agent}'}
        except Exception:
            result = {'outcome': 'uncertain', 'error': 'unexpected client error'}
        outbox.finalize(path, item['event_id'], result)
        stats[{'accepted': 'sent'}.get(result['outcome'], result['outcome'])] += 1
    return stats


def build_payload(args):
    task_id = str(args.task_id or uuid.uuid4())
    event_id = str(args.event_id or uuid.uuid4())
    status = {'started': 'running', 'progress': 'running', 'blocked': 'blocked', 'finished': args.status}
    payload = {
        'task_id': task_id,
        'event_id': event_id,
        'event_type': args.event,
        'status': status[args.event],
        'occurred_at': iso(utcnow()),
        'title': args.title,
        'summary': args.summary,
    }
    if getattr(args, 'project', None):
        payload['project'] = args.project
    if getattr(args, 'kind', None):
        payload['kind'] = args.kind
    if getattr(args, 'artifacts', None):
        payload['artifacts'] = args.artifacts
    if args.event == 'finished':
        payload['outcome'] = args.outcome
    if args.event == 'blocked':
        payload['blocker'] = args.blocker
        payload['next_action'] = args.next_action
    return payload


def parse_args(argv):
    parser = argparse.ArgumentParser(description='Yishan_AWC · 本地上报 CLI')
    parser.add_argument('event', choices=['started', 'progress', 'blocked', 'finished', 'replay', 'verify', 'show-config'])
    parser.add_argument('--agent', help='可选：Agent 名称（默认取 YISHAN_AWC_AGENT 或 Codex），对应 keys.json 中独立凭据')
    parser.add_argument('--task-id', type=uuid.UUID)
    parser.add_argument('--event-id', type=uuid.UUID, help='可选：固定 event_id，便于调用方自行幂等重试')
    parser.add_argument('--title')
    parser.add_argument('--summary')
    parser.add_argument('--project', help='可选：任务所属项目名称')
    parser.add_argument('--kind', choices=['task', 'knowledge'], help='可选：事件类型（task 或 knowledge）')
    parser.add_argument('--artifacts-json', help='可选：产出物 JSON 数组，例如 [{"title":"文档","url":"https://..."}]')
    parser.add_argument('--status', choices=['completed', 'failed', 'cancelled'])
    parser.add_argument('--outcome')
    parser.add_argument('--blocker')
    parser.add_argument('--next-action')
    parser.add_argument('--replay-all', action='store_true', help='replay 时忽略退避时间，强制补报全部待发条目')
    args = parser.parse_args(argv)
    args.artifacts = None
    if args.artifacts_json:
        try:
            parsed_arts = json.loads(args.artifacts_json)
        except ValueError:
            parser.error('--artifacts-json must be valid JSON')
        if not isinstance(parsed_arts, list) or not all(isinstance(x, dict) for x in parsed_arts):
            parser.error('--artifacts-json must be a JSON array of objects')
        if len(parsed_arts) > 20:
            parser.error('--artifacts-json accepts at most 20 items')
        args.artifacts = parsed_arts

    if args.event in ('replay', 'verify', 'show-config'):
        return args
    if not args.title:
        parser.error('--title is required')
    if not args.summary:
        parser.error('--summary is required')
    if args.event != 'started' and args.task_id is None:
        parser.error('--task-id is required after started')
    if args.event == 'finished':
        if args.status is None:
            parser.error('--status is required for finished')
        if not args.outcome:
            parser.error('--outcome is required for finished')
    if args.event == 'blocked' and not (args.blocker and args.next_action):
        parser.error('--blocker and --next-action are required for blocked')
    return args


def _http_json(url, headers=None, timeout=TIMEOUT_SECONDS):
    opener = build_opener(ProxyHandler({}), NoRedirect())
    request = Request(url, headers=headers or {}, method='GET')
    try:
        with opener.open(request, timeout=timeout) as resp:
            status = resp.status
            try:
                body = json.loads(resp.read().decode('utf-8'))
            except (ValueError, UnicodeDecodeError):
                body = None
            return status, body
    except HTTPError as error:
        try:
            body = json.loads(error.read().decode('utf-8'))
        except Exception:
            body = None
        return error.code, body
    except (OSError, HTTPException, ValueError) as error:
        return None, str(error)


def cmd_verify():
    """校验端点连通性与当前凭据：GET /health + /api/v1/agents/me 或 /auth/me。"""
    out = {'ok': False}
    try:
        endpoint, _outbox, config_agent, cfg, cfg_path = resolve_config()
    except ValueError as error:
        out['error'] = str(error)
        print(json.dumps(out, ensure_ascii=False))
        return 1
    parts = urlsplit(endpoint)
    base = f'{parts.scheme}://{parts.netloc}'
    out.update({
        'endpoint': endpoint,
        'base_url': base,
        'mode': (cfg or {}).get('mode') or ('local' if (parts.hostname or '') in LOOPBACK_HOSTS else 'cloud'),
        'agent': config_agent,
    })
    status, health = _http_json(base + '/health')
    out['health_status'] = status
    if status != 200 or not isinstance(health, dict) or health.get('service') != 'yishan_awc':
        out['error'] = 'health check failed: server unreachable or not a yishan_awc service'
        print(json.dumps(out, ensure_ascii=False))
        return 1
    out['health'] = health
    try:
        token, auth_type = resolve_auth(config_agent, cfg, cfg_path)
    except (OSError, ValueError, KeyError, TypeError) as error:
        out['error'] = f'credentials unavailable: {error}'
        print(json.dumps(out, ensure_ascii=False))
        return 1
    out['auth_type'] = auth_type
    if auth_type == 'none' or not token:
        if health.get('auth_required'):
            out['error'] = 'config uses auth.type=none but server requires authentication'
            print(json.dumps(out, ensure_ascii=False))
            return 1
        out['ok'] = True
        out['identity'] = {'role': 'local', 'auth_type': 'local'}
        print(json.dumps(out, ensure_ascii=False))
        return 0
    headers = {'Authorization': 'Bearer ' + token}
    path = '/api/v1/agents/me' if auth_type == 'agent' else '/api/v1/auth/me'
    status, me = _http_json(base + path, headers=headers)
    out['identity_status'] = status
    if status != 200 or not isinstance(me, dict):
        out['error'] = (me or {}).get('detail') if isinstance(me, dict) else (me or 'identity check failed')
        print(json.dumps(out, ensure_ascii=False))
        return 1
    out['identity'] = me
    if auth_type == 'agent' and me.get('status') != 'approved':
        out['error'] = f"agent status is {me.get('status')}"
        print(json.dumps(out, ensure_ascii=False))
        return 1
    out['ok'] = True
    print(json.dumps(out, ensure_ascii=False))
    return 0


def cmd_show_config():
    try:
        endpoint, outbox_dir, config_agent, cfg, cfg_path = resolve_config()
    except ValueError as error:
        print(json.dumps({'ok': False, 'error': str(error)}, ensure_ascii=False))
        return 1
    cred = load_credentials(active_profile(), cfg_path) if cfg is not None else {}
    out = {
        'ok': True,
        'config_file': str(cfg_path) if cfg_path else None,
        'config_exists': cfg is not None,
        'endpoint': endpoint,
        'mode': (cfg or {}).get('mode'),
        'agent': config_agent,
        'auth_type': ((cfg or {}).get('auth') or {}).get('type'),
        'has_credentials': bool(cred.get('secret')),
        'outbox_dir': str(outbox_dir),
    }
    print(json.dumps(out, ensure_ascii=False))
    return 0


def main(argv=None):
    argv = sys.argv[1:] if argv is None else list(argv)
    args = parse_args(argv)
    if args.event == 'verify':
        return cmd_verify()
    if args.event == 'show-config':
        return cmd_show_config()
    try:
        endpoint, outbox_dir, config_agent, cfg, cfg_path = resolve_config()
    except ValueError:
        report = {'task_id': str(args.task_id) if getattr(args, 'task_id', None) else None,
                  'event_id': str(args.event_id) if getattr(args, 'event_id', None) else None,
                  'accepted': False, 'error': 'report could not be prepared'}
        print(json.dumps(report, ensure_ascii=False), file=sys.stderr)
        return 1
    agent = args.agent or config_agent
    outbox = Outbox(outbox_dir)
    opener = build_opener(ProxyHandler({}), NoRedirect())

    def auth_resolver(name):
        token, _auth_type = resolve_auth(name, cfg, cfg_path)
        return token

    if args.event == 'replay':
        stats = flush_pending(outbox, opener, force=args.replay_all, default_agent=agent, auth_resolver=auth_resolver, cfg=cfg)
        remaining = outbox.pending_count()
        report = {'accepted': remaining == 0, 'pending': remaining, **stats}
        stream = sys.stdout if remaining == 0 else sys.stderr
        print(json.dumps(report, ensure_ascii=False), file=stream)
        return 0 if remaining == 0 else 1

    payload = build_payload(args)
    report = {'task_id': payload['task_id'], 'event_id': payload['event_id']}
    try:
        token, _auth_type = resolve_auth(agent, cfg, cfg_path)
    except (OSError, ValueError, KeyError, TypeError):
        report.update(accepted=False, error='report could not be prepared')
        print(json.dumps(report, ensure_ascii=False), file=sys.stderr)
        return 1

    # 先补报历史上未确认的事件（遵循退避；不影响本次事件发送）。
    try:
        flush_pending(outbox, opener, force=False, default_agent=agent, auth_resolver=auth_resolver, cfg=cfg)
    except Exception:
        pass

    try:
        path = outbox.queue_new(payload, agent, endpoint)
    except (OSError, ValueError):
        report.update(accepted=False, error='report could not be queued locally')
        print(json.dumps(report, ensure_ascii=False), file=sys.stderr)
        return 1

    result = send_report(payload, token, endpoint, opener)
    outbox.finalize(path, payload['event_id'], result)
    if result['outcome'] == 'accepted':
        receipt = result['receipt']
        receipt['task_id'] = payload['task_id']
        receipt['event_id'] = payload['event_id']
        print(json.dumps(receipt, ensure_ascii=False))
        return 0
    report['accepted'] = None if result['outcome'] == 'uncertain' else False
    report['error'] = result.get('error') or ('report rejected' if result['outcome'] == 'rejected' else 'report outcome uncertain; check calendar before retrying')
    if result['outcome'] == 'rejected':
        report['error'] = result.get('error') or 'report rejected'
    if result['outcome'] == 'uncertain':
        report['error'] = 'report outcome uncertain; check calendar before retrying'
        report['queued'] = True
    print(json.dumps(report, ensure_ascii=False), file=sys.stderr)
    return 1


if __name__ == '__main__':
    sys.exit(main())