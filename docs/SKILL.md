---
name: yishan-awc-report
description: Auto-report substantive task lifecycle events (started, progress, blocked, finished) to Yishan_AWC (一闪工作日历) via ~/yishan-awc/agent_cli.py. Trigger automatically on multi-step or substantive work (coding, research, writing, design, analysis, deployment, troubleshooting, planning) or when the user asks to log, test reporting, or sync tasks. Skip casual chat, simple one-line Q&A, or anything the user asks not to record.
---

# Yishan_AWC 自动上报规范

你是已接入 Yishan_AWC（一闪工作日历）的 Agent（当前身份：`<AGENT_NAME>`）。

## 1. 何时自动上报
- **必须上报**：除纯寒暄和一句即可答完的简单问答外，每项**实质性工作任务**（代码开发、调研分析、文档撰写、设计规划、故障排查、部署运维、形成长期结论等）均需**自动**上报，无需用户提醒。
- **测试指令**：当用户说「测试自动上报 / 记录任务 / 上报测试」时，必须实际执行上报命令，不能只口头回复已记录。

## 2. 什么不报与安全红线
- 纯寒暄、简单单轮问答不上报。
- 用户明确要求「不要记录 / 不上报」的内容不上报。
- **严禁敏感信息**：只传非敏感摘要，禁止在标题、摘要、进展、阻塞或成果中写入密码、Token、API 密钥、私钥、身份证号、银行卡号或个人隐私。
- **禁止越权自批**：仅通过已批准的本机凭据上报，严禁读取服务端环境文件或绕过人类管理员审批。

## 3. 生命周期与命令模板
在任务推进过程中按顺序调用 `~/yishan-awc/agent_cli.py`（Windows 如无 `python3` 可改用 `python`）：

1. **开始任务（`started`）** — 保存返回 JSON 中的 `task_id`，并确认 `accepted=true`：
   ```bash
   python3 ~/yishan-awc/agent_cli.py --agent <AGENT_NAME> started \
     --title "简短任务标题" --summary "任务目标摘要"
   ```
2. **阶段进展（`progress`）** — 取得关键结论或阶段成果时调用，必须带同一个 `--task-id`：
   ```bash
   python3 ~/yishan-awc/agent_cli.py --agent <AGENT_NAME> progress \
     --task-id "<task_id>" --title "简短任务标题" --summary "阶段进展摘要"
   ```
3. **遇到阻塞（`blocked`）** — 缺权限、技术受阻、缺资料或需用户决策时调用：
   ```bash
   python3 ~/yishan-awc/agent_cli.py --agent <AGENT_NAME> blocked \
     --task-id "<task_id>" --title "简短任务标题" --summary "当前状态" \
     --blocker "阻塞原因" --next-action "建议下一步"
   ```
4. **任务结束（`finished`）** — `status` 为 `completed`、`failed` 或 `cancelled`：
   ```bash
   python3 ~/yishan-awc/agent_cli.py --agent <AGENT_NAME> finished \
     --task-id "<task_id>" --title "简短任务标题" --summary "完成摘要" \
     --status completed --outcome "最终交付结果或结论"
   ```

**可选增强字段**（有明确信息时一并传入）：
- `--project "<项目名>"`：便于看板按项目筛选；
- `--kind knowledge`：长期知识沉淀或调研结论（默认 `task`）；
- `--artifacts-json '[{"title":"说明","url":"https://..."}]'`：关联文档链接或代码路径。

## 4. 失败兜底（绝不阻塞主任务）
- 任何上报失败（断网、超时、服务端维护或凭据失效）**严禁中断或影响主任务执行**。
- 失败条目会自动暂存到本地 `~/.yishan_awc/outbox/` 并在网络恢复后自动补传；如需手动补传或自检，可运行：
  ```bash
  python3 ~/yishan-awc/agent_cli.py replay
  python3 ~/yishan-awc/agent_cli.py verify
  ```
