package com.yishan.awc.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.AdminPanelSettings
import androidx.compose.material.icons.rounded.CalendarMonth
import androidx.compose.material.icons.rounded.PendingActions
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.Badge
import androidx.compose.material3.BadgedBox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.NavigationBar
import androidx.compose.material3.NavigationBarItem
import androidx.compose.material3.NavigationBarItemDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.lifecycle.compose.collectAsStateWithLifecycle
import com.yishan.awc.ui.components.FilterBottomSheet
import com.yishan.awc.ui.screens.AuthScreen
import com.yishan.awc.ui.screens.CalendarScreen
import com.yishan.awc.ui.screens.ManageScreen
import com.yishan.awc.ui.screens.OpenTasksScreen
import com.yishan.awc.ui.screens.SearchScreen
import com.yishan.awc.ui.screens.TaskDetailScreen
import com.yishan.awc.ui.theme.LocalYishanColors
import com.yishan.awc.ui.theme.YishanAwcTheme
import com.yishan.awc.ui.viewmodel.MainTab
import com.yishan.awc.ui.viewmodel.MainViewModel
import kotlinx.coroutines.launch

@Composable
fun YishanAwcApp(viewModel: MainViewModel) {
    val state by viewModel.uiState.collectAsStateWithLifecycle()
    val snackbarHostState = remember { SnackbarHostState() }
    val coroutineScope = rememberCoroutineScope()

    LaunchedEffect(state.snackbarMessage) {
        val msg = state.snackbarMessage ?: return@LaunchedEffect
        snackbarHostState.showSnackbar(msg)
        viewModel.clearSnackbar()
    }

    YishanAwcTheme(themeMode = state.themeMode) {
        val yc = LocalYishanColors.current

        when {
            !state.initialized -> {
                Box(
                    modifier = Modifier
                        .fillMaxSize()
                        .background(yc.canvas),
                    contentAlignment = Alignment.Center
                ) {
                    CircularProgressIndicator(color = yc.primary)
                }
            }
            !state.isAuthenticated -> {
                AuthScreen(
                    state = state,
                    onProbeServer = viewModel::probeServer,
                    onSubmitLogin = viewModel::submitLogin
                )
            }
            else -> {
                Box(modifier = Modifier.fillMaxSize()) {
                    Scaffold(
                        containerColor = yc.canvas,
                        snackbarHost = { SnackbarHost(snackbarHostState) },
                        bottomBar = {
                            NavigationBar(containerColor = yc.card) {
                                val openCount = state.openTasks.size
                                val pendingAgents = state.pendingAgentCount

                                val navColors = NavigationBarItemDefaults.colors(
                                    selectedIconColor = yc.primary,
                                    selectedTextColor = yc.primary,
                                    indicatorColor = yc.primarySoft,
                                    unselectedIconColor = yc.muted,
                                    unselectedTextColor = yc.muted
                                )

                                NavigationBarItem(
                                    selected = state.currentTab == MainTab.CALENDAR,
                                    onClick = { viewModel.selectTab(MainTab.CALENDAR) },
                                    icon = { Icon(Icons.Rounded.CalendarMonth, contentDescription = "日历") },
                                    label = { Text("日历") },
                                    colors = navColors
                                )

                                NavigationBarItem(
                                    selected = state.currentTab == MainTab.OPEN_TASKS,
                                    onClick = { viewModel.selectTab(MainTab.OPEN_TASKS) },
                                    icon = {
                                        BadgedBox(
                                            badge = {
                                                if (openCount > 0) {
                                                    Badge(containerColor = yc.blocked.dot) {
                                                        Text(if (openCount > 99) "99+" else "$openCount")
                                                    }
                                                }
                                            }
                                        ) {
                                            Icon(Icons.Rounded.PendingActions, contentDescription = "未结")
                                        }
                                    },
                                    label = { Text("未结") },
                                    colors = navColors
                                )

                                NavigationBarItem(
                                    selected = state.currentTab == MainTab.SEARCH,
                                    onClick = { viewModel.selectTab(MainTab.SEARCH) },
                                    icon = { Icon(Icons.Rounded.Search, contentDescription = "搜索") },
                                    label = { Text("搜索") },
                                    colors = navColors
                                )

                                NavigationBarItem(
                                    selected = state.currentTab == MainTab.MANAGE,
                                    onClick = { viewModel.selectTab(MainTab.MANAGE) },
                                    icon = {
                                        BadgedBox(
                                            badge = {
                                                if (pendingAgents > 0) {
                                                    Badge(containerColor = yc.danger) {
                                                        Text("$pendingAgents")
                                                    }
                                                }
                                            }
                                        ) {
                                            Icon(Icons.Rounded.AdminPanelSettings, contentDescription = "管理")
                                        }
                                    },
                                    label = { Text("管理") },
                                    colors = navColors
                                )
                            }
                        }
                    ) { innerPadding ->
                        Box(
                            modifier = Modifier
                                .fillMaxSize()
                                .padding(innerPadding)
                        ) {
                            when (state.currentTab) {
                                MainTab.CALENDAR -> CalendarScreen(
                                    state = state,
                                    onRefresh = { viewModel.refreshAll(silent = false) },
                                    onOpenFilterSheet = { viewModel.setFilterSheetOpen(true) },
                                    onSetViewMode = viewModel::setViewMode,
                                    onNavigatePeriod = viewModel::navigatePeriod,
                                    onGoToday = viewModel::goToday,
                                    onSelectDay = viewModel::selectDay,
                                    onSelectHour = viewModel::selectHour,
                                    onToggleStatusFilter = viewModel::toggleStatusFilter,
                                    onClearAgentFilter = { viewModel.setAgentFilter(null) },
                                    onClearProjectFilter = { viewModel.setProjectFilter(null) },
                                    onClearAllFilters = viewModel::clearAllFilters,
                                    onToggleLatestFirst = viewModel::setLatestFirst,
                                    onToggleExpandTask = viewModel::toggleExpandTask,
                                    onOpenTask = viewModel::openTask,
                                    onDeleteEvent = viewModel::deleteEvent
                                )

                                MainTab.OPEN_TASKS -> OpenTasksScreen(
                                    state = state,
                                    onRefresh = { viewModel.refreshAll(silent = false) },
                                    onOpenFilterSheet = { viewModel.setFilterSheetOpen(true) },
                                    onToggleStatusFilter = viewModel::toggleStatusFilter,
                                    onClearAgentFilter = { viewModel.setAgentFilter(null) },
                                    onClearProjectFilter = { viewModel.setProjectFilter(null) },
                                    onClearAllFilters = viewModel::clearAllFilters,
                                    onOpenTask = viewModel::openTask
                                )

                                MainTab.SEARCH -> SearchScreen(
                                    state = state,
                                    onSetSearchMode = viewModel::setSearchMode,
                                    onSearchInputChanged = viewModel::onSearchInputChanged,
                                    onClearSearch = viewModel::clearSearchInput,
                                    onSemanticInputChanged = viewModel::onSemanticInputChanged,
                                    onRunSemanticSearch = viewModel::runSemanticSearch,
                                    onClearSemanticSearch = viewModel::clearSemanticSearch,
                                    onSelectSemanticProvider = viewModel::selectSemanticProvider,
                                    onOpenLlmSettings = viewModel::openLlmManageAndCreate,
                                    onOpenFilterSheet = { viewModel.setFilterSheetOpen(true) },
                                    onToggleStatusFilter = viewModel::toggleStatusFilter,
                                    onClearAgentFilter = { viewModel.setAgentFilter(null) },
                                    onClearProjectFilter = { viewModel.setProjectFilter(null) },
                                    onLoadMore = { viewModel.fetchSearch(append = true, force = false) },
                                    onOpenTask = viewModel::openTask
                                )

                                MainTab.MANAGE -> ManageScreen(
                                    state = state,
                                    onRefreshAgents = {
                                        viewModel.loadAgents(silent = false)
                                        viewModel.loadLlmProviders(silent = false)
                                    },
                                    onApproveAgent = viewModel::approveAgent,
                                    onRejectAgent = viewModel::rejectAgent,
                                    onRevokeAgent = viewModel::revokeAgent,
                                    onDeleteAgent = viewModel::deleteAgent,
                                    onRefreshLlmProviders = { viewModel.loadLlmProviders(silent = false) },
                                    onOpenLlmCreate = viewModel::openLlmCreateSheet,
                                    onOpenLlmEdit = viewModel::openLlmEditSheet,
                                    onCloseLlmSheet = viewModel::closeLlmSheet,
                                    onTestLlmForm = viewModel::testLlmForm,
                                    onSaveLlmProvider = viewModel::saveLlmProvider,
                                    onTestLlmCard = viewModel::testLlmProviderCard,
                                    onSetDefaultLlm = viewModel::setDefaultLlmProvider,
                                    onDeleteLlm = viewModel::deleteLlmProvider,
                                    onSetThemeMode = viewModel::setThemeMode,
                                    onSetAutoRefresh = viewModel::setAutoRefresh,
                                    onSetLatestFirst = viewModel::setLatestFirst,
                                    onLogout = viewModel::logout,
                                    onCopiedNotice = { msg ->
                                        coroutineScope.launch { snackbarHostState.showSnackbar(msg) }
                                    }
                                )
                            }
                        }
                    }

                    // Full-screen Task Detail overlay
                    if (state.selectedTaskId != null) {
                        TaskDetailScreen(
                            state = state,
                            onBack = viewModel::closeTaskDetail,
                            onRefresh = {
                                state.selectedTaskId?.let { viewModel.fetchTaskDetail(it, force = true) }
                            },
                            onDeleteEvent = viewModel::deleteEvent,
                            onBatchDeleteEvents = viewModel::batchDeleteEvents,
                            onDeleteTask = viewModel::deleteTask,
                            onCopiedNotice = { msg ->
                                coroutineScope.launch { snackbarHostState.showSnackbar(msg) }
                            }
                        )
                    }

                    // Filter Bottom Sheet
                    if (state.filterSheetOpen) {
                        FilterBottomSheet(
                            filters = state.filters,
                            agentOptions = state.agentOptions,
                            projectOptions = state.projectOptions,
                            statusTotals = state.statusTotals,
                            onToggleStatus = viewModel::toggleStatusFilter,
                            onSelectAgent = viewModel::setAgentFilter,
                            onSelectProject = viewModel::setProjectFilter,
                            onClearAll = viewModel::clearAllFilters,
                            onDismiss = { viewModel.setFilterSheetOpen(false) }
                        )
                    }
                }
            }
        }
    }
}
