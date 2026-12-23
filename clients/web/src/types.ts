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