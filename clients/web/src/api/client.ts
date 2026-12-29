// Yishan_AWC · Web 客户端 API 封装
// 请求体类型由 contracts/openapi.json 生成（src/api/schema.d.ts），服务端与客户端只通过这套 HTTP 契约交互。
import type { components } from './schema';
import type {
  AdminRole, AdminUserItem, AgentRecord, AgentStatus, AuthMeResult,
  CalendarDayResponse, CalendarOverviewResponse, CalendarSearchResponse, CalendarWindowResponse,
  LlmProviderCreatePayload, LlmProviderItem, LlmProviderPatchPayload,
  LlmProviderTestPayload, LlmProviderTestResult, SemanticSearchResponse,
  TaskItem, TaskStatus, WorkEvent,
} from '../types';

export type EventInput = components['schemas']['Event'];
export type BatchDeleteInput = components['schemas']['BatchDeleteEvents'];

export interface HealthInfo {
  ok: boolean;
  service: string;
  version: string;
  schema_version: number;
  auth_required: boolean;
  public_url?: string | null;
  onboarding_url?: string | null;
  fallback_url?: string | null;
  fallback_onboarding_url?: string | null;
}

export interface DeleteEventResult {
  deleted: boolean;
  event_id: string;
  task_id: string;
  task_exists: boolean;
  remaining_events: number;
  applied_events: number;
}

export interface DeleteTaskResult {
  deleted: boolean;
  task_id: string;
  deleted_events: number;
}

export interface BatchDeleteResult {
  deleted: boolean;
  deleted_events: number;
  deleted_event_ids: string[];
  task_ids: string[];
  removed_tasks: string[];
  remaining_tasks: string[];
  remaining_events: number;
  not_found: string[];
}

export interface LoginResult {
  token: string;
  expires_at: string;
  role: string;
  name: string;
}

export interface ConditionalResult<T> {
  data: T;
  notModified: boolean;
}

export interface CalendarFilterParams {
  agent?: string;
  project?: string;
  status?: TaskStatus | 'all';
  q?: string;
}

export class ApiError extends Error {
  status: number;
  auth: boolean;
  constructor(message: string, status = 0, auth = false) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
    this.auth = auth;
  }
}

const rawBase = (import.meta.env.VITE_API_BASE_URL as string | undefined) || '';
let apiBase = rawBase.replace(/\/+$/, '');

const ETAG_CACHE_MAX = 128;
const etagCache = new Map<string, { etag: string; data: unknown }>();

export function clearApiCache(): void {
  etagCache.clear();
}

export function setApiBase(base: string): void {
  apiBase = (base || '').replace(/\/+$/, '');
}
export function getApiBase(): string {
  return apiBase;
}
function apiUrl(path: string): string {
  return apiBase ? apiBase + path : path;
}

function buildQuery(params: Record<string, string | number | boolean | undefined | null>): string {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === '') continue;
    sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? '?' + s : '';
}

function filterQueryFields(params?: CalendarFilterParams): Record<string, string | undefined> {
  if (!params) return {};
  return {
    agent: params.agent && params.agent !== 'all' ? params.agent : undefined,
    project: params.project && params.project !== 'all' ? params.project : undefined,
    status: params.status && params.status !== 'all' ? params.status : undefined,
    q: params.q?.trim() || undefined,
  };
}

interface RequestOptions {
  method?: string;
  token?: string;
  body?: unknown;
  prefix?: string;
}

async function handleErrorResponse(res: Response, opts: RequestOptions): Promise<never> {
  if (res.status === 401) throw new ApiError('管理员密钥无效（401）', 401, true);
  if (res.status === 403) throw new ApiError('需要管理员权限（403）', 403, true);
  let detail = '';
  try {
    const data = await res.json();
    if (data && data.detail) detail = typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail);
  } catch {
    // ignore non-JSON error body
  }
  if (opts.method === 'DELETE' && res.status === 404) detail = '记录不存在或已被删除';
  const msg = opts.prefix
    ? (detail ? `${opts.prefix}${detail}` : `${opts.prefix}HTTP ${res.status}`)
    : `请求失败 HTTP ${res.status}`;
  throw new ApiError(msg, res.status, false);
}

async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (opts.token) headers.Authorization = 'Bearer ' + opts.token;
  if (opts.body !== undefined) headers['Content-Type'] = 'application/json';
  let res: Response;
  try {
    res = await fetch(apiUrl(path), {
      method: opts.method || 'GET',
      headers,
      body: opts.body !== undefined ? JSON.stringify(opts.body) : undefined,
      cache: 'no-store',
    });
  } catch (err) {
    throw new ApiError(err instanceof Error ? err.message : '网络错误', 0, false);
  }
  if (!res.ok) await handleErrorResponse(res, opts);
  return res.json() as Promise<T>;
}

async function requestConditional<T>(path: string, opts: { token?: string; bypassCache?: boolean } = {}): Promise<ConditionalResult<T>> {
  const url = apiUrl(path);
  const cacheKey = `${url}|${opts.token ? opts.token.slice(-12) : ''}`;
  const cached = opts.bypassCache ? undefined : etagCache.get(cacheKey);
  const headers: Record<string, string> = {};
  if (opts.token) headers.Authorization = 'Bearer ' + opts.token;
  if (cached?.etag) headers['If-None-Match'] = cached.etag;
  let res: Response;
  try {
    res = await fetch(url, {
      method: 'GET',
      headers,
      cache: 'no-store',
    });
  } catch (err) {
    throw new ApiError(err instanceof Error ? err.message : '网络错误', 0, false);
  }
  if (res.status === 304 && cached) {
    return { data: cached.data as T, notModified: true };
  }
  if (!res.ok) await handleErrorResponse(res, opts);
  const data = (await res.json()) as T;
  const etag = res.headers.get('etag');
  if (etag) {
    if (etagCache.size >= ETAG_CACHE_MAX) {
      const oldest = etagCache.keys().next().value;
      if (oldest !== undefined) etagCache.delete(oldest);
    }
    etagCache.set(cacheKey, { etag, data });
  }
  return { data, notModified: false };
}

export const api = {
  clearCache: clearApiCache,
  health(): Promise<HealthInfo> {
    return request<HealthInfo>('/health');
  },
  async login(username: string, password: string): Promise<LoginResult> {
    let res: Response;
    try {
      res = await fetch(apiUrl('/api/v1/auth/login'), {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ username, password }),
        cache: 'no-store',
      });
    } catch (err) {
      throw new ApiError(err instanceof Error ? err.message : '网络错误', 0, false);
    }
    if (res.status === 401) throw new ApiError('密码错误（401）', 401, true);
    if (res.status === 429) {
      const retry = Number(res.headers.get('Retry-After') || '0');
      const wait = retry > 0 ? `${Math.ceil(retry / 60)} 分钟左右` : '稍后';
      throw new ApiError(`登录尝试过于频繁，请${wait}后再试（429）`, 429, false);
    }
    if (!res.ok) throw new ApiError(`登录失败 HTTP ${res.status}`, res.status, false);
    return res.json() as Promise<LoginResult>;
  },
  logout(token: string): Promise<{ ok: boolean }> {
    return request<{ ok: boolean }>('/api/v1/auth/logout', { method: 'POST', token });
  },
  listEvents(token: string): Promise<WorkEvent[]> {
    return request<WorkEvent[]>('/api/v1/events', { token });
  },
  listTasks(token: string): Promise<TaskItem[]> {
    return request<TaskItem[]>('/api/v1/tasks', { token });
  },
  getTask(token: string, taskId: string, bypassCache = false): Promise<ConditionalResult<TaskItem>> {
    return requestConditional<TaskItem>('/api/v1/tasks/' + encodeURIComponent(taskId), { token, bypassCache });
  },
  calendarOverview(token: string, params?: CalendarFilterParams, bypassCache = false): Promise<ConditionalResult<CalendarOverviewResponse>> {
    const qs = buildQuery(filterQueryFields(params));
    return requestConditional<CalendarOverviewResponse>(`/api/v1/calendar/overview${qs}`, { token, bypassCache });
  },
  calendarWindow(
    token: string,
    params: CalendarFilterParams & { from: string; to: string; scope_from?: string; scope_to?: string; include_previews?: boolean },
    bypassCache = false,
  ): Promise<ConditionalResult<CalendarWindowResponse>> {
    const qs = buildQuery({
      from: params.from,
      to: params.to,
      scope_from: params.scope_from,
      scope_to: params.scope_to,
      include_previews: params.include_previews ? 'true' : undefined,
      ...filterQueryFields(params),
    });
    return requestConditional<CalendarWindowResponse>(`/api/v1/calendar/window${qs}`, { token, bypassCache });
  },
  calendarDay(
    token: string,
    params: CalendarFilterParams & { date: string },
    bypassCache = false,
  ): Promise<ConditionalResult<CalendarDayResponse>> {
    const qs = buildQuery({
      date: params.date,
      ...filterQueryFields(params),
    });
    return requestConditional<CalendarDayResponse>(`/api/v1/calendar/day${qs}`, { token, bypassCache });
  },
  calendarSearch(
    token: string,
    params: CalendarFilterParams & { q: string; limit?: number; offset?: number },
    bypassCache = false,
  ): Promise<ConditionalResult<CalendarSearchResponse>> {
    const qs = buildQuery({
      ...filterQueryFields(params),
      q: params.q.trim(),
      limit: params.limit ?? 30,
      offset: params.offset ?? 0,
    });
    return requestConditional<CalendarSearchResponse>(`/api/v1/calendar/search${qs}`, { token, bypassCache });
  },
  deleteEvent(token: string, eventId: string): Promise<DeleteEventResult> {
    return request<DeleteEventResult>('/api/v1/events/' + encodeURIComponent(eventId), {
      method: 'DELETE', token, prefix: '删除失败：',
    });
  },
  deleteTask(token: string, taskId: string): Promise<DeleteTaskResult> {
    return request<DeleteTaskResult>('/api/v1/tasks/' + encodeURIComponent(taskId), {
      method: 'DELETE', token, prefix: '删除失败：',
    });
  },
  batchDeleteEvents(token: string, eventIds: string[]): Promise<BatchDeleteResult> {
    const body: BatchDeleteInput = { event_ids: eventIds };
    return request<BatchDeleteResult>('/api/v1/events/batch-delete', {
      method: 'POST', token, body, prefix: '批量删除失败：',
    });
  },
  me(token: string): Promise<AuthMeResult> {
    return request<AuthMeResult>('/api/v1/auth/me', { token });
  },
  listAgents(token: string, status?: AgentStatus): Promise<AgentRecord[]> {
    const qs = status ? `?status=${encodeURIComponent(status)}` : '';
    return request<AgentRecord[]>(`/api/v1/admin/agents${qs}`, { token, prefix: '加载 Agent 列表失败：' });
  },
  approveAgent(token: string, agentId: string): Promise<AgentRecord> {
    return request<AgentRecord>(`/api/v1/admin/agents/${encodeURIComponent(agentId)}/approve`, {
      method: 'POST', token, prefix: '批准失败：',
    });
  },
  rejectAgent(token: string, agentId: string): Promise<AgentRecord> {
    return request<AgentRecord>(`/api/v1/admin/agents/${encodeURIComponent(agentId)}/reject`, {
      method: 'POST', token, prefix: '拒绝失败：',
    });
  },
  revokeAgent(token: string, agentId: string): Promise<AgentRecord> {
    return request<AgentRecord>(`/api/v1/admin/agents/${encodeURIComponent(agentId)}/revoke`, {
      method: 'POST', token, prefix: '吊销失败：',
    });
  },
  deleteAgent(token: string, agentId: string): Promise<{ ok: boolean; agent_id: string }> {
    return request<{ ok: boolean; agent_id: string }>(`/api/v1/admin/agents/${encodeURIComponent(agentId)}`, {
      method: 'DELETE', token, prefix: '删除 Agent 失败：',
    });
  },
  listUsers(token: string): Promise<AdminUserItem[]> {
    return request<AdminUserItem[]>('/api/v1/admin/users', { token, prefix: '加载管理员列表失败：' });
  },
  createUser(token: string, payload: { username: string; password: string; role: AdminRole }): Promise<AdminUserItem> {
    return request<AdminUserItem>('/api/v1/admin/users', {
      method: 'POST', token, body: payload, prefix: '创建账号失败：',
    });
  },
  patchUser(token: string, username: string, payload: { password?: string; role?: AdminRole; is_active?: boolean }): Promise<AdminUserItem> {
    return request<AdminUserItem>(`/api/v1/admin/users/${encodeURIComponent(username)}`, {
      method: 'PATCH', token, body: payload, prefix: '更新账号失败：',
    });
  },
  deleteUser(token: string, username: string): Promise<{ ok: boolean; username: string }> {
    return request<{ ok: boolean; username: string }>(`/api/v1/admin/users/${encodeURIComponent(username)}`, {
      method: 'DELETE', token, prefix: '删除账号失败：',
    });
  },
  revokeAllSessions(token: string): Promise<{ ok: boolean; revoked: number }> {
    return request<{ ok: boolean; revoked: number }>('/api/v1/admin/sessions/revoke-all', {
      method: 'POST', token, prefix: '吊销会话失败：',
    });
  },
  listLlmProviders(token: string): Promise<LlmProviderItem[]> {
    return request<LlmProviderItem[]>('/api/v1/llm/providers', {
      token, prefix: '加载 AI 模型配置失败：',
    });
  },
  createLlmProvider(token: string, payload: LlmProviderCreatePayload): Promise<LlmProviderItem> {
    return request<LlmProviderItem>('/api/v1/llm/providers', {
      method: 'POST', token, body: payload, prefix: '创建模型配置失败：',
    });
  },
  patchLlmProvider(token: string, providerId: string, payload: LlmProviderPatchPayload): Promise<LlmProviderItem> {
    return request<LlmProviderItem>(`/api/v1/llm/providers/${encodeURIComponent(providerId)}`, {
      method: 'PATCH', token, body: payload, prefix: '更新模型配置失败：',
    });
  },
  deleteLlmProvider(token: string, providerId: string): Promise<{ ok: boolean; id: string }> {
    return request<{ ok: boolean; id: string }>(`/api/v1/llm/providers/${encodeURIComponent(providerId)}`, {
      method: 'DELETE', token, prefix: '删除模型配置失败：',
    });
  },
  setDefaultLlmProvider(token: string, providerId: string): Promise<LlmProviderItem> {
    return request<LlmProviderItem>(`/api/v1/llm/providers/${encodeURIComponent(providerId)}/default`, {
      method: 'POST', token, prefix: '切换默认模型失败：',
    });
  },
  testLlmProvider(token: string, payload: LlmProviderTestPayload): Promise<LlmProviderTestResult> {
    return request<LlmProviderTestResult>('/api/v1/llm/providers/test', {
      method: 'POST', token, body: payload, prefix: '测试连通性失败：',
    });
  },
  semanticSearch(
    token: string,
    payload: CalendarFilterParams & { query: string; provider_id?: string | null; limit?: number },
  ): Promise<SemanticSearchResponse> {
    const body = {
      query: payload.query.trim(),
      provider_id: payload.provider_id || undefined,
      agent: payload.agent && payload.agent !== 'all' ? payload.agent : undefined,
      project: payload.project && payload.project !== 'all' ? payload.project : undefined,
      status: payload.status && payload.status !== 'all' ? payload.status : undefined,
      limit: payload.limit ?? 20,
    };
    return request<SemanticSearchResponse>('/api/v1/calendar/semantic-search', {
      method: 'POST', token, body, prefix: 'AI 语义查询失败：',
    });
  },
};
