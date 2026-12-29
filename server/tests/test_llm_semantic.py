import json
import os
import pathlib
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch
import uuid

import httpx

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402


class LlmAndSemanticSearchTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp.name, 'llm.sqlite3')
        self.env_keys = ('YISHAN_AWC_DB', 'YISHAN_AWC_KEYS', 'YISHAN_AWC_REQUIRE_AUTH', 'YISHAN_AWC_SECRET_KEY')
        self.prev_env = {k: os.environ.get(k) for k in self.env_keys}
        os.environ['YISHAN_AWC_DB'] = self.db_path
        os.environ['YISHAN_AWC_KEYS'] = json.dumps({'admin': 'adm', 'Codex': 'codex'})
        os.environ['YISHAN_AWC_REQUIRE_AUTH'] = '1'
        os.environ.pop('YISHAN_AWC_SECRET_KEY', None)
        from server.app.main import create_app, migrate
        from server.app.migrations import latest_schema_version
        self.assertEqual(migrate(self.db_path), latest_schema_version())
        self.client = TestClient(create_app())
        self.ah = {'Authorization': 'Bearer adm'}
        self.ch = {'Authorization': 'Bearer codex'}

    def tearDown(self):
        for k, v in self.prev_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def _post_event(self, **body):
        payload = {
            'task_id': body.pop('task_id', str(uuid.uuid4())),
            'event_id': body.pop('event_id', str(uuid.uuid4())),
            **body,
        }
        r = self.client.post('/api/v1/events', headers=self.ch, json=payload)
        self.assertEqual(r.status_code, 200, r.text)
        return payload['task_id']

    def test_crypto_roundtrip_tamper_mask_and_keyfile_mode(self):
        from server.app import crypto
        secret = 'sk-test-secret-key-9876543210'
        token = crypto.encrypt_secret(secret)
        self.assertTrue(token.startswith('v1:'))
        self.assertNotIn(secret, token)
        self.assertEqual(crypto.decrypt_secret(token), secret)
        self.assertEqual(crypto.decrypt_secret(''), '')
        self.assertEqual(crypto.encrypt_secret(''), '')

        # 自动生成的密钥文件权限必须为 0600
        key_file = pathlib.Path(self.tmp.name) / crypto.KEY_FILENAME
        self.assertTrue(key_file.exists())
        mode = stat.S_IMODE(key_file.stat().st_mode)
        self.assertEqual(mode, 0o600)

        # 篡改密文应触发 MAC 校验失败
        parts = token.split(':')
        corrupted = parts[2][:-2] + ('AA' if parts[2][-2:] != 'AA' else 'BB')
        with self.assertRaises(ValueError):
            crypto.decrypt_secret(':'.join([parts[0], parts[1], corrupted, parts[3]]))

        # 脱敏规则
        self.assertEqual(crypto.mask_secret(''), '')
        self.assertEqual(crypto.mask_secret('short'), '****')
        self.assertEqual(crypto.mask_secret('sk-1234567890abcd'), 'sk-1****abcd')

    def test_provider_crud_default_promotion_and_audit_redaction(self):
        from server.app.db import connect

        # 1. 创建第一个配置自动设为默认，且返回脱敏密钥
        raw_key = 'sk-super-secret-value-1122'
        r1 = self.client.post('/api/v1/llm/providers', headers=self.ah, json={
            'name': 'DeepSeek 官方',
            'protocol': 'openai_compatible',
            'base_url': 'https://api.deepseek.com/v1/',
            'model': 'deepseek-chat',
            'api_key': raw_key,
            'extra_headers': {'X-Custom-App': 'yishan'},
        })
        self.assertEqual(r1.status_code, 201, r1.text)
        p1 = r1.json()
        self.assertTrue(p1['is_default'])
        self.assertTrue(p1['has_api_key'])
        self.assertEqual(p1['api_key_masked'], 'sk-s****1122')
        self.assertEqual(p1['base_url'], 'https://api.deepseek.com/v1')
        self.assertNotIn(raw_key, r1.text)

        # 2. 创建第二个免密钥本地配置，设为非默认
        r2 = self.client.post('/api/v1/llm/providers', headers=self.ah, json={
            'name': '本地 Ollama',
            'protocol': 'openai_compatible',
            'base_url': 'http://127.0.0.1:11434/v1',
            'model': 'qwen2.5:14b',
            'api_key': '',
        })
        self.assertEqual(r2.status_code, 201, r2.text)
        p2 = r2.json()
        self.assertFalse(p2['is_default'])
        self.assertFalse(p2['has_api_key'])

        # 3. 更新 p1 名称但不传 api_key，密钥应保留；传空串则清空
        r1_patch = self.client.patch(f"/api/v1/llm/providers/{p1['id']}", headers=self.ah, json={
            'name': 'DeepSeek 主力',
        })
        self.assertEqual(r1_patch.status_code, 200)
        self.assertTrue(r1_patch.json()['has_api_key'])
        self.assertEqual(r1_patch.json()['api_key_masked'], 'sk-s****1122')

        # 4. 切换默认至 p2
        r_def = self.client.post(f"/api/v1/llm/providers/{p2['id']}/default", headers=self.ah)
        self.assertEqual(r_def.status_code, 200)
        self.assertTrue(r_def.json()['is_default'])
        items = self.client.get('/api/v1/llm/providers', headers=self.ah).json()
        by_id = {x['id']: x for x in items}
        self.assertFalse(by_id[p1['id']]['is_default'])
        self.assertTrue(by_id[p2['id']]['is_default'])

        # 5. 删除默认项 p2 后自动提升 p1 为默认
        rd = self.client.delete(f"/api/v1/llm/providers/{p2['id']}", headers=self.ah)
        self.assertEqual(rd.status_code, 200)
        items_after = self.client.get('/api/v1/llm/providers', headers=self.ah).json()
        self.assertEqual(len(items_after), 1)
        self.assertTrue(items_after[0]['is_default'])

        # 6. 数据库与审计日志均不得包含原始明文密钥
        with connect() as c:
            row = c.execute('SELECT api_key_enc FROM llm_providers WHERE id=?', (p1['id'],)).fetchone()
            self.assertNotIn(raw_key, row['api_key_enc'])
            audits = c.execute('SELECT detail, payload FROM audit_log').fetchall()
            for a in audits:
                self.assertNotIn(raw_key, a['detail'] or '')
                self.assertNotIn(raw_key, a['payload'] or '')

    def test_llm_client_protocols_and_error_sanitization(self):
        from server.app.services import llm_client as lc

        seen_requests: list[httpx.Request] = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen_requests.append(request)
            url = str(request.url)
            if 'openai-fail' in url:
                return httpx.Response(401, json={'error': {'message': 'bad key sk-secret-abc-9999'}})
            if 'anthropic.com' in url:
                return httpx.Response(200, json={
                    'model': 'claude-sonnet-4-20250514',
                    'content': [{'type': 'text', 'text': '<think>plan</think>{"ok": true}'}],
                })
            if 'googleapis.com' in url:
                return httpx.Response(200, json={
                    'modelVersion': 'gemini-2.5-flash',
                    'candidates': [{'content': {'parts': [{'text': 'OK'}]}}],
                })
            return httpx.Response(200, json={
                'model': 'custom-model',
                'choices': [{'message': {'content': '```json\n{"a": 1}\n```'}}],
            })

        transport = httpx.MockTransport(handler)

        # OpenAI 兼容（无密钥本地模式 + 自定义头）
        cfg_local = lc.LlmProviderConfig(
            id='1', name='Ollama', protocol='openai_compatible',
            base_url='http://127.0.0.1:11434/v1', model='qwen2.5',
            api_key='', extra_headers={'X-Trace': '123'},
        )
        res1 = lc.chat_completion(cfg_local, 'sys', 'user', transport=transport)
        self.assertEqual(lc.extract_json_object(res1.content), {'a': 1})
        self.assertNotIn('authorization', seen_requests[-1].headers)
        self.assertEqual(seen_requests[-1].headers.get('x-trace'), '123')
        self.assertTrue(str(seen_requests[-1].url).endswith('/v1/chat/completions'))

        # Anthropic 原生协议
        cfg_ant = lc.LlmProviderConfig(
            id='2', name='Claude', protocol='anthropic',
            base_url='https://api.anthropic.com/v1', model='claude-sonnet-4-20250514',
            api_key='sk-ant-key-1234',
        )
        res2 = lc.chat_completion(cfg_ant, 'sys', 'user', transport=transport)
        self.assertEqual(lc.extract_json_object(res2.content), {'ok': True})
        self.assertEqual(seen_requests[-1].headers.get('x-api-key'), 'sk-ant-key-1234')
        self.assertEqual(seen_requests[-1].headers.get('anthropic-version'), '2023-06-01')

        # Gemini 原生协议：密钥必须在 x-goog-api-key 请求头中，绝不出现在 URL query
        cfg_gem = lc.LlmProviderConfig(
            id='3', name='Gemini', protocol='gemini',
            base_url='https://generativelanguage.googleapis.com/v1beta', model='gemini-2.5-flash',
            api_key='AIza-secret-gem-key',
        )
        res3 = lc.chat_completion(cfg_gem, 'sys', 'user', json_mode=True, transport=transport)
        self.assertEqual(res3.content, 'OK')
        self.assertEqual(seen_requests[-1].headers.get('x-goog-api-key'), 'AIza-secret-gem-key')
        self.assertNotIn('AIza-secret-gem-key', str(seen_requests[-1].url))
        self.assertNotIn('key=', str(seen_requests[-1].url))

        # 错误信息脱敏
        cfg_err = lc.LlmProviderConfig(
            id='4', name='Bad', protocol='openai_compatible',
            base_url='https://openai-fail.example/v1', model='gpt-4o-mini',
            api_key='sk-secret-abc-9999',
        )
        with self.assertRaises(lc.LlmUpstreamError) as ctx:
            lc.chat_completion(cfg_err, 'sys', 'user', transport=transport)
        self.assertNotIn('sk-secret-abc-9999', ctx.exception.message)
        self.assertIn('***', ctx.exception.message)

    def test_semantic_search_single_pass_and_two_stage(self):
        from server.app.schemas import SemanticSearchRequest
        from server.app.services import semantic as sem_service

        # 未配置厂商时应返回清晰 400
        r_no_prov = self.client.post('/api/v1/calendar/semantic-search', headers=self.ah, json={'query': '部署进度'})
        self.assertEqual(r_no_prov.status_code, 400)

        # 添加测试厂商
        prov = self.client.post('/api/v1/llm/providers', headers=self.ah, json={
            'name': 'Mock LLM',
            'protocol': 'openai_compatible',
            'base_url': 'https://mock-llm.example/v1',
            'model': 'mock-chat',
            'api_key': 'sk-mock-12345678',
        }).json()

        # 空库短路径
        r_empty = self.client.post('/api/v1/calendar/semantic-search', headers=self.ah, json={'query': '最近完成了什么'})
        self.assertEqual(r_empty.status_code, 200)
        self.assertEqual(r_empty.json()['mode'], 'empty')
        self.assertEqual(r_empty.json()['items'], [])

        # 写入 2 条任务 -> 单阶段路径（single_pass）
        tid1 = self._post_event(
            event_type='started', status='running',
            occurred_at='2026-12-20T02:00:00+00:00',
            title='域名 HTTPS 证书续期', summary='配置 Caddy 自动续签 SSL 证书', project='infra',
        )
        self._post_event(
            task_id=tid1, event_type='finished', status='completed',
            occurred_at='2026-12-20T03:00:00+00:00',
            title='域名 HTTPS 证书续期', summary='续签完成', outcome='证书有效期延长 90 天', project='infra',
        )
        self._post_event(
            event_type='started', status='running',
            occurred_at='2026-12-21T02:00:00+00:00',
            title='整理月度预算表', summary='核对服务器开销', project='ops',
        )

        def single_pass_handler(_req: httpx.Request) -> httpx.Response:
            body = json.dumps({
                'answer': '共找到 1 项与 HTTPS 证书部署相关的已完成任务。',
                'interpreted_filters': {
                    'date_from': '2026-12-20',
                    'date_to': '2026-12-28',
                    'agent': 'Codex',
                    'status': 'completed',
                    'keywords': ['HTTPS', '证书', 'SSL'],
                    'intent_summary': '查找近期证书续期记录',
                },
                'matches': [
                    {'task_id': tid1, 'score': 96, 'reason': '标题和成果均直接记录 HTTPS 证书续签'},
                    {'task_id': 'hallucinated-task-id', 'score': 99, 'reason': '幻觉 ID 必须被过滤'},
                ],
            }, ensure_ascii=False)
            return httpx.Response(200, json={'model': 'mock-chat-v1', 'choices': [{'message': {'content': body}}]})

        res1 = sem_service.semantic_search(
            SemanticSearchRequest(query='上周证书续期做了吗？', provider_id=prov['id']),
            transport=httpx.MockTransport(single_pass_handler),
        )
        self.assertEqual(res1['mode'], 'single_pass')
        self.assertEqual(res1['total'], 1)
        self.assertEqual(res1['items'][0]['task_id'], tid1)
        self.assertEqual(res1['items'][0]['score'], 96)
        self.assertEqual(res1['items'][0]['matched_event_count'], 2)
        self.assertEqual(res1['interpreted_filters']['status'], 'completed')

        # 补充到 42 条任务 -> 触发两阶段路径（two_stage）
        target_tid = None
        for i in range(40):
            tid = self._post_event(
                event_type='started', status='running',
                occurred_at=f'2026-12-10T0{i % 9}:{i % 60:02d}:00+00:00',
                title=f'常规巡检 #{i}', summary='日常备份检查' if i != 25 else '排查 Redis 连接池泄漏问题',
                project='ops',
            )
            if i == 25:
                target_tid = tid

        call_count = {'n': 0}

        def two_stage_handler(request: httpx.Request) -> httpx.Response:
            call_count['n'] += 1
            if call_count['n'] == 1:
                s1 = json.dumps({
                    'date_from': None,
                    'date_to': None,
                    'agent': None,
                    'status': None,
                    'keywords': ['Redis', '连接池', '泄漏'],
                    'intent_summary': '查找缓存连接池故障排查记录',
                }, ensure_ascii=False)
                return httpx.Response(200, json={'choices': [{'message': {'content': s1}}]})
            outer = json.loads(request.content.decode('utf-8'))
            payload = json.loads(outer['messages'][1]['content'])
            cands = payload['candidate_tasks']
            cand_ids = {c['task_id'] for c in cands}
            self.assertIn(target_tid, cand_ids)
            s2 = json.dumps({
                'answer': '找到 1 项 Redis 连接池排查任务。',
                'matches': [{'task_id': target_tid, 'score': 92, 'reason': '摘要明确提到排查 Redis 连接池泄漏'}],
            }, ensure_ascii=False)
            return httpx.Response(200, json={'choices': [{'message': {'content': s2}}]})

        res2 = sem_service.semantic_search(
            SemanticSearchRequest(query='之前有没有查过缓存连接池问题？'),
            transport=httpx.MockTransport(two_stage_handler),
        )
        self.assertEqual(call_count['n'], 2)
        self.assertEqual(res2['mode'], 'two_stage')
        self.assertEqual(res2['total'], 1)
        self.assertEqual(res2['items'][0]['task_id'], target_tid)

        # 通过 HTTP 接口验证连通性测试路由
        with patch('server.app.services.llm_providers.chat_completion') as mock_cc:
            from server.app.services.llm_client import LlmChatResult
            mock_cc.return_value = LlmChatResult(content='OK', latency_ms=123, model='mock-chat')
            rt = self.client.post('/api/v1/llm/providers/test', headers=self.ah, json={'provider_id': prov['id']})
            self.assertEqual(rt.status_code, 200)
            self.assertTrue(rt.json()['ok'])
            self.assertEqual(rt.json()['latency_ms'], 123)
            self.assertEqual(rt.json()['reply_preview'], 'OK')


if __name__ == '__main__':
    unittest.main()
