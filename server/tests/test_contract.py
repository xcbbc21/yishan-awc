import json
import os
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

T = tempfile.TemporaryDirectory()
os.environ['YISHAN_AWC_DB'] = os.path.join(T.name, 'contract.sqlite3')
os.environ['YISHAN_AWC_KEYS'] = '{"admin":"a","Codex":"c"}'
os.environ['YISHAN_AWC_REQUIRE_AUTH'] = '1'

from fastapi.testclient import TestClient  # noqa: E402

from server.app.main import app  # noqa: E402


class ContractTest(unittest.TestCase):
    def test_openapi_snapshot_matches(self):
        """接口契约变更必须显式重新导出 contracts/openapi.json，避免客户端字段悄悄对不上。"""
        snapshot = ROOT / 'contracts' / 'openapi.json'
        self.assertTrue(snapshot.exists(), 'contracts/openapi.json missing; run scripts/export_openapi.py')
        expected = json.loads(snapshot.read_text(encoding='utf-8'))
        self.assertEqual(app.openapi(), expected)

    def test_no_html_serving(self):
        c = TestClient(app)
        self.assertEqual(c.get('/').status_code, 404)
        self.assertEqual(c.get('/static/calendar-core.js').status_code, 404)

    def test_new_read_endpoints_and_filters(self):
        c = TestClient(app)
        h = {'Authorization': 'Bearer a'}
        # 服务启动在临时库上，列表接口默认为空数组
        self.assertEqual(c.get('/api/v1/tasks', headers=h).json(), [])
        self.assertEqual(c.get('/api/v1/events', headers=h).json(), [])
        # 单任务详情：不存在返回 404
        self.assertEqual(c.get('/api/v1/tasks/00000000-0000-4000-8000-000000000000', headers=h).status_code, 404)
        # 健康检查保持既有字段
        body = c.get('/health').json()
        self.assertEqual(body['service'], 'yishan_awc')
        self.assertTrue(body['ok'])
        self.assertIn('schema_version', body)

    def test_cors_allowlist(self):
        from server.app.main import create_app
        os.environ['YISHAN_AWC_CORS_ORIGINS'] = 'https://calendar.example.com'
        try:
            c = TestClient(create_app())
            r = c.options('/api/v1/tasks', headers={
                'Origin': 'https://calendar.example.com',
                'Access-Control-Request-Method': 'GET',
                'Access-Control-Request-Headers': 'authorization',
            })
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.headers.get('access-control-allow-origin'), 'https://calendar.example.com')
            r2 = c.options('/api/v1/tasks', headers={
                'Origin': 'https://evil.example.com',
                'Access-Control-Request-Method': 'GET',
            })
            self.assertNotEqual(r2.headers.get('access-control-allow-origin'), 'https://evil.example.com')
        finally:
            os.environ.pop('YISHAN_AWC_CORS_ORIGINS', None)


if __name__ == '__main__':
    unittest.main()