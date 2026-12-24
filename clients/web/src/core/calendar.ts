/* Yishan_AWC · 纯逻辑核心（无 DOM 依赖，可被浏览器与测试复用）
 * 所有日期归属与展示统一按 Asia/Shanghai 计算，不依赖浏览器本地时区。
 */
import type {
  Artifact, CalendarView, DaySummary, EventType, Filters, MonthStats, OpenTaskItem,
  SearchResultItem, TaskGroup, TaskItem, TaskStatus, WorkEvent,
} from '../types';

export const TZ = 'Asia/Shanghai';
const DAY_MS = 86400000;
export const STATUS_VALUES: TaskStatus[] = ['running', 'blocked', 'completed', 'failed', 'cancelled'];
export const STATUS_LABELS: Record<string, string> = {
  running: '进行中', blocked: '阻塞', completed: '已完成', failed: '失败', cancelled: '已取消',
};
export const EVENT_TYPE_LABELS: Record<string, string> = {
  started: '开始', progress: '进展', blocked: '阻塞', finished: '结束',
};
export const WEEKDAY_LABELS = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'];

const SHANGHAI_OFFSET_MS = 8 * 3600 * 1000;
const PARTS_CACHE_LIMIT = 10000;

type Parts = { year: string; month: string; day: string; hour: string; minute: string; second: string };

const pad = (n: number) => (n < 10 ? '0' + n : String(n));
const partsCache = new Map<string, Parts | null>();

function computePartsFromMs(ms: number): Parts | null {
  if (!Number.isFinite(ms)) return null;
  // Asia/Shanghai 为固定 UTC+8（无夏令时），直接做整数偏移比 Intl.DateTimeFormat 快 20~50 倍
  const d = new Date(ms + SHANGHAI_OFFSET_MS);
  return {
    year: String(d.getUTCFullYear()),
    month: pad(d.getUTCMonth() + 1),
    day: pad(d.getUTCDate()),
    hour: pad(d.getUTCHours()),
    minute: pad(d.getUTCMinutes()),
    second: pad(d.getUTCSeconds()),
  };
}

function partsOf(input: Date | string | number | null | undefined): Parts | null {
  if (input == null) return null;
  if (typeof input === 'string') {
    const cached = partsCache.get(input);
    if (cached !== undefined) return cached;
    const ms = Date.parse(input);
    const result = computePartsFromMs(ms);
    if (partsCache.size >= PARTS_CACHE_LIMIT) partsCache.clear();
    partsCache.set(input, result);
    return result;
  }
  const ms = input instanceof Date ? input.getTime() : input;
  return computePartsFromMs(ms);
}

export function dateKeyShanghai(input: Date | string | number | null | undefined): string | null {
  const p = partsOf(input);
  return p ? `${p.year}-${p.month}-${p.day}` : null;
}
export function timeShanghai(input: Date | string | number | null | undefined): string {
  const p = partsOf(input);
  return p ? `${p.hour}:${p.minute}` : '--:--';
}
export function dateTimeShanghai(input: Date | string | number | null | undefined): string {
  const p = partsOf(input);
  return p ? `${p.year}-${p.month}-${p.day} ${p.hour}:${p.minute}` : '时间未知';
}
export function monthOfKey(key: string): string { return key ? key.slice(0, 7) : ''; }

export interface KeyParts { y: number; m: number; d: number }

export function parseKey(key: string | null | undefined): KeyParts | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(key || '');
  return m ? { y: Number(m[1]), m: Number(m[2]), d: Number(m[3]) } : null;
}
export function addMonths(year: number, month: number, delta: number): { year: number; month: number } {
  const idx = year * 12 + (month - 1) + delta;
  return { year: Math.floor(idx / 12), month: ((idx % 12) + 12) % 12 + 1 };
}
export function addDaysToKey(key: string, delta: number): string | null {
  const p = parseKey(key);
  if (!p) return null;
  const dt = new Date(Date.UTC(p.y, p.m - 1, p.d + delta));
  return `${dt.getUTCFullYear()}-${pad(dt.getUTCMonth() + 1)}-${pad(dt.getUTCDate())}`;
}
export function weekStartKey(key: string): string | null {
  const p = parseKey(key);
  if (!p) return null;
  const dow = (new Date(Date.UTC(p.y, p.m - 1, p.d)).getUTCDay() + 6) % 7;
  return addDaysToKey(key, -dow);
}
export function weekKeysOf(key: string): string[] {
  const start = weekStartKey(key);
  if (!start) return [];
  return Array.from({ length: 7 }, (_, i) => addDaysToKey(start, i)!);
}

export interface MonthCell { key: string; day: number; inMonth: boolean }

export function monthGrid(year: number, month: number): MonthCell[] {
  const first = new Date(Date.UTC(year, month - 1, 1));
  const daysInMonth = new Date(Date.UTC(year, month, 0)).getUTCDate();
  const offset = (first.getUTCDay() + 6) % 7; // 周一为第一列
  const total = Math.ceil((offset + daysInMonth) / 7) * 7;
  const cells: MonthCell[] = [];
  for (let i = 0; i < total; i++) {
    const dt = new Date(Date.UTC(year, month - 1, 1 - offset + i));
    const key = `${dt.getUTCFullYear()}-${pad(dt.getUTCMonth() + 1)}-${pad(dt.getUTCDate())}`;
    cells.push({ key, day: dt.getUTCDate(), inMonth: dt.getUTCMonth() + 1 === month && dt.getUTCFullYear() === year });
  }
  return cells;
}
export function weekdayLabel(key: string): string {
  const p = parseKey(key);
  if (!p) return '';
  return WEEKDAY_LABELS[(new Date(Date.UTC(p.y, p.m - 1, p.d)).getUTCDay() + 6) % 7];
}
export function daysBetweenKeys(fromKey: string, toKey: string): number {
  const a = parseKey(fromKey), b = parseKey(toKey);
  if (!a || !b) return 0;
  return Math.round((Date.UTC(b.y, b.m - 1, b.d) - Date.UTC(a.y, a.m - 1, a.d)) / DAY_MS);
}
export function daysInMonth(year: number, month: number): number {
  return new Date(Date.UTC(year, month, 0)).getUTCDate();
}

export function taskMapOf(tasks: TaskItem[] | null | undefined): Map<string, TaskItem> {
  const map = new Map<string, TaskItem>();
  for (const t of tasks || []) if (t && t.task_id) map.set(String(t.task_id), t);
  return map;
}
function eventTime(e: WorkEvent): string { return e.occurred_at || ''; }
export function sortEventsAsc(events: WorkEvent[]): WorkEvent[] {
  return events.slice().sort((a, b) => {
    const ta = String(eventTime(a)), tb = String(eventTime(b));
    if (ta !== tb) return ta < tb ? -1 : 1;
    const ra = String(a.received_at || ''), rb = String(b.received_at || '');
    return ra < rb ? -1 : ra > rb ? 1 : 0;
  });
}
export function taskProject(task: TaskItem | null | undefined, event?: WorkEvent | null): string {
  if (task && task.project) return String(task.project);
  if (event && event.project) return String(event.project);
  return '';
}
function matchesQuery(texts: unknown[], query: string): boolean {
  if (!query) return true;
  const q = String(query).trim().toLowerCase();
  if (!q) return true;
  return texts.some(t => t != null && String(t).toLowerCase().includes(q));
}
export function eventMatches(event: WorkEvent, task: TaskItem | null | undefined, filters?: Partial<Filters>): boolean {
  const f = filters || {};
  if (f.status && f.status !== 'all' && (task?.status ?? event.status) !== f.status) return false;
  const agent = (task && task.agent) || event.agent || '';
  if (f.agent && f.agent !== 'all' && agent !== f.agent) return false;
  const project = taskProject(task, event);
  if (f.project && f.project !== 'all' && project !== f.project) return false;
  const q = (f.query || '').trim();
  if (q) {
    const texts = [
      event.title, event.summary, event.outcome, event.blocker, event.next_action,
      task && task.title, task && task.summary, task && task.outcome, task && task.blocker, task && task.next_action,
      project, agent,
    ];
    if (!matchesQuery(texts, q)) return false;
  }
  return true;
}
export function taskMatchesFilters(task: TaskItem, filters?: Partial<Filters>): boolean {
  const f = filters || {};
  if (f.status && f.status !== 'all' && task.status !== f.status) return false;
  if (f.agent && f.agent !== 'all' && (task.agent || '') !== f.agent) return false;
  if (f.project && f.project !== 'all' && (task.project || '') !== f.project) return false;
  const q = (f.query || '').trim();
  if (q) {
    if (!matchesQuery([task.title, task.summary, task.outcome, task.blocker, task.next_action, task.project, task.agent], q)) return false;
  }
  return true;
}
export function filterData(events: WorkEvent[] | null | undefined, tasks: TaskItem[] | null | undefined, filters?: Partial<Filters>): { events: WorkEvent[]; tasks: TaskItem[]; taskMap: Map<string, TaskItem> } {
  const taskMap = taskMapOf(tasks);
  const filteredEvents = (events || []).filter(e => {
    const t = taskMap.get(String(e.task_id));
    return eventMatches(e, t, filters);
  });
  const filteredTasks = (tasks || []).filter(t => taskMatchesFilters(t, filters));
  return { events: filteredEvents, tasks: filteredTasks, taskMap };
}
export function hourlyEvents(events: WorkEvent[]): WorkEvent[][] {
  const hours = Array.from({ length: 24 }, (): WorkEvent[] => []);
  for (const event of events) {
    const hour = partsOf(event.occurred_at)?.hour;
    if (hour) hours[Number(hour)].push(event);
  }
  return hours;
}

export function eventsByDay(events: WorkEvent[] | null | undefined): Map<string, WorkEvent[]> {
  const map = new Map<string, WorkEvent[]>();
  for (const e of sortEventsAsc(events || [])) {
    const key = dateKeyShanghai(e.occurred_at);
    if (!key) continue;
    if (!map.has(key)) map.set(key, []);
    map.get(key)!.push(e);
  }
  return map;
}
export function groupDayByTask(dayEvents: WorkEvent[] | null | undefined, taskMap?: Map<string, TaskItem> | null): TaskGroup[] {
  const groups = new Map<string, WorkEvent[]>();
  for (const e of sortEventsAsc(dayEvents || [])) {
    const tid = String(e.task_id);
    if (!groups.has(tid)) groups.set(tid, []);
    groups.get(tid)!.push(e);
  }
  const list: TaskGroup[] = [];
  for (const [tid, evs] of groups.entries()) {
    const latest = evs[evs.length - 1];
    const task = taskMap ? taskMap.get(tid) : null;
    list.push({
      taskId: tid,
      events: evs,
      latestEvent: latest,
      latestStatus: latest.status,
      currentStatus: task ? task.status : null,
      task: task || null,
    });
  }
  // 有阻塞/进行中的排在前面，其余按最新事件时间倒序
  const weight: Record<string, number> = { blocked: 0, running: 1, failed: 2, completed: 3, cancelled: 4 };
  list.sort((a, b) => {
    const wa = weight[a.latestStatus] ?? 9, wb = weight[b.latestStatus] ?? 9;
    if (wa !== wb) return wa - wb;
    return String(eventTime(b.latestEvent)) < String(eventTime(a.latestEvent)) ? -1 : 1;
  });
  return list;
}
export function statusCountsOf(items: Array<string | TaskStatus | null | undefined | { status?: TaskStatus | null }>): Record<TaskStatus, number> {
  const counts: Record<TaskStatus, number> = { running: 0, blocked: 0, completed: 0, failed: 0, cancelled: 0 };
  for (const item of items || []) {
    const status = typeof item === 'string' ? item : (item && item.status);
    if (status && counts[status as TaskStatus] != null) counts[status as TaskStatus] += 1;
  }
  return counts;
}
export function daySummary(dayEvents: WorkEvent[] | null | undefined, taskMap?: Map<string, TaskItem> | null): DaySummary {
  const groups = groupDayByTask(dayEvents, taskMap);
  const dayStatuses = groups.map(g => g.latestStatus);
  return {
    taskCount: groups.length,
    eventCount: (dayEvents || []).length,
    statusCounts: statusCountsOf(dayStatuses),
    groups,
  };
}
export function monthStats(monthEvents: WorkEvent[] | null | undefined, taskMap?: Map<string, TaskItem> | null): MonthStats {
  const latestEventByTask = new Map<string, WorkEvent>();
  const list = monthEvents || [];
  for (const e of list) {
    const id = String(e.task_id);
    const prev = latestEventByTask.get(id);
    if (!prev) {
      latestEventByTask.set(id, e);
    } else {
      const ta = String(eventTime(prev)), tb = String(eventTime(e));
      if (tb > ta || (tb === ta && String(e.received_at || '') >= String(prev.received_at || ''))) {
        latestEventByTask.set(id, e);
      }
    }
  }
  const currentStatuses: TaskStatus[] = [];
  for (const [id, latestEv] of latestEventByTask.entries()) {
    const t = taskMap ? taskMap.get(id) : null;
    currentStatuses.push((t && t.status) || latestEv.status || 'running');
  }
  return {
    taskCount: latestEventByTask.size,
    eventCount: list.length,
    currentStatusCounts: statusCountsOf(currentStatuses),
  };
}
export function monthEventsOf(events: WorkEvent[] | null | undefined, year: number, month: number): WorkEvent[] {
  const prefix = `${year}-${pad(month)}`;
  return (events || []).filter(e => (dateKeyShanghai(e.occurred_at) || '').startsWith(prefix));
}
export function buildOpenTasks(tasks: TaskItem[] | null | undefined, todayKey: string, filters?: Partial<Filters>): OpenTaskItem[] {
  const out: OpenTaskItem[] = [];
  for (const t of tasks || []) {
    if (!['running', 'blocked'].includes(t.status)) continue;
    if (!taskMatchesFilters(t, filters || {})) continue;
    const createdDay = dateKeyShanghai(t.created_at || t.occurred_at) || todayKey;
    const elapsedDays = Math.max(1, daysBetweenKeys(createdDay, todayKey) + 1);
    out.push({ task: t, createdDay, elapsedDays, crossDay: createdDay < todayKey });
  }
  const weight: Record<string, number> = { blocked: 0, running: 1 };
  out.sort((a, b) => (weight[a.task.status] ?? 9) - (weight[b.task.status] ?? 9) || b.elapsedDays - a.elapsedDays);
  return out;
}
export function searchResults(events: WorkEvent[] | null | undefined, tasks: TaskItem[] | null | undefined, filters?: Partial<Filters>): SearchResultItem[] {
  const q = ((filters && filters.query) || '').trim();
  if (!q) return [];
  const taskMap = taskMapOf(tasks);
  const byTask = new Map<string, WorkEvent[]>();
  for (const e of filterData(events, tasks, filters).events) {
    const tid = String(e.task_id);
    if (!byTask.has(tid)) byTask.set(tid, []);
    byTask.get(tid)!.push(e);
  }
  const results: SearchResultItem[] = [];
  for (const [tid, evs] of byTask.entries()) {
    const sorted = sortEventsAsc(evs);
    const latest = sorted[sorted.length - 1];
    results.push({ taskId: tid, task: taskMap.get(tid) || null, events: sorted, latestEvent: latest });
  }
  results.sort((a, b) => String(eventTime(b.latestEvent)) < String(eventTime(a.latestEvent)) ? -1 : 1);
  return results;
}
export function filterOptions(tasks: TaskItem[] | null | undefined, events: WorkEvent[] | null | undefined): { agents: Array<[string, number]>; projects: Array<[string, number]> } {
  const agents = new Map<string, number>(), projects = new Map<string, number>();
  for (const t of tasks || []) {
    const a = t.agent || '';
    if (a) agents.set(a, (agents.get(a) || 0) + 1);
    const p = t.project || '';
    if (p) projects.set(p, (projects.get(p) || 0) + 1);
  }
  // 兼容只在事件里出现 project 的情况
  for (const e of events || []) {
    if (e.project && !projects.has(e.project)) projects.set(e.project, (projects.get(e.project) || 0) + 1);
  }
  const sortedAgents = [...agents.entries()].sort((a, b) => a[0].localeCompare(b[0], 'zh'));
  const sortedProjects = [...projects.entries()].sort((a, b) => a[0].localeCompare(b[0], 'zh'));
  return { agents: sortedAgents, projects: sortedProjects };
}
export function validateArtifactUrl(url: unknown): string | null {
  if (typeof url !== 'string') return null;
  const trimmed = url.trim();
  if (!trimmed) return null;
  try {
    const u = new URL(trimmed);
    if (!['http:', 'https:', 'mailto:'].includes(u.protocol)) return null;
    return u.href;
  } catch {
    return null;
  }
}
export function artifactLabel(artifact: Artifact | null | undefined): string {
  if (!artifact || typeof artifact !== 'object') return '';
  for (const k of ['title', 'name', 'label', 'filename', 'path', 'url'] as const) {
    const v = artifact[k];
    if (typeof v === 'string' && v.trim()) return v.trim();
  }
  try { return JSON.stringify(artifact); } catch { return ''; }
}
export function artifactsOf(obj: { artifacts?: unknown } | null | undefined): Artifact[] {
  if (!obj || !Array.isArray(obj.artifacts)) return [];
  return obj.artifacts.filter((a): a is Artifact => !!a && typeof a === 'object');
}

export function statusLabel(s: string | null | undefined): string {
  return (s && STATUS_LABELS[s]) || s || '未知';
}
export function eventTypeLabel(t: string | null | undefined): string {
  return (t && EVENT_TYPE_LABELS[t]) || t || '';
}
/** 事件徽标文案：事件类型与状态同名（如 blocked / 阻塞）时只显示一次，避免“阻塞 · 阻塞” */
export function eventBadgeText(e: { event_type?: string | null; status?: string | null }): string {
  const type = eventTypeLabel(e.event_type);
  const st = statusLabel(e.status);
  return type === st ? st : type + ' · ' + st;
}
export function formatRangeLabel(startKey: string, endKey: string): string {
  const a = parseKey(startKey), b = parseKey(endKey);
  if (!a || !b) return '';
  const left = a.y + '年' + a.m + '月' + a.d + '日';
  const right = (a.y === b.y ? (b.m + '月' + b.d + '日') : (b.y + '年' + b.m + '月' + b.d + '日'));
  return left + ' – ' + right;
}

export const ALL_STATUSES: TaskStatus[] = ['running', 'blocked', 'completed', 'failed', 'cancelled'];
export const STATUS_WEIGHT: Record<string, number> = { blocked: 0, running: 1, failed: 2, completed: 3, cancelled: 4 };
export type { CalendarView, EventType };