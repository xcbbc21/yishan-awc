import json
import os
import pathlib
import re
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

T = tempfile.TemporaryDirectory()
os.environ['YISHAN_AWC_DB'] = os.path.join(T.name, 'guide.sqlite3')
os.environ['YISHAN_AWC_KEYS'] = '{"admin":"a","Codex":"c"}'

from fastapi.testclient import TestClient  # noqa: E402

from server.app.main import create_app  # noqa: E402


def _extract_json_block(markdown: str) -> dict:
    m = re.search(r'```json\s*(\{.*?\})\s*```', markdown, re.DOTALL)
    assert m, 'JSON block not found in agent-onboarding.md'
    return json.loads(m.group(1))


class AgentGuideTest(unittest.TestCase):
    def _env_ctx(self, **overrides):
        keys = ('YISHAN_AWC_REQUIRE_AUTH', 'YISHAN_AWC_PUBLIC_URL', 'YISHAN_AWC_FALLBACK_URL', 'YISHAN_AWC_ALLOWED_HOSTS')
        prev = {k: os.environ.get(k) for k in keys}
        for k, v in overrides.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v

        def restore():
            for k, v in prev.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

        return restore

    def test_cloud_https_only(self):
        restore = self._env_ctx(
            YISHAN_AWC_REQUIRE_AUTH='1',
            YISHAN_AWC_PUBLIC_URL='https://awc.example.com',
            YISHAN_AWC_FALLBACK_URL=None,
        )
        try:
            c = TestClient(create_app())
            h = c.get('/health').json()
            self.assertEqual(h['public_url'], 'https://awc.example.com')
            self.assertEqual(h['onboarding_url'], 'https://awc.example.com/agent-onboarding.md')
            self.assertIsNone(h['fallback_url'])
            self.assertIsNone(h['fallback_onboarding_url'])

            md = c.get('/agent-onboarding.md').text
            info = _extract_json_block(md)
            self.assertEqual(info['base_url'], 'https://awc.example.com')
            self.assertEqual(info['scheme'], 'https')
            self.assertFalse(info['insecure_http'])
            self.assertEqual(info['preferred_scheme'], 'https')
            self.assertEqual(info['connection_strategy'], 'https_preferred_http_fallback')
            self.assertIsNone(info['fallback_base_url'])
            self.assertIn('--scheme https', md)
            self.assertIn('首选方式（HTTPS + 域名，推荐）', md)
            self.assertNotIn('--port 443 --scheme https --allow-insecure-http', md)
            self.assertIn('备选方式（HTTP + IP，内网 / 无证书环境）', md)
        finally:
            restore()

    def test_cloud_https_with_http_fallback(self):
        restore = self._env_ctx(
            YISHAN_AWC_REQUIRE_AUTH='1',
            YISHAN_AWC_PUBLIC_URL='https://awc.yishanlab.com',
            YISHAN_AWC_FALLBACK_URL='http://129.211.0.86',
        )
        try:
            c = TestClient(create_app())
            h = c.get('/health').json()
            self.assertEqual(h['public_url'], 'https://awc.yishanlab.com')
            self.assertEqual(h['onboarding_url'], 'https://awc.yishanlab.com/agent-onboarding.md')
            self.assertEqual(h['fallback_url'], 'http://129.211.0.86')
            self.assertEqual(h['fallback_onboarding_url'], 'http://129.211.0.86/agent-onboarding.md')

            md = c.get('/agent-onboarding.md').text
            info = _extract_json_block(md)
            self.assertEqual(info['base_url'], 'https://awc.yishanlab.com')
            self.assertEqual(info['fallback_base_url'], 'http://129.211.0.86')
            self.assertEqual(info['fallback_onboarding_url'], 'http://129.211.0.86/agent-onboarding.md')
            self.assertEqual(info['fallback_events_url'], 'http://129.211.0.86/api/v1/events')
            self.assertFalse(info['insecure_http'])
            self.assertIn('备选地址 fallback_url', md)
            self.assertIn('http://129.211.0.86/agent-onboarding.md', md)
            self.assertIn('--host 129.211.0.86 --port 80 --scheme http --allow-insecure-http', md)
        finally:
            restore()

    def test_cloud_http_only(self):
        restore = self._env_ctx(
            YISHAN_AWC_REQUIRE_AUTH='1',
            YISHAN_AWC_PUBLIC_URL='http://10.0.0.8',
            YISHAN_AWC_FALLBACK_URL='http://10.0.0.8',  # equals primary -> ignored
        )
        try:
            c = TestClient(create_app())
            h = c.get('/health').json()
            self.assertEqual(h['public_url'], 'http://10.0.0.8')
            self.assertIsNone(h['fallback_url'])

            md = c.get('/agent-onboarding.md').text
            info = _extract_json_block(md)
            self.assertEqual(info['scheme'], 'http')
            self.assertTrue(info['insecure_http'])
            self.assertEqual(info['preferred_scheme'], 'https')
            self.assertEqual(info['connection_strategy'], 'https_preferred_http_fallback')
            self.assertIsNone(info['fallback_base_url'])
            self.assertIn('--scheme http --allow-insecure-http', md)
            self.assertIn('当前实例方式（备选方案：HTTP + IP）', md)
            self.assertIn('升级为首选方式（HTTPS + 域名，可选）', md)
        finally:
            restore()

    def test_local_mode(self):
        restore = self._env_ctx(
            YISHAN_AWC_REQUIRE_AUTH='0',
            YISHAN_AWC_PUBLIC_URL=None,
            YISHAN_AWC_FALLBACK_URL=None,
        )
        try:
            c = TestClient(create_app())
            md = c.get('/agent-onboarding.md').text
            info = _extract_json_block(md)
            self.assertFalse(info['auth_required'])
            self.assertEqual(info['connection_strategy'], 'local_loopback')
            self.assertIn('--mode local', md)
        finally:
            restore()

    def test_allowed_hosts_restriction(self):
        restore = self._env_ctx(
            YISHAN_AWC_REQUIRE_AUTH='1',
            YISHAN_AWC_ALLOWED_HOSTS='awc.yishanlab.com,129.211.0.86',
        )
        try:
            c = TestClient(create_app())
            self.assertEqual(c.get('/health', headers={'Host': 'awc.yishanlab.com'}).status_code, 200)
            self.assertEqual(c.get('/health', headers={'Host': '129.211.0.86'}).status_code, 200)
            self.assertEqual(c.get('/health', headers={'Host': '127.0.0.1:8765'}).status_code, 200)
            self.assertEqual(c.get('/health', headers={'Host': 'yishanlab.com'}).status_code, 421)
            self.assertEqual(c.get('/health', headers={'Host': 'www.yishanlab.com'}).status_code, 421)
            self.assertEqual(c.get('/health', headers={'Host': 'www.yishanlab.com:443'}).status_code, 421)
        finally:
            restore()


if __name__ == '__main__':
    unittest.main()
