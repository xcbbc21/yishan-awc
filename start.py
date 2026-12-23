import json
import os
import pathlib
import secrets
import sys
import uvicorn

ROOT = pathlib.Path(__file__).parent
keys_path = pathlib.Path(os.environ.get('YISHAN_AWC_KEYS_FILE', str(ROOT / 'keys.json'))).expanduser()
if not keys_path.exists():
    keys_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(keys_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump({a: secrets.token_urlsafe(32) for a in ['admin', 'Codex', 'ChatGPT', 'Gemini', 'Antigravity', 'WorkBuddy', '豆包']}, f)
try:
    os.chmod(keys_path, 0o600)
except OSError:
    pass
os.environ['YISHAN_AWC_KEYS'] = keys_path.read_text(encoding='utf-8')

port = int(os.environ.get('YISHAN_AWC_PORT', '8765'))
host = os.environ.get('YISHAN_AWC_HOST', '127.0.0.1').strip() or '127.0.0.1'
db_path = os.environ.get('YISHAN_AWC_DB', str(ROOT / 'data.sqlite3'))
print(f'Python {sys.version.split()[0]} | 数据库: {db_path}')
print(f'凭据文件: {keys_path}')
auth_on = os.environ.get('YISHAN_AWC_REQUIRE_AUTH', '0').strip().lower() in ('1', 'true', 'yes', 'on')
display_host = '127.0.0.1' if host == '0.0.0.0' else host
print(f'服务端只提供 API（监听 {host}:{port}）：接口文档 http://{display_host}:{port}/docs')
if auth_on:
    print('已开启验证：管理员用密码登录（YISHAN_AWC_ADMIN_PASSWORD 初始化普通 admin；YISHAN_AWC_SUPERADMIN_USERNAME/YISHAN_AWC_SUPERADMIN_PASSWORD 初始化超级管理员）')
    print('云端 Agent 接入：运行 scripts/onboard.py 申请白名单，管理员用 scripts/admin_cli.py 审批（详见 docs/客户端接入手册.md）')
else:
    print('本地免验证模式：网页客户端与本地 Agent 免认证直连（云端请设 YISHAN_AWC_REQUIRE_AUTH=1 启用白名单）')
print(f'Agent 接入说明：http://{display_host}:{port}/agent-onboarding.md')
print('启动网页客户端：cd clients/web && npm run dev（或 ./scripts/dev.sh 同时启动 API + Web）')
uvicorn.run('server.app.main:app', host=host, port=port)