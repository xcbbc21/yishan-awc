import json
import os
import pathlib
import sqlite3
import sys
import tempfile
import unittest
import uuid

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402


class PerformanceAndCalendarApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = os.path.join(self.tmp.name, 'perf.sqlite3')
        self.prev_env = {
            k: os.environ.get(k)
            for k in ('YISHAN_AWC_DB', 'YISHAN_AWC_KEYS', 'YISHAN_AWC_REQUIRE_AUTH')
        }
        os.environ['YISHAN_AWC_DB'] = self.db_path
        os.environ['YISHAN_AWC_KEYS'] = json.dumps({'admin': 'adm', 'Codex': 'codex', 'Gemini': 'gemini'})
        os.environ['YISHAN_AWC_REQUIRE_AUTH'] = '1'
        from server.app.main import create_app, migrate
        from server.app.migrations import latest_schema_version
        self.assertEqual(migrate(self.db_path), latest_schema_version())
        self.client = TestClient(create_app())
        self.ah = {'Authorization': 'Bearer adm'}
        self.ch = {'Authorization': 'Bearer codex'}
        self.gh = {'Authorization': 'Bearer gemini'}

    def tearDown(self):
        for k, v in self.prev_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def _post(self, headers, **body):
        payload = {
            'task_id': body.pop('task_id', str(uuid.uuid4())),
            'event_id': body.pop('event_id', str(uuid.uuid4())),
            **body,
        }
        r = self.client.post('/api/v1/events', headers=headers, json=payload)
        self.assertEqual(r.status_code, 200, r.text)
        return payload['task_id'], payload['event_id']

    def test_migration_5_to_6_backfill_and_indexes(self):
        """从 schema v5 旧库升级到 v6 时，应自动回填结构化列、上海日期键并建立核心索引。"""
        v5_db = os.path.join(self.tmp.name, 'v5.sqlite3')
        from server.app.migrations import MIGRATIONS, migrate
        c = sqlite3.connect(v5_db, isolation_level=None)
        c.row_factory = sqlite3.Row
        c.execute('BEGIN IMMEDIATE')
        for num, _name, fn in MIGRATIONS:
            if num <= 5:
                fn(c)
                c.execute(f'PRAGMA user_version={num}')
        tid = str(uuid.uuid4())
        eid = str(uuid.uuid4())
        payload = json.dumps({
            'schema_version': '1.0',
            'task_id': tid,
            'event_id': eid,
            'event_type': 'started',
            'status': 'running',
            'occurred_at': '2026-11-30T16:05:00+00:00',
            'title': '跨日旧数据一闪',
            'summary': '测试回填',
            'project': '旧项目',
        }, ensure_ascii=False)
        c.execute(
            'INSERT INTO tasks(id,agent,status,occurred_at,payload,created_at,updated_at,finished_at) VALUES(?,?,?,?,?,?,?,?)',
            (tid, 'Codex', 'running', '2026-11-30T16:05:00+00:00', payload, '2026-11-30T16:05:00+00:00', '2026-11-30T16:05:01+00:00', None),
        )
        c.execute(
            'INSERT INTO events(id,task_id,agent,payload,received_at,occurred_at,applied,late) VALUES(?,?,?,?,?,?,?,?)',
            (eid, tid, 'Codex', payload, '2026-11-30T16:05:01+00:00', '2026-11-30T16:05:00+00:00', 1, 0),
        )
        c.execute('COMMIT')
        c.close()

        from server.app.migrations import latest_schema_version
        self.assertEqual(migrate(v5_db), latest_schema_version())
        c2 = sqlite3.connect(v5_db)
        c2.row_factory = sqlite3.Row
        t = c2.execute('SELECT project, title, search_text FROM tasks WHERE id=?', (tid,)).fetchone()
        self.assertEqual(t['project'], '旧项目')
        self.assertEqual(t['title'], '跨日旧数据一闪')
        self.assertIn('一闪', t['search_text'])
        e = c2.execute('SELECT project, event_type, status, occurred_day, occurred_hour FROM events WHERE id=?', (eid,)).fetchone()
        self.assertEqual(e['project'], '旧项目')
        self.assertEqual(e['event_type'], 'started')
        self.assertEqual(e['status'], 'running')
        # 2026-11-30T16:05:00Z = 2026-12-01 00:05 Asia/Shanghai
        self.assertEqual(e['occurred_day'], '2026-12-01')
        self.assertEqual(e['occurred_hour'], 0)

        plan_day = ' '.join(
            r['detail'] for r in c2.execute(
                "EXPLAIN QUERY PLAN SELECT * FROM events WHERE occurred_day='2026-12-01' ORDER BY occurred_at ASC"
            ).fetchall()
        )
        self.assertIn('idx_events_day_occurred', plan_day)
        plan_tasks = ' '.join(
            r['detail'] for r in c2.execute(
                'EXPLAIN QUERY PLAN SELECT * FROM tasks ORDER BY occurred_at DESC LIMIT 50'
            ).fetchall()
        )
        self.assertIn('idx_tasks_occurred', plan_tasks)
        c2.close()

    def test_calendar_endpoints_semantics_etag_and_gzip(self):
        """验证 overview/window/day/search 语义、ETag 304 失效以及 GZip 压缩。"""
        # 任务 A：11-30 16:30 UTC (=12-01 00:30 上海) 开始，12-02 02:00 UTC (=12-02 10:00 上海) 完成
        task_a, ev_a1 = self._post(
            self.ch,
            event_type='started', status='running',
            occurred_at='2026-11-30T16:30:00+00:00',
            title='任务A', summary='开始A ' + ('长描述' * 80), project='项目一',
        )
        self._post(
            self.ch, task_id=task_a,
            event_type='finished', status='completed',
            occurred_at='2026-12-02T02:00:00+00:00',
            title='任务A', summary='完成A', outcome='成果A', project='项目一',
        )
        # 任务 B：12-01 03:00 UTC 阻塞
        task_b, _ = self._post(
            self.gh,
            event_type='started', status='running',
            occurred_at='2026-12-01T01:00:00+00:00',
            title='任务B', summary='开始B', project='项目二',
        )
        self._post(
            self.gh, task_id=task_b,
            event_type='blocked', status='blocked',
            occurred_at='2026-12-01T03:00:00+00:00',
            title='任务B', summary='阻塞B', blocker='等待审批', next_action='审批后继续', project='项目二',
        )

        # 1. overview
        ov_res = self.client.get('/api/v1/calendar/overview', headers=self.ah)
        self.assertEqual(ov_res.status_code, 200)
        ov = ov_res.json()
        self.assertEqual(ov['total_tasks'], 2)
        self.assertEqual(ov['total_events'], 4)
        self.assertEqual(ov['status_totals'], {'running': 0, 'blocked': 1, 'completed': 1, 'failed': 0, 'cancelled': 0})
        self.assertEqual([t['task_id'] for t in ov['open_tasks']], [task_b])

        # ETag 命中 304
        etag1 = ov_res.headers['etag']
        self.assertEqual(
            self.client.get('/api/v1/calendar/overview', headers={**self.ah, 'If-None-Match': etag1}).status_code,
            304,
        )

        # 2. window：12-01 当日任务 A 状态应为 running（当时状态），但月度 scope_stats 应按当前状态计 completed=1, blocked=1
        win_res = self.client.get(
            '/api/v1/calendar/window?from=2026-11-30&to=2027-01-03&scope_from=2026-12-01&scope_to=2026-12-31&include_previews=true',
            headers=self.ah,
        )
        self.assertEqual(win_res.status_code, 200)
        win = win_res.json()
        self.assertNotIn('2026-11-30', win['days'])
        self.assertEqual(win['days']['2026-12-01']['task_count'], 2)
        self.assertEqual(win['days']['2026-12-01']['event_count'], 3)
        self.assertEqual(win['days']['2026-12-01']['status_counts']['running'], 1)
        self.assertEqual(win['days']['2026-12-01']['status_counts']['blocked'], 1)
        # blocked 权重优先于 running
        self.assertEqual(win['days']['2026-12-01']['previews'][0]['task_id'], task_b)
        self.assertEqual(win['scope_stats']['task_count'], 2)
        self.assertEqual(win['scope_stats']['event_count'], 4)
        self.assertEqual(win['scope_stats']['current_status_counts']['completed'], 1)
        self.assertEqual(win['scope_stats']['current_status_counts']['blocked'], 1)

        # 3. day：跨日任务 A 在 12-01 的事件总计数 task_event_counts 应为全库 2 条（非当日 1 条）
        day_res = self.client.get('/api/v1/calendar/day?date=2026-12-01', headers=self.ah)
        self.assertEqual(day_res.status_code, 200)
        day = day_res.json()
        self.assertEqual(len(day['events']), 3)
        self.assertEqual(day['task_event_counts'][task_a], 2)
        self.assertEqual(day['task_event_counts'][task_b], 2)

        # 4. search：支持 2 字中文与大小写无关匹配，并支持分页
        sr1 = self.client.get('/api/v1/calendar/search?q=审批', headers=self.ah).json()
        self.assertEqual(sr1['total'], 1)
        self.assertEqual(sr1['items'][0]['task_id'], task_b)
        sr2 = self.client.get('/api/v1/calendar/search?q=成果a', headers=self.ah).json()
        self.assertEqual(sr2['total'], 1)
        self.assertEqual(sr2['items'][0]['task_id'], task_a)
        sr_page = self.client.get('/api/v1/calendar/search?q=任务&limit=1&offset=0', headers=self.ah).json()
        self.assertEqual(sr_page['total'], 2)
        self.assertTrue(sr_page['has_more'])
        self.assertEqual(len(sr_page['items']), 1)

        # 5. GZip 中间件对 >= 1024 字节响应生效
        gz_res = self.client.get('/api/v1/events', headers={**self.ah, 'Accept-Encoding': 'gzip'})
        self.assertEqual(gz_res.status_code, 200)
        self.assertEqual(gz_res.headers.get('content-encoding'), 'gzip')

        # 6. 删除事件后，旧 ETag 立即失效（不再返回 304）
        del_res = self.client.delete(f'/api/v1/events/{ev_a1}', headers=self.ah)
        self.assertEqual(del_res.status_code, 200)
        ov_after = self.client.get('/api/v1/calendar/overview', headers={**self.ah, 'If-None-Match': etag1})
        self.assertEqual(ov_after.status_code, 200)
        self.assertEqual(ov_after.json()['total_events'], 3)

    def test_deploy_nginx_config_enables_gzip(self):
        from scripts.deploy import _nginx_config
        cfg = _nginx_config('/opt/yishan_awc', '1.2.3.4', 80, 8765, 'http')
        self.assertIn('gzip on;', cfg)
        self.assertIn('gzip_proxied any;', cfg)
        self.assertIn('application/json', cfg)
        self.assertIn('proxy_http_version 1.1;', cfg)


if __name__ == '__main__':
    unittest.main()
