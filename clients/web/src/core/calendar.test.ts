import { describe, expect, it } from 'vitest';
import * as C from './calendar';
import type { TaskItem, WorkEvent } from '../types';

describe('上海时区边界（不依赖运行环境本地时区）', () => {
  it('跨日/跨月/跨年按 Asia/Shanghai 归属', () => {
    expect(C.dateKeyShanghai('2026-11-30T15:59:59+00:00')).toBe('2026-11-30');
    expect(C.dateKeyShanghai('2026-11-30T16:00:00+00:00')).toBe('2026-12-01');
    expect(C.dateKeyShanghai('2026-12-31T15:59:59+00:00')).toBe('2026-12-31');
    expect(C.dateKeyShanghai('2026-12-31T16:00:00+00:00')).toBe('2027-01-01');
    expect(C.timeShanghai('2026-11-30T16:05:00+00:00')).toBe('00:05');
    expect(C.timeShanghai('2026-12-01T01:30:00+00:00')).toBe('09:30');
    expect(C.dateTimeShanghai('2026-11-30T16:05:00+00:00')).toBe('2026-12-01 00:05');
    expect(C.dateKeyShanghai('not-a-date')).toBeNull();
    expect(C.weekdayLabel('2026-12-22')).toBe('周二');
    expect(C.weekdayLabel('2026-12-21')).toBe('周一');
    expect(C.weekdayLabel('2026-12-27')).toBe('周日');
  });
});

describe('月份网格与日期工具', () => {
  it('月份切换', () => {
    expect(C.addMonths(2026, 12, 1)).toEqual({ year: 2027, month: 1 });
    expect(C.addMonths(2026, 1, -1)).toEqual({ year: 2025, month: 12 });
    expect(C.addMonths(2026, 1, -14)).toEqual({ year: 2024, month: 11 });
  });
  it('网格以周一开头', () => {
    const grid = C.monthGrid(2026, 12);
    expect(grid.length % 7).toBe(0);
    expect(grid[0]).toEqual({ key: '2026-11-30', day: 30, inMonth: false });
    expect(grid[1]).toEqual({ key: '2026-12-01', day: 1, inMonth: true });
    expect(grid.filter(c => c.inMonth).length).toBe(31);
    expect(grid.filter(c => c.inMonth)[30].key).toBe('2026-12-31');
    const feb = C.monthGrid(2027, 2);
    expect(feb.length).toBe(28);
    expect(feb[0]).toEqual({ key: '2027-02-01', day: 1, inMonth: true });
  });
  it('周视图辅助', () => {
    expect(C.addDaysToKey('2026-12-31', 1)).toBe('2027-01-01');
    expect(C.addDaysToKey('2026-03-01', -1)).toBe('2026-02-28');
    expect(C.weekStartKey('2026-12-22')).toBe('2026-12-21');
    expect(C.weekKeysOf('2026-12-24')).toEqual(['2026-12-21', '2026-12-22', '2026-12-23', '2026-12-24', '2026-12-25', '2026-12-26', '2026-12-27']);
    expect(C.weekKeysOf('2026-12-28').slice(0, 3)).toEqual(['2026-12-28', '2026-12-29', '2026-12-30']);
  });
});

const tasks = [
  { task_id: 'A', agent: 'Codex', status: 'completed', title: '任务A', summary: '摘要A', outcome: '成果A', project: '项目一', created_at: '2026-12-01T00:00:00+00:00', occurred_at: '2026-12-02T02:00:00+00:00' },
  { task_id: 'B', agent: 'Gemini', status: 'blocked', title: '任务B', summary: '摘要B', blocker: '等待审批', next_action: '审批后继续', project: '项目二', created_at: '2026-12-20T00:00:00+00:00', occurred_at: '2026-12-22T01:00:00+00:00' },
  { task_id: 'C', agent: 'Codex', status: 'running', title: '任务C', summary: '摘要C', project: null, created_at: '2026-12-21T00:00:00+00:00', occurred_at: '2026-12-21T03:00:00+00:00' },
] as unknown as TaskItem[];

const events = [
  { event_id: 'e1', task_id: 'A', agent: 'Codex', event_type: 'started', status: 'running', occurred_at: '2026-11-30T16:30:00+00:00', received_at: '2026-11-30T16:30:01+00:00', title: '任务A', summary: '开始A' },
  { event_id: 'e2', task_id: 'A', agent: 'Codex', event_type: 'progress', status: 'running', occurred_at: '2026-12-01T02:00:00+00:00', received_at: '2026-12-01T02:00:01+00:00', title: '任务A', summary: '进展A' },
  { event_id: 'e3', task_id: 'A', agent: 'Codex', event_type: 'finished', status: 'completed', occurred_at: '2026-12-02T02:00:00+00:00', received_at: '2026-12-02T02:00:01+00:00', title: '任务A', summary: '完成A', outcome: '成果A' },
  { event_id: 'e4', task_id: 'B', agent: 'Gemini', event_type: 'started', status: 'running', occurred_at: '2026-12-20T01:00:00+00:00', received_at: '2026-12-20T01:00:01+00:00', title: '任务B', summary: '开始B' },
  { event_id: 'e5', task_id: 'B', agent: 'Gemini', event_type: 'blocked', status: 'blocked', occurred_at: '2026-12-22T01:00:00+00:00', received_at: '2026-12-22T01:00:01+00:00', title: '任务B', summary: '阻塞B', blocker: '等待审批', next_action: '审批后继续' },
  { event_id: 'e6', task_id: 'C', agent: 'Codex', event_type: 'started', status: 'running', occurred_at: '2026-12-21T03:00:00+00:00', received_at: '2026-12-21T03:00:01+00:00', title: '任务C', summary: '开始C', project: '项目三' },
] as unknown as WorkEvent[];

describe('数据结构与日/月统计', () => {
  it('日归属、任务去重、事件另计、当日状态与当前状态分开', () => {
    const taskMap = C.taskMapOf(tasks);
    const byDay = C.eventsByDay(events);
    expect(byDay.get('2026-11-30')).toBeUndefined();
    expect(byDay.get('2026-12-01')!.map(e => e.event_id)).toEqual(['e1', 'e2']);
    expect(byDay.get('2026-12-02')!.map(e => e.event_id)).toEqual(['e3']);

    const day1 = C.daySummary(byDay.get('2026-12-01'), taskMap);
    expect(day1.taskCount).toBe(1);
    expect(day1.eventCount).toBe(2);
    expect(day1.statusCounts.running).toBe(1);
    expect(day1.groups[0].latestStatus).toBe('running');
    expect(day1.groups[0].currentStatus).toBe('completed');
  });
  it('月统计按 task_id 去重，跨月边界正确', () => {
    const taskMap = C.taskMapOf(tasks);
    const monthEvents = C.monthEventsOf(events, 2026, 12);
    const mStats = C.monthStats(monthEvents, taskMap);
    expect(mStats.taskCount).toBe(3);
    expect(mStats.eventCount).toBe(6);
    expect(mStats.currentStatusCounts).toEqual({ running: 1, blocked: 1, completed: 1, failed: 0, cancelled: 0 });
    expect(C.monthEventsOf(events, 2026, 11).length).toBe(0);
  });
});

describe('筛选、搜索、未结事项、产出链接', () => {
  it('Agent / 项目筛选与搜索', () => {
    expect(C.filterData(events, tasks, { agent: 'Codex', project: 'all', query: '' }).events.map(e => e.event_id)).toEqual(['e1', 'e2', 'e3', 'e6']);
    expect(C.filterData(events, tasks, { agent: 'all', project: '项目一', query: '' }).events.map(e => e.event_id)).toEqual(['e1', 'e2', 'e3']);
    expect(C.filterData(events, tasks, { agent: 'all', project: '项目三', query: '' }).events.map(e => e.event_id)).toEqual(['e6']);
    expect(C.searchResults(events, tasks, { agent: 'all', project: 'all', query: '成果a' }).map(r => r.taskId)).toEqual(['A']);
    expect(C.searchResults(events, tasks, { agent: 'all', project: 'all', query: '审批' }).map(r => r.taskId)).toEqual(['B']);
    expect(C.searchResults(events, tasks, { agent: 'Gemini', project: 'all', query: '任务A' }).length).toBe(0);
  });
  it('未结事项排序与持续时间', () => {
    const open = C.buildOpenTasks(tasks, '2026-12-22', { agent: 'all', project: 'all', query: '' });
    expect(open.map(o => o.task.task_id)).toEqual(['B', 'C']);
    expect(open[0].elapsedDays).toBe(3);
    expect(open[0].crossDay).toBe(true);
    expect(open[1].elapsedDays).toBe(2);
    expect(C.buildOpenTasks(tasks, '2026-12-22', { agent: 'Codex', project: 'all', query: '' }).map(o => o.task.task_id)).toEqual(['C']);
  });
  it('产出链接只允许 http/https/mailto', () => {
    for (const ok of ['https://example.com/a?b=1', 'http://127.0.0.1:8765/x', 'mailto:a@example.com']) {
      expect(C.validateArtifactUrl(ok)).toBeTruthy();
    }
    for (const bad of ['javascript:alert(1)', 'JAVASCRIPT:alert(1)', 'data:text/html,<script>', 'file:///etc/passwd', 'ftp://x/y', '/relative/path', '', '  ', null, undefined, 'vbscript:msgbox']) {
      expect(C.validateArtifactUrl(bad)).toBeNull();
    }
    expect(C.artifactLabel({ title: '报告', url: 'https://x' })).toBe('报告');
    expect(C.artifactLabel({ url: 'https://x' })).toBe('https://x');
    expect(C.artifactsOf({ artifacts: [{ title: 'a' }, null, 'x', { url: 'https://y' }] }).length).toBe(2);
  });
  it('筛选选项', () => {
    const opts = C.filterOptions(tasks, events);
    expect(opts.agents).toEqual([['Codex', 2], ['Gemini', 1]]);
    expect(opts.projects.map(p => p[0]).sort()).toEqual(['项目一', '项目三', '项目二'].sort());
  });
});

describe('事件徽标文案', () => {
  it('类型与状态同名时不重复显示', () => {
    expect(C.eventBadgeText({ event_type: 'blocked', status: 'blocked' })).toBe('阻塞');
    expect(C.eventBadgeText({ event_type: 'started', status: 'running' })).toBe('开始 · 进行中');
    expect(C.eventBadgeText({ event_type: 'finished', status: 'completed' })).toBe('结束 · 已完成');
    expect(C.eventBadgeText({ event_type: 'progress', status: 'blocked' })).toBe('进展 · 阻塞');
  });
});
describe('按当前状态和事件小时查找', () => {
  it('按任务当前状态筛选，保留匹配任务的历史状态与日志', () => {
    const completed = C.filterData(events, tasks, { status: 'completed' });
    expect(completed.events.map(e => e.event_id)).toEqual(['e1', 'e2', 'e3']);
    expect(completed.tasks.map(t => t.task_id)).toEqual(['A']);
    expect(C.buildOpenTasks(tasks, '2026-12-22', { status: 'blocked' }).map(i => i.task.task_id)).toEqual(['B']);
    expect(C.searchResults(events, tasks, { status: 'running', query: '审批' })).toHaveLength(0);
    expect(C.filterData(events, [], { status: 'completed' }).events.map(e => e.event_id)).toEqual(['e3']);
  });

  it('按上海时间分配到 24 个时段，忽略无效时间', () => {
    const hours = C.hourlyEvents([...events, { ...events[1], occurred_at: 'invalid' }]);
    expect(hours).toHaveLength(24);
    expect(hours[0].map(e => e.event_id)).toEqual(['e1']);
    expect(hours[10].map(e => e.event_id)).toEqual(['e2', 'e3']);
    expect(hours.flat()).toHaveLength(events.length);
  });
});
