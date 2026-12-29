"""生成 Agent 接入说明文档（Markdown）。

文档由服务端在运行时根据当前实例信息动态生成，供不同 Agent 读取后自行调整接入参数。
只包含公开连接信息与接入流程说明，不包含密码、Token、密钥等敏感内容。
"""
import json
import os
from urllib.parse import urlsplit

from .config import APP_VERSION, SERVICE_NAME, auth_required


def configured_public_url() -> str:
    """读取部署时显式配置的 YISHAN_AWC_PUBLIC_URL。"""
    return (os.getenv('YISHAN_AWC_PUBLIC_URL') or '').strip().rstrip('/')


def public_base_url(request_base_url: str) -> str:
    """优先使用部署时写入的 YISHAN_AWC_PUBLIC_URL，否则退回到请求地址。"""
    configured = configured_public_url()
    base = configured or (request_base_url or '').strip().rstrip('/')
    return base or 'http://127.0.0.1:8765'


def fallback_base_url(primary_base_url: str = '') -> str:
    """读取可选的备选地址 YISHAN_AWC_FALLBACK_URL（例如保留的 HTTP + IP 地址）。"""
    configured = (os.getenv('YISHAN_AWC_FALLBACK_URL') or '').strip().rstrip('/')
    primary = (primary_base_url or '').strip().rstrip('/')
    if not configured or (primary and configured == primary):
        return ''
    return configured


def _split_base(base: str) -> dict:
    parts = urlsplit(base)
    scheme = parts.scheme or 'http'
    host = parts.hostname or '127.0.0.1'
    port = parts.port
    if port is None:
        port = 443 if scheme == 'https' else 80
    return {'scheme': scheme, 'host': host, 'port': port}


def render_agent_guide(base_url: str, fallback_url: str = '') -> str:
    base = (base_url or '').strip().rstrip('/')
    fallback = (fallback_url or '').strip().rstrip('/')
    if fallback == base:
        fallback = ''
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
        'preferred_scheme': 'https' if auth_on else 'http',
        'connection_strategy': 'https_preferred_http_fallback' if auth_on else 'local_loopback',
        'fallback_base_url': fallback or None,
        'fallback_onboarding_url': f'{fallback}/agent-onboarding.md' if fallback else None,
        'fallback_events_url': f'{fallback}/api/v1/events' if fallback else None,
        'auto_report_required': True,
        'recommended_client_dir': '~/yishan-awc',
        'client_scripts': {
            'onboard': f'{base}/api/v1/client/onboard.py',
            'agent_cli': f'{base}/api/v1/client/agent_cli.py',
            'mcp_server': f'{base}/api/v1/client/mcp_server.py',
            'skill_template': f'{base}/api/v1/client/SKILL.md',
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
        if scheme == 'https':
            primary_mode_note = (
                '- **接入策略（首选 HTTPS，备选 HTTP + IP）**：本实例已启用 **HTTPS + 域名**（首选推荐模式），'
                '网页、API、接入指引与下方接入命令均统一使用 HTTPS 加密传输。\n'
            )
            if fallback:
                primary_mode_note += (
                    f'- **备选入口保留**：为兼容内网环境或历史客户端，本实例同时保留了 **HTTP + IP** 备选地址 `{fallback}`；'
                    'HTTP 为明文传输，仅建议内网或临时兼容使用，有 HTTPS 条件时请始终优先使用 HTTPS + 域名。\n'
                )
            else:
                primary_mode_note += (
                    '- **备选方案保留**：对于无域名或无证书的内网部署，Yishan_AWC 仍长期保留 **HTTP + IP** 备选接入模式'
                    '（部署与接入时加上 `--scheme http --port 80 --allow-insecure-http` 即可）。\n'
                )
            primary_heading = '首选方式（HTTPS + 域名，推荐）'
        else:
            primary_mode_note = (
                '- **接入策略（首选 HTTPS，备选 HTTP + IP）**：公网场景首选 **HTTPS + 域名**；'
                '当前实例采用的是 **HTTP + IP 备选模式**（适合内网或暂未配置证书的环境，该模式长期保留不废弃）。\n'
                '- 当前实例使用 **HTTP + IP 明文模式**（没有 HTTPS 证书）：管理员密码、会话 Token 与 Agent 密钥'
                '会在网络中明文传输，仅建议内网或测试环境使用；正式公网部署建议新增 HTTPS + 域名（可同时保留 HTTP + IP 作为备选）。\n'
                '- HTTP 模式下 Agent 接入命令已自动附带 `--allow-insecure-http`，这是 `onboard.py` 对非回环 HTTP 地址的显式放行要求。\n'
            )
            primary_heading = '当前实例方式（备选方案：HTTP + IP）'

        fallback_section = ''
        if scheme == 'https' and fallback:
            fb = _split_base(fallback)
            fb_insecure_arg = ' --allow-insecure-http' if fb['scheme'] == 'http' else ''
            fb_onboard_cmd = (
                f"python3 scripts/onboard.py --mode cloud --host {fb['host']} --port {fb['port']} --scheme {fb['scheme']}{fb_insecure_arg} \\\n"
                f'  --agent <AGENT_NAME> --label <INSTANCE_LABEL> --yes --json --wait'
            )
            fallback_section = f"""
### 3.1 备选方式（HTTP + IP，内网 / 旧客户端兼容）

> 若当前环境无法访问 HTTPS 或需要兼容既有 HTTP + IP 接入方式，可使用以下备选地址与命令（HTTP 为明文传输，请优先选择上面的 HTTPS + 域名方式）：

- 备选接入说明：`{fallback}/agent-onboarding.md`
- 备选下载命令：

```bash
python3 -c "import pathlib,urllib.request; d=pathlib.Path.home()/'yishan-awc'; (d/'scripts').mkdir(parents=True,exist_ok=True); [urllib.request.urlretrieve(u,d/p) for u,p in [('{fallback}/api/v1/client/onboard.py','scripts/onboard.py'),('{fallback}/api/v1/client/agent_cli.py','agent_cli.py'),('{fallback}/api/v1/client/mcp_server.py','mcp_server.py')]]"
```

- 备选接入命令：

```bash
{fb_onboard_cmd}
```
"""
        elif scheme == 'https':
            fallback_section = """
### 3.1 备选方式（HTTP + IP，内网 / 无证书环境）

> 正式公网请始终优先使用上方的 **HTTPS + 域名** 方式。若部署在内网且无 TLS 证书，Yishan_AWC 仍保留 **HTTP + IP** 备选模式：服务端使用 `--scheme http --port 80` 部署，客户端接入时使用 `--scheme http --port 80 --allow-insecure-http`。
"""
        else:
            fallback_section = """
### 3.1 升级为首选方式（HTTPS + 域名，可选）

> 当前实例为 **HTTP + IP** 备选模式（内网可直接继续使用，无需废弃）。若后续绑定域名并配置好 TLS 证书，可将服务端 `YISHAN_AWC_PUBLIC_URL` 切换为 `https://你的域名`（并可选将原 HTTP + IP 地址填入 `YISHAN_AWC_FALLBACK_URL` 保留兼容），新接入 Agent 使用 `--scheme https --port 443`（无需 `--allow-insecure-http`）。
"""

        auth_section = f"""## 2. 认证与登录方式

- 本实例已开启认证：**管理员密码登录 + Agent 注册审批制**。
{primary_mode_note}- 网页/管理端登录：使用部署时设置的管理员账号（普通管理员或超级管理员）和密码，登录成功后获得会话 Token。
- Agent 接入：采用 **注册申请 → 人类管理员审批** 流程，不依赖静态密钥：
  1. Agent 调用 `POST {base}/api/v1/agents/enroll` 提交自身名称、实例标签和密钥摘要，状态为 `pending`；
  2. **审批红线（严禁自批）**：提交申请得到 `pending` 后，Agent **必须停下来提示人类管理员在网页「系统管理 → Agent 准入」中批准**；严禁 Agent 自行 SSH 登录服务端、读取 `yishan_awc.env` / `keys.json` 或代管理员运行 `admin_cli.py approve` 自批；
  3. 管理员批准后状态变为 `approved`，Agent 才可通过 `POST {base}/api/v1/events` 上报；
  4. 管理员可随时 `reject` / `revoke`，吊销后 Agent 立即无法上报（HTTP 403）。
- 兼容项：管理员也可以发放 `keys.json` 中的静态 Token，Agent 通过 `--auth token` 接入（静态 Token 仍受服务端认证保护）。

## 3. 获取客户端脚本与接入命令模板（{primary_heading}）

客户端脚本均为纯 Python 标准库实现，零第三方依赖，且可直接从当前服务端下载（无需访问 GitHub）：

1. **确定客户端目录**：统一使用当前用户主目录下的 `yishan-awc`（macOS/Linux 为 `~/yishan-awc`，Windows 为 `%USERPROFILE%\\yishan-awc`）。若该目录已存在 `scripts/onboard.py` 和 `agent_cli.py`，可直接跳到第 2 步；若为新设备，先执行下面这一行跨平台命令下载脚本（Windows 若无 `python3` 可改用 `python`）：

```bash
python3 -c "import pathlib,urllib.request; d=pathlib.Path.home()/'yishan-awc'; (d/'scripts').mkdir(parents=True,exist_ok=True); [urllib.request.urlretrieve(u,d/p) for u,p in [('{base}/api/v1/client/onboard.py','scripts/onboard.py'),('{base}/api/v1/client/agent_cli.py','agent_cli.py'),('{base}/api/v1/client/mcp_server.py','mcp_server.py')]]"
```

2. **执行接入**：切换到该目录（`cd ~/yishan-awc`），把 `AGENT_NAME` 换成你自己的 Agent 名称（例如 `Codex`、`ChatGPT`、`Gemini`、`Antigravity`、`WorkBuddy`、`豆包`），`INSTANCE_LABEL` 换成设备或实例标签，然后运行（`--wait` 会等待管理员审批，最长默认 300 秒；Windows 上若无 `python3` 请用 `python`）：

```bash
{onboard_cmd}
```

提交后若状态为 `pending`，请提示人类管理员在网页「系统管理 → Agent 准入」批准；批准后可以这样复检：

```bash
python3 scripts/onboard.py --verify
```

如果管理员发放的是静态 Token，可用兼容方式接入：

```bash
{token_cmd}
```
{fallback_section}

## 4. 自动上报规则与持久化落点（接入后必做）

**接入通过后，Agent 必须将自动上报规范固化到自身持久化配置中**，确保今后每次新对话都能自动上报、无需用户提醒。服务端提供统一标准模板：`{base}/api/v1/client/SKILL.md`。

### 4.1 三类持久化文件的推荐分工（勿重复拷贝长文，严禁写入任何密钥/密码）

| 文件/机制 | 定位 | 适用 Agent 与落点建议 |
|---|---|---|
| **标准 `SKILL.md`** | **完整操作手册**（按需加载） | 下载 `{base}/api/v1/client/SKILL.md`，将 `<AGENT_NAME>` 替换为自身名称，保存到：`~/.agents/skills/yishan-awc-report/SKILL.md`（Codex / Antigravity / WorkBuddy 等）、`~/.claude/skills/yishan-awc-report/SKILL.md`（Claude Code）或平台内置 Skill（Gemini） |
| **`AGENTS.md` / `CLAUDE.md` / Rules** | **常驻短指针**（3～5 行强提醒） | 写入下方简短触发规则，防止新对话遗忘调用 Skill（不支持 Skill 的工具可直接贴入 `SKILL.md` 正文） |
| **`MEMORY.md` / 长期记忆** | **接入状态事实**（2 行，绝不存密钥） | 记录已接入地址 `{base}`、自身名称与脚本目录 `~/yishan-awc`，避免重复跑 `onboard.py` |

`AGENTS.md` / `CLAUDE.md` 常驻短规则参考：

```markdown
## Yishan_AWC 自动上报
- 已接入 Yishan_AWC（身份：`<AGENT_NAME>`，脚本：`~/yishan-awc/agent_cli.py`）。
- 除寒暄和简单问答外，所有实质性任务必须自动按 `yishan-awc-report` 规范上报 `started → progress/blocked → finished`（全程复用同一 `task_id`）。
- 用户要求不记录的不上报；严禁传敏感信息/密钥；上报失败绝不阻塞主任务。
```

`MEMORY.md` / 长期记忆参考（严禁写入凭据或密码）：

```markdown
- Yishan_AWC 已接入 {base}（身份：`<AGENT_NAME>`，已审批），脚本在 `~/yishan-awc`，凭据在 `~/.yishan_awc/`，实质性任务按 `yishan-awc-report` 自动上报。
```

### 4.2 核心上报规则摘要

- **什么时候报（自动触发）**：除纯寒暄和一句即可答完的简单问答外，凡是**实质性工作任务**（代码开发、调研分析、文档撰写、设计规划、故障排查、部署运维、形成长期结论等），都必须自动按完整生命周期上报（`started → progress / blocked → finished`，全程复用同一 `--task-id`）；用户说「测试自动上报 / 记录任务 / 上报测试」时必须实际执行命令。
- **什么不报（排除与脱敏红线）**：纯寒暄、简单单轮问答及用户明确要求不记录的内容不上报；**只传非敏感信息**，严禁写入密码、Token、API 密钥、私钥或个人隐私。
- **失败兜底（绝不阻塞主任务）**：上报失败（断网、超时、维护或凭据失效）**严禁中断主任务**；失败条目会自动暂存到本地 `~/.yishan_awc/outbox/` 并在网络恢复后补传（也可运行 `agent_cli.py replay`）。

上报命令示例（`~/yishan-awc` 目录下执行，Windows 可用 `python` 代替 `python3`）：

```bash
python3 ~/yishan-awc/agent_cli.py --agent <AGENT_NAME> started --title "任务标题" --summary "任务摘要"
# 保存返回的 task_id，后续步骤必须带上同一个 --task-id
python3 ~/yishan-awc/agent_cli.py --agent <AGENT_NAME> progress --task-id "<task_id>" --title "任务标题" --summary "阶段进展"
python3 ~/yishan-awc/agent_cli.py --agent <AGENT_NAME> blocked --task-id "<task_id>" --title "任务标题" --summary "当前状态" --blocker "阻塞原因" --next-action "下一步建议"
python3 ~/yishan-awc/agent_cli.py --agent <AGENT_NAME> finished --task-id "<task_id>" --title "任务标题" --summary "完成摘要" --status completed --outcome "交付结果"
```

自检命令：

```bash
python3 ~/yishan-awc/agent_cli.py verify
python3 ~/yishan-awc/agent_cli.py show-config
```

## 5. 验收方式

1. `scripts/onboard.py --verify` 返回成功且凭据状态为 `approved`；
2. `agent_cli.py verify` 返回服务可达；
3. 已将第 4 节的「自动上报规则」写入 Agent 自身的持久化规则 / 记忆 / Skill；
4. 成功上报一条 `started → finished` 测试任务，登录后在看板查看，或携带认证头请求 `GET {base}/api/v1/tasks` 看到该任务；
5. 管理员可以在管理端吊销该 Agent，验证后续上报返回 403。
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

## 4. 自动上报规则（接入后必做：固化到持久化规则 / 记忆 / Skill）

**接入通过后，Agent 必须将以下自动上报规则写入自身的持久化规则文件、长期记忆或 Skill**，确保今后每次新对话自动生效：

- **什么时候报**：除纯寒暄和简单问答外，凡实质性工作任务（代码、调研、文档、设计、分析、排障、部署、长期结论等），均自动按 `started → progress / blocked → finished` 上报，后续步骤必须带同一个 `--task-id`。
- **什么不报**：用户明确要求不记录的内容不上报；只传非敏感信息，严禁写入密码、密钥、Token 或个人隐私。
- **失败兜底**：上报失败绝不影响主任务，失败条目会自动写入本地 `outbox` 并在网络恢复后补传。

```bash
python3 ~/yishan-awc/agent_cli.py --agent <AGENT_NAME> started --title "任务标题" --summary "任务摘要"
# 保存返回的 task_id，后续步骤必须带上同一个 --task-id
python3 ~/yishan-awc/agent_cli.py --agent <AGENT_NAME> finished --task-id "<task_id>" \\
  --title "任务标题" --summary "完成摘要" --status completed --outcome "交付结果"

python3 ~/yishan-awc/agent_cli.py verify
python3 ~/yishan-awc/agent_cli.py show-config
```

## 5. 验收方式

1. `scripts/onboard.py --verify` 返回成功；
2. `agent_cli.py verify` 返回服务可达；
3. 已将第 4 节自动上报规则固化到 Agent 自身的持久化规则 / 记忆 / Skill；
4. 成功上报一条 `started → finished` 测试任务，并在看板或 `GET {base}/api/v1/tasks` 中看到该任务。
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

    strategy_rows = ''
    if auth_on:
        strategy_rows = '\n| 接入策略 strategy | 首选 HTTPS + 域名（推荐）；无 HTTPS / 内网环境备选 HTTP + IP |'
        if fallback:
            strategy_rows += (
                f'\n| 备选地址 fallback_url | `{fallback}` |'
                f'\n| 备选接入说明 fallback_onboarding_url | `{fallback}/agent-onboarding.md` |'
            )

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
| 接入验收 approval | `{'registration_approval' if auth_on else 'none'}` |{strategy_rows}

机器可读信息（Agent 可直接解析此 JSON 块）：

```json
{json.dumps(info, ensure_ascii=False, indent=2)}
```

{auth_section}
{uninstall_section}
"""


def render_agent_guide_json(base_url: str, fallback_url: str = '') -> dict:
    """返回给测试或调试使用的结构化接入信息（不含敏感字段）。"""
    auth_on = auth_required()
    base = (base_url or '').strip().rstrip('/')
    fallback = (fallback_url or '').strip().rstrip('/')
    if fallback == base:
        fallback = ''
    return {
        'service': SERVICE_NAME,
        'version': APP_VERSION,
        'base_url': base,
        'auth_required': auth_on,
        'onboarding_url': f'{base}/agent-onboarding.md',
        'fallback_url': fallback or None,
        'fallback_onboarding_url': f'{fallback}/agent-onboarding.md' if fallback else None,
    }
