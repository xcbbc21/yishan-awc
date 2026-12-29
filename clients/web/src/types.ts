// Yishan_AWC · Web 客户端领域类型
// 请求体类型来自 OpenAPI 生成的 src/api/schema.d.ts；响应体结构由服务端测试保证向后兼容。

export type TaskStatus = 'running' | 'blocked' | 'completed' | 'failed' | 'cancelled';
export type EventType = 'started' | 'progress' | 'blocked' | 'finished';
export type CalendarView = 'month' | 'week' | 'day';

export interface Artifact {
  title?: string;
  name?: string;
  label?: string;
  filename?: string;
  path?: string;
  url?: string;
  href?: string;
  [key: string]: unknown;
}

export interface WorkEvent {
  schema_version?: string;
  task_id: string;
  event_id: string;
  event_type: EventType;
  status: TaskStatus;
  occurred_at: string;
  title: string;
  summary: string;
  kind?: string;
  project?: string | null;
  outcome?: string | null;
  blocker?: string | null;
  next_action?: string | null;
  artifacts?: Artifact[];
  session_ref?: string | null;
  parent_task_id?: string | null;
  agent?: string;
  received_at?: string;
  applied?: boolean;
  late?: boolean;
}

export interface TaskItem {
  task_id: string;
  event_id?: string;
  event_type?: EventType;
  status: TaskStatus;
  occurred_at: string;
  title: string;
  summary: string;
  kind?: string;
  project?: string | null;
  outcome?: string | null;
  blocker?: string | null;
  next_action?: string | null;
  artifacts?: Artifact[];
  session_ref?: string | null;
  parent_task_id?: string | null;
  agent?: string;
  created_at?: string | null;
  updated_at?: string | null;
  finished_at?: string | null;
  events?: WorkEvent[];
}

export interface Filters {
  status?: TaskStatus | 'all';
  agent: string;
  project: string;
  query: string;
}

export interface TaskGroup {
  taskId: string;
  events: WorkEvent[];
  latestEvent: WorkEvent;
  latestStatus: TaskStatus;
  currentStatus: TaskStatus | null;
  task: TaskItem | null;
}

export interface DaySummary {
  taskCount: number;
  eventCount: number;
  statusCounts: Record<TaskStatus, number>;
  groups: TaskGroup[];
}

export interface MonthStats {
  taskCount: number;
  eventCount: number;
  currentStatusCounts: Record<TaskStatus, number>;
}

export interface OpenTaskItem {
  task: TaskItem;
  createdDay: string;
  elapsedDays: number;
  crossDay: boolean;
}

export interface SearchResultItem {
  taskId: string;
  task: TaskItem | null;
  events: WorkEvent[];
  latestEvent: WorkEvent;
}

export interface CalendarOverviewResponse {
  total_tasks: number;
  total_events: number;
  agents: Array<[string, number]>;
  projects: Array<[string, number]>;
  status_totals: Record<TaskStatus, number>;
  open_tasks: TaskItem[];
}

export interface CalendarWindowPreview {
  task_id: string;
  title: string;
  latest_status: TaskStatus;
  occurred_at: string;
}

export interface CalendarWindowDay {
  task_count: number;
  event_count: number;
  status_counts: Record<TaskStatus, number>;
  previews?: CalendarWindowPreview[];
}

export interface CalendarWindowResponse {
  from: string;
  to: string;
  scope_from: string;
  scope_to: string;
  days: Record<string, CalendarWindowDay>;
  scope_stats: {
    task_count: number;
    event_count: number;
    current_status_counts: Record<TaskStatus, number>;
  };
}

export interface CalendarDayResponse {
  date: string;
  events: WorkEvent[];
  tasks: TaskItem[];
  task_event_counts: Record<string, number>;
}

export interface CalendarSearchItem {
  task_id: string;
  task: TaskItem | null;
  matched_event_count: number;
  latest_event: WorkEvent;
}

export interface CalendarSearchResponse {
  total: number;
  limit: number;
  offset: number;
  has_more: boolean;
  items: CalendarSearchItem[];
}

export type AgentStatus = 'pending' | 'approved' | 'rejected' | 'revoked';

export interface AgentRecord {
  agent_id: string;
  agent_name: string;
  instance_label: string;
  status: AgentStatus;
  note: string;
  created_at: string;
  decided_by: string | null;
  decided_at: string | null;
  last_seen_at: string | null;
}

export interface AuthMeResult {
  username?: string;
  name: string;
  role: string;
  auth_type?: string;
  expires_at?: string | null;
  agent_id?: string | null;
}

export type AdminRole = 'super_admin' | 'admin';

export interface AdminUserItem {
  username: string;
  role: AdminRole;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export type SearchMode = 'keyword' | 'semantic';
export type AdminModalSection = 'agents' | 'users' | 'llm';
export type LlmProtocol = 'openai_compatible' | 'anthropic' | 'gemini';

export interface LlmProviderItem {
  id: string;
  name: string;
  protocol: LlmProtocol;
  base_url: string;
  model: string;
  has_api_key: boolean;
  api_key_masked: string;
  extra_headers: Record<string, string>;
  timeout_seconds: number;
  is_default: boolean;
  enabled: boolean;
  created_at: string;
  updated_at: string;
}

export interface LlmProviderCreatePayload {
  name: string;
  protocol: LlmProtocol;
  base_url: string;
  model: string;
  api_key?: string;
  extra_headers?: Record<string, string>;
  timeout_seconds?: number;
  is_default?: boolean;
  enabled?: boolean;
}

export interface LlmProviderPatchPayload {
  name?: string;
  protocol?: LlmProtocol;
  base_url?: string;
  model?: string;
  api_key?: string;
  extra_headers?: Record<string, string>;
  timeout_seconds?: number;
  is_default?: boolean;
  enabled?: boolean;
}

export interface LlmProviderTestPayload {
  provider_id?: string | null;
  protocol?: LlmProtocol | null;
  base_url?: string | null;
  model?: string | null;
  api_key?: string | null;
  extra_headers?: Record<string, string> | null;
  timeout_seconds?: number | null;
}

export interface LlmProviderTestResult {
  ok: boolean;
  latency_ms: number;
  model: string;
  reply_preview: string;
  error: string | null;
}

export interface SemanticInterpretedFilters {
  date_from: string | null;
  date_to: string | null;
  agent: string | null;
  status: string | null;
  keywords: string[];
  intent_summary: string;
}

export interface SemanticSearchItem {
  task_id: string;
  score: number;
  reason: string;
  task: TaskItem | null;
  latest_event: WorkEvent;
  matched_event_count: number;
}

export interface SemanticSearchResponse {
  query: string;
  provider_id: string;
  provider_name: string;
  model: string;
  answer: string;
  interpreted_filters: SemanticInterpretedFilters;
  total: number;
  items: SemanticSearchItem[];
  latency_ms: number;
  mode: 'single_pass' | 'two_stage' | 'empty';
}