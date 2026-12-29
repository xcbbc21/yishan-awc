package com.yishan.awc.ui.viewmodel

import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import com.yishan.awc.core.CalendarCore
import com.yishan.awc.data.model.AgentRecord
import com.yishan.awc.data.model.CalendarFilterParams
import com.yishan.awc.data.model.CalendarScopeStats
import com.yishan.awc.data.model.CalendarSearchItem
import com.yishan.awc.data.model.CalendarViewMode
import com.yishan.awc.data.model.CalendarWindowDay
import com.yishan.awc.data.model.CountedOption
import com.yishan.awc.data.model.HealthInfo
import com.yishan.awc.data.model.LlmProviderCreateRequest
import com.yishan.awc.data.model.LlmProviderItem
import com.yishan.awc.data.model.LlmProviderPatchRequest
import com.yishan.awc.data.model.LlmProviderTestRequest
import com.yishan.awc.data.model.LlmProviderTestResponse
import com.yishan.awc.data.model.MonthCell
import com.yishan.awc.data.model.OpenTaskItem
import com.yishan.awc.data.model.SearchMode
import com.yishan.awc.data.model.SemanticSearchRequest
import com.yishan.awc.data.model.SemanticSearchResponse
import com.yishan.awc.data.model.TaskGroup
import com.yishan.awc.data.model.TaskItem
import com.yishan.awc.data.model.TaskStatus
import com.yishan.awc.data.model.ThemeMode
import com.yishan.awc.data.model.WorkEvent
import com.yishan.awc.data.remote.ApiException
import com.yishan.awc.data.repository.YishanRepository
import kotlinx.coroutines.Job
import kotlinx.coroutines.async
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.asStateFlow
import kotlinx.coroutines.flow.update
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch

enum class MainTab {
    CALENDAR,
    OPEN_TASKS,
    SEARCH,
    MANAGE
}

data class MainUiState(
    // Bootstrap & Connection
    val initialized: Boolean = false,
    val isAuthenticated: Boolean = false,
    val serverUrl: String = "",
    val serverHealth: HealthInfo? = null,
    val authRequired: Boolean = true,
    val token: String = "",
    val userName: String = "",
    val userRole: String = "",
    val authLoading: Boolean = false,
    val authError: String = "",
    val probeLoading: Boolean = false,
    val probeMessage: String = "",

    // Preferences
    val themeMode: ThemeMode = ThemeMode.SYSTEM,
    val autoRefresh: Boolean = true,
    val latestFirst: Boolean = false,

    // Navigation & Sheets
    val currentTab: MainTab = MainTab.CALENDAR,
    val filterSheetOpen: Boolean = false,

    // Calendar state
    val todayKey: String = CalendarCore.todayKeyShanghai(),
    val year: Int = CalendarCore.parseDateKey(CalendarCore.todayKeyShanghai())?.year ?: 2026,
    val month: Int = CalendarCore.parseDateKey(CalendarCore.todayKeyShanghai())?.monthValue ?: 1,
    val selectedDay: String = CalendarCore.todayKeyShanghai(),
    val viewMode: CalendarViewMode = CalendarViewMode.MONTH,
    val selectedHour: Int? = null,
    val filters: CalendarFilterParams = CalendarFilterParams(),

    // Loaded data
    val loading: Boolean = false,
    val refreshing: Boolean = false,
    val error: String = "",
    val totalTasks: Int = 0,
    val totalEvents: Int = 0,
    val agentOptions: List<CountedOption> = emptyList(),
    val projectOptions: List<CountedOption> = emptyList(),
    val statusTotals: Map<String, Int> = emptyMap(),
    val openTasksRaw: List<TaskItem> = emptyList(),
    val windowDays: Map<String, CalendarWindowDay> = emptyMap(),
    val scopeStats: CalendarScopeStats = CalendarScopeStats(),
    val dayEvents: List<WorkEvent> = emptyList(),
    val dayTasks: List<TaskItem> = emptyList(),
    val expandedTaskIds: Set<String> = emptySet(),

    // Search
    val searchMode: SearchMode = SearchMode.KEYWORD,
    val searchInput: String = "",
    val searchItems: List<CalendarSearchItem> = emptyList(),
    val searchTotal: Int = 0,
    val searchHasMore: Boolean = false,
    val searchLoading: Boolean = false,
    val searchLoadingMore: Boolean = false,

    // AI Semantic Search
    val semanticInput: String = "",
    val semanticLoading: Boolean = false,
    val semanticError: String = "",
    val semanticResult: SemanticSearchResponse? = null,
    val selectedProviderId: String? = null,

    // LLM Providers Management
    val llmProviders: List<LlmProviderItem> = emptyList(),
    val llmProvidersLoading: Boolean = false,
    val llmProvidersError: String = "",
    val llmBusyId: String? = null,
    val llmTesting: Boolean = false,
    val llmCardTestResults: Map<String, LlmProviderTestResponse> = emptyMap(),
    val llmFormTestResult: LlmProviderTestResponse? = null,
    val llmSheetOpen: Boolean = false,
    val llmEditingProvider: LlmProviderItem? = null,
    val llmSaving: Boolean = false,
    val llmFormError: String = "",

    // Task detail overlay
    val selectedTaskId: String? = null,
    val selectedTaskDetail: TaskItem? = null,
    val selectedTaskLoading: Boolean = false,
    val detailBusy: Boolean = false,

    // Agents management
    val agents: List<AgentRecord> = emptyList(),
    val agentsLoading: Boolean = false,
    val agentsBusyId: String? = null,
    val agentsError: String = "",

    // One-shot feedback message
    val snackbarMessage: String? = null
) {
    val isSuperAdmin: Boolean
        get() = userRole == "super_admin" || !authRequired

    val enabledLlmProviders: List<LlmProviderItem>
        get() = llmProviders.filter { it.enabled }

    val activeLlmProvider: LlmProviderItem?
        get() {
            val enabled = enabledLlmProviders
            if (enabled.isEmpty()) return null
            if (!selectedProviderId.isNullOrBlank()) {
                enabled.firstOrNull { it.id == selectedProviderId }?.let { return it }
            }
            return enabled.firstOrNull { it.isDefault } ?: enabled.first()
        }

    val pendingAgentCount: Int
        get() = agents.count { it.status == "pending" }

    val openTasks: List<OpenTaskItem>
        get() = CalendarCore.buildOpenTasks(openTasksRaw, todayKey, filters)

    val monthCells: List<MonthCell>
        get() = CalendarCore.monthGrid(year, month)

    val weekKeys: List<String>
        get() = CalendarCore.weekKeysOf(selectedDay)

    val scopeLabel: String
        get() = when (viewMode) {
            CalendarViewMode.MONTH -> "${year}年${month}月"
            CalendarViewMode.WEEK -> {
                val wk = weekKeys
                if (wk.size == 7) CalendarCore.formatRangeLabel(wk.first(), wk.last()) else selectedDay
            }
            CalendarViewMode.DAY -> "$selectedDay ${CalendarCore.weekdayLabel(selectedDay)}"
        }

    val scopePrefix: String
        get() = when (viewMode) {
            CalendarViewMode.MONTH -> "本月"
            CalendarViewMode.WEEK -> "本周"
            CalendarViewMode.DAY -> "当日"
        }

    val hourlyCounts: IntArray
        get() = CalendarCore.hourlyEventCounts(dayEvents)

    val visibleDayEvents: List<WorkEvent>
        get() = if (selectedHour == null) {
            dayEvents
        } else {
            dayEvents.filter { CalendarCore.hourShanghai(it.occurredAt) == selectedHour }
        }

    val dayTaskGroups: List<TaskGroup>
        get() = CalendarCore.groupDayByTask(visibleDayEvents, dayTasks, latestFirst)

    val effectiveScopeStats: CalendarScopeStats
        get() {
            if (viewMode != CalendarViewMode.DAY) return scopeStats
            val groups = CalendarCore.groupDayByTask(dayEvents, dayTasks, latestFirst = false)
            val counts = mutableMapOf<String, Int>()
            for (g in groups) {
                val st = g.currentStatus ?: g.latestStatus
                counts[st] = (counts[st] ?: 0) + 1
            }
            return CalendarScopeStats(
                taskCount = groups.size,
                eventCount = dayEvents.size,
                currentStatusCounts = counts
            )
        }
}

class MainViewModel(private val repo: YishanRepository) : ViewModel() {

    private val _uiState = MutableStateFlow(MainUiState())
    val uiState: StateFlow<MainUiState> = _uiState.asStateFlow()

    private var overviewSeq = 0
    private var windowSeq = 0
    private var daySeq = 0
    private var taskSeq = 0
    private var searchSeq = 0

    private var searchDebounceJob: Job? = null
    private var autoRefreshJob: Job? = null

    init {
        bootstrap()
    }

    private fun bootstrap() {
        viewModelScope.launch {
            val saved = repo.readSettings()
            val today = CalendarCore.todayKeyShanghai()
            val parsedToday = CalendarCore.parseDateKey(today)
            _uiState.update {
                it.copy(
                    initialized = true,
                    serverUrl = saved.serverUrl,
                    userName = saved.username,
                    token = saved.token,
                    themeMode = saved.themeMode,
                    autoRefresh = saved.autoRefresh,
                    latestFirst = saved.latestFirst,
                    todayKey = today,
                    selectedDay = today,
                    year = parsedToday?.year ?: it.year,
                    month = parsedToday?.monthValue ?: it.month
                )
            }
            if (saved.serverUrl.isNotBlank()) {
                attemptAutoReconnect(saved.serverUrl, saved.token)
            }
        }
    }

    private suspend fun attemptAutoReconnect(url: String, token: String) {
        _uiState.update { it.copy(authLoading = true, authError = "") }
        try {
            val health = repo.checkHealth(url)
            if (!health.authRequired) {
                _uiState.update {
                    it.copy(
                        serverHealth = health,
                        authRequired = false,
                        isAuthenticated = true,
                        userName = "local",
                        userRole = "admin",
                        authLoading = false
                    )
                }
                loadAll(force = true)
                loadLlmProviders(silent = true)
                startAutoRefreshLoop()
                return
            }
            if (token.isNotBlank()) {
                val me = repo.me(url, token)
                _uiState.update {
                    it.copy(
                        serverHealth = health,
                        authRequired = true,
                        isAuthenticated = true,
                        userName = me.username.ifBlank { me.name },
                        userRole = me.role,
                        authLoading = false
                    )
                }
                loadAll(force = true)
                loadAgents(silent = true)
                loadLlmProviders(silent = true)
                startAutoRefreshLoop()
            } else {
                _uiState.update {
                    it.copy(
                        serverHealth = health,
                        authRequired = true,
                        isAuthenticated = false,
                        authLoading = false
                    )
                }
            }
        } catch (e: ApiException) {
            if (e.isAuthError) {
                repo.clearSessionToken()
            }
            _uiState.update {
                it.copy(
                    isAuthenticated = false,
                    token = if (e.isAuthError) "" else it.token,
                    authLoading = false,
                    authError = if (e.isAuthError) "上次登录已过期，请重新登录" else ""
                )
            }
        }
    }

    // ---------------- Auth & Server Connection ----------------

    fun probeServer(rawUrl: String) {
        val normalized = CalendarCore.normalizeServerUrl(rawUrl)
        if (normalized == null) {
            _uiState.update { it.copy(authError = "请输入有效的服务端地址（例如 http://129.211.0.86 或 https://你的域名）", probeMessage = "") }
            return
        }
        viewModelScope.launch {
            _uiState.update { it.copy(probeLoading = true, authError = "", probeMessage = "") }
            try {
                val health = repo.checkHealth(normalized)
                if (!health.ok) {
                    _uiState.update { it.copy(probeLoading = false, authError = "服务端健康检查异常") }
                    return@launch
                }
                val modeDesc = if (health.authRequired) "需要管理员密码登录" else "本地免认证模式，可直接进入"
                _uiState.update {
                    it.copy(
                        probeLoading = false,
                        serverUrl = normalized,
                        serverHealth = health,
                        authRequired = health.authRequired,
                        probeMessage = "已连通 ${health.service.ifBlank { "Yishan_AWC" }} v${health.version} · $modeDesc"
                    )
                }
            } catch (e: ApiException) {
                _uiState.update {
                    it.copy(
                        probeLoading = false,
                        serverHealth = null,
                        authError = e.message,
                        probeMessage = ""
                    )
                }
            }
        }
    }

    fun submitLogin(rawUrl: String, username: String, password: String) {
        val normalized = CalendarCore.normalizeServerUrl(rawUrl)
        if (normalized == null) {
            _uiState.update { it.copy(authError = "请输入有效的服务端地址（如 http://129.211.0.86）") }
            return
        }
        viewModelScope.launch {
            _uiState.update { it.copy(authLoading = true, authError = "") }
            try {
                val health = repo.checkHealth(normalized)
                if (!health.authRequired) {
                    repo.saveLocalNoAuthConnection(normalized)
                    _uiState.update {
                        it.copy(
                            serverUrl = normalized,
                            serverHealth = health,
                            authRequired = false,
                            token = "",
                            userName = "local",
                            userRole = "admin",
                            isAuthenticated = true,
                            authLoading = false,
                            authError = ""
                        )
                    }
                    loadAll(force = true)
                    loadLlmProviders(silent = true)
                    startAutoRefreshLoop()
                    return@launch
                }

                val cleanUser = username.trim().ifBlank { "admin" }
                if (password.isBlank()) {
                    _uiState.update {
                        it.copy(
                            serverUrl = normalized,
                            serverHealth = health,
                            authRequired = true,
                            authLoading = false,
                            authError = "请输入管理员密码"
                        )
                    }
                    return@launch
                }

                val res = repo.login(normalized, cleanUser, password)
                _uiState.update {
                    it.copy(
                        serverUrl = normalized,
                        serverHealth = health,
                        authRequired = true,
                        token = res.token,
                        userName = res.name.ifBlank { cleanUser },
                        userRole = res.role,
                        isAuthenticated = true,
                        authLoading = false,
                        authError = "",
                        probeMessage = ""
                    )
                }
                loadAll(force = true)
                loadAgents(silent = true)
                loadLlmProviders(silent = true)
                startAutoRefreshLoop()
            } catch (e: ApiException) {
                _uiState.update {
                    it.copy(
                        authLoading = false,
                        authError = e.message
                    )
                }
            }
        }
    }

    fun logout() {
        val current = _uiState.value
        autoRefreshJob?.cancel()
        viewModelScope.launch {
            repo.logout(current.serverUrl, current.token)
            _uiState.update {
                MainUiState(
                    initialized = true,
                    isAuthenticated = false,
                    serverUrl = current.serverUrl,
                    userName = current.userName.takeUnless { u -> u == "local" } ?: "admin",
                    themeMode = current.themeMode,
                    autoRefresh = current.autoRefresh,
                    latestFirst = current.latestFirst
                )
            }
        }
    }

    // ---------------- Navigation & Preferences ----------------

    fun selectTab(tab: MainTab) {
        _uiState.update { it.copy(currentTab = tab) }
        if (tab == MainTab.MANAGE) {
            if (_uiState.value.agents.isEmpty()) loadAgents(silent = false)
            if (_uiState.value.llmProviders.isEmpty()) loadLlmProviders(silent = false)
        }
        if (tab == MainTab.SEARCH && _uiState.value.llmProviders.isEmpty()) {
            loadLlmProviders(silent = true)
        }
    }

    fun openLlmManageAndCreate() {
        _uiState.update {
            it.copy(
                currentTab = MainTab.MANAGE,
                llmEditingProvider = null,
                llmFormError = "",
                llmFormTestResult = null,
                llmSheetOpen = true
            )
        }
        if (_uiState.value.llmProviders.isEmpty()) {
            loadLlmProviders(silent = false)
        }
    }

    fun setFilterSheetOpen(open: Boolean) {
        _uiState.update { it.copy(filterSheetOpen = open) }
    }

    fun setThemeMode(mode: ThemeMode) {
        _uiState.update { it.copy(themeMode = mode) }
        viewModelScope.launch { repo.setThemeMode(mode) }
    }

    fun setAutoRefresh(enabled: Boolean) {
        _uiState.update { it.copy(autoRefresh = enabled) }
        viewModelScope.launch { repo.setAutoRefresh(enabled) }
        if (enabled) startAutoRefreshLoop() else autoRefreshJob?.cancel()
    }

    fun setLatestFirst(enabled: Boolean) {
        _uiState.update { it.copy(latestFirst = enabled) }
        viewModelScope.launch { repo.setLatestFirst(enabled) }
    }

    fun clearSnackbar() {
        _uiState.update { it.copy(snackbarMessage = null) }
    }

    private fun showSnackbar(message: String) {
        _uiState.update { it.copy(snackbarMessage = message) }
    }

    // ---------------- Calendar Navigation & Filters ----------------

    fun setViewMode(mode: CalendarViewMode) {
        val current = _uiState.value
        if (current.viewMode == mode) return
        val parsed = CalendarCore.parseDateKey(current.selectedDay)
        _uiState.update {
            it.copy(
                viewMode = mode,
                selectedHour = null,
                year = parsed?.year ?: it.year,
                month = parsed?.monthValue ?: it.month
            )
        }
        if (mode != CalendarViewMode.DAY) {
            fetchWindow(force = false, replaceAll = false)
        }
    }

    fun selectDay(dateKey: String) {
        val current = _uiState.value
        val parsed = CalendarCore.parseDateKey(dateKey) ?: return
        val monthChanged = parsed.year != current.year || parsed.monthValue != current.month
        _uiState.update {
            it.copy(
                selectedDay = dateKey,
                year = parsed.year,
                month = parsed.monthValue,
                selectedHour = null,
                expandedTaskIds = if (it.selectedDay != dateKey) emptySet() else it.expandedTaskIds
            )
        }
        fetchDay(force = false)
        if (monthChanged && current.viewMode != CalendarViewMode.DAY) {
            fetchWindow(force = false, replaceAll = false)
        }
    }

    fun navigatePeriod(delta: Long) {
        val current = _uiState.value
        when (current.viewMode) {
            CalendarViewMode.MONTH -> {
                val (ny, nm) = CalendarCore.addMonths(current.year, current.month, delta)
                val prefix = "%04d-%02d".format(ny, nm)
                val nextDay = when {
                    current.todayKey.startsWith(prefix) -> current.todayKey
                    else -> "$prefix-01"
                }
                _uiState.update {
                    it.copy(
                        year = ny,
                        month = nm,
                        selectedDay = nextDay,
                        selectedHour = null,
                        expandedTaskIds = emptySet()
                    )
                }
                fetchWindow(force = false, replaceAll = false)
                fetchDay(force = false)
            }
            CalendarViewMode.WEEK -> {
                val nextDay = CalendarCore.addDaysToKey(current.selectedDay, delta * 7) ?: return
                val parsed = CalendarCore.parseDateKey(nextDay) ?: return
                _uiState.update {
                    it.copy(
                        year = parsed.year,
                        month = parsed.monthValue,
                        selectedDay = nextDay,
                        selectedHour = null,
                        expandedTaskIds = emptySet()
                    )
                }
                fetchWindow(force = false, replaceAll = false)
                fetchDay(force = false)
            }
            CalendarViewMode.DAY -> {
                val nextDay = CalendarCore.addDaysToKey(current.selectedDay, delta) ?: return
                val parsed = CalendarCore.parseDateKey(nextDay) ?: return
                _uiState.update {
                    it.copy(
                        year = parsed.year,
                        month = parsed.monthValue,
                        selectedDay = nextDay,
                        selectedHour = null,
                        expandedTaskIds = emptySet()
                    )
                }
                fetchDay(force = false)
            }
        }
    }

    fun goToday() {
        val today = CalendarCore.todayKeyShanghai()
        val parsed = CalendarCore.parseDateKey(today) ?: return
        _uiState.update {
            it.copy(
                todayKey = today,
                year = parsed.year,
                month = parsed.monthValue,
                selectedDay = today,
                selectedHour = null,
                expandedTaskIds = emptySet()
            )
        }
        if (_uiState.value.viewMode != CalendarViewMode.DAY) {
            fetchWindow(force = false, replaceAll = false)
        }
        fetchDay(force = false)
    }

    fun selectHour(hour: Int?) {
        _uiState.update {
            it.copy(selectedHour = if (it.selectedHour == hour) null else hour)
        }
    }

    fun toggleExpandTask(taskId: String) {
        _uiState.update { state ->
            val next = state.expandedTaskIds.toMutableSet()
            if (!next.add(taskId)) next.remove(taskId)
            state.copy(expandedTaskIds = next)
        }
    }

    fun toggleStatusFilter(status: TaskStatus) {
        val next = if (_uiState.value.filters.status == status) null else status
        updateFilters(_uiState.value.filters.copy(status = next))
    }

    fun setAgentFilter(agent: String?) {
        updateFilters(_uiState.value.filters.copy(agent = agent))
    }

    fun setProjectFilter(project: String?) {
        updateFilters(_uiState.value.filters.copy(project = project))
    }

    fun clearAllFilters() {
        searchDebounceJob?.cancel()
        _uiState.update { it.copy(searchInput = "") }
        updateFilters(CalendarFilterParams())
    }

    fun onSearchInputChanged(raw: String) {
        _uiState.update { it.copy(searchInput = raw) }
        searchDebounceJob?.cancel()
        searchDebounceJob = viewModelScope.launch {
            delay(220)
            val trimmed = raw.trim()
            if (trimmed != _uiState.value.filters.query) {
                _uiState.update {
                    it.copy(filters = it.filters.copy(query = trimmed))
                }
                fetchSearch(append = false, force = false)
            }
        }
    }

    fun clearSearchInput() {
        searchDebounceJob?.cancel()
        _uiState.update {
            it.copy(
                searchInput = "",
                filters = it.filters.copy(query = ""),
                searchItems = emptyList(),
                searchTotal = 0,
                searchHasMore = false
            )
        }
    }

    private fun updateFilters(newFilters: CalendarFilterParams) {
        _uiState.update {
            it.copy(
                filters = newFilters,
                selectedHour = null,
                expandedTaskIds = emptySet()
            )
        }
        loadAll(force = false, replaceWindow = true)
        if (newFilters.query.isNotBlank()) {
            fetchSearch(append = false, force = false)
        }
    }

    // ---------------- Data Loading ----------------

    fun refreshAll(silent: Boolean = false) {
        loadAll(force = !silent, silent = silent, replaceWindow = false)
        if (_uiState.value.currentTab == MainTab.MANAGE) {
            loadAgents(silent = silent)
        }
        if (_uiState.value.filters.query.isNotBlank()) {
            fetchSearch(append = false, force = !silent)
        }
        _uiState.value.selectedTaskId?.let { tid ->
            fetchTaskDetail(tid, force = !silent)
        }
    }

    private fun currentWindowRange(state: MainUiState): QuadRange {
        return when (state.viewMode) {
            CalendarViewMode.WEEK -> {
                val wk = state.weekKeys
                val from = wk.firstOrNull() ?: state.selectedDay
                val to = wk.lastOrNull() ?: state.selectedDay
                QuadRange(from, to, from, to)
            }
            CalendarViewMode.MONTH -> {
                val cells = state.monthCells
                val from = cells.firstOrNull()?.dateKey ?: state.selectedDay
                val to = cells.lastOrNull()?.dateKey ?: state.selectedDay
                val dim = CalendarCore.daysInMonth(state.year, state.month)
                val mm = "%02d".format(state.month)
                val scopeFrom = "${state.year}-$mm-01"
                val scopeTo = "${state.year}-$mm-%02d".format(dim)
                QuadRange(from, to, scopeFrom, scopeTo)
            }
            CalendarViewMode.DAY -> QuadRange(state.selectedDay, state.selectedDay, state.selectedDay, state.selectedDay)
        }
    }

    private data class QuadRange(
        val from: String,
        val to: String,
        val scopeFrom: String,
        val scopeTo: String
    )

    private fun loadAll(force: Boolean = false, silent: Boolean = false, replaceWindow: Boolean = false) {
        val state = _uiState.value
        if (!state.isAuthenticated || state.serverUrl.isBlank()) return
        val oSeq = ++overviewSeq
        val wSeq = ++windowSeq
        val dSeq = ++daySeq
        val range = currentWindowRange(state)
        val filterNoSearch = state.filters.copy(query = "")

        viewModelScope.launch {
            _uiState.update {
                it.copy(
                    loading = !silent && it.windowDays.isEmpty() && it.dayEvents.isEmpty(),
                    refreshing = silent || it.windowDays.isNotEmpty() || it.dayEvents.isNotEmpty(),
                    error = if (!silent) "" else it.error
                )
            }
            try {
                val ovDeferred = async { repo.fetchOverview(state.serverUrl, state.token, filterNoSearch, force) }
                val winDeferred = if (state.viewMode != CalendarViewMode.DAY) {
                    async {
                        repo.fetchWindow(
                            state.serverUrl, state.token,
                            range.from, range.to, range.scopeFrom, range.scopeTo,
                            filterNoSearch, force
                        )
                    }
                } else null
                val dayDeferred = async {
                    repo.fetchDay(state.serverUrl, state.token, state.selectedDay, filterNoSearch, force)
                }

                val ovRes = ovDeferred.await()
                val winRes = winDeferred?.await()
                val dayRes = dayDeferred.await()

                _uiState.update { cur ->
                    var next = cur.copy(loading = false, refreshing = false, error = "")
                    if (oSeq == overviewSeq) {
                        val ov = ovRes.data
                        next = next.copy(
                            totalTasks = ov.totalTasks,
                            totalEvents = ov.totalEvents,
                            agentOptions = ov.agents.sortedBy { it.name.lowercase() },
                            projectOptions = ov.projects.sortedBy { it.name.lowercase() },
                            statusTotals = ov.statusTotals,
                            openTasksRaw = ov.openTasks
                        )
                    }
                    if (winRes != null && wSeq == windowSeq) {
                        val merged = mergeWindowDays(cur.windowDays, winRes.data.from, winRes.data.to, winRes.data.days, replaceWindow || force)
                        next = next.copy(
                            windowDays = merged,
                            scopeStats = winRes.data.scopeStats
                        )
                    }
                    if (dSeq == daySeq) {
                        next = next.copy(
                            dayEvents = dayRes.data.events,
                            dayTasks = dayRes.data.tasks
                        )
                    }
                    next
                }
            } catch (e: ApiException) {
                handleApiError(e)
            }
        }
    }

    private fun fetchWindow(force: Boolean, replaceAll: Boolean) {
        val state = _uiState.value
        if (!state.isAuthenticated || state.viewMode == CalendarViewMode.DAY) return
        val seq = ++windowSeq
        val range = currentWindowRange(state)
        val filterNoSearch = state.filters.copy(query = "")

        viewModelScope.launch {
            try {
                val res = repo.fetchWindow(
                    state.serverUrl, state.token,
                    range.from, range.to, range.scopeFrom, range.scopeTo,
                    filterNoSearch, force
                )
                if (seq != windowSeq) return@launch
                _uiState.update { cur ->
                    cur.copy(
                        windowDays = mergeWindowDays(cur.windowDays, res.data.from, res.data.to, res.data.days, replaceAll),
                        scopeStats = res.data.scopeStats,
                        error = ""
                    )
                }
            } catch (e: ApiException) {
                if (seq == windowSeq) handleApiError(e)
            }
        }
    }

    private fun fetchDay(force: Boolean) {
        val state = _uiState.value
        if (!state.isAuthenticated) return
        val seq = ++daySeq
        val filterNoSearch = state.filters.copy(query = "")

        viewModelScope.launch {
            try {
                val res = repo.fetchDay(state.serverUrl, state.token, state.selectedDay, filterNoSearch, force)
                if (seq != daySeq) return@launch
                _uiState.update {
                    it.copy(
                        dayEvents = res.data.events,
                        dayTasks = res.data.tasks,
                        error = ""
                    )
                }
            } catch (e: ApiException) {
                if (seq == daySeq) handleApiError(e)
            }
        }
    }

    fun fetchSearch(append: Boolean = false, force: Boolean = false) {
        val state = _uiState.value
        val q = state.filters.query.trim()
        if (!state.isAuthenticated || q.isEmpty()) {
            _uiState.update {
                it.copy(
                    searchItems = emptyList(),
                    searchTotal = 0,
                    searchHasMore = false,
                    searchLoading = false,
                    searchLoadingMore = false
                )
            }
            return
        }
        val seq = ++searchSeq
        val offset = if (append) state.searchItems.size else 0
        viewModelScope.launch {
            _uiState.update {
                if (append) it.copy(searchLoadingMore = true) else it.copy(searchLoading = true)
            }
            try {
                val res = repo.searchCalendar(
                    state.serverUrl, state.token, state.filters,
                    limit = SEARCH_PAGE_SIZE, offset = offset, force = force
                )
                if (seq != searchSeq) return@launch
                _uiState.update { cur ->
                    cur.copy(
                        searchItems = if (append) cur.searchItems + res.data.items else res.data.items,
                        searchTotal = res.data.total,
                        searchHasMore = res.data.hasMore,
                        searchLoading = false,
                        searchLoadingMore = false
                    )
                }
            } catch (e: ApiException) {
                if (seq == searchSeq) {
                    _uiState.update { it.copy(searchLoading = false, searchLoadingMore = false) }
                    handleApiError(e)
                }
            }
        }
    }

    // ---------------- Task Detail & Deletion ----------------

    fun openTask(taskId: String) {
        val cur = _uiState.value
        val preview = cur.dayTasks.firstOrNull { it.taskId == taskId }
            ?: cur.openTasksRaw.firstOrNull { it.taskId == taskId }
            ?: cur.searchItems.firstOrNull { it.taskId == taskId }?.task
        _uiState.update {
            it.copy(
                selectedTaskId = taskId,
                selectedTaskDetail = preview,
                selectedTaskLoading = true
            )
        }
        fetchTaskDetail(taskId, force = false)
    }

    fun closeTaskDetail() {
        _uiState.update {
            it.copy(
                selectedTaskId = null,
                selectedTaskDetail = null,
                selectedTaskLoading = false
            )
        }
    }

    fun fetchTaskDetail(taskId: String, force: Boolean = false) {
        val state = _uiState.value
        if (!state.isAuthenticated) return
        val seq = ++taskSeq
        viewModelScope.launch {
            _uiState.update { it.copy(selectedTaskLoading = true) }
            try {
                val res = repo.fetchTaskDetail(state.serverUrl, state.token, taskId, force)
                if (seq != taskSeq) return@launch
                _uiState.update {
                    it.copy(
                        selectedTaskDetail = res.data,
                        selectedTaskLoading = false
                    )
                }
            } catch (e: ApiException) {
                if (seq != taskSeq) return@launch
                if (e.statusCode == 404) {
                    _uiState.update {
                        it.copy(selectedTaskId = null, selectedTaskDetail = null, selectedTaskLoading = false)
                    }
                    showSnackbar("任务不存在或已被删除")
                } else {
                    _uiState.update { it.copy(selectedTaskLoading = false) }
                    handleApiError(e)
                }
            }
        }
    }

    fun deleteEvent(eventId: String) {
        val state = _uiState.value
        if (!state.isAuthenticated || state.detailBusy) return
        viewModelScope.launch {
            _uiState.update { it.copy(detailBusy = true) }
            try {
                val res = repo.deleteEvent(state.serverUrl, state.token, eventId)
                _uiState.update { it.copy(detailBusy = false) }
                if (!res.taskExists && state.selectedTaskId == res.taskId) {
                    closeTaskDetail()
                    showSnackbar("已删除最后一条日志，任务已同步移除")
                } else {
                    state.selectedTaskId?.let { fetchTaskDetail(it, force = true) }
                    showSnackbar("日志已删除")
                }
                loadAll(force = true, silent = true, replaceWindow = true)
            } catch (e: ApiException) {
                _uiState.update { it.copy(detailBusy = false) }
                handleApiError(e)
            }
        }
    }

    fun batchDeleteEvents(eventIds: List<String>) {
        val state = _uiState.value
        if (!state.isAuthenticated || state.detailBusy || eventIds.isEmpty()) return
        viewModelScope.launch {
            _uiState.update { it.copy(detailBusy = true) }
            try {
                val res = repo.batchDeleteEvents(state.serverUrl, state.token, eventIds)
                _uiState.update { it.copy(detailBusy = false) }
                if (state.selectedTaskId != null && state.selectedTaskId in res.removedTasks) {
                    closeTaskDetail()
                } else {
                    state.selectedTaskId?.let { fetchTaskDetail(it, force = true) }
                }
                showSnackbar("已批量删除 ${res.deletedEvents} 条日志")
                loadAll(force = true, silent = true, replaceWindow = true)
            } catch (e: ApiException) {
                _uiState.update { it.copy(detailBusy = false) }
                handleApiError(e)
            }
        }
    }

    fun deleteTask(taskId: String) {
        val state = _uiState.value
        if (!state.isAuthenticated || state.detailBusy) return
        viewModelScope.launch {
            _uiState.update { it.copy(detailBusy = true) }
            try {
                val res = repo.deleteTask(state.serverUrl, state.token, taskId)
                _uiState.update {
                    it.copy(
                        detailBusy = false,
                        selectedTaskId = if (it.selectedTaskId == taskId) null else it.selectedTaskId,
                        selectedTaskDetail = if (it.selectedTaskId == taskId) null else it.selectedTaskDetail
                    )
                }
                showSnackbar("已删除任务及 ${res.deletedEvents} 条日志")
                loadAll(force = true, silent = true, replaceWindow = true)
            } catch (e: ApiException) {
                _uiState.update { it.copy(detailBusy = false) }
                handleApiError(e)
            }
        }
    }

    // ---------------- Agent Whitelist Management ----------------

    fun loadAgents(silent: Boolean = false) {
        val state = _uiState.value
        if (!state.isAuthenticated) return
        viewModelScope.launch {
            if (!silent) {
                _uiState.update { it.copy(agentsLoading = true, agentsError = "") }
            }
            try {
                val list = repo.listAgents(state.serverUrl, state.token)
                _uiState.update {
                    it.copy(
                        agents = list,
                        agentsLoading = false,
                        agentsError = ""
                    )
                }
            } catch (e: ApiException) {
                if (e.isAuthError) {
                    handleApiError(e)
                } else {
                    _uiState.update { it.copy(agentsLoading = false, agentsError = e.message) }
                }
            }
        }
    }

    fun approveAgent(agentId: String) = runAgentAction(agentId, "已批准该 Agent") {
        repo.approveAgent(_uiState.value.serverUrl, _uiState.value.token, agentId)
    }

    fun rejectAgent(agentId: String) = runAgentAction(agentId, "已拒绝该 Agent 申请") {
        repo.rejectAgent(_uiState.value.serverUrl, _uiState.value.token, agentId)
    }

    fun revokeAgent(agentId: String) = runAgentAction(agentId, "已吊销该 Agent 权限") {
        repo.revokeAgent(_uiState.value.serverUrl, _uiState.value.token, agentId)
    }

    fun deleteAgent(agentId: String) = runAgentAction(agentId, "已彻底删除该 Agent 记录") {
        repo.deleteAgent(_uiState.value.serverUrl, _uiState.value.token, agentId)
    }

    private fun runAgentAction(agentId: String, successMsg: String, block: suspend () -> Any) {
        if (_uiState.value.agentsBusyId != null) return
        viewModelScope.launch {
            _uiState.update { it.copy(agentsBusyId = agentId, agentsError = "") }
            try {
                block()
                val updated = repo.listAgents(_uiState.value.serverUrl, _uiState.value.token)
                _uiState.update {
                    it.copy(agents = updated, agentsBusyId = null)
                }
                showSnackbar(successMsg)
            } catch (e: ApiException) {
                _uiState.update { it.copy(agentsBusyId = null, agentsError = e.message) }
                if (e.isAuthError) handleApiError(e)
            }
        }
    }

    // ---------------- AI Semantic Search & LLM Providers ----------------

    fun setSearchMode(mode: SearchMode) {
        _uiState.update { state ->
            val seededInput = if (mode == SearchMode.SEMANTIC && state.semanticInput.isBlank() && state.searchInput.isNotBlank()) {
                state.searchInput.trim()
            } else {
                state.semanticInput
            }
            state.copy(searchMode = mode, semanticInput = seededInput)
        }
        if (mode == SearchMode.SEMANTIC && _uiState.value.llmProviders.isEmpty()) {
            loadLlmProviders(silent = true)
        }
    }

    fun onSemanticInputChanged(raw: String) {
        _uiState.update { it.copy(semanticInput = raw) }
    }

    fun clearSemanticSearch() {
        _uiState.update {
            it.copy(
                semanticInput = "",
                semanticError = "",
                semanticResult = null,
                semanticLoading = false
            )
        }
    }

    fun selectSemanticProvider(providerId: String) {
        _uiState.update { it.copy(selectedProviderId = providerId) }
        val lastQuery = _uiState.value.semanticResult?.query
        if (!lastQuery.isNullOrBlank()) {
            runSemanticSearch(lastQuery)
        }
    }

    fun runSemanticSearch(queryOverride: String? = null) {
        val state = _uiState.value
        if (!state.isAuthenticated) return
        val q = (queryOverride ?: state.semanticInput).trim()
        if (q.isEmpty()) {
            _uiState.update { it.copy(semanticError = "请输入自然语言问题后再查询") }
            return
        }
        viewModelScope.launch {
            _uiState.update {
                it.copy(
                    searchMode = SearchMode.SEMANTIC,
                    semanticInput = q,
                    semanticLoading = true,
                    semanticError = ""
                )
            }
            try {
                val res = repo.semanticSearch(
                    serverUrl = state.serverUrl,
                    token = state.token,
                    payload = SemanticSearchRequest(
                        query = q,
                        providerId = state.activeLlmProvider?.id,
                        agent = state.filters.agent,
                        project = state.filters.project,
                        status = state.filters.status?.apiValue,
                        limit = 20
                    )
                )
                _uiState.update {
                    it.copy(
                        semanticLoading = false,
                        semanticResult = res,
                        semanticError = ""
                    )
                }
            } catch (e: ApiException) {
                if (e.isAuthError) {
                    handleApiError(e)
                } else {
                    _uiState.update { it.copy(semanticLoading = false, semanticError = e.message) }
                }
            }
        }
    }

    fun loadLlmProviders(silent: Boolean = false) {
        val state = _uiState.value
        if (!state.isAuthenticated) return
        viewModelScope.launch {
            if (!silent) {
                _uiState.update { it.copy(llmProvidersLoading = true, llmProvidersError = "") }
            }
            try {
                val list = repo.listLlmProviders(state.serverUrl, state.token)
                _uiState.update { cur ->
                    val keptSelected = cur.selectedProviderId?.takeIf { id ->
                        list.any { it.id == id && it.enabled }
                    }
                    cur.copy(
                        llmProviders = list,
                        selectedProviderId = keptSelected,
                        llmProvidersLoading = false,
                        llmProvidersError = ""
                    )
                }
            } catch (e: ApiException) {
                if (e.isAuthError) {
                    handleApiError(e)
                } else if (!silent) {
                    _uiState.update { it.copy(llmProvidersLoading = false, llmProvidersError = e.message) }
                } else {
                    _uiState.update { it.copy(llmProvidersLoading = false) }
                }
            }
        }
    }

    fun openLlmCreateSheet() {
        _uiState.update {
            it.copy(
                llmEditingProvider = null,
                llmFormError = "",
                llmFormTestResult = null,
                llmSheetOpen = true
            )
        }
    }

    fun openLlmEditSheet(item: LlmProviderItem) {
        _uiState.update {
            it.copy(
                llmEditingProvider = item,
                llmFormError = "",
                llmFormTestResult = null,
                llmSheetOpen = true
            )
        }
    }

    fun closeLlmSheet() {
        _uiState.update {
            it.copy(
                llmSheetOpen = false,
                llmEditingProvider = null,
                llmFormError = "",
                llmFormTestResult = null,
                llmTesting = false
            )
        }
    }

    fun testLlmForm(request: LlmProviderTestRequest) {
        val state = _uiState.value
        if (!state.isAuthenticated || state.llmTesting) return
        viewModelScope.launch {
            _uiState.update { it.copy(llmTesting = true, llmFormError = "", llmFormTestResult = null) }
            try {
                val res = repo.testLlmProvider(state.serverUrl, state.token, request)
                _uiState.update { it.copy(llmTesting = false, llmFormTestResult = res) }
            } catch (e: ApiException) {
                if (e.isAuthError) {
                    handleApiError(e)
                } else {
                    _uiState.update { it.copy(llmTesting = false, llmFormError = e.message) }
                }
            }
        }
    }

    fun saveLlmProvider(
        editingId: String?,
        name: String,
        protocol: String,
        baseUrl: String,
        model: String,
        apiKey: String?,
        timeoutSeconds: Int,
        isDefault: Boolean,
        enabled: Boolean
    ) {
        val state = _uiState.value
        if (!state.isAuthenticated || state.llmSaving) return
        viewModelScope.launch {
            _uiState.update { it.copy(llmSaving = true, llmFormError = "") }
            try {
                if (editingId == null) {
                    repo.createLlmProvider(
                        state.serverUrl,
                        state.token,
                        LlmProviderCreateRequest(
                            name = name.trim(),
                            protocol = protocol,
                            baseUrl = baseUrl.trim(),
                            model = model.trim(),
                            apiKey = apiKey.orEmpty().trim(),
                            timeoutSeconds = timeoutSeconds.coerceIn(5, 180),
                            isDefault = isDefault,
                            enabled = enabled
                        )
                    )
                    showSnackbar("已添加模型配置「${name.trim()}」")
                } else {
                    repo.patchLlmProvider(
                        state.serverUrl,
                        state.token,
                        editingId,
                        LlmProviderPatchRequest(
                            name = name.trim(),
                            protocol = protocol,
                            baseUrl = baseUrl.trim(),
                            model = model.trim(),
                            apiKey = apiKey,
                            timeoutSeconds = timeoutSeconds.coerceIn(5, 180),
                            isDefault = isDefault,
                            enabled = enabled
                        )
                    )
                    showSnackbar("已更新模型配置「${name.trim()}」")
                }
                _uiState.update {
                    it.copy(
                        llmSaving = false,
                        llmSheetOpen = false,
                        llmEditingProvider = null,
                        llmFormTestResult = null
                    )
                }
                loadLlmProviders(silent = false)
            } catch (e: ApiException) {
                if (e.isAuthError) {
                    handleApiError(e)
                } else {
                    _uiState.update { it.copy(llmSaving = false, llmFormError = e.message) }
                }
            }
        }
    }

    fun testLlmProviderCard(providerId: String) {
        val state = _uiState.value
        if (!state.isAuthenticated || state.llmBusyId != null) return
        viewModelScope.launch {
            _uiState.update {
                it.copy(
                    llmBusyId = providerId,
                    llmCardTestResults = it.llmCardTestResults - providerId
                )
            }
            try {
                val res = repo.testLlmProvider(
                    state.serverUrl,
                    state.token,
                    LlmProviderTestRequest(providerId = providerId)
                )
                _uiState.update {
                    it.copy(
                        llmBusyId = null,
                        llmCardTestResults = it.llmCardTestResults + (providerId to res)
                    )
                }
            } catch (e: ApiException) {
                if (e.isAuthError) {
                    handleApiError(e)
                } else {
                    _uiState.update {
                        it.copy(
                            llmBusyId = null,
                            llmCardTestResults = it.llmCardTestResults + (
                                providerId to LlmProviderTestResponse(ok = false, error = e.message)
                                )
                        )
                    }
                }
            }
        }
    }

    fun setDefaultLlmProvider(providerId: String) {
        val state = _uiState.value
        if (!state.isAuthenticated || state.llmBusyId != null) return
        viewModelScope.launch {
            _uiState.update { it.copy(llmBusyId = providerId, llmProvidersError = "") }
            try {
                val updated = repo.setDefaultLlmProvider(state.serverUrl, state.token, providerId)
                _uiState.update { it.copy(llmBusyId = null) }
                showSnackbar("已将「${updated.name}」设为默认模型")
                loadLlmProviders(silent = true)
            } catch (e: ApiException) {
                _uiState.update { it.copy(llmBusyId = null, llmProvidersError = e.message) }
                if (e.isAuthError) handleApiError(e)
            }
        }
    }

    fun deleteLlmProvider(providerId: String) {
        val state = _uiState.value
        if (!state.isAuthenticated || state.llmBusyId != null) return
        viewModelScope.launch {
            _uiState.update { it.copy(llmBusyId = providerId, llmProvidersError = "") }
            try {
                repo.deleteLlmProvider(state.serverUrl, state.token, providerId)
                _uiState.update {
                    it.copy(
                        llmBusyId = null,
                        llmCardTestResults = it.llmCardTestResults - providerId
                    )
                }
                showSnackbar("已删除模型配置")
                loadLlmProviders(silent = true)
            } catch (e: ApiException) {
                _uiState.update { it.copy(llmBusyId = null, llmProvidersError = e.message) }
                if (e.isAuthError) handleApiError(e)
            }
        }
    }

    // ---------------- Helpers ----------------

    private fun mergeWindowDays(
        existing: Map<String, CalendarWindowDay>,
        from: String,
        to: String,
        incoming: Map<String, CalendarWindowDay>,
        replaceAll: Boolean
    ): Map<String, CalendarWindowDay> {
        val next = if (replaceAll) LinkedHashMap() else LinkedHashMap(existing)
        if (!replaceAll && from.isNotBlank() && to.isNotBlank()) {
            next.keys.removeAll { it >= from && it <= to }
        }
        next.putAll(incoming)
        return next
    }

    private fun handleApiError(e: ApiException) {
        if (e.isAuthError) {
            autoRefreshJob?.cancel()
            viewModelScope.launch { repo.clearSessionToken() }
            _uiState.update {
                it.copy(
                    isAuthenticated = false,
                    token = "",
                    loading = false,
                    refreshing = false,
                    authError = e.message
                )
            }
        } else {
            _uiState.update {
                it.copy(
                    loading = false,
                    refreshing = false,
                    error = e.message
                )
            }
        }
    }

    private fun startAutoRefreshLoop() {
        autoRefreshJob?.cancel()
        if (!_uiState.value.autoRefresh) return
        autoRefreshJob = viewModelScope.launch {
            while (isActive) {
                delay(AUTO_REFRESH_INTERVAL_MS)
                val cur = _uiState.value
                if (cur.isAuthenticated && cur.autoRefresh && !cur.loading && !cur.refreshing) {
                    refreshAll(silent = true)
                }
            }
        }
    }

    companion object {
        private const val SEARCH_PAGE_SIZE = 30
        private const val AUTO_REFRESH_INTERVAL_MS = 60_000L

        fun factory(repo: YishanRepository): ViewModelProvider.Factory =
            object : ViewModelProvider.Factory {
                @Suppress("UNCHECKED_CAST")
                override fun <T : ViewModel> create(modelClass: Class<T>): T =
                    MainViewModel(repo) as T
            }
    }
}
