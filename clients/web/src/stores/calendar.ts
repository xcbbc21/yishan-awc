import { computed, reactive, ref, watch } from 'vue';
import { defineStore } from 'pinia';

import { api, ApiError } from '../api/client';
import {
  addDaysToKey, addMonths, buildOpenTasks, dateKeyShanghai, dateTimeShanghai, daySummary,
  eventTypeLabel, eventsByDay, filterData, filterOptions, formatRangeLabel, monthEventsOf,
  monthGrid, monthStats, parseKey, searchResults, sortEventsAsc, statusLabel, hourlyEvents, timeShanghai,
  weekKeysOf, weekdayLabel, ALL_STATUSES,
} from '../core/calendar';
import type { AgentRecord, CalendarView, Filters, TaskItem, TaskStatus, WorkEvent } from '../types';

export const KEY_STORAGE = 'yishan_awc_session_token';

type ScopeCell = { key: string; day: number; inMonth: boolean };

export const useCalendarStore = defineStore('calendar', () => {
  // ---------------- 认证与连接状态 ----------------
  const key = ref(localStorage.getItem(KEY_STORAGE) || '');
  const authRequired = ref(true);
  const gateVisible = ref(false);
  const gateCancellable = ref(false);
  const gateError = ref('');
  const gateUsername = ref('admin');
  const gateInput = ref('');
  const userName = ref('');
  const userRole = ref('');
  const agentList = ref<AgentRecord[]>([]);
  const agentsLoading = ref(false);
  const agentsBusyId = ref<string | null>(null);
  const agentsError = ref('');
  const agentsModalOpen = ref(false);

  // ---------------- 数据 ----------------
  const events = ref<WorkEvent[]>([]);
  const tasks = ref<TaskItem[]>([]);
  const loaded = ref(false);
  const loading = ref(false);
  const refreshing = ref(false);
  const error = ref('');
  const statusKind = ref('');
  const statusText = ref('未连接');

  // ---------------- 视图与筛选 ----------------
  const todayKey = ref('');
  const selectedDay = ref('');
  const year = ref(0);
  const month = ref(0);
  const view = ref<CalendarView>('month');
  const selectedTaskId = ref<string | null>(null);
  const filters = reactive<Filters>({ status: 'all', agent: 'all', project: 'all', query: '' });
  const searchInput = ref('');
  const selectedHour = ref<number | null>(null);
  const latestFirst = ref(false);
  const autoRefresh = ref(true);

  // ---------------- 批量删除与折叠 ----------------
  const batchMode = ref(false);
  const selectedEventIds = reactive(new Set<string>());
  const expandedTaskCards = reactive(new Set<string>());

  let timer: ReturnType<typeof setInterval> | null = null;
  let searchDebounce: ReturnType<typeof setTimeout> | null = null;

  // ---------------- 派生数据 ----------------
  const canLoad = computed(() => !authRequired.value || !!key.value);
  const pendingAgentCount = computed(() => agentList.value.filter(a => a.status === 'pending').length);
  const isSuperAdmin = computed(() => userRole.value === 'super_admin' || !authRequired.value);
  const filterOpts = computed(() => filterOptions(tasks.value, events.value));
  const hasFilters = computed(() => filters.status !== 'all' || filters.agent !== 'all' || filters.project !== 'all' || !!searchInput.value);
  const statusTotals = computed(() => {
    // 历史日志也可能匹配关键词，计数与搜索结果同样按任务去重。
    const { events: matches, taskMap } = filterData(events.value, tasks.value, { ...filters, status: 'all' });
    return monthStats(matches, taskMap).currentStatusCounts;
  });
  const filtered = computed(() => filterData(events.value, tasks.value, filters));
  const byDay = computed(() => eventsByDay(filtered.value.events));
  const openTasks = computed(() => buildOpenTasks(tasks.value, todayKey.value, filters));

  const calendarScope = computed(() => {
    const selectedKey = selectedDay.value || todayKey.value;
    let scopeEvents: WorkEvent[] = [];
    let scopePrefix = '本月';
    let calLabel = `${year.value}年${month.value}月`;
    let cells: ScopeCell[] = [];
    if (view.value === 'week') {
      const keys = weekKeysOf(selectedKey);
      const keySet = new Set(keys);
      scopeEvents = filtered.value.events.filter(e => keySet.has(dateKeyShanghai(e.occurred_at) || ''));
      scopePrefix = '本周';
      calLabel = formatRangeLabel(keys[0], keys[keys.length - 1]);
      cells = keys.map(k => ({ key: k, day: parseKey(k)!.d, inMonth: true }));
    } else if (view.value === 'day') {
      scopeEvents = byDay.value.get(selectedKey) || [];
      scopePrefix = '当日';
      calLabel = selectedKey + ' ' + weekdayLabel(selectedKey);
      cells = [];
    } else {
      scopeEvents = monthEventsOf(filtered.value.events, year.value, month.value);
      cells = monthGrid(year.value, month.value);
    }
    const stats = monthStats(scopeEvents, filtered.value.taskMap);
    return { selectedKey, scopeEvents, scopePrefix, calLabel, cells, stats };
  });

  const detailLoading = computed(() => !loaded.value && loading.value);
  const isSearch = computed(() => !selectedTaskId.value && !!filters.query);
  const dayEvents = computed(() => byDay.value.get(selectedDay.value) || []);
  const hours = computed(() => hourlyEvents(dayEvents.value));
  const detailDayEvents = computed(() => selectedHour.value === null ? dayEvents.value : hours.value[selectedHour.value]);
  const detailDaySummary = computed(() => daySummary(detailDayEvents.value, filtered.value.taskMap));
  const searchList = computed(() => (isSearch.value ? searchResults(events.value, tasks.value, filters) : []));
  const selectedTask = computed(() => {
    if (!selectedTaskId.value) return null;
    return tasks.value.find(t => String(t.task_id) === selectedTaskId.value) || null;
  });
  const selectedTaskEvents = computed(() => {
    if (!selectedTaskId.value) return [];
    return sortEventsAsc(events.value.filter(e => String(e.task_id) === selectedTaskId.value));
  });
  const detailMode = computed<'loading' | 'task' | 'search' | 'day'>(() => {
    if (detailLoading.value) return 'loading';
    if (selectedTaskId.value) return 'task';
    if (filters.query) return 'search';
    return 'day';
  });

  // 仅保留当前可见范围内的批量选择，防止切换日期后误删隐藏日志。
  watch([selectedHour, selectedTaskId], exitBatch, { flush: 'sync' });
  watch([selectedDay, view, () => filters.agent, () => filters.project,
    () => filters.status, () => filters.query], () => {
    exitBatch();
    selectedHour.value = null;
    selectedTaskId.value = null;
  }, { flush: 'sync' });

  function selectHour(hour: number | null) {
    selectedTaskId.value = null;
    selectedHour.value = hour === selectedHour.value ? null : hour;
  }

  // ---------------- 基础动作 ----------------
  function initDateState() {
    todayKey.value = dateKeyShanghai(new Date()) || '';
    const p = parseKey(todayKey.value);
    if (p) {
      year.value = p.y;
      month.value = p.m;
    }
    selectedDay.value = todayKey.value;
  }

  function setStatus(kind: string, text: string) {
    statusKind.value = kind;
    statusText.value = text;
  }

  function showGate(cancellable = false, errorMsg = '') {
    gateVisible.value = true;
    gateError.value = errorMsg || '';
    gateCancellable.value = cancellable;
    gateInput.value = '';
  }

  function hideGate() {
    gateVisible.value = false;
    gateError.value = '';
  }

  function validateSelections() {
    const opts = filterOpts.value;
    if (filters.agent !== 'all' && !opts.agents.some(a => a[0] === filters.agent)) filters.agent = 'all';
    if (filters.project !== 'all' && !opts.projects.some(p => p[0] === filters.project)) filters.project = 'all';
    if (selectedTaskId.value && !tasks.value.some(t => String(t.task_id) === selectedTaskId.value)) selectedTaskId.value = null;
    const visible = selectedTaskId.value ? selectedTaskEvents.value : detailDayEvents.value;
    if (selectedHour.value !== null && !hours.value[selectedHour.value].length) selectedHour.value = null;
    if (!visible.length) exitBatch();
    const validEventIds = new Set(visible.map(e => String(e.event_id)));
    for (const id of [...selectedEventIds]) {
      if (!validEventIds.has(id)) selectedEventIds.delete(id);
    }
  }

  async function loadData(opts?: { silent?: boolean }) {
    const silent = !!(opts && opts.silent);
    if (!canLoad.value) {
      showGate(false);
      return;
    }
    if (loading.value || refreshing.value) return;
    if (silent) refreshing.value = true;
    else loading.value = true;
    if (!silent) {
      error.value = '';
      setStatus('loading', '加载中…');
    }
    try {
      const [evs, tks] = await Promise.all([api.listEvents(key.value), api.listTasks(key.value)]);
      events.value = Array.isArray(evs) ? evs : [];
      tasks.value = Array.isArray(tks) ? tks : [];
      loaded.value = true;
      error.value = '';
      setStatus('ok', '已连接' + (authRequired.value ? '' : '（本地免验证）') + ' · ' + events.value.length + ' 事件 / ' + tasks.value.length + ' 任务');
      hideGate();
      validateSelections();
      if (authRequired.value && key.value) {
        void refreshAdminState();
      }
    } catch (err) {
      const e = err as ApiError;
      error.value = e.message || '加载失败';
      setStatus('err', e.auth ? '认证失败' : '连接失败');
      if (e.auth) {
        key.value = '';
        localStorage.removeItem(KEY_STORAGE);
        showGate(false, e.message);
      }
    } finally {
      loading.value = false;
      refreshing.value = false;
    }
  }

  async function submitKey() {
    const username = gateUsername.value.trim() || 'admin';
    const val = gateInput.value.trim();
    if (!val) {
      gateError.value = '请输入管理员密码';
      return;
    }
    gateError.value = '';
    try {
      const result = await api.login(username, val);
      key.value = result.token;
      localStorage.setItem(KEY_STORAGE, result.token);
      error.value = '';
      await loadData();
      if (gateVisible.value) {
        key.value = '';
        localStorage.removeItem(KEY_STORAGE);
      }
    } catch (err) {
      key.value = '';
      localStorage.removeItem(KEY_STORAGE);
      gateError.value = (err as ApiError).message || '登录失败';
    }
  }

  async function logout() {
    const token = key.value;
    if (token) {
      try { await api.logout(token); } catch { /* 本地仍清理登录态 */ }
    }
    key.value = '';
    localStorage.removeItem(KEY_STORAGE);
    userName.value = '';
    userRole.value = '';
    agentList.value = [];
    agentsError.value = '';
    agentsModalOpen.value = false;
    events.value = [];
    tasks.value = [];
    loaded.value = false;
    batchMode.value = false;
    selectedEventIds.clear();
    expandedTaskCards.clear();
    selectedTaskId.value = null;
    clearFilters();
    showGate(false);
    setStatus('', '未连接');
  }

  // ---------------- 日期与视图交互 ----------------
  function clearSearch() {
    if (searchDebounce) clearTimeout(searchDebounce);
    filters.query = '';
    searchInput.value = '';
  }

  function selectDay(k: string, keepSearch = false) {
    if (selectedDay.value !== k) expandedTaskCards.clear();
    selectedDay.value = k;
    selectedTaskId.value = null;
    if (!keepSearch) clearSearch();
    selectedHour.value = null;
    const p = parseKey(k);
    if (p && (p.y !== year.value || p.m !== month.value)) {
      year.value = p.y;
      month.value = p.m;
    }
  }

  function gotoMonth(y: number, m: number, selectToday = false) {
    const prevDay = selectedDay.value;
    year.value = y;
    month.value = m;
    if (selectToday) {
      selectedDay.value = todayKey.value;
    } else {
      const prefix = y + '-' + String(m).padStart(2, '0');
      if (!selectedDay.value || !selectedDay.value.startsWith(prefix)) {
        selectedDay.value = todayKey.value.startsWith(prefix) ? todayKey.value : prefix + '-01';
      }
    }
    selectedTaskId.value = null;
    if (selectedDay.value !== prevDay) expandedTaskCards.clear();
  }

  function setView(v: CalendarView) {
    if (!['month', 'week', 'day'].includes(v)) return;
    view.value = v;
    selectedTaskId.value = null;
    if (v !== 'month' && selectedDay.value) {
      const p = parseKey(selectedDay.value);
      if (p) {
        year.value = p.y;
        month.value = p.m;
      }
    }
  }

  function navigateCalendar(delta: number) {
    if (view.value === 'month') {
      const t = addMonths(year.value, month.value, delta);
      gotoMonth(t.year, t.month);
    } else {
      const base = selectedDay.value || todayKey.value;
      const nk = addDaysToKey(base, delta * (view.value === 'week' ? 7 : 1));
      if (nk) selectDay(nk, true);
    }
  }

  function goToday() {
    clearSearch();
    selectedHour.value = null;
    if (view.value === 'month') {
      const p = parseKey(todayKey.value);
      if (p) gotoMonth(p.y, p.m, true);
    } else {
      selectDay(todayKey.value);
    }
  }

  // ---------------- 搜索与筛选 ----------------
  function onSearchInput(raw: string) {
    searchInput.value = raw;
    if (searchDebounce) clearTimeout(searchDebounce);
    searchDebounce = setTimeout(() => {
      filters.query = raw.trim();
      if (filters.query) selectedTaskId.value = null;
    }, 140);
  }

  function clearFilters() {
    filters.status = 'all';
    selectedHour.value = null;
    filters.agent = 'all';
    filters.project = 'all';
    clearSearch();
  }

  function toggleStatus(status: TaskStatus) {
    filters.status = filters.status === status ? 'all' : status;
  }

  function setAgentFilter(name: string) { filters.agent = name; }
  function setProjectFilter(name: string) { filters.project = name; }

  // ---------------- 任务详情与折叠 ----------------
  function openTask(taskId: string) {
    selectedTaskId.value = String(taskId);
  }

  function backToDay() {
    selectedTaskId.value = null;
  }

  function toggleExpand(tid: string) {
    if (expandedTaskCards.has(tid)) expandedTaskCards.delete(tid);
    else expandedTaskCards.add(tid);
  }

  // ---------------- 批量删除 ----------------
  function toggleBatchMode() {
    batchMode.value = !batchMode.value;
    if (!batchMode.value) selectedEventIds.clear();
  }

  function isEventSelected(id: string) {
    return selectedEventIds.has(id);
  }

  function setEventSelected(id: string, checked: boolean) {
    if (checked) selectedEventIds.add(id);
    else selectedEventIds.delete(id);
  }

  function selectAllEvents(ids: string[], checked: boolean) {
    for (const id of ids) {
      if (checked) selectedEventIds.add(id);
      else selectedEventIds.delete(id);
    }
  }

  function exitBatch() {
    batchMode.value = false;
    selectedEventIds.clear();
  }

  // ---------------- 删除动作 ----------------
  async function deleteEvent(eventId: string, label?: string) {
    const event = events.value.find(e => String(e.event_id) === String(eventId));
    if (!event) return;
    const tid = String(event.task_id);
    const count = events.value.filter(e => String(e.task_id) === tid).length;
    const name = label || event.title || eventTypeLabel(event.event_type) || '这条日志';
    const msg = count <= 1
      ? '确定删除「' + name + '」吗？这是该任务的最后一条日志，删除后整个任务也会被移除，且无法恢复。'
      : '确定删除「' + name + '」吗？删除后不可恢复，任务快照会按剩余日志重新计算。';
    if (!window.confirm(msg)) return;
    error.value = '';
    try {
      const result = await api.deleteEvent(key.value, eventId);
      if (selectedTaskId.value === tid && result && result.task_exists === false) selectedTaskId.value = null;
      await loadData();
    } catch (err) {
      const e = err as ApiError;
      error.value = e.message || '删除失败';
      if (e.auth) showGate(false, e.message);
    }
  }

  async function deleteTask(taskId: string, title?: string) {
    const name = title || '这个任务';
    if (!window.confirm('确定删除「' + name + '」及其全部日志吗？此操作不可恢复。')) return;
    error.value = '';
    try {
      await api.deleteTask(key.value, taskId);
      if (selectedTaskId.value && String(selectedTaskId.value) === String(taskId)) selectedTaskId.value = null;
      await loadData();
    } catch (err) {
      const e = err as ApiError;
      error.value = e.message || '删除失败';
      if (e.auth) showGate(false, e.message);
    }
  }

  async function batchDeleteSelected() {
    const ids = [...selectedEventIds];
    if (!ids.length) return;
    if (!window.confirm('确定批量删除选中的 ' + ids.length + ' 条日志吗？涉及的任务会按剩余日志重新计算；若某任务没有剩余日志，该任务也会被移除。此操作不可恢复。')) return;
    error.value = '';
    try {
      const result = await api.batchDeleteEvents(key.value, ids);
      if (selectedTaskId.value && result && Array.isArray(result.removed_tasks) && result.removed_tasks.includes(String(selectedTaskId.value))) {
        selectedTaskId.value = null;
      }
      batchMode.value = false;
      selectedEventIds.clear();
      await loadData();
    } catch (err) {
      const e = err as ApiError;
      error.value = e.message || '批量删除失败';
      if (e.auth) showGate(false, e.message);
    }
  }

  // ---------------- 自动刷新与启动 ----------------
  function setupAutoRefresh() {
    if (timer) clearInterval(timer);
    timer = setInterval(() => {
      if (autoRefresh.value && canLoad.value && loaded.value && !document.hidden && !loading.value && !refreshing.value) {
        void loadData({ silent: true });
      }
    }, 60000);
  }

  function onVisibilityChange() {
    if (!document.hidden && autoRefresh.value && canLoad.value && loaded.value) {
      void loadData({ silent: true });
    }
  }

  async function start() {
    initDateState();
    setupAutoRefresh();
    if (typeof document !== 'undefined') document.addEventListener('visibilitychange', onVisibilityChange);
    try {
      const health = await api.health();
      authRequired.value = health.auth_required !== false;
    } catch {
      authRequired.value = true;
    }
    if (!authRequired.value) {
      await loadData();
    } else if (key.value) {
      await loadData();
    } else {
      showGate(false);
      setStatus('', '未连接');
    }
  }

  function stop() {
    if (timer) clearInterval(timer);
    timer = null;
    if (searchDebounce) clearTimeout(searchDebounce);
    if (typeof document !== 'undefined') document.removeEventListener('visibilitychange', onVisibilityChange);
  }

  async function refreshAdminState() {
    if (!key.value) return;
    try {
      const [meRes, agentsRes] = await Promise.all([
        api.me(key.value).catch(() => null),
        api.listAgents(key.value).catch(() => null),
      ]);
      if (meRes) {
        userName.value = meRes.name || meRes.username || '';
        userRole.value = meRes.role || '';
      }
      if (Array.isArray(agentsRes)) {
        agentList.value = agentsRes;
      }
    } catch {
      // 不阻塞主日历加载
    }
  }

  async function loadAgents() {
    if (!key.value && authRequired.value) return;
    agentsLoading.value = true;
    agentsError.value = '';
    try {
      const [meRes, list] = await Promise.all([
        api.me(key.value).catch(() => null),
        api.listAgents(key.value),
      ]);
      if (meRes) {
        userName.value = meRes.name || meRes.username || '';
        userRole.value = meRes.role || '';
      }
      agentList.value = Array.isArray(list) ? list : [];
    } catch (err) {
      const e = err as ApiError;
      agentsError.value = e.message || '加载 Agent 列表失败';
      if (e.auth && e.status === 401) showGate(false, e.message);
    } finally {
      agentsLoading.value = false;
    }
  }

  function openAgentsModal() {
    agentsModalOpen.value = true;
    void loadAgents();
  }

  function closeAgentsModal() {
    agentsModalOpen.value = false;
    agentsError.value = '';
  }

  async function runAgentAction(agentId: string, action: () => Promise<unknown>) {
    if (agentsBusyId.value) return;
    agentsBusyId.value = agentId;
    agentsError.value = '';
    try {
      await action();
      await loadAgents();
    } catch (err) {
      const e = err as ApiError;
      agentsError.value = e.message || '操作失败';
      if (e.auth && e.status === 401) showGate(false, e.message);
    } finally {
      agentsBusyId.value = null;
    }
  }

  async function approveAgent(agentId: string) {
    await runAgentAction(agentId, () => api.approveAgent(key.value, agentId));
  }

  async function rejectAgent(agentId: string) {
    if (!window.confirm('确定拒绝该 Agent 的准入申请吗？')) return;
    await runAgentAction(agentId, () => api.rejectAgent(key.value, agentId));
  }

  async function revokeAgent(agentId: string, label?: string) {
    const name = label || agentId;
    if (!window.confirm(`确定吊销「${name}」的上报权限吗？吊销后该 Agent 将立即无法上报。`)) return;
    await runAgentAction(agentId, () => api.revokeAgent(key.value, agentId));
  }

  async function deleteAgent(agentId: string, label?: string) {
    const name = label || agentId;
    if (!window.confirm(`确定彻底删除「${name}」的白名单记录吗？此操作不可恢复。`)) return;
    await runAgentAction(agentId, () => api.deleteAgent(key.value, agentId));
  }

  function refreshClick() {
    if (!canLoad.value) showGate(false);
    else void loadData();
  }

  return {
    KEY_STORAGE,
    // state
    key, authRequired, gateVisible, gateCancellable, gateError, gateUsername, gateInput,
    userName, userRole, agentList, agentsLoading, agentsBusyId, agentsError, agentsModalOpen,
    events, tasks, loaded, loading, refreshing, error, statusKind, statusText,
    todayKey, selectedDay, year, month, view, selectedTaskId, filters, searchInput, autoRefresh,
    batchMode, selectedEventIds, expandedTaskCards,
    // computed
    canLoad, pendingAgentCount, isSuperAdmin, filterOpts, filtered, byDay, openTasks, calendarScope,
    hasFilters, statusTotals, toggleStatus, selectedHour, selectHour, hours, dayEvents, latestFirst,
    detailLoading, isSearch, detailDayEvents, detailDaySummary, searchList,
    selectedTask, selectedTaskEvents, detailMode,
    // helpers
    STATUSES: ALL_STATUSES,
    statusLabel, eventTypeLabel, dateTimeShanghai, timeShanghai,
    // actions
    initDateState, setStatus, showGate, hideGate, loadData, submitKey, logout,
    clearSearch, selectDay, gotoMonth, setView, navigateCalendar, goToday,
    onSearchInput, clearFilters, setAgentFilter, setProjectFilter,
    openTask, backToDay, toggleExpand,
    toggleBatchMode, isEventSelected, setEventSelected, selectAllEvents, exitBatch,
    deleteEvent, deleteTask, batchDeleteSelected,
    loadAgents, openAgentsModal, closeAgentsModal, approveAgent, rejectAgent, revokeAgent, deleteAgent,
    setupAutoRefresh, start, stop, refreshClick,
  };
});