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
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.KeyboardArrowRight
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.FilterList
import androidx.compose.material.icons.rounded.Folder
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material3.Badge
import androidx.compose.material3.BadgedBox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.yishan.awc.core.CalendarCore
import com.yishan.awc.data.model.CalendarSearchItem
import com.yishan.awc.data.model.TaskStatus
import com.yishan.awc.ui.components.ActiveFilterChipsRow
import com.yishan.awc.ui.components.AgentMark
import com.yishan.awc.ui.components.EmptyStateCard
import com.yishan.awc.ui.components.StatusBadge
import com.yishan.awc.ui.components.TagPill
import com.yishan.awc.ui.theme.LocalYishanColors
import com.yishan.awc.ui.viewmodel.MainUiState

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SearchScreen(
    state: MainUiState,
    onSearchInputChanged: (String) -> Unit,
    onClearSearch: () -> Unit,
    onOpenFilterSheet: () -> Unit,
    onToggleStatusFilter: (TaskStatus) -> Unit,
    onClearAgentFilter: () -> Unit,
    onClearProjectFilter: () -> Unit,
    onLoadMore: () -> Unit,
    onOpenTask: (String) -> Unit
) {
    val yc = LocalYishanColors.current
    val focusManager = LocalFocusManager.current
    val hasFilterBadges = state.filters.status != null || state.filters.agent != null || state.filters.project != null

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
            title = { Text("全局搜索", style = MaterialTheme.typography.titleLarge) },
            actions = {
                IconButton(onClick = onOpenFilterSheet) {
                    BadgedBox(
                        badge = {
                            if (hasFilterBadges) Badge(containerColor = yc.primary)
                        }
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.FilterList,
                            contentDescription = "筛选条件",
                            tint = if (hasFilterBadges) yc.primary else yc.textSecondary
                        )
                    }
                }
            }
        )

        if (state.searchLoading) {
            LinearProgressIndicator(
                modifier = Modifier.fillMaxWidth(),
                color = yc.primary,
                trackColor = yc.primarySoft
            )
        }

        Column(
            modifier = Modifier
                .fillMaxWidth()
                .background(yc.card)
                .padding(horizontal = 14.dp, vertical = 10.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            OutlinedTextField(
                value = state.searchInput,
                onValueChange = onSearchInputChanged,
                placeholder = { Text("搜索标题、摘要、成果、阻塞或下一步…") },
                leadingIcon = { Icon(Icons.Rounded.Search, contentDescription = null) },
                trailingIcon = {
                    if (state.searchInput.isNotEmpty()) {
                        IconButton(onClick = onClearSearch) {
                            Icon(Icons.Rounded.Close, contentDescription = "清空搜索")
                        }
                    }
                },
                singleLine = true,
                keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                keyboardActions = KeyboardActions(onSearch = { focusManager.clearFocus() }),
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(12.dp)
            )
            ActiveFilterChipsRow(
                filters = state.filters,
                onClearStatus = { state.filters.status?.let(onToggleStatusFilter) },
                onClearAgent = onClearAgentFilter,
                onClearProject = onClearProjectFilter
            )
        }

        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(horizontal = 14.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            val q = state.filters.query.trim()
            if (q.isEmpty()) {
                item(key = "hint") {
                    EmptyStateCard(
                        title = "按关键词检索全部历史日志",
                        subtitle = "支持跨日期匹配任务标题、摘要、成果、阻塞原因和下一步，可叠加右上角 Agent / 项目 / 状态筛选。"
                    )
                }
            } else if (!state.searchLoading && state.searchItems.isEmpty()) {
                item(key = "no_results") {
                    EmptyStateCard(
                        title = "未找到包含「$q」的记录",
                        subtitle = "请尝试更换关键词，或放宽筛选条件。",
                        actionLabel = "清空搜索",
                        onAction = onClearSearch
                    )
                }
            } else {
                item(key = "summary_header") {
                    Text(
                        text = "共找到 ${state.searchTotal} 项匹配任务（已显示 ${state.searchItems.size} 项）",
                        style = MaterialTheme.typography.labelMedium,
                        color = yc.muted
                    )
                }
                items(state.searchItems, key = { it.taskId }) { item ->
                    SearchResultCard(item = item, onClick = { onOpenTask(item.taskId) })
                }
                if (state.searchHasMore) {
                    item(key = "load_more") {
                        OutlinedButton(
                            onClick = onLoadMore,
                            enabled = !state.searchLoadingMore,
                            modifier = Modifier.fillMaxWidth(),
                            shape = RoundedCornerShape(10.dp)
                        ) {
                            if (state.searchLoadingMore) {
                                CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp)
                                Spacer(Modifier.width(8.dp))
                                Text("加载中…")
                            } else {
                                Text("加载更多结果")
                            }
                        }
                    }
                }
            }
            item(key = "bottom_space") { Spacer(Modifier.height(12.dp)) }
        }
    }
}

@Composable
private fun SearchResultCard(
    item: CalendarSearchItem,
    onClick: () -> Unit
) {
    val yc = LocalYishanColors.current
    val task = item.task
    val ev = item.latestEvent
    val title = task?.title?.ifBlank { ev.title } ?: ev.title.ifBlank { "(无标题)" }
    val agent = task?.agent ?: ev.agent ?: "未知 Agent"
    val project = task?.project ?: ev.project
    val status = task?.status ?: ev.status

    Surface(
        modifier = Modifier
            .fillMaxWidth()
            .clickable(onClick = onClick),
        shape = RoundedCornerShape(14.dp),
        color = yc.card,
        border = BorderStroke(1.dp, yc.line)
    ) {
        Column(
            modifier = Modifier.padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(7.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                AgentMark(name = agent, size = 22.dp)
                Text(agent, style = MaterialTheme.typography.labelMedium, color = yc.textSecondary)
                Text(
                    text = CalendarCore.dateTimeShanghai(ev.occurredAt),
                    style = MaterialTheme.typography.labelSmall,
                    color = yc.muted
                )
                Spacer(Modifier.weight(1f))
                StatusBadge(status = status)
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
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
                    contentDescription = null,
                    tint = yc.muted,
                    modifier = Modifier.size(20.dp)
                )
            }

            val preview = ev.summary.ifBlank { ev.outcome ?: task?.summary.orEmpty() }
            if (preview.isNotBlank()) {
                Text(
                    text = preview,
                    style = MaterialTheme.typography.bodySmall,
                    color = yc.textSecondary,
                    maxLines = 2,
                    overflow = TextOverflow.Ellipsis
                )
            }

            Row(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                TagPill(text = "命中 ${item.matchedEventCount} 条日志", accentColor = yc.primary)
                if (!project.isNullOrBlank()) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(3.dp)
                    ) {
                        Icon(Icons.Rounded.Folder, contentDescription = null, tint = yc.muted, modifier = Modifier.size(13.dp))
                        Text(project, style = MaterialTheme.typography.labelSmall, color = yc.muted)
                    }
                }
            }
        }
    }
}
