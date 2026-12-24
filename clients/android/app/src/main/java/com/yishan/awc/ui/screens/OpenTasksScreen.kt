package com.yishan.awc.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.KeyboardArrowRight
import androidx.compose.material.icons.rounded.FilterList
import androidx.compose.material.icons.rounded.Folder
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material.icons.rounded.Schedule
import androidx.compose.material3.Badge
import androidx.compose.material3.BadgedBox
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.yishan.awc.core.CalendarCore
import com.yishan.awc.data.model.OpenTaskItem
import com.yishan.awc.data.model.TaskStatus
import com.yishan.awc.ui.components.ActiveFilterChipsRow
import com.yishan.awc.ui.components.AgentMark
import com.yishan.awc.ui.components.EmptyStateCard
import com.yishan.awc.ui.components.KeyValueNoteBox
import com.yishan.awc.ui.components.StatusBadge
import com.yishan.awc.ui.components.TagPill
import com.yishan.awc.ui.theme.LocalYishanColors
import com.yishan.awc.ui.viewmodel.MainUiState

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun OpenTasksScreen(
    state: MainUiState,
    onRefresh: () -> Unit,
    onOpenFilterSheet: () -> Unit,
    onToggleStatusFilter: (TaskStatus) -> Unit,
    onClearAgentFilter: () -> Unit,
    onClearProjectFilter: () -> Unit,
    onClearAllFilters: () -> Unit,
    onOpenTask: (String) -> Unit
) {
    val yc = LocalYishanColors.current
    val itemsList = state.openTasks
    val blockedCount = itemsList.count { it.task.status == "blocked" }
    val runningCount = itemsList.count { it.task.status == "running" }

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
                Column {
                    Text("未结事项", style = MaterialTheme.typography.titleLarge)
                    Text(
                        text = "阻塞 $blockedCount · 进行中 $runningCount",
                        style = MaterialTheme.typography.labelSmall,
                        color = yc.muted
                    )
                }
            },
            actions = {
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
                    Icon(Icons.Rounded.Refresh, contentDescription = "刷新", tint = yc.textSecondary)
                }
            }
        )

        PullToRefreshBox(
            isRefreshing = state.refreshing,
            onRefresh = onRefresh,
            modifier = Modifier.fillMaxSize()
        ) {
            LazyColumn(
                modifier = Modifier.fillMaxSize(),
                contentPadding = PaddingValues(horizontal = 14.dp, vertical = 12.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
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

                if (itemsList.isEmpty()) {
                    item(key = "empty") {
                        EmptyStateCard(
                            title = if (state.filters.hasActiveFilters) "当前筛选下无未结事项" else "所有任务均已收尾",
                            subtitle = "进行中（running）与阻塞（blocked）的任务会在这里集中追踪。",
                            actionLabel = if (state.filters.hasActiveFilters) "清除筛选" else null,
                            onAction = if (state.filters.hasActiveFilters) onClearAllFilters else null
                        )
                    }
                } else {
                    items(itemsList, key = { it.task.taskId }) { item ->
                        OpenTaskCard(item = item, onClick = { onOpenTask(item.task.taskId) })
                    }
                }

                item(key = "bottom_space") { Spacer(Modifier.height(12.dp)) }
            }
        }
    }
}

@Composable
private fun OpenTaskCard(
    item: OpenTaskItem,
    onClick: () -> Unit
) {
    val yc = LocalYishanColors.current
    val task = item.task
    val isBlocked = task.status == "blocked"
    val borderColor = if (isBlocked) yc.blocked.dot.copy(alpha = 0.55f) else yc.line

    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick),
        shape = RoundedCornerShape(14.dp),
        color = yc.card,
        border = BorderStroke(if (isBlocked) 1.3.dp else 1.dp, borderColor)
    ) {
        Column(
            modifier = Modifier.padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                AgentMark(name = task.agent ?: "?", size = 22.dp)
                Text(
                    text = task.agent ?: "未知 Agent",
                    style = MaterialTheme.typography.labelMedium,
                    color = yc.textSecondary
                )
                Spacer(Modifier.weight(1f))
                if (item.crossDay) {
                    TagPill(text = "跨日 · 第${item.elapsedDays}天", accentColor = yc.blocked.fg)
                } else {
                    TagPill(text = "今日开始")
                }
                StatusBadge(status = task.status)
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = task.title.ifBlank { "(无标题)" },
                    style = MaterialTheme.typography.titleMedium,
                    color = yc.textPrimary,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f)
                )
                Icon(
                    imageVector = Icons.AutoMirrored.Rounded.KeyboardArrowRight,
                    contentDescription = null,
                    tint = yc.muted,
                    modifier = Modifier.size(20.dp)
                )
            }

            Row(
                horizontalArrangement = Arrangement.spacedBy(12.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    Icon(
                        imageVector = Icons.Rounded.Schedule,
                        contentDescription = null,
                        tint = yc.muted,
                        modifier = Modifier.size(13.dp)
                    )
                    Text(
                        text = "创建 ${item.createdDay} · 更新 ${CalendarCore.dateTimeShanghai(task.updatedAt ?: task.occurredAt)}",
                        style = MaterialTheme.typography.labelSmall,
                        color = yc.muted
                    )
                }
            }

            if (!task.project.isNullOrBlank()) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    Icon(Icons.Rounded.Folder, contentDescription = null, tint = yc.muted, modifier = Modifier.size(13.dp))
                    Text(task.project, style = MaterialTheme.typography.labelSmall, color = yc.muted)
                }
            }

            if (!task.blocker.isNullOrBlank()) {
                KeyValueNoteBox("阻塞原因", task.blocker, yc.blocked.fg, yc.blocked.bg)
            }
            if (!task.nextAction.isNullOrBlank()) {
                KeyValueNoteBox("下一步", task.nextAction, yc.running.fg, yc.running.bg)
            } else if (task.summary.isNotBlank()) {
                Text(
                    text = task.summary,
                    style = MaterialTheme.typography.bodySmall,
                    color = yc.textSecondary,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis
                )
            }
        }
    }
}
