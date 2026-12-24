package com.yishan.awc.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.KeyboardArrowRight
import androidx.compose.material.icons.rounded.ChevronLeft
import androidx.compose.material.icons.rounded.ChevronRight
import androidx.compose.material.icons.rounded.DeleteOutline
import androidx.compose.material.icons.rounded.ExpandLess
import androidx.compose.material.icons.rounded.ExpandMore
import androidx.compose.material.icons.rounded.FilterList
import androidx.compose.material.icons.rounded.Folder
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Sort
import androidx.compose.material3.Badge
import androidx.compose.material3.BadgedBox
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.yishan.awc.core.CalendarCore
import com.yishan.awc.data.model.CalendarViewMode
import com.yishan.awc.data.model.CalendarWindowDay
import com.yishan.awc.data.model.TaskGroup
import com.yishan.awc.data.model.TaskStatus
import com.yishan.awc.data.model.WorkEvent
import com.yishan.awc.ui.components.ActiveFilterChipsRow
import com.yishan.awc.ui.components.AgentMark
import com.yishan.awc.ui.components.ArtifactChipRow
import com.yishan.awc.ui.components.ConfirmDangerDialog
import com.yishan.awc.ui.components.EmptyStateCard
import com.yishan.awc.ui.components.ErrorBanner
import com.yishan.awc.ui.components.EventBadge
import com.yishan.awc.ui.components.KeyValueNoteBox
import com.yishan.awc.ui.components.StatusBadge
import com.yishan.awc.ui.components.TagPill
import com.yishan.awc.ui.theme.LocalYishanColors
import com.yishan.awc.ui.viewmodel.MainUiState

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CalendarScreen(
    state: MainUiState,
    onRefresh: () -> Unit,
    onOpenFilterSheet: () -> Unit,
    onSetViewMode: (CalendarViewMode) -> Unit,
    onNavigatePeriod: (Long) -> Unit,
    onGoToday: () -> Unit,
    onSelectDay: (String) -> Unit,
    onSelectHour: (Int?) -> Unit,
    onToggleStatusFilter: (TaskStatus) -> Unit,
    onClearAgentFilter: () -> Unit,
    onClearProjectFilter: () -> Unit,
    onClearAllFilters: () -> Unit,
    onToggleLatestFirst: (Boolean) -> Unit,
    onToggleExpandTask: (String) -> Unit,
    onOpenTask: (String) -> Unit,
    onDeleteEvent: (String) -> Unit
) {
    val yc = LocalYishanColors.current
    var pendingDeleteEvent by remember { mutableStateOf<WorkEvent?>(null) }

    pendingDeleteEvent?.let { ev ->
        ConfirmDangerDialog(
            title = "删除工作日志",
            message = "确定删除「${ev.title.ifBlank { CalendarCore.eventTypeLabel(ev.eventType) }}」（${CalendarCore.timeShanghai(ev.occurredAt)}）吗？如果这是该任务的最后一条日志，任务将一并移除。",
            onConfirm = {
                pendingDeleteEvent = null
                onDeleteEvent(ev.eventId)
            },
            onDismiss = { pendingDeleteEvent = null }
        )
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(yc.canvas)
    ) {
        TopAppBar(
            colors = TopAppBarDefaults.topAppBarColors(
                containerColor = yc.card,
                titleContentColor = yc.textPrimary
            ),
            title = {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    Box(
                        modifier = Modifier
                            .size(26.dp)
                            .clip(RoundedCornerShape(7.dp))
                            .background(yc.primary),
                        contentAlignment = Alignment.Center
                    ) {
                        Text("一", color = Color.White, fontWeight = FontWeight.Bold, fontSize = 14.sp)
                    }
                    Text(
                        text = "工作日历",
                        style = MaterialTheme.typography.titleLarge,
                        maxLines = 1
                    )
                }
            },
            actions = {
                TextButton(onClick = onGoToday) {
                    Text("今天", color = yc.primary, fontWeight = FontWeight.SemiBold)
                }
                IconButton(onClick = onOpenFilterSheet) {
                    BadgedBox(
                        badge = {
                            if (state.filters.hasActiveFilters) {
                                Badge(containerColor = yc.primary)
                            }
                        }
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.FilterList,
                            contentDescription = "筛选",
                            tint = if (state.filters.hasActiveFilters) yc.primary else yc.textSecondary
                        )
                    }
                }
                IconButton(onClick = onRefresh) {
                    Icon(
                        imageVector = Icons.Rounded.Refresh,
                        contentDescription = "刷新",
                        tint = yc.textSecondary
                    )
                }
            }
        )

        if (state.loading) {
            LinearProgressIndicator(
                modifier = Modifier.fillMaxWidth(),
                color = yc.primary,
                trackColor = yc.primarySoft
            )
        }

        PullToRefreshBox(
            isRefreshing = state.refreshing,
            onRefresh = onRefresh,
            modifier = Modifier.fillMaxSize()
        ) {
            val groups = state.dayTaskGroups
            LazyColumn(
                modifier = Modifier.fillMaxSize(),
                contentPadding = PaddingValues(horizontal = 14.dp, vertical = 12.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                if (state.error.isNotBlank()) {
                    item(key = "error") {
                        ErrorBanner(message = state.error, onRetry = onRefresh)
                    }
                }

                // Period navigation + View mode switcher
                item(key = "controls") {
                    CalendarControlsRow(
                        scopeLabel = state.scopeLabel,
                        viewMode = state.viewMode,
                        onNavigatePeriod = onNavigatePeriod,
                        onSetViewMode = onSetViewMode
                    )
                }

                if (state.filters.status != null || state.filters.agent != null || state.filters.project != null) {
                    item(key = "active_filters") {
                        ActiveFilterChipsRow(
                            filters = state.filters,
                            onClearStatus = { state.filters.status?.let(onToggleStatusFilter) },
                            onClearAgent = onClearAgentFilter,
                            onClearProject = onClearProjectFilter
                        )
                    }
                }

                // Scope stats strip
                item(key = "stats") {
                    ScopeStatsStrip(
                        prefix = state.scopePrefix,
                        taskCount = state.effectiveScopeStats.taskCount,
                        eventCount = state.effectiveScopeStats.eventCount,
                        statusCounts = state.effectiveScopeStats.currentStatusCounts,
                        activeStatus = state.filters.status,
                        onToggleStatus = onToggleStatusFilter
                    )
                }

                // Calendar grid / week strip / day hourly chart
                item(key = "calendar_sheet") {
                    when (state.viewMode) {
                        CalendarViewMode.MONTH -> MonthCalendarCard(
                            state = state,
                            onSelectDay = onSelectDay
                        )
                        CalendarViewMode.WEEK -> WeekCalendarCard(
                            state = state,
                            onSelectDay = onSelectDay
                        )
                        CalendarViewMode.DAY -> DayHourlyChartCard(
                            hourlyCounts = state.hourlyCounts,
                            selectedHour = state.selectedHour,
                            onSelectHour = onSelectHour
                        )
                    }
                }

                // Selected Day section header
                item(key = "day_header") {
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .padding(top = 4.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        Column(modifier = Modifier.weight(1f)) {
                            val dayTitle = "${state.selectedDay} ${CalendarCore.weekdayLabel(state.selectedDay)}"
                            val hourSuffix = state.selectedHour?.let { " · %02d:00".format(it) }.orEmpty()
                            Text(
                                text = dayTitle + hourSuffix,
                                style = MaterialTheme.typography.titleMedium,
                                color = yc.textPrimary
                            )
                            Text(
                                text = "${groups.size} 项任务 · ${state.visibleDayEvents.size} 条日志（Asia/Shanghai）",
                                style = MaterialTheme.typography.labelSmall,
                                color = yc.muted
                            )
                        }
                        Surface(
                            shape = RoundedCornerShape(8.dp),
                            color = yc.card,
                            border = BorderStroke(1.dp, yc.line),
                            modifier = Modifier.clickable { onToggleLatestFirst(!state.latestFirst) }
                        ) {
                            Row(
                                modifier = Modifier.padding(horizontal = 9.dp, vertical = 5.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(4.dp)
                            ) {
                                Icon(
                                    imageVector = Icons.Rounded.Sort,
                                    contentDescription = null,
                                    tint = yc.muted,
                                    modifier = Modifier.size(14.dp)
                                )
                                Text(
                                    text = if (state.latestFirst) "最新优先" else "状态优先",
                                    style = MaterialTheme.typography.labelSmall,
                                    color = yc.textSecondary
                                )
                            }
                        }
                    }
                }

                if (groups.isEmpty() && !state.loading) {
                    item(key = "empty_day") {
                        EmptyStateCard(
                            title = if (state.filters.hasActiveFilters) {
                                "当天没有符合筛选的工作记录"
                            } else {
                                "当天暂无工作记录"
                            },
                            subtitle = if (state.selectedHour != null) {
                                "当前仅查看 %02d:00 时段，点击可查看全天".format(state.selectedHour)
                            } else {
                                "可切换日期或下拉刷新获取最新 Agent 上报"
                            },
                            actionLabel = when {
                                state.selectedHour != null -> "查看全天"
                                state.filters.hasActiveFilters -> "清除筛选"
                                state.selectedDay != state.todayKey -> "回到今天"
                                else -> null
                            },
                            onAction = {
                                when {
                                    state.selectedHour != null -> onSelectHour(null)
                                    state.filters.hasActiveFilters -> onClearAllFilters()
                                    else -> onGoToday()
                                }
                            }
                        )
                    }
                } else {
                    items(groups, key = { it.taskId }) { group ->
                        DayTaskGroupCard(
                            group = group,
                            expanded = group.taskId in state.expandedTaskIds,
                            onToggleExpand = { onToggleExpandTask(group.taskId) },
                            onOpenTask = { onOpenTask(group.taskId) },
                            onRequestDeleteEvent = { pendingDeleteEvent = it }
                        )
                    }
                }

                item(key = "bottom_spacer") {
                    Spacer(Modifier.height(12.dp))
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun CalendarControlsRow(
    scopeLabel: String,
    viewMode: CalendarViewMode,
    onNavigatePeriod: (Long) -> Unit,
    onSetViewMode: (CalendarViewMode) -> Unit
) {
    val yc = LocalYishanColors.current
    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = scopeLabel,
                style = MaterialTheme.typography.titleLarge,
                color = yc.textPrimary,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis,
                modifier = Modifier.weight(1f)
            )
            IconButton(
                onClick = { onNavigatePeriod(-1) },
                modifier = Modifier.size(34.dp)
            ) {
                Icon(Icons.Rounded.ChevronLeft, contentDescription = "上一周期", tint = yc.textSecondary)
            }
            IconButton(
                onClick = { onNavigatePeriod(1) },
                modifier = Modifier.size(34.dp)
            ) {
                Icon(Icons.Rounded.ChevronRight, contentDescription = "下一周期", tint = yc.textSecondary)
            }
        }

        val options = listOf(
            CalendarViewMode.MONTH to "月视图",
            CalendarViewMode.WEEK to "周视图",
            CalendarViewMode.DAY to "日视图"
        )
        SingleChoiceSegmentedButtonRow(modifier = Modifier.fillMaxWidth()) {
            options.forEachIndexed { index, (mode, label) ->
                SegmentedButton(
                    selected = viewMode == mode,
                    onClick = { onSetViewMode(mode) },
                    shape = SegmentedButtonDefaults.itemShape(index = index, count = options.size),
                    colors = SegmentedButtonDefaults.colors(
                        activeContainerColor = yc.primarySoft,
                        activeContentColor = yc.primary,
                        inactiveContainerColor = yc.card,
                        inactiveContentColor = yc.muted,
                        activeBorderColor = yc.primary.copy(alpha = 0.35f),
                        inactiveBorderColor = yc.line
                    )
                ) {
                    Text(label, style = MaterialTheme.typography.labelMedium)
                }
            }
        }
    }
}

@Composable
private fun ScopeStatsStrip(
    prefix: String,
    taskCount: Int,
    eventCount: Int,
    statusCounts: Map<String, Int>,
    activeStatus: TaskStatus?,
    onToggleStatus: (TaskStatus) -> Unit
) {
    val yc = LocalYishanColors.current
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .horizontalScroll(rememberScrollState()),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        StatChip(label = "${prefix}任务", value = taskCount, dotColor = null, active = false, onClick = null)
        StatChip(label = "${prefix}事件", value = eventCount, dotColor = null, active = false, onClick = null)
        for (st in TaskStatus.STAT_PILL_ORDER) {
            val cnt = statusCounts[st.apiValue] ?: 0
            if (cnt > 0 || activeStatus == st) {
                val palette = yc.statusPalette(st.apiValue)
                StatChip(
                    label = CalendarCore.statusLabel(st.apiValue),
                    value = cnt,
                    dotColor = palette.dot,
                    active = activeStatus == st,
                    onClick = { onToggleStatus(st) }
                )
            }
        }
    }
}

@Composable
private fun StatChip(
    label: String,
    value: Int,
    dotColor: Color?,
    active: Boolean,
    onClick: (() -> Unit)?
) {
    val yc = LocalYishanColors.current
    Surface(
        shape = RoundedCornerShape(999.dp),
        color = if (active) yc.primarySoft else yc.card,
        border = BorderStroke(1.dp, if (active) yc.primary else yc.line),
        modifier = if (onClick != null) Modifier.clickable(onClick = onClick) else Modifier
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(5.dp)
        ) {
            if (dotColor != null) {
                Box(
                    modifier = Modifier
                        .size(7.dp)
                        .clip(CircleShape)
                        .background(dotColor)
                )
            }
            Text(
                text = label,
                style = MaterialTheme.typography.labelSmall,
                color = if (active) yc.primary else yc.muted
            )
            Text(
                text = value.toString(),
                style = MaterialTheme.typography.labelMedium,
                fontWeight = FontWeight.Bold,
                color = if (active) yc.primary else yc.textPrimary
            )
        }
    }
}

@Composable
private fun MonthCalendarCard(
    state: MainUiState,
    onSelectDay: (String) -> Unit
) {
    val yc = LocalYishanColors.current
    val cells = state.monthCells
    val rows = cells.chunked(7)

    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(16.dp),
        color = yc.card,
        border = BorderStroke(1.dp, yc.line)
    ) {
        Column(
            modifier = Modifier.padding(horizontal = 8.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp)
        ) {
            Row(modifier = Modifier.fillMaxWidth()) {
                for (wd in CalendarCore.WEEKDAY_LABELS) {
                    Text(
                        text = wd.removePrefix("周"),
                        modifier = Modifier.weight(1f),
                        textAlign = TextAlign.Center,
                        style = MaterialTheme.typography.labelSmall,
                        color = yc.muted
                    )
                }
            }
            Spacer(Modifier.height(2.dp))
            for (weekRow in rows) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(3.dp)
                ) {
                    for (cell in weekRow) {
                        val dayData = state.windowDays[cell.dateKey]
                        val selected = cell.dateKey == state.selectedDay
                        val isToday = cell.dateKey == state.todayKey
                        MonthDayCell(
                            dayNumber = cell.dayOfMonth,
                            inMonth = cell.inMonth,
                            selected = selected,
                            isToday = isToday,
                            summary = dayData,
                            onClick = { onSelectDay(cell.dateKey) },
                            modifier = Modifier.weight(1f)
                        )
                    }
                }
            }
        }
    }
}

@Composable
private fun MonthDayCell(
    dayNumber: Int,
    inMonth: Boolean,
    selected: Boolean,
    isToday: Boolean,
    summary: CalendarWindowDay?,
    onClick: () -> Unit,
    modifier: Modifier = Modifier
) {
    val yc = LocalYishanColors.current
    val taskCount = summary?.taskCount ?: 0
    val bg = when {
        selected -> yc.primarySoft
        !inMonth -> Color.Transparent
        taskCount > 0 -> yc.surface2
        else -> Color.Transparent
    }
    val borderColor = when {
        selected -> yc.primary
        isToday -> yc.primary.copy(alpha = 0.55f)
        else -> Color.Transparent
    }

    Column(
        modifier = modifier
            .height(54.dp)
            .clip(RoundedCornerShape(10.dp))
            .background(bg)
            .border(
                width = if (selected || isToday) 1.3.dp else 0.dp,
                color = borderColor,
                shape = RoundedCornerShape(10.dp)
            )
            .clickable(onClick = onClick)
            .padding(horizontal = 3.dp, vertical = 5.dp),
        horizontalAlignment = Alignment.CenterHorizontally,
        verticalArrangement = Arrangement.SpaceBetween
    ) {
        Text(
            text = dayNumber.toString(),
            style = MaterialTheme.typography.labelMedium,
            fontWeight = if (selected || isToday) FontWeight.Bold else FontWeight.Medium,
            color = when {
                selected -> yc.primary
                !inMonth -> yc.faint.copy(alpha = 0.55f)
                isToday -> yc.primary
                else -> yc.textPrimary
            }
        )

        if (taskCount > 0) {
            Text(
                text = "${taskCount}项",
                fontSize = 9.sp,
                lineHeight = 11.sp,
                color = if (selected) yc.primary else yc.muted,
                maxLines = 1
            )
            StatusColorBar(statusCounts = summary?.statusCounts.orEmpty())
        } else {
            Spacer(Modifier.height(10.dp))
        }
    }
}

@Composable
private fun StatusColorBar(statusCounts: Map<String, Int>) {
    val yc = LocalYishanColors.current
    val active = TaskStatus.ALL.mapNotNull { st ->
        val c = statusCounts[st.apiValue] ?: 0
        if (c > 0) st to c else null
    }
    if (active.isEmpty()) return
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(horizontal = 3.dp)
            .height(4.dp)
            .clip(RoundedCornerShape(999.dp)),
        horizontalArrangement = Arrangement.spacedBy(1.dp)
    ) {
        for ((st, count) in active) {
            Box(
                modifier = Modifier
                    .weight(count.toFloat())
                    .fillMaxHeight()
                    .background(yc.statusPalette(st.apiValue).dot)
            )
        }
    }
}

@Composable
private fun WeekCalendarCard(
    state: MainUiState,
    onSelectDay: (String) -> Unit
) {
    val yc = LocalYishanColors.current
    val keys = state.weekKeys
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(16.dp),
        color = yc.card,
        border = BorderStroke(1.dp, yc.line)
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 8.dp, vertical = 10.dp),
            horizontalArrangement = Arrangement.spacedBy(4.dp)
        ) {
            for (k in keys) {
                val parsed = CalendarCore.parseDateKey(k)
                val dayData = state.windowDays[k]
                val selected = k == state.selectedDay
                val isToday = k == state.todayKey
                val taskCount = dayData?.taskCount ?: 0

                Column(
                    modifier = Modifier
                        .weight(1f)
                        .clip(RoundedCornerShape(10.dp))
                        .background(if (selected) yc.primarySoft else yc.surface2)
                        .border(
                            width = if (selected || isToday) 1.3.dp else 0.dp,
                            color = if (selected) yc.primary else if (isToday) yc.primary.copy(alpha = 0.5f) else Color.Transparent,
                            shape = RoundedCornerShape(10.dp)
                        )
                        .clickable { onSelectDay(k) }
                        .padding(vertical = 8.dp, horizontal = 3.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    Text(
                        text = CalendarCore.weekdayLabel(k).removePrefix("周"),
                        style = MaterialTheme.typography.labelSmall,
                        color = if (selected) yc.primary else yc.muted
                    )
                    Text(
                        text = (parsed?.dayOfMonth ?: 0).toString(),
                        style = MaterialTheme.typography.titleMedium,
                        color = if (selected || isToday) yc.primary else yc.textPrimary
                    )
                    Text(
                        text = if (taskCount > 0) "${taskCount}项" else "—",
                        fontSize = 10.sp,
                        color = if (taskCount > 0) yc.textSecondary else yc.faint
                    )
                    if (taskCount > 0) {
                        StatusColorBar(statusCounts = dayData?.statusCounts.orEmpty())
                    } else {
                        Spacer(Modifier.height(4.dp))
                    }
                }
            }
        }
    }
}

@Composable
private fun DayHourlyChartCard(
    hourlyCounts: IntArray,
    selectedHour: Int?,
    onSelectHour: (Int?) -> Unit
) {
    val yc = LocalYishanColors.current
    val maxCount = (hourlyCounts.maxOrNull() ?: 0).coerceAtLeast(1)

    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(16.dp),
        color = yc.card,
        border = BorderStroke(1.dp, yc.line)
    ) {
        Column(
            modifier = Modifier.padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = "24 小时活跃分布",
                    style = MaterialTheme.typography.titleSmall,
                    color = yc.textPrimary,
                    modifier = Modifier.weight(1f)
                )
                if (selectedHour != null) {
                    Text(
                        text = "已选 %02d:00（点此取消）".format(selectedHour),
                        style = MaterialTheme.typography.labelSmall,
                        color = yc.primary,
                        modifier = Modifier.clickable { onSelectHour(null) }
                    )
                } else {
                    Text(
                        text = "点击柱条按小时筛选",
                        style = MaterialTheme.typography.labelSmall,
                        color = yc.muted
                    )
                }
            }

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .height(74.dp),
                horizontalArrangement = Arrangement.spacedBy(2.dp),
                verticalAlignment = Alignment.Bottom
            ) {
                for (hour in 0..23) {
                    val cnt = hourlyCounts[hour]
                    val fraction = if (cnt == 0) 0.08f else (cnt.toFloat() / maxCount).coerceIn(0.18f, 1f)
                    val isSelected = selectedHour == hour
                    val barColor = when {
                        isSelected -> yc.primary
                        cnt > 0 -> yc.primary.copy(alpha = 0.45f)
                        else -> yc.surface3
                    }
                    Box(
                        modifier = Modifier
                            .weight(1f)
                            .fillMaxHeight()
                            .clickable(enabled = cnt > 0 || isSelected) { onSelectHour(hour) },
                        contentAlignment = Alignment.BottomCenter
                    ) {
                        Box(
                            modifier = Modifier
                                .fillMaxWidth()
                                .fillMaxHeight(fraction)
                                .clip(RoundedCornerShape(topStart = 3.dp, topEnd = 3.dp))
                                .background(barColor)
                        )
                    }
                }
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                listOf("00", "06", "12", "18", "23").forEach { label ->
                    Text(label, style = MaterialTheme.typography.labelSmall, color = yc.faint)
                }
            }
        }
    }
}

@Composable
private fun DayTaskGroupCard(
    group: TaskGroup,
    expanded: Boolean,
    onToggleExpand: () -> Unit,
    onOpenTask: () -> Unit,
    onRequestDeleteEvent: (WorkEvent) -> Unit
) {
    val yc = LocalYishanColors.current
    val agentName = group.latestEvent.agent ?: group.task?.agent ?: "未知 Agent"
    val title = group.task?.title?.ifBlank { group.latestEvent.title } ?: group.latestEvent.title.ifBlank { "(无标题)" }
    val project = group.task?.project ?: group.latestEvent.project
    val sameStatus = group.currentStatus == null || group.currentStatus == group.latestStatus

    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(14.dp),
        color = yc.card,
        border = BorderStroke(1.dp, yc.line)
    ) {
        Column(
            modifier = Modifier.padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            // Top byline: Agent + time + status badge(s)
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                AgentMark(name = agentName, size = 22.dp)
                Text(
                    text = agentName,
                    style = MaterialTheme.typography.labelMedium,
                    color = yc.textSecondary,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
                Text(
                    text = CalendarCore.timeShanghai(group.latestEvent.occurredAt),
                    style = MaterialTheme.typography.labelSmall,
                    color = yc.muted
                )
                Spacer(Modifier.weight(1f))
                if (sameStatus) {
                    StatusBadge(status = group.latestStatus)
                } else {
                    StatusBadge(status = group.latestStatus, prefix = "当时 ")
                    StatusBadge(status = group.currentStatus, prefix = "当前 ")
                }
            }

            // Clickable title row -> open full task timeline
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable(onClick = onOpenTask),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = title,
                    style = MaterialTheme.typography.titleMedium,
                    color = yc.textPrimary,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f)
                )
                Icon(
                    imageVector = Icons.AutoMirrored.Rounded.KeyboardArrowRight,
                    contentDescription = "查看任务详情",
                    tint = yc.muted,
                    modifier = Modifier.size(20.dp)
                )
            }

            if (!project.isNullOrBlank()) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    Icon(
                        imageVector = Icons.Rounded.Folder,
                        contentDescription = null,
                        tint = yc.muted,
                        modifier = Modifier.size(13.dp)
                    )
                    Text(
                        text = project,
                        style = MaterialTheme.typography.labelSmall,
                        color = yc.muted
                    )
                }
            }

            if (!expanded) {
                val preview = group.latestEvent.summary.ifBlank { group.latestEvent.outcome.orEmpty() }
                if (preview.isNotBlank()) {
                    Text(
                        text = preview,
                        style = MaterialTheme.typography.bodySmall,
                        color = yc.textSecondary,
                        maxLines = 2,
                        overflow = TextOverflow.Ellipsis
                    )
                }
            }

            // Expand / collapse logs button
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(RoundedCornerShape(8.dp))
                    .background(yc.surface2)
                    .clickable(onClick = onToggleExpand)
                    .padding(horizontal = 10.dp, vertical = 7.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = "当日共 ${group.events.size} 条日志",
                    style = MaterialTheme.typography.labelMedium,
                    color = yc.textSecondary,
                    modifier = Modifier.weight(1f)
                )
                Icon(
                    imageVector = if (expanded) Icons.Rounded.ExpandLess else Icons.Rounded.ExpandMore,
                    contentDescription = if (expanded) "收起" else "展开",
                    tint = yc.muted,
                    modifier = Modifier.size(18.dp)
                )
            }

            if (expanded) {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    for (ev in group.events) {
                        HorizontalDivider(color = yc.line)
                        InlineEventRow(
                            event = ev,
                            taskTitle = title,
                            onRequestDelete = { onRequestDeleteEvent(ev) }
                        )
                    }
                    TextButton(
                        onClick = onOpenTask,
                        modifier = Modifier.align(Alignment.End)
                    ) {
                        Text("查看完整时间线 →", color = yc.primary)
                    }
                }
            }
        }
    }
}

@Composable
private fun InlineEventRow(
    event: WorkEvent,
    taskTitle: String,
    onRequestDelete: () -> Unit
) {
    val yc = LocalYishanColors.current
    Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            Text(
                text = CalendarCore.timeShanghai(event.occurredAt),
                style = MaterialTheme.typography.labelMedium,
                fontWeight = FontWeight.SemiBold,
                color = yc.textPrimary
            )
            EventBadge(eventType = event.eventType, status = event.status)
            if (event.late == true || event.applied == false) {
                TagPill(text = "迟到", accentColor = yc.blocked.fg)
            }
            Spacer(Modifier.weight(1f))
            IconButton(
                onClick = onRequestDelete,
                modifier = Modifier.size(28.dp)
            ) {
                Icon(
                    imageVector = Icons.Rounded.DeleteOutline,
                    contentDescription = "删除日志",
                    tint = yc.muted,
                    modifier = Modifier.size(16.dp)
                )
            }
        }
        if (event.title.isNotBlank() && event.title != taskTitle) {
            Text(
                text = event.title,
                style = MaterialTheme.typography.labelLarge,
                color = yc.textPrimary
            )
        }
        if (event.summary.isNotBlank()) {
            Text(
                text = event.summary,
                style = MaterialTheme.typography.bodySmall,
                color = yc.textSecondary
            )
        }
        if (!event.outcome.isNullOrBlank()) {
            KeyValueNoteBox("成果", event.outcome, yc.completed.fg, yc.completed.bg)
        }
        if (!event.blocker.isNullOrBlank()) {
            KeyValueNoteBox("阻塞原因", event.blocker, yc.blocked.fg, yc.blocked.bg)
        }
        if (!event.nextAction.isNullOrBlank()) {
            KeyValueNoteBox("下一步", event.nextAction, yc.running.fg, yc.running.bg)
        }
        val arts = CalendarCore.parseArtifacts(event.artifacts)
        if (arts.isNotEmpty()) {
            ArtifactChipRow(artifacts = arts)
        }
    }
}
