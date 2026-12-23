#!/usr/bin/env python3
"""Yishan_AWC · MCP 服务（标准库，stdio JSON-RPC）

供 ChatGPT 桌面端及其他 MCP 客户端调用，通过 agent_cli.py 将工作日志上报到 Yishan_AWC
服务端（地址与凭据来自 ~/.yishan_awc/config.json 或环境变量）。
不读取/输出任何密钥。

可用 `--agent <名称>` 或环境变量 `YISHAN_AWC_MCP_AGENT` 指定已配置凭据的 Agent。
"""
import argparse
import json
import os
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent
AGENT_CLI = ROOT / 'agent_cli.py'
DEFAULT_AGENT = 'ChatGPT'
# 未显式指定 Agent 时，由 agent_cli 读取 ~/.yishan_awc/config.json（或静态 keys.json）。
# 显式设置 YISHAN_AWC_MCP_AGENT 或 --agent 时才覆盖。
AGENT = (os.environ.get('YISHAN_AWC_MCP_AGENT') or '').strip() or None
PROTOCOL_VERSION = '2025-06-18'
SERVER_INFO = {'name': 'yishan_awc', 'version': '0.5.0'}

INSTRUCTIONS = (
    'Yishan_AWC 自动上报（本机）。除寒暄和简单问答外，每项实质性用户任务'
    '（调研、代码、文档、设计、分析、排障、长期结论等）都必须使用本服务记录非敏感工作日志：'
    '1) 开始时调用 yishan_awc_report_started，检查返回 JSON 的 accepted=true 并保存 task_id；'
    '2) 重要进展调用 yishan_awc_report_progress；3) 遇阻调用 yishan_awc_report_blocked；'
    '4) 结束时调用 yishan_awc_report_finished（status 为 completed/failed/cancelled）。'
    '后续调用必须带同一 task_id。用户说“测试自动上报 / 记录任务 / 上报测试”时，'
    '必须实际调用工具，不能只口头回答已记录。用户明确要求不记录的内容不上报；'
    '只传非敏感信息，禁止密码、密钥、令牌、个人隐私。上报失败不要影响主任务。'
)

TOOLS = [
    {
        'name': 'yishan_awc_report_started',
        'description': '在开始一项新的实质性用户工作时调用，创建 Yishan_AWC 任务并返回 task_id。用户要求“测试自动上报/记录任务”时也必须调用。',
        'inputSchema': {
            'type': 'object',
            'properties': {
                'title': {'type': 'string', 'description': '简短标题（不含敏感信息）'},
                'summary': {'type': 'string', 'description': '简短摘要（不含敏感信息）'},
            },
            'required': ['title', 'summary'],
            'additionalProperties': False,
        },
    },
    {
        'name': 'yishan_awc_report_progress',
        'description': '在任务取得重要进展或形成关键结论时调用；必须使用开始上报返回的 task_id。',
        'inputSchema': {
            'type': 'object',
            'properties': {
                'task_id': {'type': 'string', 'description': 'yishan_awc_report_started 返回的 task_id'},
                'title': {'type': 'string', 'description': '简短标题'},
                'summary': {'type': 'string', 'description': '进展摘要'},
            },
            'required': ['task_id', 'title', 'summary'],
            'additionalProperties': False,
        },
    },
    {
        'name': 'yishan_awc_report_blocked',
        'description': '在任务遇到权限不足、技术障碍、资料缺失或需要用户决策时调用；必须提供阻塞原因与下一步行动。',
        'inputSchema': {
            'type': 'object',
            'properties': {
                'task_id': {'type': 'string', 'description': 'yishan_awc_report_started 返回的 task_id'},
                'title': {'type': 'string', 'description': '简短标题'},
                'summary': {'type': 'string', 'description': '当前情况摘要'},
                'blocker': {'type': 'string', 'description': '阻塞原因'},
                'next_action': {'type': 'string', 'description': '建议的下一步行动'},
            },
            'required': ['task_id', 'title', 'summary', 'blocker', 'next_action'],
            'additionalProperties': False,
        },
    },
    {
        'name': 'yishan_awc_report_finished',
        'description': '在任务结束时调用，记录最终状态与成果；必须使用开始上报返回的 task_id。',
        'inputSchema': {
            'type': 'object',
            'properties': {
                'task_id': {'type': 'string', 'description': 'yishan_awc_report_started 返回的 task_id'},
                'title': {'type': 'string', 'description': '简短标题'},
                'summary': {'type': 'string', 'description': '完成摘要'},
                'status': {'type': 'string', 'enum': ['completed', 'failed', 'cancelled'], 'description': '最终状态'},
                'outcome': {'type': 'string', 'description': '交付结果或结论'},
            },
            'required': ['task_id', 'title', 'summary', 'status', 'outcome'],
            'additionalProperties': False,
        },
    },
]


def call_cli(action, args):
    cmd = [sys.executable, str(AGENT_CLI)]
    if AGENT:
        cmd += ['--agent', AGENT]
    cmd.append(action)
    for flag in ('task_id', 'title', 'summary', 'status', 'outcome', 'blocker', 'next_action'):
        if flag in args and args[flag] is not None:
            cmd += ['--' + flag.replace('_', '-'), str(args[flag])]
    env = os.environ.copy()
    if AGENT:
        env['YISHAN_AWC_AGENT'] = AGENT
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=20, env=env)
    except subprocess.TimeoutExpired:
        return True, json.dumps({'accepted': False, 'error': '本地上报命令超时'}, ensure_ascii=False)
    stdout = proc.stdout.strip()
    parsed = None
    if stdout:
        for line in reversed(stdout.splitlines()):
            try:
                parsed = json.loads(line)
                break
            except ValueError:
                continue
    if parsed is None:
        parsed = {'accepted': False, 'error': (proc.stderr or stdout or '上报脚本无输出').strip()[:500], 'exit_code': proc.returncode}
    failed = not (isinstance(parsed, dict) and parsed.get('accepted') is True)
    if failed and isinstance(parsed, dict) and 'accepted' not in parsed:
        parsed['accepted'] = False
    return failed, json.dumps(parsed, ensure_ascii=False)


def validate(action, args):
    required = {
        'started': ['title', 'summary'],
        'progress': ['task_id', 'title', 'summary'],
        'blocked': ['task_id', 'title', 'summary', 'blocker', 'next_action'],
        'finished': ['task_id', 'title', 'summary', 'status', 'outcome'],
    }[action]
    for key in required:
        if not isinstance(args.get(key), str) or not args.get(key, '').strip():
            return f'缺少必填参数: {key}'
    if action == 'finished' and args['status'] not in ('completed', 'failed', 'cancelled'):
        return 'status 必须为 completed、failed 或 cancelled'
    return None


def handle_call(name, args):
    mapping = {
        'yishan_awc_report_started': 'started',
        'yishan_awc_report_progress': 'progress',
        'yishan_awc_report_blocked': 'blocked',
        'yishan_awc_report_finished': 'finished',
    }
    action = mapping.get(name)
    if not action:
        return {'content': [{'type': 'text', 'text': json.dumps({'error': '未知工具: ' + str(name)}, ensure_ascii=False)}], 'isError': True}
    args = args if isinstance(args, dict) else {}
    err = validate(action, args)
    if err:
        return {'content': [{'type': 'text', 'text': json.dumps({'accepted': False, 'error': err}, ensure_ascii=False)}], 'isError': True}
    is_error, text = call_cli(action, args)
    return {'content': [{'type': 'text', 'text': text}], 'isError': is_error}


def response(msg_id, result=None, error=None):
    out = {'jsonrpc': '2.0', 'id': msg_id}
    if error is not None:
        out['error'] = error
    else:
        out['result'] = result
    return out


def handle(msg):
    method = msg.get('method')
    msg_id = msg.get('id')
    params = msg.get('params') or {}
    if method == 'initialize':
        requested = params.get('protocolVersion')
        version = requested if isinstance(requested, str) and requested else PROTOCOL_VERSION
        return response(msg_id, {
            'protocolVersion': version,
            'capabilities': {'tools': {'listChanged': False}},
            'serverInfo': SERVER_INFO,
            'instructions': INSTRUCTIONS,
        })
    if method == 'notifications/initialized' or str(method).startswith('notifications/'):
        return None
    if method == 'ping':
        return response(msg_id, {})
    if method == 'tools/list':
        return response(msg_id, {'tools': TOOLS})
    if method == 'tools/call':
        return response(msg_id, handle_call(params.get('name'), params.get('arguments')))
    if msg_id is None:
        return None
    return response(msg_id, error={'code': -32601, 'message': 'Method not found: ' + str(method)})


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description='Yishan_AWC 本地 MCP 服务')
    parser.add_argument('--agent', default=os.environ.get('YISHAN_AWC_MCP_AGENT') or None,
                        help='可选：覆盖统一配置里的 Agent 名称（默认读取 ~/.yishan_awc/config.json）')
    return parser.parse_args(argv)


def main(argv=None):
    global AGENT
    args = parse_args(argv)
    agent = (args.agent or '').strip()
    AGENT = agent or None
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            continue
        resp = handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + '\n')
            sys.stdout.flush()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())