import { computed, reactive, ref, shallowRef, watch } from 'vue';
import { defineStore } from 'pinia';

import { api, ApiError, type CalendarFilterParams } from '../api/client';
import {
  addDaysToKey, addMonths, buildOpenTasks, dateKeyShanghai, dateTimeShanghai, daySummary,
  daysInMonth, eventTypeLabel, formatRangeLabel, hourlyEvents, monthGrid, monthStats,
  parseKey, sortEventsAsc, statusLabel, taskMapOf, timeShanghai, weekKeysOf, weekdayLabel,
  ALL_STATUSES,
} from '../core/calendar';
import type {
  AdminModalSection, AgentRecord, CalendarDayResponse, CalendarOverviewResponse, CalendarSearchItem,
  CalendarView, CalendarWindowDay, CalendarWindowResponse, Filters, LlmProviderItem, MonthStats,
  SearchMode, SemanticSearchResponse, TaskItem, TaskStatus, WorkEvent,
} from '../types';

export const KEY_STORAGE = 'yishan_awc_session_token';
const SEARCH_PAGE_SIZE = 30;
const VISIBILITY_REFRESH_COOLDOWN_MS = 20_000;

type ScopeCell = { key: string; day: number; inMonth: boolean };

function emptyStatusCounts(): Record<TaskStatus, number> {
  return { running: 0, blocked: 0, completed: 0, failed: 0, cancelled: 0 };
}

function emptyMonthStats(): MonthStats {
  return { taskCount: 0, eventCount: 0, currentStatusCounts: emptyStatusCounts() };
}

export const useCalendarStore = defineStore('calendar', () => {
  // ---------------- 认证与连接状态 ----------------
  const key = ref(localStorage.getItem(KEY_STORAGE) || '');
  const authRequired = ref(true);
  const publicUrl = ref('');
  const onboardingUrl = ref('');
  const fallbackUrl = ref('');
  const fallbackOnboardingUrl = ref('');
  const gateVisible = ref(false);
  const gateCancellable = ref(false);
  const gateError = ref('');
  const gateUsername = ref('admin');
  const gateInput = ref('');
  const userName = ref('');
  const userRole = ref('');
  const agentList = shallowRef<AgentRecord[]>([]);
  const agentsLoading = ref(false);
  const agentsBusyId = ref<string | null>(null);
  const agentsError = ref('');
  const agentsModalOpen = ref(false);
  const adminModalInitialSection = ref<AdminModalSection>('agents');

  // ---------------- LLM 模型厂商与语义查询 ----------------
  const searchMode = ref<SearchMode>('keyword');
  const semanticInput = ref('');
  const semanticLoading = ref(false);
  const semanticError = ref('');
  const semanticResult = shallowRef<SemanticSearchResponse | null>(null);
  const selectedProviderId = ref('');
  const llmProviders = shallowRef<LlmProviderItem[]>([]);
  const llmProvidersLoading = ref(false);
  const llmProvidersError = ref('');
  const llmBusyId = ref<string | null>(null);

  // ---------------- 按需加载数据（shallowRef 避免深度代理大列表） ----------------
  const totalTasks = ref(0);
  const totalEvents = ref(0);
  const agentOptsRaw = shallowRef<Array<[string, number]>>([]);
  const projectOptsRaw = shallowRef<Array<[string, number]>>([]);
  const statusTotalsRaw = shallowRef<Record<TaskStatus, number>>(emptyStatusCounts());
  const openTaskRows = shallowRef<TaskItem[]>([]);

  const windowDays = shallowRef<Record<string, CalendarWindowDay>>({});
  const windowScopeStats = shallowRef<MonthStats>(emptyMonthStats());

  const dayEventsRaw = shallowRef<WorkEvent[]>([]);
  const dayTasksRaw = shallowRef<TaskItem[]>([]);
  const dayTaskEventCounts = shallowRef<Record<string, number>>({});

  const selectedTaskDetail = shallowRef<TaskItem | null>(null);
  const selectedTaskLoading = ref(false);

  const searchItems = shallowRef<CalendarSearchItem[]>([]);
  const searchTotal = ref(0);
  const searchHasMore = ref(false);
  const searchLoading = ref(false);
  const searchLoadingMore = ref(false);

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
  let lastLoadedAt = 0;
  let adminStateLoaded = false;

  // 单调序号防并发乱序覆盖
  let overviewSeq = 0;
  let windowSeq = 0;
  let daySeq = 0;
  let taskSeq = 0;
  let searchSeq = 0;
  let semanticSeq = 0;

  // ---------------- 派生数据 ----------------
  const canLoad = computed(() => !authRequired.value || !!key.value);
  const pendingAgentCount = computed(() => agentList.value.filter(a => a.status === 'pending').length);
  const isSuperAdmin = computed(() => userRole.value === 'super_admin' || !authRequired.value);
  const filterOpts = computed(() => ({
    agents: [...agentOptsRaw.value].sort((a, b) => a[0].localeCompare(b[0], 'zh')),
    projects: [...projectOptsRaw.value].sort((a, b) => a[0].localeCompare(b[0], 'zh')),
  }));
  const hasFilters = computed(() => filters.status !== 'all' || filters.agent !== 'all' || filters.project !== 'all' || !!searchInput.value);
  const statusTotals = computed(() => statusTotalsRaw.value);
  const openTasks = computed(() => buildOpenTasks(openTaskRows.value, todayKey.value, filters));

  const dayTaskMap = computed(() => taskMapOf(dayTasksRaw.value));
  const dayEvents = computed(() => dayEventsRaw.value);
  const hours = computed(() => hourlyEvents(dayEvents.value));
  const detailDayEvents = computed(() => selectedHour.value === null ? dayEvents.value : hours.value[selectedHour.value]);
  const detailDaySummary = computed(() => daySummary(detailDayEvents.value, dayTaskMap.value));

  const calendarScope = computed(() => {
    const selectedKey = selectedDay.value || todayKey.value;
    let scopePrefix = '本月';
    let calLabel = `${year.value}年${month.value}月`;
    let cells: ScopeCell[] = [];
    let fromDay = selectedKey;
    let toDay = selectedKey;
    let scopeFrom = selectedKey;
    let scopeTo = selectedKey;

    if (view.value === 'week') {
      const keys = weekKeysOf(selectedKey);
      scopePrefix = '本周';
      calLabel = keys.length ? formatRangeLabel(keys[0], keys[keys.length - 1]) : '';
      cells = keys.map(k => ({ key: k, day: parseKey(k)!.d, inMonth: true }));
      if (keys.length) {
        fromDay = keys[0];
        toDay = keys[keys.length - 1];
        scopeFrom = fromDay;
        scopeTo = toDay;
      }
    } else if (view.value === 'day') {
      scopePrefix = '当日';
      calLabel = selectedKey + ' ' + weekdayLabel(selectedKey);
      cells = [];
    } else {
      cells = monthGrid(year.value, month.value);
      if (cells.length) {
        fromDay = cells[0].key;
        toDay = cells[cells.length - 1].key;
      }
      const mm = String(month.value).padStart(2, '0');
      const dim = String(daysInMonth(year.value, month.value)).padStart(2, '0');
      scopeFrom = `${year.value}-${mm}-01`;
      scopeTo = `${year.value}-${mm}-${dim}`;
    }

    const stats: MonthStats = view.value === 'day'
      ? monthStats(dayEventsRaw.value, dayTaskMap.value)
      : windowScopeStats.value;

    return { selectedKey, scopePrefix, calLabel, cells, stats, fromDay, toDay, scopeFrom, scopeTo };
  });

  const detailLoading = computed(() => !loaded.value && loading.value);
  const isSearch = computed(() => !selectedTaskId.value && !!filters.query);

  const selectedTask = computed(() => {
    if (!selectedTaskId.value) return null;
    if (selectedTaskDetail.value && String(selectedTaskDetail.value.task_id) === selectedTaskId.value) {
      return selectedTaskDetail.value;
    }
    return dayTasksRaw.value.find(t => String(t.task_id) === selectedTaskId.value)
      || openTaskRows.value.find(t => String(t.task_id) === selectedTaskId.value)
      || searchItems.value.find(r => r.task_id === selectedTaskId.value)?.task
      || semanticResult.value?.items.find(r => r.task_id === selectedTaskId.value)?.task
      || null;
  });

  const enabledLlmProviders = computed(() => llmProviders.value.filter(p => p.enabled));
  const activeLlmProvider = computed(() => {
    const list = enabledLlmProviders.value;
    if (!list.length) return null;
    if (selectedProviderId.value) {
      const picked = list.find(p => p.id === selectedProviderId.value);
      if (picked) return picked;
    }
    return list.find(p => p.is_default) || list[0];
  });

  const selectedTaskEvents = computed(() => {
    if (!selectedTaskId.value) return [];
    if (selectedTaskDetail.value && String(selectedTaskDetail.value.task_id) === selectedTaskId.value && Array.isArray(selectedTaskDetail.value.events)) {
      return sortEventsAsc(selectedTaskDetail.value.events);
    }
    return sortEventsAsc(dayEventsRaw.value.filter(e => String(e.task_id) === selectedTaskId.value));
  });

  const detailMode = computed<'loading' | 'task' | 'semantic' | 'search' | 'day'>(() => {
    if (detailLoading.value) return 'loading';
    if (selectedTaskId.value) return 'task';
    if (searchMode.value === 'semantic') return 'semantic';
    if (filters.query) return 'search';
    return 'day';
  });

  function currentFilterParams(): CalendarFilterParams {
    return {
      agent: filters.agent,
      project: filters.project,
      status: filters.status,
      q: filters.query,
    };
  }

  function updateConnectedStatusText() {
    setStatus(
      'ok',
      '已连接' + (authRequired.value ? '' : '（本地免验证）') + ' · ' + totalEvents.value + ' 事件 / ' + totalTasks.value + ' 任务',
    );
  }

  function applyOverview(ov: CalendarOverviewResponse) {
    totalTasks.value = ov.total_tasks || 0;
    totalEvents.value = ov.total_events || 0;
    agentOptsRaw.value = Array.isArray(ov.agents) ? ov.agents : [];
    projectOptsRaw.value = Array.isArray(ov.projects) ? ov.projects : [];
    statusTotalsRaw.value = ov.status_totals || emptyStatusCounts();
    openTaskRows.value = Array.isArray(ov.open_tasks) ? ov.open_tasks : [];
    updateConnectedStatusText();
  }

  function applyWindow(win: CalendarWindowResponse, replaceAll = false) {
    const next: Record<string, CalendarWindowDay> = replaceAll ? {} : { ...windowDays.value };
    if (!replaceAll && win.from && win.to) {
      for (const k of Object.keys(next)) {
        if (k >= win.from && k <= win.to) delete next[k];
      }
    }
    if (win.days) {
      for (const [k, v] of Object.entries(win.days)) {
        next[k] = v;
      }
    }
    windowDays.value = next;
    const st = win.scope_stats;
    windowScopeStats.value = st
      ? {
          taskCount: st.task_count || 0,
          eventCount: st.event_count || 0,
          currentStatusCounts: st.current_status_counts || emptyStatusCounts(),
        }
      : emptyMonthStats();
  }

  function applyDay(dayRes: CalendarDayResponse) {
    dayEventsRaw.value = Array.isArray(dayRes.events) ? dayRes.events : [];
    dayTasksRaw.value = Array.isArray(dayRes.tasks) ? dayRes.tasks : [];
    dayTaskEventCounts.value = dayRes.task_event_counts || {};
  }

  function handleFetchError(err: unknown) {
    const e = err as ApiError;
    error.value = e.message || '加载失败';
    setStatus('err', e.auth ? '认证失败' : '连接失败');
    if (e.auth) {
      key.value = '';
      localStorage.removeItem(KEY_STORAGE);
      api.clearCache();
      showGate(false, e.message);
    }
  }

  // ---------------- 细粒度按需拉取 ----------------
  async function fetchOverview(opts?: { force?: boolean; skipUnchanged?: boolean }) {
    if (!canLoad.value) return;
    const seq = ++overviewSeq;
    try {
      const res = await api.calendarOverview(key.value, currentFilterParams(), !!opts?.force);
      if (seq !== overviewSeq) return;
      if (opts?.skipUnchanged && res.notModified) return;
      applyOverview(res.data);
      validateSelections();
    } catch (err) {
      if (seq === overviewSeq) handleFetchError(err);
    }
  }

  async function fetchWindow(opts?: { force?: boolean; skipUnchanged?: boolean; replaceAll?: boolean }) {
    if (!canLoad.value || view.value === 'day') return;
    const sc = calendarScope.value;
    if (!sc.fromDay || !sc.toDay) return;
    const seq = ++windowSeq;
    try {
      const res = await api.calendarWindow(
        key.value,
        {
          from: sc.fromDay,
          to: sc.toDay,
          scope_from: sc.scopeFrom,
          scope_to: sc.scopeTo,
          include_previews: true,
          ...currentFilterParams(),
        },
        !!opts?.force,
      );
      if (seq !== windowSeq) return;
      if (opts?.skipUnchanged && res.notModified) return;
      applyWindow(res.data, !!opts?.replaceAll);
    } catch (err) {
      if (seq === windowSeq) handleFetchError(err);
    }
  }

  async function fetchDay(opts?: { force?: boolean; skipUnchanged?: boolean }) {
    if (!canLoad.value || !selectedDay.value) return;
    const seq = ++daySeq;
    try {
      const res = await api.calendarDay(
        key.value,
        { date: selectedDay.value, ...currentFilterParams() },
        !!opts?.force,
      );
      if (seq !== daySeq) return;
      if (opts?.skipUnchanged && res.notModified) return;
      applyDay(res.data);
      validateSelections();
    } catch (err) {
      if (seq === daySeq) handleFetchError(err);
    }
  }

  async function fetchTaskDetail(taskId: string, opts?: { force?: boolean; skipUnchanged?: boolean }) {
    if (!canLoad.value || !taskId) return;
    const seq = ++taskSeq;
    selectedTaskLoading.value = true;
    try {
      const res = await api.getTask(key.value, taskId, !!opts?.force);
      if (seq !== taskSeq) return;
      if (opts?.skipUnchanged && res.notModified) return;
      selectedTaskDetail.value = res.data;
    } catch (err) {
      if (seq !== taskSeq) return;
      const e = err as ApiError;
      if (e.status === 404) {
        selectedTaskDetail.value = null;
        selectedTaskId.value = null;
      } else {
        handleFetchError(err);
      }
    } finally {
      if (seq === taskSeq) selectedTaskLoading.value = false;
    }
  }

  async function fetchSearch(opts?: { force?: boolean; skipUnchanged?: boolean; append?: boolean }) {
    const q = filters.query.trim();
    if (!canLoad.value || !q) {
      searchItems.value = [];
      searchTotal.value = 0;
      searchHasMore.value = false;
      return;
    }
    const seq = ++searchSeq;
    const append = !!opts?.append;
    const offset = append ? searchItems.value.length : 0;
    if (append) searchLoadingMore.value = true;
    else searchLoading.value = true;
    try {
      const res = await api.calendarSearch(
        key.value,
        { ...currentFilterParams(), q, limit: SEARCH_PAGE_SIZE, offset },
        !!opts?.force,
      );
      if (seq !== searchSeq) return;
      if (!append && opts?.skipUnchanged && res.notModified) return;
      searchTotal.value = res.data.total || 0;
      searchHasMore.value = !!res.data.has_more;
      searchItems.value = append
        ? [...searchItems.value, ...(res.data.items || [])]
        : (res.data.items || []);
    } catch (err) {
      if (seq === searchSeq) handleFetchError(err);
    } finally {
      if (seq === searchSeq) {
        searchLoading.value = false;
        searchLoadingMore.value = false;
      }
    }
  }

  async function loadMoreSearch() {
    if (searchLoading.value || searchLoadingMore.value || !searchHasMore.value) return;
    await fetchSearch({ append: true });
  }

  // ---------------- 细粒度响应式监听 ----------------
  // 仅保留当前可见范围内的批量选择，防止切换日期后误删隐藏日志。
  watch([selectedHour, selectedTaskId], exitBatch, { flush: 'sync' });
  watch([selectedDay, view, () => filters.agent, () => filters.project,
    () => filters.status, () => filters.query], () => {
    exitBatch();
    selectedHour.value = null;
    selectedTaskId.value = null;
  }, { flush: 'sync' });

  // 按请求维度拆分监听，避免切换单日时重拉月历或全局概览
  const overviewKey = computed(() => `${filters.agent}|${filters.project}|${filters.status || 'all'}|${filters.query}`);
  const windowKey = computed(() => {
    if (view.value === 'day') return 'day';
    const sc = calendarScope.value;
    return `${view.value}|${sc.fromDay}|${sc.toDay}|${sc.scopeFrom}|${sc.scopeTo}|${overviewKey.value}`;
  });
  const dayKey = computed(() => `${selectedDay.value}|${overviewKey.value}`);
  const searchKey = computed(() => (filters.query ? overviewKey.value : ''));

  let lastWindowFilterKey = '';
  watch(overviewKey, () => {
    if (loaded.value) void fetchOverview();
  });
  watch(windowKey, (next) => {
    if (loaded.value && next !== 'day') {
      const filterChanged = overviewKey.value !== lastWindowFilterKey;
      lastWindowFilterKey = overviewKey.value;
      void fetchWindow({ replaceAll: filterChanged });
    }
  });
  watch(dayKey, () => {
    if (loaded.value && selectedDay.value) void fetchDay();
  });
  watch(searchKey, (next) => {
    if (!loaded.value) return;
    if (next) void fetchSearch();
    else {
      searchItems.value = [];
      searchTotal.value = 0;
      searchHasMore.value = false;
    }
  });
  watch(selectedTaskId, (tid) => {
    if (!tid) {
      selectedTaskDetail.value = null;
      return;
    }
    if (loaded.value) void fetchTaskDetail(tid);
  });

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
    const visible = selectedTaskId.value ? selectedTaskEvents.value : detailDayEvents.value;
    if (selectedHour.value !== null && !hours.value[selectedHour.value].length) selectedHour.value = null;
    if (!visible.length) exitBatch();
    const validEventIds = new Set(visible.map(e => String(e.event_id)));
    for (const id of [...selectedEventIds]) {
      if (!validEventIds.has(id)) selectedEventIds.delete(id);
    }
  }

  async function loadData(opts?: { silent?: boolean; force?: boolean }) {
    const silent = !!(opts && opts.silent);
    const force = !!(opts && opts.force);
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

    const sc = calendarScope.value;
    const fp = currentFilterParams();
    const oSeq = ++overviewSeq;
    const wSeq = ++windowSeq;
    const dSeq = ++daySeq;
    const tSeq = ++taskSeq;
    const sSeq = ++searchSeq;

    try {
      const ovPromise = api.calendarOverview(key.value, fp, force);
      const winPromise = view.value !== 'day' && sc.fromDay && sc.toDay
        ? api.calendarWindow(
            key.value,
            {
              from: sc.fromDay,
              to: sc.toDay,
              scope_from: sc.scopeFrom,
              scope_to: sc.scopeTo,
              include_previews: true,
              ...fp,
            },
            force,
          )
        : Promise.resolve(null);
      const dayPromise = selectedDay.value
        ? api.calendarDay(key.value, { date: selectedDay.value, ...fp }, force)
        : Promise.resolve(null);
      const taskPromise = selectedTaskId.value
        ? api.getTask(key.value, selectedTaskId.value, force).catch((err: ApiError) => {
            if (err.status === 404) return null;
            throw err;
          })
        : Promise.resolve(undefined);
      const searchPromise = filters.query.trim()
        ? api.calendarSearch(key.value, { ...fp, q: filters.query.trim(), limit: SEARCH_PAGE_SIZE, offset: 0 }, force)
        : Promise.resolve(null);

      // 首次加载时与主数据并行拉取管理员元数据，消除串行 RTT
      if (authRequired.value && key.value && !adminStateLoaded) {
        void refreshAdminState();
      }
      if (!silent && !llmProviders.value.length && canLoad.value) {
        void loadLlmProviders();
      }

      const [ovRes, winRes, dayRes, taskRes, searchRes] = await Promise.all([
        ovPromise, winPromise, dayPromise, taskPromise, searchPromise,
      ]);

      const skipUnchanged = silent && loaded.value && !force;
      if (oSeq === overviewSeq && (!skipUnchanged || !ovRes.notModified)) {
        applyOverview(ovRes.data);
      } else if (!loaded.value) {
        applyOverview(ovRes.data);
      }
      if (winRes && wSeq === windowSeq && (!skipUnchanged || !winRes.notModified)) {
        lastWindowFilterKey = overviewKey.value;
        applyWindow(winRes.data, force || !loaded.value);
      }
      if (dayRes && dSeq === daySeq && (!skipUnchanged || !dayRes.notModified)) {
        applyDay(dayRes.data);
      }
      if (taskRes !== undefined && tSeq === taskSeq) {
        if (taskRes === null) {
          selectedTaskDetail.value = null;
          selectedTaskId.value = null;
        } else if (!skipUnchanged || !taskRes.notModified) {
          selectedTaskDetail.value = taskRes.data;
        }
      }
      if (searchRes && sSeq === searchSeq && (!skipUnchanged || !searchRes.notModified)) {
        searchTotal.value = searchRes.data.total || 0;
        searchHasMore.value = !!searchRes.data.has_more;
        searchItems.value = searchRes.data.items || [];
      }

      loaded.value = true;
      lastLoadedAt = Date.now();
      error.value = '';
      updateConnectedStatusText();
      hideGate();
      validateSelections();
      if (authRequired.value && key.value && !silent) {
        void refreshAdminState();
      }
    } catch (err) {
      handleFetchError(err);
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
      api.clearCache();
      adminStateLoaded = false;
      error.value = '';
      await loadData({ force: true });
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
    loaded.value = false;
    adminStateLoaded = false;
    api.clearCache();
    key.value = '';
    localStorage.removeItem(KEY_STORAGE);
    userName.value = '';
    userRole.value = '';
    agentList.value = [];
    agentsError.value = '';
    agentsModalOpen.value = false;
    totalTasks.value = 0;
    totalEvents.value = 0;
    agentOptsRaw.value = [];
    projectOptsRaw.value = [];
    statusTotalsRaw.value = emptyStatusCounts();
    openTaskRows.value = [];
    windowDays.value = {};
    windowScopeStats.value = emptyMonthStats();
    dayEventsRaw.value = [];
    dayTasksRaw.value = [];
    dayTaskEventCounts.value = {};
    selectedTaskDetail.value = null;
    searchItems.value = [];
    searchTotal.value = 0;
    searchHasMore.value = false;
    searchMode.value = 'keyword';
    semanticInput.value = '';
    semanticError.value = '';
    semanticResult.value = null;
    selectedProviderId.value = '';
    llmProviders.value = [];
    llmProvidersError.value = '';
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

  function clearSemanticSearch() {
    semanticSeq += 1;
    semanticInput.value = '';
    semanticError.value = '';
    semanticResult.value = null;
    semanticLoading.value = false;
  }

  function setSearchMode(mode: SearchMode) {
    if (searchMode.value === mode) return;
    searchMode.value = mode;
    selectedTaskId.value = null;
    if (mode === 'semantic') {
      if (!semanticInput.value && searchInput.value.trim()) {
        semanticInput.value = searchInput.value.trim();
      }
      if (!llmProviders.value.length && !llmProvidersLoading.value) {
        void loadLlmProviders();
      }
    }
  }

  function selectSemanticProvider(providerId: string) {
    selectedProviderId.value = providerId;
  }

  async function runSemanticSearch(queryOverride?: string) {
    const q = (queryOverride !== undefined ? queryOverride : semanticInput.value).trim();
    if (!q) {
      semanticError.value = '请输入自然语言问题后再查询';
      return;
    }
    if (!canLoad.value) {
      showGate(false);
      return;
    }
    semanticInput.value = q;
    searchMode.value = 'semantic';
    selectedTaskId.value = null;
    semanticError.value = '';
    semanticLoading.value = true;
    const seq = ++semanticSeq;
    try {
      const providerId = activeLlmProvider.value?.id || undefined;
      const res = await api.semanticSearch(key.value, {
        ...currentFilterParams(),
        query: q,
        provider_id: providerId,
        limit: 20,
      });
      if (seq !== semanticSeq) return;
      semanticResult.value = res;
    } catch (err) {
      if (seq !== semanticSeq) return;
      const e = err as ApiError;
      semanticError.value = e.message || 'AI 语义查询失败';
      if (e.auth && e.status === 401) {
        key.value = '';
        localStorage.removeItem(KEY_STORAGE);
        api.clearCache();
        showGate(false, e.message);
      }
    } finally {
      if (seq === semanticSeq) semanticLoading.value = false;
    }
  }

  async function loadLlmProviders() {
    if (!canLoad.value) return;
    llmProvidersLoading.value = true;
    llmProvidersError.value = '';
    try {
      const list = await api.listLlmProviders(key.value);
      llmProviders.value = Array.isArray(list) ? list : [];
      if (selectedProviderId.value && !llmProviders.value.some(p => p.id === selectedProviderId.value && p.enabled)) {
        selectedProviderId.value = '';
      }
    } catch (err) {
      const e = err as ApiError;
      llmProvidersError.value = e.message || '加载 AI 模型配置失败';
      if (e.auth && e.status === 401) showGate(false, e.message);
    } finally {
      llmProvidersLoading.value = false;
    }
  }

  function selectDay(k: string, keepSearch = false) {
    if (selectedDay.value !== k) expandedTaskCards.clear();
    selectedDay.value = k;
    selectedTaskId.value = null;
    if (!keepSearch) {
      clearSearch();
      searchMode.value = 'keyword';
    }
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
    }, 180);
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
    const pool = selectedTaskId.value ? selectedTaskEvents.value : dayEventsRaw.value;
    const event = pool.find(e => String(e.event_id) === String(eventId));
    if (!event) return;
    const tid = String(event.task_id);
    const count = selectedTaskId.value === tid
      ? selectedTaskEvents.value.length
      : (dayTaskEventCounts.value[tid] ?? dayEventsRaw.value.filter(e => String(e.task_id) === tid).length);
    const name = label || event.title || eventTypeLabel(event.event_type) || '这条日志';
    const msg = count <= 1
      ? '确定删除「' + name + '」吗？这是该任务的最后一条日志，删除后整个任务也会被移除，且无法恢复。'
      : '确定删除「' + name + '」吗？删除后不可恢复，任务快照会按剩余日志重新计算。';
    if (!window.confirm(msg)) return;
    error.value = '';
    try {
      const result = await api.deleteEvent(key.value, eventId);
      if (selectedTaskId.value === tid && result && result.task_exists === false) selectedTaskId.value = null;
      api.clearCache();
      await loadData({ force: true });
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
      api.clearCache();
      await loadData({ force: true });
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
      api.clearCache();
      await loadData({ force: true });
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
      if (Date.now() - lastLoadedAt >= VISIBILITY_REFRESH_COOLDOWN_MS) {
        void loadData({ silent: true });
      }
    }
  }

  function applyHealthInfo(h: {
    auth_required?: boolean;
    public_url?: string | null;
    onboarding_url?: string | null;
    fallback_url?: string | null;
    fallback_onboarding_url?: string | null;
  }) {
    authRequired.value = h.auth_required !== false;
    publicUrl.value = h.public_url || '';
    onboardingUrl.value = h.onboarding_url || '';
    fallbackUrl.value = h.fallback_url || '';
    fallbackOnboardingUrl.value = h.fallback_onboarding_url || '';
  }

  async function start() {
    initDateState();
    setupAutoRefresh();
    if (typeof document !== 'undefined') document.addEventListener('visibilitychange', onVisibilityChange);

    if (key.value) {
      // 已有本地会话 Token 时，/health 与首屏数据并行拉取，消除串行等待
      const healthPromise = api.health()
        .then(h => {
          applyHealthInfo(h);
          if (loaded.value) updateConnectedStatusText();
        })
        .catch(() => { authRequired.value = true; });
      await Promise.all([healthPromise, loadData()]);
      return;
    }

    try {
      const health = await api.health();
      applyHealthInfo(health);
    } catch {
      authRequired.value = true;
    }
    if (!authRequired.value) {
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
    adminStateLoaded = true;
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

  function openAgentsModal(initialSection?: AdminModalSection) {
    adminModalInitialSection.value = initialSection || (authRequired.value ? 'agents' : 'llm');
    agentsModalOpen.value = true;
    if (authRequired.value) void loadAgents();
    void loadLlmProviders();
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
    else void loadData({ force: true });
  }

  return {
    KEY_STORAGE,
    // state
    key, authRequired, publicUrl, onboardingUrl, fallbackUrl, fallbackOnboardingUrl,
    gateVisible, gateCancellable, gateError, gateUsername, gateInput,
    userName, userRole, agentList, agentsLoading, agentsBusyId, agentsError, agentsModalOpen, adminModalInitialSection,
    searchMode, semanticInput, semanticLoading, semanticError, semanticResult, selectedProviderId,
    llmProviders, llmProvidersLoading, llmProvidersError, llmBusyId, enabledLlmProviders, activeLlmProvider,
    totalTasks, totalEvents, windowDays,
    loaded, loading, refreshing, error, statusKind, statusText,
    todayKey, selectedDay, year, month, view, selectedTaskId, filters, searchInput, autoRefresh,
    batchMode, selectedEventIds, expandedTaskCards,
    selectedTaskLoading, searchItems, searchTotal, searchHasMore, searchLoading, searchLoadingMore,
    // computed
    canLoad, pendingAgentCount, isSuperAdmin, filterOpts, openTasks, calendarScope,
    hasFilters, statusTotals, toggleStatus, selectedHour, selectHour, hours, dayEvents, latestFirst,
    detailLoading, isSearch, detailDayEvents, detailDaySummary,
    selectedTask, selectedTaskEvents, detailMode,
    // helpers
    STATUSES: ALL_STATUSES,
    statusLabel, eventTypeLabel, dateTimeShanghai, timeShanghai,
    // actions
    initDateState, setStatus, showGate, hideGate, loadData, submitKey, logout,
    clearSearch, clearSemanticSearch, setSearchMode, selectSemanticProvider, runSemanticSearch, loadLlmProviders,
    selectDay, gotoMonth, setView, navigateCalendar, goToday,
    onSearchInput, clearFilters, setAgentFilter, setProjectFilter,
    openTask, backToDay, toggleExpand, loadMoreSearch,
    toggleBatchMode, isEventSelected, setEventSelected, selectAllEvents, exitBatch,
    deleteEvent, deleteTask, batchDeleteSelected,
    loadAgents, openAgentsModal, closeAgentsModal, approveAgent, rejectAgent, revokeAgent, deleteAgent,
    setupAutoRefresh, start, stop, refreshClick,
  };
});
