#!/usr/bin/env python3
"""Yishan_AWC 统一部署脚本（本地 / 云端，人工交互 / Agent 非交互）。

用法示例：
  python3 scripts/deploy.py                       # 交互式向导（推荐给人用）
  python3 scripts/deploy.py --mode local --yes    # 本地部署，非交互
  python3 scripts/deploy.py --mode cloud --host calendar.example.com \
      --superadmin-password '***' --admin-password '***' --yes
  python3 scripts/deploy.py --mode cloud --host calendar.example.com \
      --ssh root@1.2.3.4 --superadmin-password '***' --admin-password '***' --yes --json

说明：
  - 本地部署使用 Python 虚拟环境启动 API（默认免认证），并生成 Agent 接入说明。
  - 云端部署支持 HTTPS 域名和 HTTP + IP 两种访问模式；支持两种运行方式：docker（Docker Compose + Caddy）
    或 native（venv + systemd + Nginx），--runtime auto 会自动选择（Docker 可用且端口匹配时优先 Docker，否则 native）。
    HTTP + IP 模式直接用 --scheme http --host <IP>（默认 80 端口；Docker 方式 HTTP 固定 80，其它端口用 native）。
  - 云端脚本可直接在服务器上以 root/sudo 执行，也可以通过 --ssh 从本地远程上传并执行。
  - --json 时日志输出到 stderr，stdout 只输出一个 JSON 结果；--config-stdin 可从标准输入读取 JSON 配置（避免密码出现在命令行）。
"""
import argparse
import getpass
import json
import os
import pathlib
import platform
import secrets
import shlex
import shutil
import signal
import socket
import ssl
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
SERVICE = 'yishan_awc'
AGENT_NAMES = ['admin', 'Codex', 'ChatGPT', 'Gemini', 'Antigravity', 'WorkBuddy', '豆包']
EXCLUDE_DIRS = {'.git', '.venv', 'venv', 'node_modules', 'logs', 'backups', 'data',
                '__pycache__', '.pytest_cache', 'outbox'}
EXCLUDE_FILES = {'.DS_Store', 'keys.json', 'data.sqlite3', 'agent-onboarding.md',
                 'yishan_awc.env'}


class DeployError(RuntimeError):
    pass


def log(msg, json_mode=False):
    print(msg, file=sys.stderr if json_mode else sys.stdout, flush=True)


def run(cmd, *, check=True, cwd=None, env=None, input_data=None, capture=False, json_mode=False):
    if capture:
        res = subprocess.run(cmd, cwd=cwd, env=env, input=input_data, text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if check and res.returncode != 0:
            raise DeployError(f"命令执行失败（{cmd[0]}）：{(res.stderr or res.stdout).strip()[:800]}")
        return res
    out = sys.stderr if json_mode else sys.stdout
    proc = subprocess.run(cmd, cwd=cwd, env=env, input=input_data, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if proc.stdout:
        print(proc.stdout, end='', file=out, flush=True)
    if check and proc.returncode != 0:
        raise DeployError(f"命令执行失败（{cmd[0]}），退出码 {proc.returncode}")
    return proc


def http_get(url, timeout=3, insecure=False):
    handlers = [urllib.request.ProxyHandler({})]
    if insecure:
        handlers.append(urllib.request.HTTPSHandler(context=ssl._create_unverified_context()))
    opener = urllib.request.build_opener(*handlers)
    try:
        with opener.open(url, timeout=timeout) as resp:
            return resp.status, resp.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as exc:
        return exc.code, ''
    except Exception:
        return 0, ''


def get_health(base_url, timeout=2, insecure=False):
    code, body = http_get(base_url.rstrip('/') + '/health', timeout=timeout, insecure=insecure)
    if code != 200:
        return None
    try:
        data = json.loads(body)
    except ValueError:
        return None
    return data if data.get('service') == SERVICE else None


def wait_health(base_url, *, timeout=30, insecure=False, json_mode=False, label='服务'):
    deadline = time.time() + timeout
    last = '无响应'
    while time.time() < deadline:
        data = get_health(base_url, timeout=3, insecure=insecure)
        if data:
            return data
        last = '健康检查未通过'
        time.sleep(1)
    raise DeployError(f'{label}健康检查失败（{base_url}/health，等待 {timeout} 秒）：{last}')


def save_guide(base_url, out_path, *, insecure=False):
    code, text = http_get(base_url.rstrip('/') + '/agent-onboarding.md', timeout=8, insecure=insecure)
    if code != 200 or not text.strip().startswith('# Yishan_AWC'):
        raise DeployError(f'获取 Agent 接入说明失败（{base_url}/agent-onboarding.md，HTTP {code}）')
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(text, encoding='utf-8')
    try:
        os.chmod(out_path, 0o644)
    except OSError:
        pass
    return out_path


def port_in_use(host, port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.5)
        return s.connect_ex((host, int(port))) == 0


def ensure_keys_file(path):
    path = pathlib.Path(path)
    if path.exists():
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    data = {name: secrets.token_urlsafe(32) for name in AGENT_NAMES}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    os.chmod(path, 0o600)
    return True


def _env_quote(value):
    value = str(value)
    if '\n' in value or '\r' in value or "'" in value or '\\' in value:
        raise DeployError('配置值不能包含换行、单引号或反斜杠')
    if value == '' or any(ch in value for ch in " #\"`$"):
        return "'" + value + "'"
    return value


def write_env_file(path, values):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f'{key}={_env_quote(val)}' for key, val in values.items()]
    path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def read_env_file(path):
    result = {}
    path = pathlib.Path(path)
    if not path.exists():
        return result
    for line in path.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#') or '=' not in line:
            continue
        key, val = line.split('=', 1)
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
            val = val[1:-1]
        result[key.strip()] = val
    return result


def build_public_url(scheme, host, port):
    default = 443 if scheme == 'https' else 80
    p = int(port or default)
    suffix = '' if p == default else f':{p}'
    return f'{scheme}://{host}{suffix}'


def resolve_credentials(args, existing_env=None, *, json_mode=False):
    existing = existing_env or {}
    sa_user = (args.superadmin_username or existing.get('YISHAN_AWC_SUPERADMIN_USERNAME')
               or 'superadmin').strip() or 'superadmin'
    sa_pw = args.superadmin_password or existing.get('YISHAN_AWC_SUPERADMIN_PASSWORD') or ''
    admin_pw = args.admin_password or existing.get('YISHAN_AWC_ADMIN_PASSWORD') or ''
    if len(sa_pw) < 8:
        raise DeployError('缺少超级管理员密码或长度不足 8 位：请传 --superadmin-password（或交互输入）')
    if len(admin_pw) < 8:
        raise DeployError('缺少普通管理员 admin 密码或长度不足 8 位：请传 --admin-password（或交互输入）')
    for label, value in (('超级管理员密码', sa_pw), ('普通管理员密码', admin_pw)):
        if any(ch in value for ch in ("'", '\\', '\n', '\r')):
            raise DeployError(f'{label}不能包含单引号、反斜杠或换行，请换一个密码')
    try:
        session_days = int(args.session_days or existing.get('YISHAN_AWC_SESSION_DAYS') or 30)
    except ValueError:
        session_days = 30
    return sa_user, sa_pw, admin_pw, max(1, min(session_days, 365))


def deploy_local(args, json_mode=False):
    if sys.version_info < (3, 11):
        raise DeployError('本地部署需要 Python 3.11 或更高版本')
    port = int(args.port or 8765)
    base = f'http://127.0.0.1:{port}'

    log(f'[本地部署] 项目目录：{ROOT}', json_mode)
    log(f'[本地部署] 监听地址：{base}', json_mode)

    # 1. 配置密钥
    if ensure_keys_file(ROOT / 'keys.json'):
        log('[本地部署] 已生成 keys.json（权限 600）', json_mode)

    # 2. 虚拟环境与依赖
    venv = ROOT / '.venv'
    vpy = venv / 'bin' / 'python'
    if not vpy.exists():
        log('[本地部署] 创建 Python 虚拟环境 .venv …', json_mode)
        run([sys.executable, '-m', 'venv', str(venv)], json_mode=json_mode)
    dep_ok = subprocess.run([str(vpy), '-c', 'import fastapi, uvicorn'], capture_output=True).returncode == 0
    if not dep_ok:
        log('[本地部署] 安装服务端依赖 …', json_mode)
        run([str(vpy), '-m', 'pip', 'install', '-r', str(ROOT / 'requirements.txt')], json_mode=json_mode)

    # 3. 启动 API（如果尚未运行）
    existing = get_health(base)
    started = False
    if existing:
        log('[本地部署] 检测到服务已在运行，跳过启动', json_mode)
    else:
        if port_in_use('127.0.0.1', port):
            raise DeployError(f'端口 {port} 已被其他程序占用，请换端口后重试（--port）')
        log('[本地部署] 启动 API 服务 …', json_mode)
        log_dir = ROOT / 'logs'
        log_dir.mkdir(parents=True, exist_ok=True)
        log_file = log_dir / 'api.log'
        env = os.environ.copy()
        env.update({
            'YISHAN_AWC_HOST': '127.0.0.1',
            'YISHAN_AWC_PORT': str(port),
            'YISHAN_AWC_DB': str(ROOT / 'data.sqlite3'),
            'YISHAN_AWC_KEYS_FILE': str(ROOT / 'keys.json'),
            'YISHAN_AWC_REQUIRE_AUTH': '0',
            'YISHAN_AWC_PUBLIC_URL': base,
        })
        with open(log_file, 'ab') as lf:
            proc = subprocess.Popen([str(vpy), str(ROOT / 'start.py')], cwd=str(ROOT), env=env,
                                    stdout=lf, stderr=subprocess.STDOUT, start_new_session=True)
        (log_dir / 'api.pid').write_text(str(proc.pid))
        started = True

    health = wait_health(base, timeout=30, json_mode=json_mode, label='本地服务')
    guide_file = save_guide(base, ROOT / 'agent-onboarding.md')

    return {
        'ok': True,
        'mode': 'local',
        'runtime': 'venv',
        'url': base,
        'api_url': base,
        'health_url': f'{base}/health',
        'health': health,
        'agent_guide_url': f'{base}/agent-onboarding.md',
        'agent_guide_file': str(guide_file),
        'install_dir': str(ROOT),
        'service': SERVICE,
        'auth_required': False,
        'started': started,
        'notes': ['本地部署为免认证模式，请勿直接暴露公网。',
                  '本地脚本只启动 API；需要浏览器界面请另开终端运行 ./scripts/dev.sh 后打开 http://127.0.0.1:5173。'],
    }


def stop_local(args, json_mode=False):
    port = int(args.port or 8765)
    base = f'http://127.0.0.1:{port}'
    pid_file = ROOT / 'logs' / 'api.pid'
    health = get_health(base)
    if not health:
        if pid_file.exists():
            pid_file.unlink(missing_ok=True)
        result = {'ok': True, 'mode': 'local', 'stopped': False, 'message': '未检测到运行中的本地服务'}
        print(json.dumps(result, ensure_ascii=False) if json_mode else '未检测到运行中的本地服务')
        return result
    if not pid_file.exists():
        raise DeployError(f'检测到 {base} 有服务在运行，但没有找到 {pid_file}；请手动停止占用端口 {port} 的进程')
    try:
        pid = int(pid_file.read_text().strip())
    except ValueError:
        raise DeployError(f'PID 文件内容无效：{pid_file}')
    if port_in_use('127.0.0.1', port) and health.get('service') != SERVICE:
        raise DeployError('运行中的服务身份不匹配，已取消停止操作')
    forced = False
    stopped = False
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        stopped = True
    deadline = time.time() + 5
    while not stopped and time.time() < deadline:
        if not port_in_use('127.0.0.1', port):
            stopped = True
            break
        time.sleep(0.5)
    if not stopped:
        try:
            os.kill(pid, signal.SIGKILL)
            forced = True
        except ProcessLookupError:
            pass
        deadline = time.time() + 3
        while time.time() < deadline:
            if not port_in_use('127.0.0.1', port):
                stopped = True
                break
            time.sleep(0.3)
    if not stopped:
        raise DeployError(f'停止失败：进程 {pid} 仍占用端口 {port}')
    pid_file.unlink(missing_ok=True)
    result = {'ok': True, 'mode': 'local', 'stopped': True, 'pid': pid, 'forced': forced}
    if json_mode:
        print(json.dumps(result, ensure_ascii=False))
    else:
        print(f'本地服务已停止（PID {pid}{"，强制结束" if forced else ""}）')
    return result


def _docker_available():
    if not shutil.which('docker'):
        return False
    return subprocess.run(['docker', 'compose', 'version'], capture_output=True).returncode == 0


def _run_docker_compose(install_dir, compose_args, *, json_mode=False, capture=False):
    cmd = ['docker', 'compose', '-f', 'deploy/docker-compose.yml', '--env-file', 'deploy/.env'] + compose_args
    return run(cmd, cwd=str(install_dir), json_mode=json_mode, capture=capture)


def deploy_cloud_docker(args, install_dir, public_url, host, json_mode=False):
    install_dir = pathlib.Path(install_dir)
    host = host or ''
    if not host:
        raise DeployError('云端 Docker 部署需要提供 --host（域名或服务器 IP）')
    scheme = args.scheme or 'https'
    port = int(args.port or (443 if scheme == 'https' else 80))
    if scheme == 'https' and port != 443:
        raise DeployError('Docker + Caddy 的 HTTPS 方式固定使用 443 端口；如需其它端口请改用 --runtime native')
    if scheme == 'http' and port != 80:
        raise DeployError('Docker + Caddy 的 HTTP + IP 方式固定使用 80 端口；如需其它端口请改用 --runtime native')
    if not _docker_available():
        raise DeployError('未检测到 Docker / Docker Compose；请安装 Docker 或改用 --runtime native')

    env_path = install_dir / 'deploy' / '.env'
    existing = read_env_file(env_path)
    sa_user, sa_pw, admin_pw, session_days = resolve_credentials(args, existing, json_mode=json_mode)
    ensure_keys_file(install_dir / 'keys.json')

    site = host if scheme == 'https' else f'http://{host}'
    fallback_url = (getattr(args, 'fallback_url', None) or existing.get('YISHAN_AWC_FALLBACK_URL') or '').strip().rstrip('/')
    if fallback_url == public_url:
        fallback_url = ''
    values = {
        'YISHAN_AWC_SITE': site,
        'YISHAN_AWC_PUBLIC_URL': public_url,
        'YISHAN_AWC_ADMIN_PASSWORD': admin_pw,
        'YISHAN_AWC_SUPERADMIN_USERNAME': sa_user,
        'YISHAN_AWC_SUPERADMIN_PASSWORD': sa_pw,
        'YISHAN_AWC_SESSION_DAYS': str(session_days),
    }
    if fallback_url:
        values['YISHAN_AWC_FALLBACK_URL'] = fallback_url
    if existing.get('YISHAN_AWC_ALLOWED_HOSTS'):
        values['YISHAN_AWC_ALLOWED_HOSTS'] = existing['YISHAN_AWC_ALLOWED_HOSTS']
    else:
        from urllib.parse import urlsplit
        ah = [host]
        if fallback_url:
            fb_host = urlsplit(fallback_url).hostname
            if fb_host and fb_host not in ah:
                ah.append(fb_host)
        values['YISHAN_AWC_ALLOWED_HOSTS'] = ','.join(ah)
    for key in ('YISHAN_AWC_LOGIN_MAX_ATTEMPTS', 'YISHAN_AWC_LOGIN_WINDOW_SECONDS',
                'YISHAN_AWC_ENROLL_MAX_ATTEMPTS', 'YISHAN_AWC_ENROLL_WINDOW_SECONDS'):
        if key in existing:
            values[key] = existing[key]
    write_env_file(env_path, values)
    log(f'[云端部署] 已写入 {env_path}（权限 600）', json_mode)
    log('[云端部署] 启动容器（Docker Compose + Caddy），首次构建可能需要几分钟 …', json_mode)
    _run_docker_compose(install_dir, ['up', '-d', '--build'], json_mode=json_mode)

    # 等待容器内 API 健康（通过 docker compose exec 检查）
    deadline = time.time() + 90
    health = None
    while time.time() < deadline:
        res = _run_docker_compose(
            install_dir,
            ['exec', '-T', 'api', 'python', '-c',
             "import urllib.request;print(urllib.request.urlopen('http://127.0.0.1:8765/health').read().decode())"],
            json_mode=json_mode, capture=True,
        )
        try:
            data = json.loads(res.stdout)
            if data.get('service') == SERVICE:
                health = data
                break
        except Exception:
            pass
        time.sleep(1)
    if not health:
        raise DeployError('API 容器启动后健康检查失败，请运行 docker compose logs api 查看日志')

    # 容器内获取 Agent 接入说明并保存到宿主机
    res = _run_docker_compose(
        install_dir,
        ['exec', '-T', 'api', 'python', '-c',
         "import urllib.request,sys;sys.stdout.write(urllib.request.urlopen('http://127.0.0.1:8765/agent-onboarding.md').read().decode())"],
        json_mode=json_mode, capture=True,
    )
    guide_file = install_dir / 'agent-onboarding.md'
    guide_text = res.stdout
    if not guide_text.strip().startswith('# Yishan_AWC'):
        raise DeployError('容器内 Agent 接入说明生成异常')
    guide_file.write_text(guide_text, encoding='utf-8')
    os.chmod(guide_file, 0o644)

    # 公网健康检查（忽略证书链校验，避免首次证书签发时误报）
    log('[云端部署] 检查公网访问地址 …', json_mode)
    wait_health(public_url, timeout=60, insecure=True, json_mode=json_mode, label='公网服务')

    result = {
        'ok': True,
        'mode': 'cloud',
        'runtime': 'docker',
        'url': public_url,
        'api_url': public_url,
        'health_url': f'{public_url}/health',
        'health': health,
        'agent_guide_url': f'{public_url}/agent-onboarding.md',
        'agent_guide_file': str(guide_file),
        'install_dir': str(install_dir),
        'service': SERVICE,
        'auth_required': True,
        'superadmin_username': sa_user,
        'static_token_supported': True,
        'notes': ['公网访问统一由 Caddy 提供静态网页与 API 反代，API 端口不直接暴露。']
            + (['当前为 HTTP + IP 明文模式（备选方案，长期保留），仅建议内网或测试使用；正式公网首选 HTTPS 域名。'] if scheme == 'http' else []),
    }
    if fallback_url:
        result['fallback_url'] = fallback_url
        result['fallback_agent_guide_url'] = f'{fallback_url}/agent-onboarding.md'
    return result


def _nginx_config(install_dir, host, port, api_port, scheme, tls_cert=None, tls_key=None, fallback_url=''):
    from urllib.parse import urlsplit
    root = (pathlib.Path(install_dir) / 'clients' / 'web' / 'dist').as_posix()
    gzip_block = """    gzip on;
    gzip_vary on;
    gzip_proxied any;
    gzip_comp_level 5;
    gzip_min_length 1024;
    gzip_types application/json application/javascript text/css image/svg+xml text/plain;"""
    proxy = f"""        proxy_pass http://127.0.0.1:{api_port};
        proxy_http_version 1.1;
        proxy_set_header Connection "";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;"""
    locations = f"""        location /api/ {{
{proxy}
        }}
        location = /health {{
            proxy_pass http://127.0.0.1:{api_port};
            proxy_set_header Host $host;
            proxy_set_header X-Forwarded-Proto $scheme;
        }}
        location = /agent-onboarding.md {{
            proxy_pass http://127.0.0.1:{api_port};
            proxy_set_header Host $host;
            proxy_set_header X-Forwarded-Proto $scheme;
        }}
        location /assets/ {{ expires 30d; try_files $uri =404; }}
        location / {{ try_files $uri $uri/ /index.html; }}"""
    if scheme == 'https':
        fallback_block = ''
        fb = (fallback_url or '').strip().rstrip('/')
        if fb:
            parsed = urlsplit(fb)
            if parsed.scheme == 'http' and parsed.hostname and parsed.hostname != host:
                fb_port = parsed.port or 80
                fallback_block = f"""
server {{
    listen {fb_port};
    server_name {parsed.hostname};
    root {root};
    index index.html;
    client_max_body_size 4m;
{gzip_block}
{locations}
}}
"""
        return f"""server {{
    listen {port} ssl http2;
    server_name {host};
    ssl_certificate {tls_cert};
    ssl_certificate_key {tls_key};
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_prefer_server_ciphers off;
    ssl_session_cache shared:SSL:10m;
    ssl_session_timeout 1d;
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains" always;
    root {root};
    index index.html;
    client_max_body_size 4m;
{gzip_block}
{locations}
}}

server {{
    listen 80;
    server_name {host};
    location ^~ /.well-known/acme-challenge/ {{
        root /var/www/certbot;
    }}
    location / {{
        return 301 https://$host$request_uri;
    }}
}}
{fallback_block}"""
    return f"""server {{
    listen {port};
    server_name {host};
    root {root};
    index index.html;
    client_max_body_size 4m;
{gzip_block}
{locations}
}}
"""


def _write_nginx_config(config_text):
    sites_available = pathlib.Path('/etc/nginx/sites-available')
    sites_enabled = pathlib.Path('/etc/nginx/sites-enabled')
    if sites_available.is_dir() and sites_enabled.is_dir():
        target = sites_available / 'yishan-awc'
        target.write_text(config_text, encoding='utf-8')
        link = sites_enabled / 'yishan-awc'
        if link.is_symlink() or link.exists():
            try:
                link.unlink()
            except OSError:
                pass
        try:
            link.symlink_to(target)
        except OSError:
            pass
    else:
        target = pathlib.Path('/etc/nginx/conf.d/yishan-awc.conf')
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(config_text, encoding='utf-8')
    check = run(['nginx', '-t'], capture=True, check=False)
    if check.returncode != 0:
        raise DeployError(f'Nginx 配置检查失败：{check.stderr.strip()[:600]}')
    active = subprocess.run(['systemctl', 'is-active', 'nginx'], capture_output=True, text=True).stdout.strip()
    if active == 'active':
        run(['systemctl', 'reload', 'nginx'], check=True)
    else:
        run(['systemctl', 'enable', '--now', 'nginx'], check=False)
        if subprocess.run(['systemctl', 'is-active', 'nginx'], capture_output=True, text=True).stdout.strip() != 'active':
            run(['nginx'], check=True)


def deploy_cloud_native(args, install_dir, public_url, host, json_mode=False):
    if os.name != 'posix' or os.geteuid() != 0:
        raise DeployError('云端本机部署需要 Linux 环境，并使用 root 权限执行（例如 sudo python3 scripts/deploy.py）')
    install_dir = pathlib.Path(install_dir)
    host = host or ''
    scheme = args.scheme or 'https'
    port = int(args.port or (443 if scheme == 'https' else 80))
    api_port = int(args.api_port or 8765)
    tls_cert = args.tls_cert or ''
    tls_key = args.tls_key or ''
    if not host:
        raise DeployError('云端部署需要提供 --host（域名或服务器 IP）')
    if scheme == 'https' and (not tls_cert or not tls_key):
        raise DeployError('Nginx 原生部署使用 HTTPS 需要提供 --tls-cert 和 --tls-key；'
                          '可改用 --runtime docker 自动申请证书，或先用 --scheme http 部署')
    if scheme == 'https' and not (pathlib.Path(tls_cert).is_file() and pathlib.Path(tls_key).is_file()):
        raise DeployError('TLS 证书或私钥文件不存在')
    if not shutil.which('nginx'):
        raise DeployError('未检测到 nginx，请先安装 Nginx 或改用 --runtime docker')
    has_npm = bool(shutil.which('npm') and shutil.which('node'))
    dist_index = install_dir / 'clients' / 'web' / 'dist' / 'index.html'
    if not has_npm and not dist_index.exists():
        raise DeployError('未检测到 Node.js / npm，且缺少 Web 构建产物 clients/web/dist；'
                          '请安装 Node.js 20+ 后重试，或改用 --runtime docker')

    # 1. 服务用户与目录
    uid_code = subprocess.run(['id', '-u', 'yishan_awc'], capture_output=True).returncode
    if uid_code != 0:
        run(['useradd', '--system', '--home', str(install_dir), '--shell', '/usr/sbin/nologin', 'yishan_awc'])
    import pwd, grp
    uid = pwd.getpwnam('yishan_awc').pw_uid
    gid = grp.getgrnam('yishan_awc').gr_gid
    for d in [install_dir / 'data', install_dir / 'logs']:
        d.mkdir(parents=True, exist_ok=True)

    def chown_tree(path):
        os.chown(path, uid, gid)
        for root_dir, dirs, files in os.walk(path):
            for name in dirs + files:
                try:
                    os.chown(os.path.join(root_dir, name), uid, gid)
                except OSError:
                    pass

    def as_user(cmd, cwd=None):
        if shutil.which('runuser'):
            prefix = ['runuser', '-u', 'yishan_awc', '--']
        else:
            prefix = ['sudo', '-u', 'yishan_awc', '--']
        env_cmd = ['env', f'HOME={install_dir}', 'PATH=' + os.environ.get('PATH', '/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin')]
        return prefix + env_cmd + cmd

    log('[云端部署] 准备运行用户与目录 …', json_mode)
    chown_tree(install_dir)

    # 2. Python 虚拟环境与依赖
    venv = install_dir / '.venv'
    vpy = venv / 'bin' / 'python'
    if not vpy.exists():
        log('[云端部署] 创建 Python 虚拟环境 …', json_mode)
        run(as_user(['python3', '-m', 'venv', str(venv)]), cwd=str(install_dir), json_mode=json_mode)
    dep_ok = subprocess.run([str(vpy), '-c', 'import fastapi, uvicorn'], capture_output=True).returncode == 0
    if not dep_ok:
        log('[云端部署] 安装服务端依赖 …', json_mode)
        run(as_user([str(vpy), '-m', 'pip', 'install', '-r', str(install_dir / 'requirements.txt')]),
            cwd=str(install_dir), json_mode=json_mode)

    # 3. 构建 Web 静态文件
    web_dir = install_dir / 'clients' / 'web'
    if has_npm:
        log('[云端部署] 构建 Web 前端 …', json_mode)
        if not (web_dir / 'node_modules').exists():
            run(as_user(['npm', 'ci']), cwd=str(web_dir), json_mode=json_mode)
        run(as_user(['npm', 'run', 'build']), cwd=str(web_dir), json_mode=json_mode)
    else:
        log('[云端部署] 未检测到 npm，使用已有 clients/web/dist 构建产物', json_mode)

    # 4. keys.json 与环境文件
    keys_path = install_dir / 'keys.json'
    if ensure_keys_file(keys_path):
        log(f'[云端部署] 已生成 {keys_path}', json_mode)
    os.chown(keys_path, uid, gid)

    env_path = install_dir / 'yishan_awc.env'
    existing = read_env_file(env_path)
    sa_user, sa_pw, admin_pw, session_days = resolve_credentials(args, existing, json_mode=json_mode)
    fallback_url = (getattr(args, 'fallback_url', None) or existing.get('YISHAN_AWC_FALLBACK_URL') or '').strip().rstrip('/')
    if fallback_url == public_url:
        fallback_url = ''
    values = {
        'YISHAN_AWC_HOST': '127.0.0.1',
        'YISHAN_AWC_PORT': str(api_port),
        'YISHAN_AWC_DB': str(install_dir / 'data' / 'data.sqlite3'),
        'YISHAN_AWC_KEYS_FILE': str(keys_path),
        'YISHAN_AWC_REQUIRE_AUTH': '1',
        'YISHAN_AWC_TRUST_PROXY': '1',
        'YISHAN_AWC_PUBLIC_URL': public_url,
        'YISHAN_AWC_SUPERADMIN_USERNAME': sa_user,
        'YISHAN_AWC_SUPERADMIN_PASSWORD': sa_pw,
        'YISHAN_AWC_ADMIN_PASSWORD': admin_pw,
        'YISHAN_AWC_SESSION_DAYS': str(session_days),
    }
    if fallback_url:
        values['YISHAN_AWC_FALLBACK_URL'] = fallback_url
    if existing.get('YISHAN_AWC_ALLOWED_HOSTS'):
        values['YISHAN_AWC_ALLOWED_HOSTS'] = existing['YISHAN_AWC_ALLOWED_HOSTS']
    else:
        from urllib.parse import urlsplit
        ah = [host]
        if fallback_url:
            fb_host = urlsplit(fallback_url).hostname
            if fb_host and fb_host not in ah:
                ah.append(fb_host)
        values['YISHAN_AWC_ALLOWED_HOSTS'] = ','.join(ah)
    for key in ('YISHAN_AWC_LOGIN_MAX_ATTEMPTS', 'YISHAN_AWC_LOGIN_WINDOW_SECONDS',
                'YISHAN_AWC_ENROLL_MAX_ATTEMPTS', 'YISHAN_AWC_ENROLL_WINDOW_SECONDS'):
        if key in existing:
            values[key] = existing[key]
    write_env_file(env_path, values)
    os.chmod(env_path, 0o600)

    # 5. systemd 服务
    unit = f"""[Unit]
Description=Yishan_AWC API
After=network.target

[Service]
Type=simple
User=yishan_awc
Group=yishan_awc
WorkingDirectory={install_dir}
EnvironmentFile={env_path}
ExecStart={vpy} {install_dir / 'start.py'}
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
"""
    unit_path = pathlib.Path('/etc/systemd/system/yishan-awc.service')
    unit_path.write_text(unit, encoding='utf-8')
    chown_tree(install_dir)
    log('[云端部署] 启动 systemd 服务 yishan-awc …', json_mode)
    run(['systemctl', 'daemon-reload'], capture=True)
    run(['systemctl', 'enable', 'yishan-awc'], capture=True)
    run(['systemctl', 'restart', 'yishan-awc'], check=False)
    if subprocess.run(['systemctl', 'is-active', 'yishan-awc'], capture_output=True, text=True).stdout.strip() != 'active':
        raise DeployError('yishan-awc 服务启动失败，请查看 journalctl -u yishan-awc -n 50')

    local_base = f'http://127.0.0.1:{api_port}'
    health = wait_health(local_base, timeout=40, json_mode=json_mode, label='本机 API 服务')

    # 6. Nginx 反向代理与静态托管
    config_text = _nginx_config(install_dir, host, port, api_port, scheme, tls_cert, tls_key, fallback_url)
    _write_nginx_config(config_text)
    log('[云端部署] Nginx 配置已生效', json_mode)

    guide_file = save_guide(local_base, install_dir / 'agent-onboarding.md')
    os.chmod(guide_file, 0o644)

    log('[云端部署] 检查公网访问地址 …', json_mode)
    wait_health(public_url, timeout=30, insecure=(scheme == 'https'), json_mode=json_mode, label='公网服务')

    result = {
        'ok': True,
        'mode': 'cloud',
        'runtime': 'native',
        'url': public_url,
        'api_url': local_base,
        'health_url': f'{public_url}/health',
        'health': health,
        'agent_guide_url': f'{public_url}/agent-onboarding.md',
        'agent_guide_file': str(guide_file),
        'install_dir': str(install_dir),
        'service': SERVICE,
        'auth_required': True,
        'superadmin_username': sa_user,
        'static_token_supported': True,
        'notes': ['API 仅监听 127.0.0.1，由 Nginx 对外提供 HTTP/HTTPS 与网页静态文件。']
        + (['当前为 HTTP + IP 明文模式（备选方案，长期保留），仅建议内网或测试使用；正式公网首选 HTTPS 域名。'] if scheme == 'http' else []),
    }
    if fallback_url:
        result['fallback_url'] = fallback_url
        result['fallback_agent_guide_url'] = f'{fallback_url}/agent-onboarding.md'
    return result


# ---------------- 远程 SSH 部署 ----------------

def _ssh_base(args, *, noninteractive=True):
    cmd = ['ssh', '-o', 'ConnectTimeout=15']
    if noninteractive:
        cmd += ['-o', 'BatchMode=yes']
    if args.ssh_port:
        cmd += ['-p', str(args.ssh_port)]
    if args.ssh_key:
        cmd += ['-i', os.path.expanduser(args.ssh_key)]
    return cmd + [args.ssh]


def _build_project_tar(dest_path):
    with tarfile.open(dest_path, 'w:gz') as tf:
        for path in sorted(ROOT.rglob('*')):
            rel = path.relative_to(ROOT)
            if any(part in EXCLUDE_DIRS for part in rel.parts):
                continue
            if path.name in EXCLUDE_FILES:
                continue
            if rel.as_posix() == 'deploy/.env':
                continue
            if path.is_file() and (path.suffix in ('.sqlite3', '.log') or path.name.endswith('.sqlite3-wal') or path.name.endswith('.sqlite3-shm')):
                continue
            if path.is_file():
                tf.add(path, arcname=rel.as_posix(), recursive=False)


def deploy_remote(args, json_mode=False):
    host = args.host or ''
    if not host:
        raise DeployError('云端 SSH 部署需要提供 --host（公网域名或 IP）')
    scheme = args.scheme or 'https'
    port = int(args.port or (443 if scheme == 'https' else 80))
    runtime = args.runtime or 'auto'
    install_dir = str(args.install_dir or '/opt/yishan_awc')
    ssh_base = _ssh_base(args, noninteractive=args.yes or json_mode)
    log(f'[远程部署] 连接 {args.ssh} …', json_mode)
    test = run(ssh_base + ['echo ok'], capture=True, check=False)
    if test.returncode != 0:
        raise DeployError(f'SSH 连接失败：{(test.stderr or test.stdout).strip()[:400]}')

    uid_res = run(ssh_base + ['id -u'], capture=True)
    sudo = ''
    if uid_res.stdout.strip() != '0':
        sudo = 'sudo -n '
        sudo_test = run(ssh_base + [sudo + 'true'], capture=True, check=False)
        if sudo_test.returncode != 0:
            raise DeployError('远端账号不是 root，且无法免密使用 sudo；请改用 root 或配置免密 sudo')

    py_check_cmd = shlex.join(['python3', '-c', 'import sys; print(sys.version_info[:2])'])
    py_res = run(ssh_base + [py_check_cmd], capture=True, check=False)
    if py_res.returncode != 0:
        raise DeployError('远端未找到 python3，请先安装 Python 3.11+')

    log('[远程部署] 上传项目文件 …', json_mode)
    with tempfile.NamedTemporaryFile(suffix='.tar.gz', delete=False) as tmp:
        tmp_path = tmp.name
    try:
        _build_project_tar(tmp_path)
        cmd = f"{sudo}mkdir -p {shlex.quote(install_dir)} && {sudo}tar -xzf - -C {shlex.quote(install_dir)}"
        with open(tmp_path, 'rb') as fh:
            res = subprocess.run(ssh_base + [cmd], stdin=fh, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        if res.returncode != 0:
            raise DeployError(f'上传项目文件失败：{res.stderr.decode("utf-8", "replace")[:600]}')
    finally:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass

    payload = {
        'mode': 'cloud',
        'host': host,
        'scheme': scheme,
        'port': port,
        'api_port': int(args.api_port or 8765),
        'runtime': runtime,
        'install_dir': install_dir,
        'superadmin_username': args.superadmin_username or 'superadmin',
        'superadmin_password': args.superadmin_password,
        'admin_password': args.admin_password,
        'session_days': args.session_days or 30,
        'tls_cert': args.tls_cert,
        'tls_key': args.tls_key,
        'fallback_url': getattr(args, 'fallback_url', None),
    }
    remote_cmd = (f"{sudo}python3 {shlex.quote(install_dir + '/scripts/deploy.py')} "
                  f"--mode cloud --yes --json --on-server --config-stdin")
    log('[远程部署] 在远端执行部署脚本（交互日志略，失败时会返回原因）…', json_mode)
    res = run(ssh_base + [remote_cmd], input_data=json.dumps(payload, ensure_ascii=False),
              capture=True, check=False, json_mode=json_mode)
    if res.returncode != 0:
        out = (res.stdout or '').strip()
        err = (res.stderr or '').strip()
        detail = ''
        try:
            detail = json.loads(out).get('error', '')
        except Exception:
            pass
        raise DeployError(f'远端部署失败：{detail or err[-800:] or out[-800:] or "未知错误"}')
    try:
        result = json.loads(res.stdout.strip().splitlines()[-1])
    except Exception:
        raise DeployError(f'远端部署返回无法解析：{res.stdout[-500:]}')

    local_guide = ROOT / 'agent-onboarding.md'
    cat_res = run(ssh_base + [f"{sudo}cat {shlex.quote(install_dir + '/agent-onboarding.md')}"],
                  capture=True, check=False)
    if cat_res.returncode == 0 and cat_res.stdout.strip().startswith('# Yishan_AWC'):
        local_guide.write_text(cat_res.stdout, encoding='utf-8')
        try:
            os.chmod(local_guide, 0o644)
        except OSError:
            pass
        result['agent_guide_file_local'] = str(local_guide)
    result['remote'] = args.ssh
    return result


# ---------------- 交互向导与入口 ----------------

def ask(prompt, default=''):
    text = f'{prompt} [{default}]：' if default else f'{prompt}：'
    try:
        ans = input(text).strip()
    except EOFError:
        ans = ''
    return ans or default


def ask_password(prompt):
    while True:
        try:
            pw1 = getpass.getpass(f'{prompt}：')
            pw2 = getpass.getpass('请再输入一次：')
        except (EOFError, KeyboardInterrupt):
            raise DeployError('已取消')
        if pw1 != pw2:
            print('两次输入不一致，请重新输入。')
            continue
        if len(pw1) < 8:
            print('密码至少需要 8 位，请重新输入。')
            continue
        if any(ch in pw1 for ch in ("'", '\\', '\n', '\r')):
            print('密码不能包含单引号、反斜杠或换行，请重新输入。')
            continue
        return pw1


def collect_args(args):
    interactive = not args.yes and not args.json and sys.stdin.isatty()
    if args.mode is None:
        if not interactive:
            raise DeployError('缺少 --mode local 或 --mode cloud')
        print('\n=== Yishan_AWC 部署向导 ===')
        print('1. 本地部署（仅本机访问，免认证）')
        print('2. 云端部署（服务器部署，管理员密码登录 + Agent 注册审批）')
        choice = ask('请选择部署方式（1/2）', '1')
        args.mode = 'local' if choice in ('1', 'local', '本地') else 'cloud'

    if args.mode == 'local':
        if args.ssh:
            raise DeployError('本地部署不接受 --ssh；云端部署请使用 --mode cloud')
        args.scheme = 'http'
        args.host = args.host or '127.0.0.1'
        if args.port is None:
            args.port = int(ask('本地 API 端口', '8765')) if interactive else 8765
        return args

    # 云端
    if interactive:
        print('\n--- 云端部署参数 ---')
        if not args.ssh:
            default_pos = '1' if platform.system() == 'Linux' else '2'
            pos = ask('部署位置：1 当前服务器本机执行，2 通过 SSH 远程执行', default_pos)
            if pos == '2':
                args.ssh = ask('SSH 目标（例如 root@1.2.3.4 或 ubuntu@example.com）')
                if not args.ssh:
                    raise DeployError('必须填写 SSH 目标')
        if args.ssh and interactive:
            args.ssh_port = int(args.ssh_port or ask('SSH 端口', '22'))
            args.ssh_key = args.ssh_key or ask('SSH 私钥路径（留空使用 ssh 默认配置）', '')
        if not args.host:
            args.host = ask('公网域名或服务器 IP')
        if not args.host:
            raise DeployError('必须填写公网域名或 IP')
        while args.scheme not in ('http', 'https'):
            raw_scheme = ask('访问协议：1 HTTPS 域名（推荐） / 2 HTTP + IP（无需证书）', '1').strip().lower()
            args.scheme = {'1': 'https', '2': 'http'}.get(raw_scheme, raw_scheme)
        if args.scheme == 'http':
            log('已选择 HTTP + IP 模式：不申请证书，明文传输，仅建议内网或测试使用；默认端口 80。', json_mode)
        default_port = 443 if args.scheme == 'https' else 80
        if not args.port:
            args.port = int(ask('对外服务端口', str(default_port)))
        while args.runtime not in ('auto', 'docker', 'native'):
            hint = 'auto 自动选择 / docker（仅 HTTPS:443 或 HTTP:80）/ native' if args.scheme == 'http' else 'auto 自动选择 / docker / native'
            args.runtime = ask(f'运行方式（{hint}）', 'auto').strip().lower()
        if not args.install_dir:
            args.install_dir = ask('安装目录', '/opt/yishan_awc')
        args.superadmin_username = args.superadmin_username or ask('超级管理员用户名', 'superadmin')
        if not args.superadmin_password:
            args.superadmin_password = ask_password('设置超级管理员密码（至少 8 位）')
        if not args.admin_password:
            args.admin_password = ask_password('设置普通管理员 admin 密码（至少 8 位）')
        if not args.session_days:
            args.session_days = int(ask('登录会话有效天数', '30'))
        if args.scheme == 'https' and (args.runtime or 'auto') == 'native' and not args.tls_cert:
            args.tls_cert = ask('Nginx TLS 证书文件路径（native + https 必填）', '')
            args.tls_key = args.tls_key or ask('Nginx TLS 私钥文件路径', '')
    else:
        args.host = args.host or ''
        args.scheme = args.scheme or 'https'
        args.runtime = args.runtime or 'auto'
        args.install_dir = args.install_dir or '/opt/yishan_awc'
        args.superadmin_username = args.superadmin_username or 'superadmin'
        args.session_days = args.session_days or 30
        default_port = 443 if args.scheme == 'https' else 80
        args.port = int(args.port or default_port)
        if not args.host:
            raise DeployError('云端部署必须提供 --host（域名或服务器 IP）')
        if args.superadmin_password and len(args.superadmin_password) < 8:
            raise DeployError('超级管理员密码至少需要 8 位')
        if args.admin_password and len(args.admin_password) < 8:
            raise DeployError('普通管理员密码至少需要 8 位')
    return args


def deploy(args, json_mode=False):
    if args.mode == 'local':
        return deploy_local(args, json_mode=json_mode)

    host = args.host
    scheme = args.scheme or 'https'
    port = int(args.port or (443 if scheme == 'https' else 80))
    public_url = build_public_url(scheme, host, port)

    if args.ssh:
        return deploy_remote(args, json_mode=json_mode)

    install_dir = pathlib.Path(args.install_dir or '/opt/yishan_awc').resolve()
    runtime = args.runtime or 'auto'
    if runtime == 'auto':
        docker_port_ok = (scheme == 'https' and port == 443) or (scheme == 'http' and port == 80)
        runtime = 'docker' if (_docker_available() and docker_port_ok) else 'native'
    if runtime == 'docker':
        return deploy_cloud_docker(args, install_dir, public_url, host, json_mode=json_mode)
    if runtime == 'native':
        return deploy_cloud_native(args, install_dir, public_url, host, json_mode=json_mode)
    raise DeployError(f'未知运行方式：{runtime}')


def print_success(result):
    print('\n=== 部署成功 ===')
    print(f"部署方式：{result['mode']} / {result['runtime']}")
    print(f"访问地址：{result['url']}")
    print(f"健康检查：{result['health_url']}")
    print(f"Agent 接入说明：{result['agent_guide_url']}")
    if result.get('fallback_agent_guide_url'):
        print(f"备选接入说明（HTTP + IP）：{result['fallback_agent_guide_url']}")
    print(f"接入说明文件：{result.get('agent_guide_file_local') or result['agent_guide_file']}")
    if result.get('superadmin_username'):
        print(f"超级管理员：{result['superadmin_username']}（密码为部署时填写/传入的密码）")
    print('认证方式：' + ('管理员密码登录 + Agent 注册审批（兼容静态 Token）' if result.get('auth_required') else '本地免认证'))
    for note in result.get('notes') or []:
        print(f'提示：{note}')


def parse_args(argv=None):
    p = argparse.ArgumentParser(description='Yishan_AWC 统一部署脚本（人工交互 / Agent 非交互）')
    p.add_argument('--mode', choices=['local', 'cloud'], help='部署方式：本地或云端')
    p.add_argument('--yes', action='store_true', help='非交互模式：使用参数/配置文件完成部署')
    p.add_argument('--json', action='store_true', help='输出 JSON 结果（日志走 stderr）')
    p.add_argument('--dry-run', action='store_true', help='只展示部署参数，不实际执行')
    p.add_argument('--stop', action='store_true', help='停止本机本地部署启动的 API 服务（配合 --mode local 或 --port）')
    p.add_argument('--uninstall', action='store_true', help='卸载服务端部署（支持本地与云端；默认保留数据库，支持 --dry-run 预览）')
    p.add_argument('--purge-data', action='store_true', help='配合 --uninstall：连同数据库文件 / Docker 数据卷一并删除（不可恢复）')
    p.add_argument('--config-stdin', action='store_true', help='从标准输入读取 JSON 配置（Agent/远程调用用）')
    p.add_argument('--host', help='云端公网域名或 IP')
    p.add_argument('--scheme', choices=['http', 'https'], help='云端访问协议（默认 https）')
    p.add_argument('--port', type=int, help='本地=API 端口（默认 8765）；云端=对外服务端口（默认 443/80）')
    p.add_argument('--api-port', type=int, default=8765, help='云端 API 内部监听端口（默认 8765）')
    p.add_argument('--runtime', choices=['auto', 'docker', 'native'], default=None,
                   help='云端运行方式：auto（默认）/ docker / native')
    p.add_argument('--install-dir', help='云端安装目录（默认 /opt/yishan_awc）')
    p.add_argument('--superadmin-username', help='超级管理员用户名（默认 superadmin）')
    p.add_argument('--superadmin-password', help='超级管理员初始密码（至少 8 位）')
    p.add_argument('--admin-password', help='普通管理员 admin 初始密码（至少 8 位）')
    p.add_argument('--session-days', type=int, help='登录会话有效天数（默认 30）')
    p.add_argument('--tls-cert', help='native HTTPS 模式的证书文件路径')
    p.add_argument('--tls-key', help='native HTTPS 模式的私钥文件路径')
    p.add_argument('--fallback-url', help='可选：保留的备选访问地址（如 http://1.2.3.4），与 HTTPS 首选入口并存')
    p.add_argument('--ssh', help='通过 SSH 远程部署，格式 user@host')
    p.add_argument('--ssh-port', type=int, default=22, help='SSH 端口（默认 22）')
    p.add_argument('--ssh-key', help='SSH 私钥路径')
    p.add_argument('--on-server', action='store_true', help=argparse.SUPPRESS)
    return p.parse_args(argv)


def _confirm_uninstall(actions, args, json_mode=False):
    if args.dry_run:
        return True
    interactive = not args.yes and not json_mode and sys.stdin.isatty()
    if not args.yes and not interactive:
        raise DeployError('非交互模式下执行 --uninstall 必须显式传入 --yes（建议先用 --dry-run 预览）')
    if interactive:
        print('即将执行以下服务端卸载操作：')
        for item in actions:
            print(f'  - {item}')
        if args.purge_data:
            print('⚠ 已开启 --purge-data：历史数据库 / 数据卷将被永久删除且无法恢复！')
        ans = ask('确认执行卸载？输入 yes 确认', '')
        if ans.lower() != 'yes':
            raise DeployError('已取消卸载')
    return True


def uninstall_local(args, json_mode=False):
    port = int(args.port or 8765)
    targets = [ROOT / '.venv', ROOT / 'logs', ROOT / 'agent-onboarding.md', ROOT / 'keys.json']
    if args.purge_data:
        targets += [ROOT / 'data.sqlite3', ROOT / 'data.sqlite3-wal', ROOT / 'data.sqlite3-shm']
    existing = [p for p in targets if p.exists()]
    planned = [f'尝试停止本地 API 服务（端口 {port}）'] + [f'删除 {p}' for p in existing]
    _confirm_uninstall(planned, args, json_mode=json_mode)
    if args.dry_run:
        return {'ok': True, 'dry_run': True, 'mode': 'local', 'purge_data': bool(args.purge_data), 'would_remove': planned}
    removed = []
    try:
        res = stop_local(args, json_mode=True)
        if res.get('stopped'):
            pid_val = res.get('pid')
            removed.append(f'已停止本地 API（PID {pid_val}）')
    except DeployError as exc:
        removed.append(f'跳过停止本地服务：{exc}')
    for p in existing:
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
        else:
            p.unlink(missing_ok=True)
        removed.append(f'已删除 {p}')
    notes = [] if args.purge_data else ['已保留数据库 data.sqlite3（如需一并删除请加 --purge-data）']
    return {'ok': True, 'dry_run': False, 'mode': 'local', 'purge_data': bool(args.purge_data), 'removed': removed, 'notes': notes}


def uninstall_cloud(args, json_mode=False):
    install_dir = pathlib.Path(args.install_dir or '/opt/yishan_awc').resolve()
    runtime = args.runtime or 'auto'
    has_docker_env = (install_dir / 'deploy' / '.env').exists()
    unit_path = pathlib.Path('/etc/systemd/system/yishan-awc.service')
    has_native = unit_path.exists() or (install_dir / 'yishan_awc.env').exists()
    if runtime == 'auto':
        if has_docker_env and not has_native:
            runtime = 'docker'
        elif has_native:
            runtime = 'native'
        else:
            runtime = 'docker' if _docker_available() else 'native'

    if runtime == 'docker':
        planned = ['停止并移除 Docker 容器（docker compose down' + (' -v，含数据卷' if args.purge_data else '，保留数据卷') + '）']
        file_targets = [install_dir / 'deploy' / '.env', install_dir / 'agent-onboarding.md', install_dir / 'keys.json']
        existing = [p for p in file_targets if p.exists()]
        planned += [f'删除 {p}' for p in existing]
        _confirm_uninstall(planned, args, json_mode=json_mode)
        if args.dry_run:
            return {'ok': True, 'dry_run': True, 'mode': 'cloud', 'runtime': 'docker', 'purge_data': bool(args.purge_data), 'would_remove': planned}
        removed = []
        if _docker_available() and (install_dir / 'deploy' / 'docker-compose.yml').exists():
            down_args = ['down', '-v'] if args.purge_data else ['down']
            env_file = install_dir / 'deploy' / '.env'
            cmd = ['docker', 'compose', '-f', 'deploy/docker-compose.yml']
            if env_file.exists():
                cmd += ['--env-file', 'deploy/.env']
            cmd += down_args
            run(cmd, cwd=str(install_dir), check=False, json_mode=json_mode)
            removed.append('已停止并移除 Docker 容器' + ('及数据卷' if args.purge_data else ''))
        for p in existing:
            p.unlink(missing_ok=True)
            removed.append(f'已删除 {p}')
        notes = [] if args.purge_data else ['已保留 Docker 数据卷（如需彻底删除数据请加 --purge-data）']
        return {'ok': True, 'dry_run': False, 'mode': 'cloud', 'runtime': 'docker', 'purge_data': bool(args.purge_data), 'removed': removed, 'notes': notes}

    if os.name != 'posix' or (not args.dry_run and os.geteuid() != 0):
        raise DeployError('云端原生卸载需要 Linux 环境并使用 root/sudo 权限执行')
    nginx_files = [
        pathlib.Path('/etc/nginx/sites-enabled/yishan-awc'),
        pathlib.Path('/etc/nginx/sites-available/yishan-awc'),
        pathlib.Path('/etc/nginx/conf.d/yishan-awc.conf'),
    ]
    existing_nginx = [p for p in nginx_files if p.exists() or p.is_symlink()]
    dir_targets = [install_dir / '.venv', install_dir / 'logs', install_dir / 'yishan_awc.env', install_dir / 'keys.json', install_dir / 'agent-onboarding.md']
    if args.purge_data:
        dir_targets.append(install_dir / 'data')
    existing_files = [p for p in dir_targets if p.exists()]
    planned = []
    if unit_path.exists():
        planned.append(f'停止并删除 systemd 服务：{unit_path}')
    planned += [f'删除 Nginx 配置：{p}' for p in existing_nginx]
    planned += [f'删除 {p}' for p in existing_files]
    if args.purge_data:
        planned.append('删除系统运行用户 yishan_awc（若存在）')
    _confirm_uninstall(planned, args, json_mode=json_mode)
    if args.dry_run:
        return {'ok': True, 'dry_run': True, 'mode': 'cloud', 'runtime': 'native', 'purge_data': bool(args.purge_data), 'would_remove': planned}
    removed = []
    if unit_path.exists():
        run(['systemctl', 'disable', '--now', 'yishan-awc'], check=False, capture=True)
        unit_path.unlink(missing_ok=True)
        run(['systemctl', 'daemon-reload'], check=False, capture=True)
        removed.append(f'已停止并删除 {unit_path}')
    for p in existing_nginx:
        p.unlink(missing_ok=True)
        removed.append(f'已删除 {p}')
    if existing_nginx and shutil.which('nginx'):
        if run(['nginx', '-t'], capture=True, check=False).returncode == 0:
            run(['systemctl', 'reload', 'nginx'], check=False, capture=True)
            removed.append('已重载 Nginx 配置')
    for p in existing_files:
        if p.is_dir():
            shutil.rmtree(p, ignore_errors=True)
        else:
            p.unlink(missing_ok=True)
        removed.append(f'已删除 {p}')
    if args.purge_data:
        if subprocess.run(['id', '-u', 'yishan_awc'], capture_output=True).returncode == 0:
            run(['userdel', 'yishan_awc'], check=False, capture=True)
            removed.append('已删除系统用户 yishan_awc')
    data_dir = install_dir / 'data'
    notes = [] if args.purge_data else [f'已保留数据目录 {data_dir}（如需彻底删除数据请加 --purge-data）']
    return {'ok': True, 'dry_run': False, 'mode': 'cloud', 'runtime': 'native', 'purge_data': bool(args.purge_data), 'removed': removed, 'notes': notes}


def merge_config_stdin(args):
    if not args.config_stdin:
        return args
    raw = sys.stdin.read()
    if not raw.strip():
        raise DeployError('--config-stdin 标准输入为空')
    try:
        data = json.loads(raw)
    except ValueError as exc:
        raise DeployError(f'--config-stdin JSON 解析失败：{exc}')
    if not isinstance(data, dict):
        raise DeployError('--config-stdin 需要 JSON 对象')
    for key in ('mode', 'host', 'scheme', 'port', 'api_port', 'runtime', 'install_dir',
                'superadmin_username', 'superadmin_password', 'admin_password',
                'session_days', 'tls_cert', 'tls_key', 'fallback_url'):
        if getattr(args, key, None) in (None, False, '') and key in data and data[key] is not None:
            setattr(args, key, data[key])
    return args


def main(argv=None):
    args = parse_args(argv)
    json_mode = args.json
    try:
        args = merge_config_stdin(args)
        if args.stop:
            if args.mode == 'cloud':
                raise DeployError('--stop 仅用于停止本地部署的 API；云端请使用 systemctl 或 docker compose 管理')
            stop_local(args, json_mode=json_mode)
            return 0
        if args.uninstall:
            if args.ssh:
                raise DeployError('暂不支持通过 --ssh 远程卸载；请登录目标服务器后执行 python3 scripts/deploy.py --mode cloud --uninstall')
            mode = args.mode or 'local'
            res = uninstall_local(args, json_mode=json_mode) if mode == 'local' else uninstall_cloud(args, json_mode=json_mode)
            if json_mode:
                print(json.dumps(res, ensure_ascii=False))
            else:
                header = '服务端卸载演练（未修改文件）：' if res.get('dry_run') else '服务端卸载完成：'
                print(header)
                for item in (res.get('would_remove') if res.get('dry_run') else res.get('removed')) or ['无需要清理的项目']:
                    print(f'  - {item}')
                for note in res.get('notes') or []:
                    print(f'提示：{note}')
            return 0
        args = collect_args(args)
        if args.dry_run:
            plan = {'mode': args.mode, 'host': args.host, 'scheme': args.scheme,
                    'port': args.port, 'runtime': args.runtime,
                    'install_dir': args.install_dir, 'ssh': args.ssh}
            if json_mode:
                print(json.dumps({'ok': True, 'dry_run': True, 'plan': plan}, ensure_ascii=False))
            else:
                print('部署计划（dry-run，不执行）：')
                for k, v in plan.items():
                    print(f'  {k}: {v}')
            return 0
        result = deploy(args, json_mode=json_mode)
        if json_mode:
            print(json.dumps(result, ensure_ascii=False))
        else:
            print_success(result)
        return 0
    except DeployError as exc:
        if json_mode:
            print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False))
        else:
            print(f'\n部署失败：{exc}', file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        if json_mode:
            print(json.dumps({'ok': False, 'error': '用户取消'}, ensure_ascii=False))
        else:
            print('\n已取消部署', file=sys.stderr)
        return 130


if __name__ == '__main__':
    sys.exit(main())