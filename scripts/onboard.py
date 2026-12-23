#!/usr/bin/env python3
"""Yishan_AWC · Agent 接入引导脚本（标准库，无第三方依赖）。

三步引导：① 部署方式（本地免认证 / 云端白名单）② 地址与端口 ③ 认证方式与 Agent 身份。
完成后写入 ~/.yishan_awc/config.json 与 ~/.yishan_awc/credentials.json（0600），
agent_cli.py / mcp_server.py 自动读取。

人机两用：交互运行是向导；给 AI 传参加 --yes --json 即可非交互完成。
退出码：0 成功/已批准；2 失败；3 用户取消；4 已提交申请等待管理员审批。
"""
import argparse
import getpass
import hashlib
import json
import os
import pathlib
import secrets
import shutil
import socket
import sys
import time
from datetime import datetime, timezone
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

ROOT = pathlib.Path(__file__).resolve().parents[1]
AGENT_CLI = ROOT / 'agent_cli.py'
DEFAULT_CONFIG = '~/.yishan_awc/config.json'
PRESET_AGENTS = ['Codex', 'ChatGPT', 'Gemini', 'Antigravity', 'WorkBuddy', '豆包']
EXIT_OK, EXIT_FAIL, EXIT_CANCEL, EXIT_PENDING = 0, 2, 3, 4


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def now_iso():
    return datetime.now(timezone.utc).astimezone().isoformat(timespec='seconds')


def log(msg='', err=False):
    print(msg, file=sys.stderr if err else sys.stdout)


def http_json(method, url, payload=None, token=None, timeout=8):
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
            return resp.status, body, None
    except HTTPError as err:
        raw = err.read().decode('utf-8', 'replace')
        try:
            body = json.loads(raw)
        except ValueError:
            body = raw
        return err.code, body, None
    except (OSError, HTTPException, ValueError) as err:
        return None, None, str(err)


def detail_of(body, default=''):
    if isinstance(body, dict):
        return str(body.get('detail') or body.get('error') or default)
    if isinstance(body, str) and body:
        return body[:300]
    return default


def read_json(path):
    try:
        data = json.loads(pathlib.Path(path).read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError):
        return None


def write_json(path, data):
    p = pathlib.Path(path).expanduser()
    p.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.chmod(p.parent, 0o700)
    except OSError:
        pass
    tmp = p.with_name(f'.{p.name}.{os.getpid()}.tmp')
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
            f.write('\n')
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, p)
        os.chmod(p, 0o600)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def default_port(scheme, mode):
    if mode == 'local':
        return 8765
    return 443 if scheme == 'https' else 8765


def build_base(scheme, host, port, base_path=''):
    netloc = host
    if not ((scheme == 'http' and port == 80) or (scheme == 'https' and port == 443)):
        netloc = f'{host}:{port}'
    path = '/' + base_path.strip('/') if base_path.strip('/') else ''
    return f'{scheme}://{netloc}{path}'


def probe_health(base):
    status, body, err = http_json('GET', base + '/health')
    if status is None:
        return None, None, f'无法连接 {base}/health：{err}'
    if status != 200 or not isinstance(body, dict) or body.get('service') != 'yishan_awc':
        return status, body, f'{base}/health 返回异常（HTTP {status}）：不是 Yishan_AWC 服务'
    return status, body, None


def rules_snippet(cfg, cred_path, agent_name):
    cli = str(AGENT_CLI)
    cfg_file = cfg.get('_config_path') or DEFAULT_CONFIG
    lines = [
        'Yishan_AWC · Agent 接入说明',
        f'- 配置文件：{cfg_file}（勿修改；可用环境变量 YISHAN_AWC_CONFIG 覆盖路径）',
        f'- 凭据文件：{cred_path}（权限 600，勿写入规则文件、勿外泄）',
        f'- 上报命令（示例，所有调用都必须带 --agent {agent_name}）：',
        f"  python3 {cli} --agent {agent_name} started --title '标题' --summary '摘要'",
        f"  python3 {cli} --agent {agent_name} progress --task-id '<task_id>' --title '标题' --summary '进展'",
        f"  python3 {cli} --agent {agent_name} blocked --task-id '<task_id>' --title '标题' --summary '摘要' --blocker '原因' --next-action '下一步'",
        f"  python3 {cli} --agent {agent_name} finished --task-id '<task_id>' --title '标题' --summary '摘要' --status completed --outcome '成果'",
        f'- 自检：python3 {cli} verify',
        f'- 卸载本机接入：python3 {str(ROOT / "scripts" / "onboard.py")} --uninstall（同时移除 MCP / 规则配置；云端白名单由管理员 revoke / delete-agent）',
        '- 规则要求：实质性任务开始/进展/阻塞/结束都要上报；只传非敏感信息；上报失败不影响主任务；用户明确要求不记录的内容不上报。',
    ]
    return '\n'.join(lines)


def ask(prompt):
    try:
        return input(prompt).strip()
    except EOFError:
        return ''


def parse_args(argv):
    p = argparse.ArgumentParser(description='Yishan_AWC · Agent 接入引导')
    p.add_argument('--mode', choices=['local', 'cloud'], help='服务端部署方式')
    p.add_argument('--host', help='云端服务地址（域名或 IP）')
    p.add_argument('--port', type=int, help='端口（本地默认 8765；云端 https 默认 443）')
    p.add_argument('--scheme', choices=['http', 'https'], help='协议（本地固定 http；云端默认 https）')
    p.add_argument('--base-path', default='', help='反向代理子路径，如 /yishan_awc，一般留空')
    p.add_argument('--allow-insecure-http', action='store_true', help='云端显式允许 http 明文（有安全风险）')
    p.add_argument('--agent', help='Agent 名称：' + ' / '.join(PRESET_AGENTS) + ' / 自定义')
    p.add_argument('--label', default='', help='实例标签（默认主机名）')
    p.add_argument('--auth', choices=['enroll', 'token'], help='云端认证方式：申请白名单（默认）或已有 Token')
    p.add_argument('--token', help='已有 Token（建议用 --token-stdin 避免进入命令历史）')
    p.add_argument('--token-stdin', action='store_true', help='从标准输入读取 Token')
    p.add_argument('--note', default='', help='申请白名单时的留言（非敏感）')
    p.add_argument('--config', default=os.environ.get('YISHAN_AWC_CONFIG') or DEFAULT_CONFIG,
                   help='配置文件路径（默认 YISHAN_AWC_CONFIG 或 ~/.yishan_awc/config.json）')
    p.add_argument('--profile', default='default', help='凭据 profile（默认 default）')
    p.add_argument('--yes', action='store_true', help='非交互模式，缺省值直接采用')
    p.add_argument('--json', action='store_true', help='输出 JSON')
    p.add_argument('--dry-run', action='store_true', help='只检查与展示，不写任何文件')
    p.add_argument('--force', action='store_true', help='强制重新申请/覆盖现有配置')
    p.add_argument('--wait', action='store_true', help='提交申请后轮询等待管理员审批')
    p.add_argument('--wait-timeout', type=int, default=300, help='--wait 最长等待秒数（默认 300）')
    p.add_argument('--verify', action='store_true', help='校验现有配置的连通性与凭据')
    p.add_argument('--show', action='store_true', help='脱敏展示当前配置')
    p.add_argument('--print-rules', action='store_true', help='打印接入说明片段')
    p.add_argument('--uninstall', action='store_true', help='卸载本机接入：删除配置与当前 profile 凭据，并清理无其他 profile 时的 outbox')
    p.add_argument('--purge-admin', action='store_true', help='配合 --uninstall：同时注销并删除本机 admin_session.json 管理员登录凭据')
    p.add_argument('--revoke-remote', action='store_true', help='配合 --uninstall：若本机已有对应云端管理员会话，顺手吊销云端 Agent 白名单')
    return p.parse_args(argv)


def emit(args, result, exit_code):
    if args.json:
        print(json.dumps(result, ensure_ascii=False))
    else:
        msg = result.get('message')
        if msg:
            log(msg, err=(exit_code != EXIT_OK))
        if result.get('agent_id') and result.get('status') == 'pending':
            log(f"  agent_id: {result['agent_id']}")
            log('  请管理员审批：python3 scripts/admin_cli.py pending 查看，再 approve <agent_id>（或 Web 管理端）')
            log('  审批通过后运行：python3 scripts/onboard.py --verify')
        if result.get('rules') and args.print_rules:
            log('')
            log(result['rules'])
    return exit_code


def config_path_for(args):
    return pathlib.Path(args.config).expanduser()


def cred_path_for(cfg_path):
    return cfg_path.with_name('credentials.json')


def load_creds(cfg_path, profile='default'):
    data = read_json(cred_path_for(cfg_path)) or {}
    profiles = data.get('profiles') if isinstance(data.get('profiles'), dict) else {}
    cred = profiles.get(profile) or {}
    return data, cred if isinstance(cred, dict) else {}


def save_creds(cfg_path, profile, cred):
    path = cred_path_for(cfg_path)
    data = read_json(path) or {}
    if not isinstance(data.get('profiles'), dict):
        data = {'version': 1, 'profiles': {}}
    data['profiles'][profile] = cred
    write_json(path, data)
    return path


def verify_saved(args, cfg_path, cfg, cred):
    base = build_base(cfg.get('scheme', 'http'), cfg['host'], int(cfg['port']), cfg.get('base_path', ''))
    report = {
        'ok': False,
        'mode': cfg.get('mode'),
        'endpoint': cfg.get('endpoint'),
        'agent': cfg.get('agent'),
        'auth_type': (cfg.get('auth') or {}).get('type'),
        'config_file': str(cfg_path),
    }
    _st, health, err = probe_health(base)
    if err:
        report['error'] = err
        return report
    report['health'] = health
    auth_type = (cfg.get('auth') or {}).get('type')
    if auth_type == 'none':
        if health.get('auth_required'):
            report['error'] = '配置为本地免认证，但服务端开启了认证'
            return report
        report['identity'] = {'role': 'local', 'auth_type': 'local'}
        report['ok'] = True
        return report
    secret = cred.get('secret')
    if not secret:
        report['error'] = '缺少凭据，请重新运行引导脚本'
        return report
    if auth_type == 'agent':
        agent_id = (cfg.get('auth') or {}).get('agent_id') or cred.get('agent_id')
        status, body, err = http_json('GET', f"{base}/api/v1/agents/enroll/{agent_id}", token=secret)
        if status != 200 or not isinstance(body, dict):
            report['error'] = f"审批状态查询失败：{detail_of(body, err or f'HTTP {status}')}"
            return report
        report['status'] = body.get('status')
        report['agent_id'] = body.get('agent_id')
        report['identity'] = {'agent_name': body.get('agent_name'), 'status': body.get('status'), 'agent_id': body.get('agent_id')}
        if body.get('status') != 'approved':
            report['error'] = f"Agent 尚未通过审批（当前状态：{body.get('status')}）"
            return report
        report['ok'] = True
        return report
    # token 模式
    status, body, err = http_json('GET', base + '/api/v1/auth/me', token=secret)
    if status != 200 or not isinstance(body, dict):
        report['error'] = f"凭据校验失败：{detail_of(body, err or f'HTTP {status}')}"
        return report
    report['identity'] = body
    report['ok'] = True
    return report


def cmd_verify(args):
    cfg_path = config_path_for(args)
    cfg = read_json(cfg_path)
    if not cfg or not cfg.get('host') or not cfg.get('port'):
        return emit(args, {'ok': False, 'error': f'未找到有效配置：{cfg_path}', 'message': f'未找到有效配置：{cfg_path}'}, EXIT_FAIL)
    _data, cred = load_creds(cfg_path, args.profile)
    report = verify_saved(args, cfg_path, cfg, cred)
    if report.get('ok'):
        report['message'] = f"校验通过：{report['endpoint']}（{report.get('mode')}，认证方式 {report.get('auth_type')}）"
        return emit(args, report, EXIT_OK)
    report['message'] = '校验失败：' + report.get('error', 'unknown')
    return emit(args, report, EXIT_FAIL)


def cmd_show(args):
    cfg_path = config_path_for(args)
    cfg = read_json(cfg_path)
    if not cfg:
        return emit(args, {'ok': False, 'error': f'未找到配置文件：{cfg_path}', 'message': f'未找到配置文件：{cfg_path}'}, EXIT_FAIL)
    _data, cred = load_creds(cfg_path, args.profile)
    out = {
        'ok': True,
        'config_file': str(cfg_path),
        'config': cfg,
        'credentials_file': str(cred_path_for(cfg_path)),
        'has_credentials': bool(cred.get('secret')),
        'credentials_status': cred.get('status') or cfg.get('auth', {}).get('status'),
    }
    if args.json:
        print(json.dumps(out, ensure_ascii=False))
    else:
        log(f"配置文件：{cfg_path}")
        log(json.dumps(cfg, ensure_ascii=False, indent=2))
        log(f"凭据文件：{cred_path_for(cfg_path)}（{'已保存，密钥不回显' if cred.get('secret') else '无'}）")
    return EXIT_OK


def cmd_print_rules(args):
    cfg_path = config_path_for(args)
    cfg = read_json(cfg_path) or {}
    cfg['_config_path'] = str(cfg_path)
    agent_name = args.agent or cfg.get('agent') or 'Codex'
    text = rules_snippet(cfg, str(cred_path_for(cfg_path)), agent_name)
    if args.json:
        print(json.dumps({'ok': True, 'rules': text}, ensure_ascii=False))
    else:
        print(text)
    return EXIT_OK


def _count_pending_outbox(outbox_dir):
    if not outbox_dir.exists() or not outbox_dir.is_dir():
        return 0
    return sum(1 for p in outbox_dir.glob('*.json') if p.is_file())


def cmd_uninstall(args):
    """安全卸载本机接入配置：保护多 profile、提醒未发送日志、支持清理管理员会话与远端吊销。"""
    cfg_path = config_path_for(args)
    cred_path = cred_path_for(cfg_path)
    admin_session_path = pathlib.Path(
        os.environ.get('YISHAN_AWC_ADMIN_SESSION') or str(cfg_path.with_name('admin_session.json'))
    ).expanduser()
    cfg = read_json(cfg_path) or {}
    cred_data = read_json(cred_path) or {}
    profiles = dict(cred_data.get('profiles')) if isinstance(cred_data.get('profiles'), dict) else {}
    has_profile = args.profile in profiles
    profile_cred = profiles.get(args.profile) if isinstance(profiles.get(args.profile), dict) else {}

    auth = cfg.get('auth') if isinstance(cfg.get('auth'), dict) else {}
    mode = cfg.get('mode')
    auth_type = auth.get('type')
    agent_id = auth.get('agent_id') or profile_cred.get('agent_id')
    base = None
    try:
        if cfg.get('host') and cfg.get('port'):
            base = build_base(cfg.get('scheme', 'http'), cfg['host'], int(cfg['port']), cfg.get('base_path', ''))
    except (TypeError, ValueError):
        base = None

    remaining_profiles = {k: v for k, v in profiles.items() if k != args.profile}
    remove_config = cfg_path.exists() and (not remaining_profiles or args.force)

    home_cfg_dir = pathlib.Path('~/.yishan_awc').expanduser()
    outbox_dir = pathlib.Path(cfg.get('outbox_dir') or '~/.yishan_awc/outbox').expanduser()
    safe_outbox = ((cfg_path.parent == home_cfg_dir and outbox_dir == home_cfg_dir / 'outbox')
                   or cfg_path.parent in outbox_dir.parents)
    remove_outbox = (not remaining_profiles and safe_outbox and outbox_dir.exists() and outbox_dir.is_dir())
    pending_outbox = _count_pending_outbox(outbox_dir) if remove_outbox else 0

    warnings = []
    if remaining_profiles and not args.force and cfg_path.exists():
        names = ', '.join(sorted(remaining_profiles.keys()))
        warnings.append(f'保留共用配置文件 {cfg_path}（凭据中仍有其他 profile：{names}；如需一并删除请加 --force）')
    if pending_outbox > 0:
        warnings.append(f'离线队列 {outbox_dir} 中仍有 {pending_outbox} 条未发送的工作日志，卸载后会丢失（建议先运行 python3 agent_cli.py replay 补报）')
    if admin_session_path.exists() and not args.purge_admin:
        warnings.append(f'本机仍保留管理员登录凭据 {admin_session_path}；如需彻底清理并注销会话，请加 --purge-admin')

    planned = []
    if remove_config:
        planned.append(('remove_config', f'删除配置文件：{cfg_path}'))
    if has_profile or profiles:
        if remaining_profiles:
            planned.append(('trim_profile', f'从凭据文件移除 profile={args.profile}：{cred_path}'))
        elif cred_path.exists():
            planned.append(('remove_cred', f'删除凭据文件：{cred_path}'))
    if remove_outbox:
        suffix = f'（含 {pending_outbox} 条未发送日志）' if pending_outbox > 0 else ''
        planned.append(('remove_outbox', f'删除离线队列目录：{outbox_dir}{suffix}'))
    if args.revoke_remote and mode == 'cloud' and agent_id and base:
        planned.append(('revoke_remote', f'吊销云端 Agent 白名单：{agent_id}（{base}）'))
    if args.purge_admin and admin_session_path.exists():
        planned.append(('purge_admin', f'注销并删除管理员登录凭据：{admin_session_path}'))

    interactive = sys.stdin.isatty() and not args.yes and not args.json and not args.dry_run
    if interactive and planned:
        log('即将执行以下卸载操作：')
        for _kind, desc in planned:
            log(f'  - {desc}')
        for w in warnings:
            log(f'⚠ {w}')
        ans = ask('确认执行卸载？输入 yes 确认：')
        if ans.lower() != 'yes':
            return emit(args, {'ok': False, 'cancelled': True, 'message': '已取消卸载'}, EXIT_CANCEL)

    actions = []
    remote_revoked = False

    if args.dry_run:
        actions = [f'[dry-run] 将{desc}' for _kind, desc in planned]
    else:
        if args.revoke_remote and mode == 'cloud' and agent_id and base:
            sessions = read_json(admin_session_path) or {}
            entry = sessions.get(base) if isinstance(sessions.get(base), dict) else None
            admin_token = os.environ.get('YISHAN_AWC_ADMIN_TOKEN') or (entry.get('token') if entry else None)
            if admin_token:
                st, body, err = http_json('POST', f'{base}/api/v1/admin/agents/{agent_id}/revoke', token=admin_token)
                if st == 200:
                    remote_revoked = True
                    actions.append(f'已吊销云端 Agent 白名单：{agent_id}')
                else:
                    warnings.append(f'远端吊销失败（{detail_of(body, err or f"HTTP {st}")}），请手动执行 admin_cli.py revoke')
            else:
                warnings.append(f'未找到 {base} 的管理员登录会话，跳过远端吊销，请手动执行 admin_cli.py revoke {agent_id}')

        if remove_config and cfg_path.exists():
            cfg_path.unlink()
            actions.append(f'已删除配置：{cfg_path}')

        if has_profile or profiles:
            if remaining_profiles:
                new_data = dict(cred_data)
                new_data['version'] = new_data.get('version', 1)
                new_data['profiles'] = remaining_profiles
                write_json(cred_path, new_data)
                actions.append(f'已从凭据文件移除 profile={args.profile}：{cred_path}')
            elif cred_path.exists():
                cred_path.unlink()
                actions.append(f'已删除凭据文件：{cred_path}')

        if remove_outbox and outbox_dir.exists():
            shutil.rmtree(outbox_dir, ignore_errors=True)
            actions.append(f'已删除离线队列目录：{outbox_dir}')

        if args.purge_admin and admin_session_path.exists():
            sessions = read_json(admin_session_path) or {}
            for ep, entry in sessions.items():
                if isinstance(entry, dict) and entry.get('token'):
                    try:
                        http_json('POST', ep.rstrip('/') + '/api/v1/auth/logout', token=entry['token'], timeout=4)
                    except Exception:
                        pass
            admin_session_path.unlink()
            actions.append(f'已注销并删除管理员登录凭据：{admin_session_path}')

        if cfg_path.parent == home_cfg_dir and home_cfg_dir.exists():
            try:
                if not any(home_cfg_dir.iterdir()):
                    home_cfg_dir.rmdir()
                    actions.append(f'已清理空目录：{home_cfg_dir}')
            except OSError:
                pass

    agent_cleanup = [
        '从 MCP 客户端配置中移除 yishan_awc 条目（如 mcpServers.yishan_awc）',
        '删除为本服务创建的 Agent 规则 / 技能文件（如 ~/.agents/skills/ 下的相关目录）',
    ]
    server_cleanup = []
    if mode == 'cloud' and agent_id and not remote_revoked:
        prefix = f'python3 scripts/admin_cli.py --endpoint {base}' if base else 'python3 scripts/admin_cli.py'
        server_cleanup = [
            f'{prefix} revoke {agent_id}（吊销，保留记录）',
            f'{prefix} delete-agent {agent_id}（彻底删除）',
        ]
    elif mode == 'cloud' and auth_type == 'token':
        server_cleanup = ['静态 Token：由管理员从服务端 keys.json / YISHAN_AWC_KEYS 移除对应密钥并重启服务']
    elif mode == 'local':
        server_cleanup = ['本地部署免认证，无服务端白名单记录需要清理']

    if args.dry_run:
        message = '卸载演练（未修改文件）：\n' + '\n'.join(actions or ['未发现本机配置文件'])
    else:
        message = '本机接入已卸载：' + ('；'.join(actions) if actions else '未发现配置文件或凭据')
    if warnings:
        message += '\n注意：' + '；'.join(warnings)
    if agent_cleanup:
        message += '\n仍需手动处理：' + '；'.join(agent_cleanup)
    if server_cleanup:
        message += '\n服务端清理：' + '；'.join(server_cleanup)

    result = {
        'ok': True,
        'dry_run': bool(args.dry_run),
        'mode': mode,
        'agent_id': agent_id,
        'profile': args.profile,
        'config_file': str(cfg_path),
        'credentials_file': str(cred_path),
        'pending_outbox_events': pending_outbox,
        'remote_revoked': remote_revoked,
        'warnings': warnings,
        'removed': [] if args.dry_run else actions,
        'would_remove': actions if args.dry_run else [],
        'agent_cleanup': agent_cleanup,
        'server_cleanup': server_cleanup,
        'message': message,
    }
    return emit(args, result, EXIT_OK)


def interactive_cloud(args):
    if not args.host:
        host = ask('服务地址（云端域名或 IP）：')
        if not host:
            return False
        args.host = host
    if not args.scheme:
        ans = ask('协议 [1] https（推荐） [2] http：').strip()
        args.scheme = 'http' if ans == '2' else 'https'
    if not args.port:
        default = default_port(args.scheme, 'cloud')
        raw = ask(f'端口（回车默认 {default}）：')
        args.port = int(raw) if raw.isdigit() else default
    if not args.auth:
        ans = ask('认证方式 [1] 申请加入白名单（推荐） [2] 使用已有 Token：').strip()
        args.auth = 'token' if ans == '2' else 'enroll'
    if args.scheme == 'http' and not args.allow_insecure_http:
        ans = ask('⚠ HTTP 明文会暴露密钥与日志，确认继续？输入 yes 确认：')
        if ans.lower() != 'yes':
            return False
        args.allow_insecure_http = True
    return True


def main(argv=None):
    args = parse_args(sys.argv[1:] if argv is None else argv)
    if args.verify:
        return cmd_verify(args)
    if args.show:
        return cmd_show(args)
    if args.print_rules:
        return cmd_print_rules(args)
    if args.uninstall:
        return cmd_uninstall(args)

    interactive = sys.stdin.isatty() and not args.yes
    cfg_path = config_path_for(args)

    # 1) 部署方式
    if not args.mode:
        if not interactive:
            return emit(args, {'ok': False, 'error': '缺少 --mode local|cloud', 'message': '缺少 --mode local|cloud'}, EXIT_FAIL)
        ans = ask('服务端部署方式 [1] 本地（免认证） [2] 云端（白名单审批）：').strip()
        if ans not in ('1', '2'):
            return emit(args, {'ok': False, 'error': '已取消', 'message': '已取消'}, EXIT_CANCEL)
        args.mode = 'local' if ans == '1' else 'cloud'

    # Agent 名称
    if not args.agent:
        if interactive:
            log('Agent 名称：' + ' / '.join(PRESET_AGENTS) + ' / 自定义')
            args.agent = ask('请输入 Agent 名称：')
            if not args.agent:
                return emit(args, {'ok': False, 'error': '已取消', 'message': '已取消'}, EXIT_CANCEL)
        else:
            return emit(args, {'ok': False, 'error': '缺少 --agent', 'message': '缺少 --agent'}, EXIT_FAIL)
    if not args.label:
        args.label = socket.gethostname()

    if args.mode == 'local':
        return run_local(args, cfg_path)
    return run_cloud(args, cfg_path, interactive)


def run_local(args, cfg_path):
    if args.auth in ('enroll', 'token'):
        return emit(args, {'ok': False, 'error': '本地部署免认证，不需要 --auth', 'message': '本地部署免认证，不需要 --auth'}, EXIT_FAIL)
    scheme = 'http'
    host = '127.0.0.1'
    port = args.port or 8765
    if not (1 <= port <= 65535):
        return emit(args, {'ok': False, 'error': '端口需在 1-65535 之间', 'message': '端口需在 1-65535 之间'}, EXIT_FAIL)
    base = build_base(scheme, host, port, args.base_path)
    endpoint = base + '/api/v1/events'
    _st, health, err = probe_health(base)
    if err:
        msg = (f'本地服务不可达：{err}。请先启动本地服务端：'
               f'YISHAN_AWC_PORT={port} .venv/bin/python start.py，或运行 python3 scripts/deploy.py），再重试。')
        return emit(args, {'ok': False, 'error': err, 'message': msg, 'endpoint': endpoint}, EXIT_FAIL)
    if health.get('auth_required'):
        msg = '本地服务端开启了认证（YISHAN_AWC_REQUIRE_AUTH=1）；本地部署应免认证，请检查服务端配置（仅监听 127.0.0.1）。'
        return emit(args, {'ok': False, 'error': 'auth_required=true', 'message': msg, 'endpoint': endpoint}, EXIT_FAIL)

    cfg = {
        'version': 2,
        'mode': 'local',
        'scheme': scheme,
        'host': host,
        'port': port,
        'base_path': args.base_path.strip('/'),
        'endpoint': endpoint,
        'agent': args.agent,
        'instance_label': args.label,
        'auth': {'type': 'none'},
        'insecure_http': False,
        'outbox_dir': '~/.yishan_awc/outbox',
        'updated_at': now_iso(),
    }
    cfg['_config_path'] = str(cfg_path)
    result = {
        'ok': True,
        'status': 'ready',
        'mode': 'local',
        'endpoint': endpoint,
        'agent': args.agent,
        'auth_type': 'none',
        'config_file': str(cfg_path),
        'credentials_file': None,
        'health': health,
        'message': f'本地接入完成（免认证）：{endpoint}',
        'rules': rules_snippet(cfg, str(cred_path_for(cfg_path)), args.agent),
    }
    if args.dry_run:
        result['dry_run'] = True
        return emit(args, result, EXIT_OK)
    # 本地不使用凭据；清理同一 profile 的旧云端凭据，避免误用
    write_json(cfg_path, {k: v for k, v in cfg.items() if not k.startswith('_')})
    cred_file = cred_path_for(cfg_path)
    data = read_json(cred_file)
    if data and isinstance(data.get('profiles'), dict):
        data['profiles'].pop(args.profile, None)
        write_json(cred_file, data)
    return emit(args, result, EXIT_OK)


def run_cloud(args, cfg_path, interactive):
    if interactive and not args.host:
        if not interactive_cloud(args):
            return emit(args, {'ok': False, 'error': '已取消', 'message': '已取消'}, EXIT_CANCEL)
    if not args.host:
        return emit(args, {'ok': False, 'error': '缺少 --host', 'message': '云端接入需要 --host（域名或 IP）'}, EXIT_FAIL)
    host = args.host.strip()
    # 允许直接传 scheme://host:port
    if '://' in host:
        parts = urlsplit(host)
        args.scheme = args.scheme or parts.scheme
        args.host = parts.hostname or ''
        host = args.host
        if parts.port and not args.port:
            args.port = parts.port
        if parts.path and parts.path != '/' and not args.base_path:
            args.base_path = parts.path
    scheme = args.scheme or 'https'
    if scheme not in ('https', 'http'):
        return emit(args, {'ok': False, 'error': '协议只能是 https 或 http', 'message': '协议只能是 https 或 http'}, EXIT_FAIL)
    port = args.port or default_port(scheme, 'cloud')
    if not (1 <= port <= 65535):
        return emit(args, {'ok': False, 'error': '端口需在 1-65535 之间', 'message': '端口需在 1-65535 之间'}, EXIT_FAIL)
    if scheme == 'http' and not args.allow_insecure_http:
        return emit(args, {'ok': False,
                           'error': 'insecure http not allowed',
                           'message': '云端非回环地址使用 http 需显式加 --allow-insecure-http（明文传输有泄露密钥风险，建议改用 https）'},
                    EXIT_FAIL)
    auth = args.auth or 'enroll'
    base = build_base(scheme, host, port, args.base_path)
    _st, health, err = probe_health(base)
    if err:
        return emit(args, {'ok': False, 'error': err, 'message': f'云端服务不可达：{err}'}, EXIT_FAIL)
    if not health.get('auth_required'):
        return emit(args, {'ok': False, 'error': 'auth_required=false',
                           'message': '云端的服务端未开启认证（/health 显示 auth_required=false）。请服务端设置 YISHAN_AWC_REQUIRE_AUTH=1 并配置管理员后再接入。'},
                    EXIT_FAIL)
    endpoint = base + '/api/v1/events'

    if auth == 'token':
        token = args.token
        if not token and args.token_stdin:
            token = sys.stdin.read().strip()
        if not token and interactive:
            token = getpass.getpass('请粘贴 Token（不回显）：').strip()
        if not token:
            return emit(args, {'ok': False, 'error': '缺少 Token', 'message': '缺少 Token（--token / --token-stdin）'}, EXIT_FAIL)
        status, body, err = http_json('GET', base + '/api/v1/auth/me', token=token)
        if status != 200 or not isinstance(body, dict):
            return emit(args, {'ok': False, 'error': detail_of(body, err or f'HTTP {status}'),
                               'message': f"Token 校验失败：{detail_of(body, err or f'HTTP {status}')}"}, EXIT_FAIL)
        cfg = {
            'version': 2, 'mode': 'cloud', 'scheme': scheme, 'host': host, 'port': port,
            'base_path': args.base_path.strip('/'), 'endpoint': endpoint, 'agent': args.agent,
            'instance_label': args.label, 'auth': {'type': 'token'},
            'insecure_http': scheme == 'http', 'outbox_dir': '~/.yishan_awc/outbox', 'updated_at': now_iso(),
        }
        cred = {'type': 'token', 'secret': token, 'updated_at': now_iso()}
    else:
        cfg, cred, pending = prepare_enroll(args, cfg_path, base, endpoint, scheme, host, port, health)
        if pending is not None:
            return pending
    cfg['_config_path'] = str(cfg_path)
    result = {
        'ok': True,
        'status': cred.get('status', 'approved') if auth == 'enroll' else 'approved',
        'mode': 'cloud',
        'endpoint': endpoint,
        'agent': args.agent,
        'auth_type': auth,
        'agent_id': cred.get('agent_id'),
        'config_file': str(cfg_path),
        'credentials_file': str(cred_path_for(cfg_path)),
        'health': health,
        'identity': cred.get('identity'),
        'message': f'云端接入完成（{"白名单 Agent" if auth == "enroll" else "已有 Token"}）：{endpoint}',
        'rules': rules_snippet(cfg, str(cred_path_for(cfg_path)), args.agent),
    }
    if args.dry_run:
        result['dry_run'] = True
        return emit(args, result, EXIT_OK)
    write_json(cfg_path, {k: v for k, v in cfg.items() if not k.startswith('_')})
    save_creds(cfg_path, args.profile, cred)
    return emit(args, result, EXIT_OK)


def prepare_enroll(args, cfg_path, base, endpoint, scheme, host, port, health):
    """申请白名单；返回 (cfg, cred, early_exit_or_None)。"""
    old_cfg = read_json(cfg_path) or {}
    _data, old_cred = load_creds(cfg_path, args.profile)
    same_target = (old_cfg.get('endpoint') == endpoint and old_cfg.get('agent') == args.agent)
    if not args.force and same_target and old_cred.get('type') == 'agent' and old_cred.get('agent_id') and old_cred.get('secret'):
        agent_id = old_cred['agent_id']
        secret = old_cred['secret']
        status, body, err = http_json('GET', f'{base}/api/v1/agents/enroll/{agent_id}', token=secret)
        if status == 200 and isinstance(body, dict):
            st = body.get('status')
            if st == 'approved':
                cfg = dict(old_cfg)
                cfg['auth'] = {'type': 'agent', 'agent_id': agent_id, 'status': 'approved'}
                cfg['updated_at'] = now_iso()
                cred = dict(old_cred, status='approved', identity=body)
                return cfg, cred, None
            if st == 'pending':
                cred = dict(old_cred, status='pending', identity=body)
                if args.wait:
                    return wait_for_approval(args, cfg_path, base, endpoint, scheme, host, port, old_cfg, cred, body)
                result = {
                    'ok': False, 'status': 'pending', 'message': '申请已提交，仍在等待管理员审批',
                    'agent_id': agent_id, 'endpoint': endpoint, 'agent': args.agent,
                    'auth_type': 'enroll', 'config_file': str(cfg_path),
                    'credentials_file': str(cred_path_for(cfg_path)),
                }
                return None, None, emit(args, result, EXIT_PENDING)

    secret = secrets.token_urlsafe(32)
    secret_hash = hashlib.sha256(secret.encode('utf-8')).hexdigest()
    payload = {
        'agent_name': args.agent,
        'instance_label': args.label,
        'secret_hash': secret_hash,
        'note': args.note,
    }
    status, body, err = http_json('POST', base + '/api/v1/agents/enroll', payload)
    if status != 200 or not isinstance(body, dict) or not body.get('agent_id'):
        result = {'ok': False, 'error': detail_of(body, err or f'HTTP {status}'),
                  'message': f"提交接入申请失败：{detail_of(body, err or f'HTTP {status}')}"}
        return None, None, emit(args, result, EXIT_FAIL)
    agent_id = body['agent_id']
    cfg = {
        'version': 2, 'mode': 'cloud', 'scheme': scheme, 'host': host, 'port': port,
        'base_path': args.base_path.strip('/'), 'endpoint': endpoint, 'agent': args.agent,
        'instance_label': args.label,
        'auth': {'type': 'agent', 'agent_id': agent_id, 'status': 'pending'},
        'insecure_http': scheme == 'http', 'outbox_dir': '~/.yishan_awc/outbox', 'updated_at': now_iso(),
    }
    cred = {'type': 'agent', 'agent_id': agent_id, 'secret': secret, 'status': 'pending', 'updated_at': now_iso()}
    if args.dry_run:
        result = {'ok': False, 'status': 'pending', 'dry_run': True, 'agent_id': agent_id,
                  'endpoint': endpoint, 'message': 'dry-run：已校验服务端，未提交申请、未写配置'}
        return None, None, emit(args, result, EXIT_OK)
    # 先落盘 pending（即使未审批，以后 --verify 可查）
    write_json(cfg_path, cfg)
    save_creds(cfg_path, args.profile, cred)
    if args.wait:
        return wait_for_approval(args, cfg_path, base, endpoint, scheme, host, port, cfg, cred, body)
    result = {
        'ok': False, 'status': 'pending', 'message': '已提交白名单申请，等待管理员审批',
        'agent_id': agent_id, 'endpoint': endpoint, 'agent': args.agent,
        'auth_type': 'enroll', 'config_file': str(cfg_path),
        'credentials_file': str(cred_path_for(cfg_path)),
    }
    return None, None, emit(args, result, EXIT_PENDING)


def wait_for_approval(args, cfg_path, base, endpoint, scheme, host, port, cfg, cred, last_body):
    agent_id = cred.get('agent_id')
    deadline = time.time() + max(1, args.wait_timeout)
    body = last_body
    while time.time() < deadline:
        status, resp, _err = http_json('GET', f'{base}/api/v1/agents/enroll/{agent_id}', token=cred.get('secret'))
        if status == 200 and isinstance(resp, dict):
            body = resp
            st = resp.get('status')
            if st == 'approved':
                new_cfg = dict(cfg)
                new_cfg['auth'] = {'type': 'agent', 'agent_id': agent_id, 'status': 'approved'}
                new_cfg['updated_at'] = now_iso()
                new_cred = dict(cred, status='approved', identity=resp)
                new_cfg['_config_path'] = str(cfg_path)
                if not args.dry_run:
                    write_json(cfg_path, cfg_from_internal(new_cfg))
                    save_creds(cfg_path, args.profile, new_cred)
                result = {
                    'ok': True, 'status': 'approved', 'mode': 'cloud', 'endpoint': endpoint,
                    'agent': args.agent, 'auth_type': 'enroll', 'agent_id': agent_id,
                    'config_file': str(cfg_path), 'credentials_file': str(cred_path_for(cfg_path)),
                    'identity': resp, 'message': f'管理员已批准，云端接入完成：{endpoint}',
                    'rules': rules_snippet(new_cfg, str(cred_path_for(cfg_path)), args.agent),
                }
                return emit(args, result, EXIT_OK)
            if st == 'rejected':
                result = {'ok': False, 'status': 'rejected', 'agent_id': agent_id,
                          'message': '申请被管理员拒绝', 'endpoint': endpoint}
                return emit(args, result, EXIT_FAIL)
        time.sleep(2)
    result = {
        'ok': False, 'status': (body or {}).get('status', 'pending'), 'agent_id': agent_id,
        'endpoint': endpoint, 'config_file': str(cfg_path),
        'message': '等待审批超时，请管理员审批后运行：python3 scripts/onboard.py --verify',
    }
    return emit(args, result, EXIT_PENDING)


def cfg_from_internal(cfg):
    return {k: v for k, v in cfg.items() if not k.startswith('_')}


if __name__ == '__main__':
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        log('已取消')
        sys.exit(EXIT_CANCEL)