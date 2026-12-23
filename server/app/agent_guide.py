"""生成 Agent 接入说明文档（Markdown）。

文档由服务端在运行时根据当前实例信息动态生成，供不同 Agent 读取后自行调整接入参数。
只包含公开连接信息与接入流程说明，不包含密码、Token、密钥等敏感内容。
"""
import json
import os
from urllib.parse import urlsplit

from .config import APP_VERSION, SERVICE_NAME, auth_required


def public_base_url(request_base_url: str) -> str:
    """优先使用部署时写入的 YISHAN_AWC_PUBLIC_URL，否则退回到请求地址。"""
    configured = (os.getenv('YISHAN_AWC_PUBLIC_URL') or '').strip().rstrip('/')
    base = configured or (request_base_url or '').strip().rstrip('/')
    return base or 'http://127.0.0.1:8765'


def _split_base(base: str) -> dict:
    parts = urlsplit(base)
    scheme = parts.scheme or 'http'
    host = parts.hostname or '127.0.0.1'
    port = parts.port
    if port is None:
        port = 443 if scheme == 'https' else 80
    return {'scheme': scheme, 'host': host, 'port': port}


def render_agent_guide(base_url: str) -> str:
    base = (base_url or '').strip().rstrip('/')
    auth_on = auth_required()
    parts = _split_base(base)
    host = parts['host']
    port = parts['port']
    scheme = parts['scheme']

    info = {
        'service': SERVICE_NAME,
        'version': APP_VERSION,
        'base_url': base,
        'scheme': scheme,
        'host': host,
        'port': port,
        'health_url': f'{base}/health',
        'enroll_url': f'{base}/api/v1/agents/enroll',
        'events_url': f'{base}/api/v1/events',
        'auth_required': auth_on,
        'auth_mode': 'password_login+agent_registration_approval' if auth_on else 'none',
        'login': 'admin_password' if auth_on else 'none',
        'approval': 'registration_approval' if auth_on else 'none',
        'static_token_supported': auth_on,
        'insecure_http': scheme == 'http',
        'recommended_client_dir': '~/yishan-awc',
        'client_scripts': {
            'onboard': f'{base}/api/v1/client/onboard.py',
            'agent_cli': f'{base}/api/v1/client/agent_cli.py',
            'mcp_server': f'{base}/api/v1/client/mcp_server.py',
        },
        'uninstall_command': 'python3 scripts/onboard.py --uninstall',
    }

    if auth_on:
        mode = 'cloud'
        cloud_port_arg = f' --port {port}'
        insecure_arg = ' --allow-insecure-http' if scheme == 'http' else ''
        onboard_cmd = (
            f'python3 scripts/onboard.py --mode cloud --host {host}{cloud_port_arg} --scheme {scheme}{insecure_arg} \\\n'
            f'  --agent <AGENT_NAME> --label <INSTANCE_LABEL> --yes --json --wait'
        )
        token_cmd = (
            f'python3 scripts/onboard.py --mode cloud --host {host}{cloud_port_arg} --scheme {scheme}{insecure_arg} \\\n'
            f'  --agent <AGENT_NAME> --label <INSTANCE_LABEL> --auth token --token-stdin --yes --json'
        )
        http_warning = ''
        if scheme == 'http':
            http_warning = (
                '- 当前实例使用 **HTTP + IP 明文模式**（没有 HTTPS 证书）：管理员密码、会话 Token 与 Agent 密钥'
                '会在网络中明文传输，仅建议内网或测试环境使用；正式公网部署请改用 HTTPS 域名。\n'
                '- HTTP 模式下 Agent 接入命令已自动附带 `--allow-insecure-http`，这是 `onboard.py` 对非回环 HTTP 地址的显式放行要求。\n'
            )
        auth_section = f"""## 2. 认证与登录方式

- 本实例已开启认证：**管理员密码登录 + Agent 注册审批制**。
{http_warning}- 网页/管理端登录：使用部署时设置的管理员账号（普通管理员或超级管理员）和密码，登录成功后获得会话 Token。
- Agent 接入：采用 **注册申请 → 管理员审批** 流程，不依赖静态密钥：
  1. Agent 调用 `POST {base}/api/v1/agents/enroll` 提交自身名称、实例标签和密钥摘要，状态为 `pending`；
  2. 管理员使用 `scripts/admin_cli.py`（或在管理端）批准（`approve`）后状态变为 `approved`；
  3. Agent 之后才可通过 `POST {base}/api/v1/events` 上报；
  4. 管理员可随时 `reject` / `revoke`，吊销后 Agent 立即无法上报（HTTP 403）。
- 兼容项：管理员也可以发放 `keys.json` 中的静态 Token，Agent 通过 `--auth token` 接入（静态 Token 仍受服务端认证保护）。

## 3. 获取客户端脚本与接入命令模板（Windows / macOS / Linux 通用）

客户端脚本均为纯 Python 标准库实现，零第三方依赖，且可直接从当前服务端下载（无需访问 GitHub）：

1. **确定客户端目录**：统一使用当前用户主目录下的 `yishan-awc`（macOS/Linux 为 `~/yishan-awc`，Windows 为 `%USERPROFILE%\\yishan-awc`）。若该目录已存在 `scripts/onboard.py` 和 `agent_cli.py`，可直接跳到第 2 步；若为新设备，先执行下面这一行跨平台命令下载脚本（Windows 若无 `python3` 可改用 `python`）：

```bash
python3 -c "import pathlib,urllib.request; d=pathlib.Path.home()/'yishan-awc'; (d/'scripts').mkdir(parents=True,exist_ok=True); [urllib.request.urlretrieve(u,d/p) for u,p in [('{base}/api/v1/client/onboard.py','scripts/onboard.py'),('{base}/api/v1/client/agent_cli.py','agent_cli.py'),('{base}/api/v1/client/mcp_server.py','mcp_server.py')]]"
```

2. **执行接入**：切换到该目录（`cd ~/yishan-awc`），把 `AGENT_NAME` 换成你自己的 Agent 名称（例如 `Codex`、`ChatGPT`、`Gemini`、`Antigravity`、`WorkBuddy`、`豆包`），`INSTANCE_LABEL` 换成设备或实例标签，然后运行（`--wait` 会等待管理员审批，最长默认 300 秒；Windows 上若无 `python3` 请用 `python`）：

```bash
{onboard_cmd}
```

提交后若状态为 `pending`，需要管理员在服务端批准；批准后可以这样复检：

```bash
python3 scripts/onboard.py --verify
```

如果管理员发放的是静态 Token，可用兼容方式接入：

```bash
{token_cmd}
```

## 4. 上报与自检

接入成功后，Agent 使用 `agent_cli.py` 或 `mcp_server.py` 按任务生命周期上报（`started → progress / blocked → finished`）：

```bash
python3 agent_cli.py --agent <AGENT_NAME> started --title "任务标题" --summary "任务摘要"
# 保存返回的 task_id，后续步骤必须带上同一个 --task-id
python3 agent_cli.py --agent <AGENT_NAME> finished --task-id "<task_id>" \\
  --title "任务标题" --summary "完成摘要" --status completed --outcome "交付结果"
```

自检命令：

```bash
python3 agent_cli.py verify
python3 agent_cli.py show-config
```

## 5. 验收方式

1. `scripts/onboard.py --verify` 返回成功且凭据状态为 `approved`；
2. `agent_cli.py verify` 返回服务可达；
3. 成功上报一条 `started` 测试事件，登录后在看板查看，或携带认证头请求 `GET {base}/api/v1/tasks` 看到该任务；
4. 管理员可以在管理端吊销该 Agent，验证后续上报返回 403。
"""
    else:
        mode = 'local'
        onboard_cmd = (
            f'python3 scripts/onboard.py --mode local --port {port} --agent <AGENT_NAME> --yes --json'
        )
        auth_section = f"""## 2. 认证与登录方式

- 本实例是本地部署，**免认证**：网页客户端与本地 Agent 均可直接访问 `127.0.0.1` 上的服务，不需要密码或 Token。
- 不要把这个免认证服务暴露到公网；如需公网访问，请重新按云端方式部署并开启认证。

## 3. Agent 接入命令模板

在项目根目录，把 `AGENT_NAME` 换成你自己的 Agent 名称（例如 `Codex`、`ChatGPT`、`Gemini`、`Antigravity`、`WorkBuddy`、`豆包`），然后运行：

```bash
{onboard_cmd}
```

完成后自检：

```bash
python3 scripts/onboard.py --verify
```

## 4. 上报与自检

```bash
python3 agent_cli.py --agent <AGENT_NAME> started --title "任务标题" --summary "任务摘要"
# 保存返回的 task_id，后续步骤必须带上同一个 --task-id
python3 agent_cli.py --agent <AGENT_NAME> finished --task-id "<task_id>" \\
  --title "任务标题" --summary "完成摘要" --status completed --outcome "交付结果"

python3 agent_cli.py verify
python3 agent_cli.py show-config
```

## 5. 验收方式

1. `scripts/onboard.py --verify` 返回成功；
2. `agent_cli.py verify` 返回服务可达；
3. 成功上报一条 `started` 测试事件，并在看板或 `GET {base}/api/v1/tasks` 中看到该任务。
"""

    if auth_on:
        uninstall_section = """## 6. 卸载与断开接入

1. **本机卸载**：删除接入配置与当前 profile 凭据，并在没有其他 profile 时清理离线 outbox：

```bash
python3 scripts/onboard.py --uninstall
```

先预览将删除的内容可加 `--dry-run`；非默认 profile 请加 `--profile <NAME>`；输出结构化结果可加 `--json`。

2. **Agent 侧清理**：从 MCP 客户端配置中移除 `yishan_awc` 条目（如 `mcpServers.yishan_awc`），并删除为本服务创建的规则 / 技能文件（如 `~/.agents/skills/` 下的相关目录）。

3. **云端白名单**：本机卸载不会删除服务端记录，请管理员执行以下任一命令（或登录管理端操作）：

```bash
python3 scripts/admin_cli.py --endpoint BASE_URL revoke <AGENT_ID>       # 吊销，保留记录
python3 scripts/admin_cli.py --endpoint BASE_URL delete-agent <AGENT_ID>  # 彻底删除
```

   如使用静态 Token，请管理员从服务端 `keys.json` / `YISHAN_AWC_KEYS` 移除对应密钥并重启服务。
""" .replace('BASE_URL', base)
    else:
        uninstall_section = """## 6. 卸载与断开接入

1. **本机卸载**：删除接入配置与当前 profile 凭据，并在没有其他 profile 时清理离线 outbox：

```bash
python3 scripts/onboard.py --uninstall
```

先预览将删除的内容可加 `--dry-run`；输出结构化结果可加 `--json`。

2. **Agent 侧清理**：从 MCP 客户端配置中移除 `yishan_awc` 条目（如 `mcpServers.yishan_awc`），并删除为本服务创建的规则 / 技能文件（如 `~/.agents/skills/` 下的相关目录）。

3. **本地服务端**：本地部署免认证，没有 Agent 白名单记录需要清理；如需停止本地 API，运行 `python3 scripts/deploy.py --mode local --stop`。
"""

    return f"""# Yishan_AWC Agent 接入说明（服务端自动生成）

> 本文件由服务端根据当前实例配置生成，只包含公开的连接信息与接入步骤，**不包含任何密码、Token 或密钥**。
> 服务端地址或认证配置变更后，请重新读取本文件。

## 1. 服务连接信息

| 字段 | 值 |
|---|---|
| 服务标识 service | `{SERVICE_NAME}` |
| 版本 version | `{APP_VERSION}` |
| 部署方式 mode | `{mode}` |
| 服务地址 base_url | `{base}` |
| 主机 host | `{host}` |
| 端口 port | `{port}` |
| 协议 scheme | `{scheme}` |
| 健康检查 health_url | `{base}/health` |
| 事件上报 events_url | `{base}/api/v1/events` |
| 白名单申请 enroll_url | `{base}/api/v1/agents/enroll` |
| 接入验收 approval | `{'registration_approval' if auth_on else 'none'}` |

机器可读信息（Agent 可直接解析此 JSON 块）：

```json
{json.dumps(info, ensure_ascii=False, indent=2)}
```

{auth_section}
{uninstall_section}
"""


def render_agent_guide_json(base_url: str) -> dict:
    """返回给测试或调试使用的结构化接入信息（不含敏感字段）。"""
    auth_on = auth_required()
    base = (base_url or '').strip().rstrip('/')
    return {
        'service': SERVICE_NAME,
        'version': APP_VERSION,
        'base_url': base,
        'auth_required': auth_on,
        'onboarding_url': f'{base}/agent-onboarding.md',
    }