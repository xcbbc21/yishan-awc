# Yishan_AWC

Yishan_AWC 是一套面向 AI Agent 的工作日历与任务上报系统，采用服务端与客户端解耦架构：

- `server/`：FastAPI + SQLite，纯 API 服务，负责接收上报、维护任务状态与提供查询/管理接口。
- `clients/web/`：Vue 3 + TypeScript + Vite Web 客户端，只通过 HTTP 接口读写数据。
- `contracts/openapi.json`：服务端与客户端共同遵守的 OpenAPI 接口契约。

架构图见 `docs/architecture.svg`；项目结构与工作流程图见 `docs/project-structure.svg`、`docs/workflow.svg`。

## 部署与接入

- **服务端部署**统一使用终端脚本 `python3 scripts/deploy.py`：
  - 支持本地部署、云端部署；云端可在服务器本机执行，也可从本地通过 SSH 远程执行。
  - 云端支持 **HTTPS 域名** 与 **HTTP + IP** 两种访问模式。
  - 运行方式支持 Docker（Compose + Caddy）或 native（venv + systemd + Nginx）；Docker 为可选项。
  - 人工运行进入逐步向导；Agent 可使用 `--yes --json` 或 `--config-stdin` 非交互自动部署。
- **认证与登录**：本地部署免认证；云端使用管理员密码登录 + Agent 注册审批制，静态 Token 作为兼容项。
- **Agent 接入说明**：服务端部署成功后自动生成 `GET /agent-onboarding.md`，包含当前实例的真实地址、端口、认证与注册审批方式及接入命令模板；不包含密码、Token 或密钥。**策略统一为：首选 HTTPS + 域名，无 HTTPS / 内网环境保留 HTTP + IP 作为备选**（可通过 `YISHAN_AWC_FALLBACK_URL` 与 HTTPS 并存）。网页「系统管理 → Agent 准入」顶部支持**一键复制完整地址**。
- **给人看的文档**：
  - 服务端部署手册：`docs/服务端部署手册.md`
  - 客户端接入手册：`docs/客户端接入手册.md`

## 目录结构

```text
Yishan_AWC/
├── server/                  # 服务端（FastAPI + SQLite，纯 API）
│   ├── app/                 #   config / db / migrations / security / schemas / services / api
│   └── tests/               #   服务端契约测试
├── contracts/openapi.json   # OpenAPI 接口契约快照
├── clients/web/             # Web 客户端（Vue 3 + TypeScript + Vite）
├── scripts/                 # deploy.py、dev.sh、onboard.py、admin_cli.py、backup_db.py、export_openapi.py
├── deploy/                  # Docker Compose / Caddy / 环境变量示例 / 镜像构建文件
├── agent_cli.py             # Agent 命令行上报工具（标准库）
├── mcp_server.py            # MCP 服务入口（stdio）
├── start.py                 # 服务端 API 启动入口
└── docs/                    # 架构图、结构图、工作流程图、服务端与客户端手册
```

## 快速开始

在项目根目录执行：

```bash
python3 scripts/deploy.py
```

按向导选择本地或云端部署，部署完成后终端会打印：

- 访问地址
- 健康检查地址（`/health`）
- Agent 接入说明地址（`/agent-onboarding.md`）
- 管理员账号提示

详细参数和流程见 `docs/服务端部署手册.md`。

## 本地开发

前置：Python 3.11+；Web 前端需要 Node.js 20+ 与 npm。以下命令均在项目根目录执行：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt

# 一条命令同时启动 API（8765）与 Web 开发服务器（5173，自动代理 /api）
./scripts/dev.sh
# 浏览器打开 http://127.0.0.1:5173
```

也可以分开启动：

```bash
.venv/bin/python start.py              # API：http://127.0.0.1:8765/docs
cd clients/web && npm run dev          # Web：http://127.0.0.1:5173
```

- 本地默认免认证，只监听 `127.0.0.1`，请勿直接暴露公网。
- 需要本地开启登录时，可在启动前设置 `YISHAN_AWC_REQUIRE_AUTH=1` 和 `YISHAN_AWC_ADMIN_PASSWORD`（至少 8 位）。
- 端口被占用时：`API_PORT=8780 WEB_PORT=5174 ./scripts/dev.sh`。
- 前端生产构建：`cd clients/web && npm run build`（产物在 `clients/web/dist/`）。
- 本地部署启动的 API 可用 `python3 scripts/deploy.py --mode local --stop` 停止；服务端完整卸载可使用 `python3 scripts/deploy.py --mode local|cloud --uninstall`（支持 `--dry-run` 预览，默认保留数据库，加 `--purge-data` 连同数据一起删除）。

## 功能概览

- **解耦架构**：服务端只返回 JSON，不托管网页静态资源；Web 客户端通过 `/api/v1` 接口访问。
- **日历视图**：月 / 周 / 日三种视图；上一段 / 下一段 / 今天导航；左侧 Agent 与项目筛选、跨日未结事项；右侧每日工作与任务详情。
- **统计口径**：日格展示去重任务数与当日最新事件状态摘要，事件数单独标识；全月统计按 `task_id` 去重；区分当日事件状态与任务当前状态。
- **时间与安全**：日期归属和展示固定按 `Asia/Shanghai`；数据以纯文本渲染；产出链接仅允许 `http:` / `https:` / `mailto:`。
- **刷新与状态**：手动刷新 + 页面可见时每 60 秒自动刷新；包含加载、空态、错误态与认证失效提示。
- **搜索**：按标题、摘要、成果、阻塞、下一步全局搜索，可叠加 Agent / 项目筛选。
- **任务详情与折叠**：任务卡片默认折叠，支持展开/收起、切换日期重置；批量模式自动展开全部卡片；完整事件时间轴包含迟到标记。
- **日志删除**：支持单条删除、删最后一条连同任务移除、整任务删除、跨日 / 按日 / 按任务批量删除，均需二次确认并写入审计日志。
- **布局稳定**：页面级滚动条槽预留 + 详情栏限高，切换日期或内容变化时日历网格保持稳定。

## Agent 接入

### 读取服务端生成的接入说明

让 Agent 先读取：

```text
https://你的域名/agent-onboarding.md          # 云端 HTTPS（首选）
http://服务器IP/agent-onboarding.md           # 云端 HTTP + IP（备选 / 内网保留）
http://127.0.0.1:8765/agent-onboarding.md     # 本地部署
```

也可以登录管理后台，打开「系统管理 → Agent 准入」，直接在顶部卡片一键复制完整的 `agent-onboarding.md` 地址（HTTPS 与 HTTP + IP 并存时会分别列出，优先复制 HTTPS）。

文档内含服务地址、主机、端口、协议、认证与审批方式、接入命令模板，以及机器可读 JSON 块。

### 使用 onboard.py 接入

接入脚本：`scripts/onboard.py`。交互运行：

```bash
python3 scripts/onboard.py
```

常用非交互示例：

```bash
# 本地部署（免认证）
python3 scripts/onboard.py --mode local --port 8765 --agent 豆包 --yes

# 云端 HTTPS：提交白名单申请，--wait 可等待管理员审批（最长默认 300 秒）
python3 scripts/onboard.py --mode cloud --host calendar.example.com \
  --agent 豆包 --label 我的Mac --yes --wait

# 云端 HTTP + IP（默认 80 端口；其它端口替换 --port）
python3 scripts/onboard.py --mode cloud --host 1.2.3.4 --port 80 \
  --scheme http --allow-insecure-http --agent 豆包 --label 我的Mac --yes --wait

# 已有静态 Token（兼容方式）
python3 scripts/onboard.py --mode cloud --host calendar.example.com \
  --agent Codex --auth token --token-stdin --yes

# 校验配置 / 脱敏查看配置
python3 scripts/onboard.py --verify
python3 scripts/onboard.py --show
```

说明：

- 云端默认认证方式为「注册申请 → 管理员审批」：脚本生成随机密钥并提交申请，状态为 `pending`；管理员批准后变为 `approved`，之后才能上报。`pending` 时脚本退出码为 `4`。
- 管理员可使用 `scripts/admin_cli.py` 执行 `pending / approve / reject / revoke / agents` 等操作。
- 状态拒绝或吊销后上报返回 `403`。
- 客户端配置文件位于 `~/.yishan_awc/config.json`，凭据位于 `~/.yishan_awc/credentials.json`（权限 `600`，服务端只存密钥哈希）；可使用 `YISHAN_AWC_CONFIG` 覆盖配置路径。
- 断开/卸载本机接入：`python3 scripts/onboard.py --uninstall`（先用 `--dry-run` 预览）；云端白名单记录请管理员用 `admin_cli.py revoke <agent_id>` 或 `delete-agent <agent_id>` 清理；同时移除 Agent 客户端的 MCP 配置和规则文件。
- 完整步骤见 `docs/客户端接入手册.md`。

## Agent 上报

上报入口：`POST /api/v1/events`（`Authorization: Bearer <Agent密钥或静态Token>`）。事件生命周期：

`started → progress / blocked → finished`

### 命令行上报

`agent_cli.py` 会自动读取 `~/.yishan_awc/config.json`（以下命令在项目根目录执行）：

```bash
# 1）开始任务：返回 task_id，请保存
python3 agent_cli.py --agent 豆包 started \
  --title "部署接口文档" --summary "开始整理服务端部署步骤"

# 2）进展：必须带同一个 task-id
python3 agent_cli.py --agent 豆包 progress --task-id "<task_id>" \
  --title "部署接口文档" --summary "已完成环境变量与启动章节"

# 3）阻塞：blocker 与 next-action 必填
python3 agent_cli.py --agent 豆包 blocked --task-id "<task_id>" \
  --title "部署接口文档" --summary "等待域名解析" \
  --blocker "域名 A 记录尚未生效" --next-action "联系域名管理员确认解析"

# 4）结束：status 为 completed / failed / cancelled，outcome 记录成果
python3 agent_cli.py --agent 豆包 finished --task-id "<task_id>" \
  --title "部署接口文档" --summary "文档已完成" \
  --status completed --outcome "输出 docs/服务端部署手册.md"

# 自检与配置查看
python3 agent_cli.py verify
python3 agent_cli.py show-config

# 补报离线队列
python3 agent_cli.py replay
python3 agent_cli.py replay --replay-all
```

上报规则与可靠性：

- `started` 创建任务并生成 `task_id`；`progress / blocked` 必须携带同一 `task-id`；`finished` 进入终态。
- 事件发送前会先写入本机 outbox（`~/.yishan_awc/outbox`，不保存密钥）；网络失败或服务端异常时保留待补报，并按退避策略重试。
- 服务端明确拒绝（4xx）的条目进入 `rejected/`，不会自动重试。
- 迟到的状态事件会保留在时间轴中但不更新任务快照；非法状态流转返回 `409` 并记入审计日志。
- 只上报完成任务追踪所需的非敏感信息，不要上报密码、Token、个人隐私等数据。

### 接入 MCP

MCP 服务入口是项目根目录的 `mcp_server.py`，通过 stdio 与桌面客户端通信，内部调用 `agent_cli.py`。先完成上面的 `onboard.py` 接入，再在客户端注册：

```json
{
  "mcpServers": {
    "yishan_awc": {
      "command": "python3",
      "args": ["/绝对路径/Yishan_AWC/mcp_server.py", "--agent", "ChatGPT"]
    }
  }
}
```

> 请把 `/绝对路径/Yishan_AWC/mcp_server.py` 替换为项目在本机的实际绝对路径。`--agent` 需要与接入时使用的 Agent 名称一致。

注册后提供 4 个工具：

- `yishan_awc_report_started`
- `yishan_awc_report_progress`
- `yishan_awc_report_blocked`
- `yishan_awc_report_finished`

### 客户端环境变量覆盖

优先级：命令行参数 > 环境变量 > `~/.yishan_awc/config.json`。

| 变量 | 作用 |
|---|---|
| `YISHAN_AWC_CONFIG` | 客户端配置文件路径 |
| `YISHAN_AWC_ENDPOINT` | 覆盖上报地址 |
| `YISHAN_AWC_AGENT` | 覆盖 Agent 名称 |
| `YISHAN_AWC_PROFILE` | 凭据 profile，默认 `default` |
| `YISHAN_AWC_CREDENTIALS_FILE` | 覆盖凭据文件路径 |
| `YISHAN_AWC_KEYS_FILE` | 覆盖静态 `keys.json` 路径 |
| `YISHAN_AWC_OUTBOX_DIR` | 覆盖离线 outbox 目录 |
| `YISHAN_AWC_ALLOWED_HOSTS` | 允许访问的 HTTPS 域名，逗号分隔 |

安全限制：非回环地址仅允许 HTTPS；HTTP 仅允许在 `onboard.py --allow-insecure-http` 显式写入配置后使用。

## 管理员与权限

角色层级：`super_admin` > `admin` > `agent` > `local`。

- 普通管理员 `admin`：登录、查看数据、删除日志、审批 / 拒绝 / 吊销 Agent。
- 超级管理员 `super_admin`：拥有普通管理员权限，并可管理管理员账号、吊销全部会话、查看系统状态、彻底删除 Agent。
- 首次启动会根据部署时设置的环境变量创建超级管理员与普通管理员账号。

管理员命令行工具：`scripts/admin_cli.py`。登录状态保存在 `~/.yishan_awc/admin_session.json`（权限 `600`）。

在项目根目录执行：

```bash
# 登录（https 示例；HTTP + IP 模式把 endpoint 换成 http://服务器IP）
printf '%s\n' '管理员密码' | \
  python3 scripts/admin_cli.py --endpoint https://你的域名 login \
    --username superadmin --password-stdin

python3 scripts/admin_cli.py --endpoint https://你的域名 whoami

# Agent 审批
python3 scripts/admin_cli.py --endpoint https://你的域名 pending
python3 scripts/admin_cli.py --endpoint https://你的域名 approve <agent_id>
python3 scripts/admin_cli.py --endpoint https://你的域名 reject <agent_id>
python3 scripts/admin_cli.py --endpoint https://你的域名 revoke <agent_id>
python3 scripts/admin_cli.py --endpoint https://你的域名 agents --status approved

# 超级管理员：账号管理、会话吊销、系统状态
python3 scripts/admin_cli.py --endpoint https://你的域名 users list
printf '%s\n' '新密码' | \
  python3 scripts/admin_cli.py --endpoint https://你的域名 users set-password ops --password-stdin
python3 scripts/admin_cli.py --endpoint https://你的域名 revoke-sessions
python3 scripts/admin_cli.py --endpoint https://你的域名 system
```

## 接口一览

服务端只提供 API 与接口文档。本地模式默认开放 `/docs` 与 `/openapi.json`，云端开启认证后默认关闭公网文档暴露（如需开启可设 `YISHAN_AWC_EXPOSE_DOCS=1`）；契约快照在 `contracts/openapi.json`。

| 方法 | 路径 | 权限 | 说明 |
|---|---|---|---|
| GET | `/health` | 无 | 返回 `ok / service / version / schema_version / auth_required` |
| GET | `/agent-onboarding.md` | 无 | 服务端动态生成的 Agent 接入说明（公开只读，不含敏感信息） |
| POST | `/api/v1/events` | Agent Bearer（免验证时无需） | 上报任务事件 |
| GET | `/api/v1/events` | admin（免验证时开放） | 查询事件，支持 `task_id / agent / project / event_type / q / from / to / limit / offset` |
| DELETE | `/api/v1/events/{event_id}` | admin（免验证时开放） | 删除单条日志并重算任务快照 |
| POST | `/api/v1/events/batch-delete` | admin（免验证时开放） | 批量删除日志，请求体 `{"event_ids":["..."]}` |
| GET | `/api/v1/tasks` | admin（免验证时开放） | 查询任务，支持 `agent / project / status / q / from / to / limit / offset` |
| GET | `/api/v1/tasks/{task_id}` | admin（免验证时开放） | 单个任务快照与事件时间轴 |
| DELETE | `/api/v1/tasks/{task_id}` | admin（免验证时开放） | 删除任务及其全部日志 |
| GET | `/api/v1/audit` | admin（免验证时开放） | 最近审计记录 |
| POST | `/api/v1/auth/login` | 无 | 管理员密码登录，返回会话 Token |
| POST | `/api/v1/auth/logout` | Bearer | 撤销当前会话 |
| GET | `/api/v1/auth/me` | Bearer（免验证时可匿名） | 当前身份、角色、认证方式与过期时间 |
| POST | `/api/v1/agents/enroll` | 无（按 IP 限流） | 申请加入 Agent 白名单 |
| GET | `/api/v1/agents/enroll/{agent_id}` | Agent Bearer | 查询白名单申请状态 |
| GET | `/api/v1/agents/me` | Agent Bearer | 当前已批准 Agent 的身份信息 |
| GET | `/api/v1/admin/agents` | admin | 查看 Agent 白名单 |
| POST | `/api/v1/admin/agents/{agent_id}/approve` | admin | 批准 Agent |
| POST | `/api/v1/admin/agents/{agent_id}/reject` | admin | 拒绝申请 |
| POST | `/api/v1/admin/agents/{agent_id}/revoke` | admin | 吊销已批准 Agent |
| DELETE | `/api/v1/admin/agents/{agent_id}` | super_admin | 彻底删除 Agent 记录 |
| GET / POST | `/api/v1/admin/users` | super_admin | 管理员账号列表 / 创建 |
| PATCH / DELETE | `/api/v1/admin/users/{username}` | super_admin | 修改 / 删除管理员账号 |
| POST | `/api/v1/admin/sessions/revoke-all` | super_admin | 吊销全部会话 Token |
| GET | `/api/v1/admin/system` | super_admin | 系统状态与数据计数 |

权限说明：

- `YISHAN_AWC_REQUIRE_AUTH` 默认关闭（本地模式），查询接口无需密钥；开启后（云端模式）查询接口需要管理员身份，Agent 上报需要有效 Agent 凭据。
- 携带有效 Agent Token 的上报归属对应 Agent；免验证模式下未带有效凭据的写入归属 `local`。
- 任务归属冲突返回 `403`；非法状态流转返回 `409`。

## 自动化测试

```bash
# 服务端契约测试
.venv/bin/python server/tests/test_contract.py

# Web 客户端
cd clients/web
npm run typecheck
npm run test:unit
npm run test:e2e
```

- 服务端测试校验实际接口与 `contracts/openapi.json` 一致，并校验服务端不托管 HTML。
- Web 测试覆盖类型检查、核心日历逻辑单测以及 Playwright 端到端流程。
- 修改服务端接口后，执行 `.venv/bin/python scripts/export_openapi.py` 更新契约，再运行 `cd clients/web && npm run gen:api` 更新前端类型。

## 开源协议

本项目采用 [MIT License](LICENSE) 开源。