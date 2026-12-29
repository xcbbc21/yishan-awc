package com.yishan.awc.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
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
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.KeyboardArrowRight
import androidx.compose.material.icons.rounded.AutoAwesome
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.FilterList
import androidx.compose.material.icons.rounded.Folder
import androidx.compose.material.icons.rounded.KeyboardArrowDown
import androidx.compose.material.icons.rounded.Search
import androidx.compose.material.icons.rounded.Settings
import androidx.compose.material3.Badge
import androidx.compose.material3.BadgedBox
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.yishan.awc.core.CalendarCore
import com.yishan.awc.data.model.CalendarSearchItem
import com.yishan.awc.data.model.SearchMode
import com.yishan.awc.data.model.SemanticSearchItem
import com.yishan.awc.data.model.SemanticSearchResponse
import com.yishan.awc.data.model.TaskStatus
import com.yishan.awc.ui.components.ActiveFilterChipsRow
import com.yishan.awc.ui.components.AgentMark
import com.yishan.awc.ui.components.EmptyStateCard
import com.yishan.awc.ui.components.ErrorBanner
import com.yishan.awc.ui.components.StatusBadge
import com.yishan.awc.ui.components.TagPill
import com.yishan.awc.ui.theme.LocalYishanColors
import com.yishan.awc.ui.viewmodel.MainUiState

private val SEMANTIC_EXAMPLES = listOf(
    "本周有哪些阻塞或未完成的任务？",
    "最近完成了哪些重要成果？",
    "帮我总结近期各 Agent 的工作进展"
)

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun SearchScreen(
    state: MainUiState,
    onSetSearchMode: (SearchMode) -> Unit,
    onSearchInputChanged: (String) -> Unit,
    onClearSearch: () -> Unit,
    onSemanticInputChanged: (String) -> Unit,
    onRunSemanticSearch: (String?) -> Unit,
    onClearSemanticSearch: () -> Unit,
    onSelectSemanticProvider: (String) -> Unit,
    onOpenLlmSettings: () -> Unit,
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
    var modelMenuExpanded by remember { mutableStateOf(false) }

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
                Text(
                    text = if (state.searchMode == SearchMode.SEMANTIC) "AI 语义查询" else "全局搜索",
                    style = MaterialTheme.typography.titleLarge
                )
            },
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

        if (state.searchLoading || state.semanticLoading) {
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
            SingleChoiceSegmentedButtonRow(modifier = Modifier.fillMaxWidth()) {
                SearchMode.entries.forEachIndexed { idx, mode ->
                    SegmentedButton(
                        selected = state.searchMode == mode,
                        onClick = { onSetSearchMode(mode) },
                        shape = SegmentedButtonDefaults.itemShape(idx, SearchMode.entries.size),
                        colors = SegmentedButtonDefaults.colors(
                            activeContainerColor = yc.primarySoft,
                            activeContentColor = yc.primary,
                            inactiveContainerColor = yc.surface2,
                            inactiveContentColor = yc.muted
                        ),
                        icon = {
                            Icon(
                                imageVector = if (mode == SearchMode.SEMANTIC) Icons.Rounded.AutoAwesome else Icons.Rounded.Search,
                                contentDescription = null,
                                modifier = Modifier.size(16.dp)
                            )
                        }
                    ) {
                        Text(mode.label, style = MaterialTheme.typography.labelMedium, maxLines = 1)
                    }
                }
            }

            if (state.searchMode == SearchMode.KEYWORD) {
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
            } else {
                // 模型选择器条
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.SpaceBetween
                ) {
                    val active = state.activeLlmProvider
                    if (active != null) {
                        Box {
                            Surface(
                                shape = RoundedCornerShape(8.dp),
                                color = yc.primarySoft,
                                modifier = Modifier.clickable { modelMenuExpanded = true }
                            ) {
                                Row(
                                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 5.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(4.dp)
                                ) {
                                    Icon(
                                        Icons.Rounded.AutoAwesome,
                                        contentDescription = null,
                                        tint = yc.primary,
                                        modifier = Modifier.size(14.dp)
                                    )
                                    Text(
                                        text = "${active.name} · ${active.model}",
                                        style = MaterialTheme.typography.labelSmall,
                                        color = yc.primary,
                                        fontWeight = FontWeight.Medium,
                                        maxLines = 1,
                                        overflow = TextOverflow.Ellipsis
                                    )
                                    Icon(
                                        Icons.Rounded.KeyboardArrowDown,
                                        contentDescription = "切换模型",
                                        tint = yc.primary,
                                        modifier = Modifier.size(15.dp)
                                    )
                                }
                            }
                            DropdownMenu(
                                expanded = modelMenuExpanded,
                                onDismissRequest = { modelMenuExpanded = false }
                            ) {
                                for (p in state.enabledLlmProviders) {
                                    DropdownMenuItem(
                                        text = {
                                            Text(
                                                "${p.name} · ${p.model}${if (p.isDefault) "（默认）" else ""}",
                                                style = MaterialTheme.typography.bodySmall
                                            )
                                        },
                                        onClick = {
                                            modelMenuExpanded = false
                                            onSelectSemanticProvider(p.id)
                                        }
                                    )
                                }
                            }
                        }
                    } else {
                        Text(
                            text = "尚未配置可用模型厂商",
                            style = MaterialTheme.typography.labelSmall,
                            color = yc.muted
                        )
                    }
                    TextButton(onClick = onOpenLlmSettings) {
                        Icon(Icons.Rounded.Settings, contentDescription = null, modifier = Modifier.size(15.dp))
                        Spacer(Modifier.width(4.dp))
                        Text("管理模型", style = MaterialTheme.typography.labelMedium)
                    }
                }

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp)
                ) {
                    OutlinedTextField(
                        value = state.semanticInput,
                        onValueChange = onSemanticInputChanged,
                        placeholder = { Text("用自然语言提问，例如：上周哪些任务卡住了？") },
                        trailingIcon = {
                            if (state.semanticInput.isNotEmpty() || state.semanticResult != null) {
                                IconButton(onClick = onClearSemanticSearch) {
                                    Icon(Icons.Rounded.Close, contentDescription = "清空查询")
                                }
                            }
                        },
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
                        keyboardActions = KeyboardActions(
                            onSearch = {
                                focusManager.clearFocus()
                                onRunSemanticSearch(null)
                            }
                        ),
                        modifier = Modifier.weight(1f),
                        shape = RoundedCornerShape(12.dp)
                    )
                    Button(
                        onClick = {
                            focusManager.clearFocus()
                            onRunSemanticSearch(null)
                        },
                        enabled = !state.semanticLoading && state.semanticInput.isNotBlank() && state.enabledLlmProviders.isNotEmpty(),
                        shape = RoundedCornerShape(12.dp),
                        contentPadding = PaddingValues(horizontal = 14.dp, vertical = 14.dp)
                    ) {
                        Text(if (state.semanticLoading) "查询中" else "查询")
                    }
                }
            }

            ActiveFilterChipsRow(
                filters = state.filters,
                onClearStatus = { state.filters.status?.let(onToggleStatusFilter) },
                onClearAgent = onClearAgentFilter,
                onClearProject = onClearProjectFilter
            )
        }

        if (state.searchMode == SearchMode.KEYWORD) {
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
        } else {
            LazyColumn(
                modifier = Modifier.fillMaxSize(),
                contentPadding = PaddingValues(horizontal = 14.dp, vertical = 12.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                if (state.enabledLlmProviders.isEmpty() && !state.llmProvidersLoading) {
                    item(key = "no_provider") {
                        EmptyStateCard(
                            title = "尚未配置 LLM 模型厂商",
                            subtitle = "添加 OpenAI 兼容接口、DeepSeek、通义千问、Anthropic、Gemini 或本地 Ollama，即可使用 AI 语义检索与智能总结。",
                            actionLabel = "前往配置模型",
                            onAction = onOpenLlmSettings
                        )
                    }
                } else {
                    if (state.semanticError.isNotBlank()) {
                        item(key = "semantic_error") {
                            ErrorBanner(
                                message = state.semanticError,
                                onRetry = { onRunSemanticSearch(null) }
                            )
                        }
                    }

                    val result = state.semanticResult
                    if (state.semanticLoading && result == null) {
                        item(key = "semantic_loading") {
                            Surface(
                                modifier = Modifier.fillMaxWidth(),
                                shape = RoundedCornerShape(14.dp),
                                color = yc.primarySoft,
                                border = BorderStroke(1.dp, yc.primary.copy(alpha = 0.25f))
                            ) {
                                Row(
                                    modifier = Modifier.padding(16.dp),
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(12.dp)
                                ) {
                                    CircularProgressIndicator(
                                        modifier = Modifier.size(20.dp),
                                        strokeWidth = 2.5.dp,
                                        color = yc.primary
                                    )
                                    Column {
                                        Text(
                                            "正在理解问题并检索相关记录…",
                                            style = MaterialTheme.typography.titleSmall,
                                            color = yc.textPrimary
                                        )
                                        state.activeLlmProvider?.let { p ->
                                            Text(
                                                "当前模型：${p.name}（${p.model}）",
                                                style = MaterialTheme.typography.labelSmall,
                                                color = yc.muted
                                            )
                                        }
                                    }
                                }
                            }
                        }
                    } else if (result != null) {
                        item(key = "semantic_summary") {
                            SemanticSummaryCard(result = result)
                        }
                        if (result.items.isEmpty()) {
                            item(key = "semantic_empty_match") {
                                EmptyStateCard(
                                    title = "未找到高度匹配的任务",
                                    subtitle = "试试换一种问法，或放宽右上角筛选条件。"
                                )
                            }
                        } else {
                            items(result.items, key = { it.taskId }) { item ->
                                SemanticResultCard(item = item, onClick = { onOpenTask(item.taskId) })
                            }
                        }
                    } else {
                        item(key = "semantic_hint") {
                            Surface(
                                modifier = Modifier.fillMaxWidth(),
                                shape = RoundedCornerShape(14.dp),
                                color = yc.card,
                                border = BorderStroke(1.dp, yc.line)
                            ) {
                                Column(
                                    modifier = Modifier.padding(16.dp),
                                    verticalArrangement = Arrangement.spacedBy(10.dp)
                                ) {
                                    Row(
                                        verticalAlignment = Alignment.CenterVertically,
                                        horizontalArrangement = Arrangement.spacedBy(6.dp)
                                    ) {
                                        Icon(
                                            Icons.Rounded.AutoAwesome,
                                            contentDescription = null,
                                            tint = yc.primary,
                                            modifier = Modifier.size(18.dp)
                                        )
                                        Text(
                                            "用自然语言检索历史工作记录",
                                            style = MaterialTheme.typography.titleMedium,
                                            color = yc.textPrimary
                                        )
                                    }
                                    Text(
                                        "点击下方示例直接发起 AI 语义查询：",
                                        style = MaterialTheme.typography.bodySmall,
                                        color = yc.muted
                                    )
                                    for (ex in SEMANTIC_EXAMPLES) {
                                        Surface(
                                            modifier = Modifier
                                                .fillMaxWidth()
                                                .clickable { onRunSemanticSearch(ex) },
                                            shape = RoundedCornerShape(10.dp),
                                            color = yc.surface2,
                                            border = BorderStroke(1.dp, yc.line)
                                        ) {
                                            Text(
                                                text = ex,
                                                style = MaterialTheme.typography.bodySmall,
                                                color = yc.textPrimary,
                                                modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp)
                                            )
                                        }
                                    }
                                }
                            }
                        }
                    }
                }
                item(key = "bottom_space_semantic") { Spacer(Modifier.height(12.dp)) }
            }
        }
    }
}

@Composable
private fun SemanticSummaryCard(result: SemanticSearchResponse) {
    val yc = LocalYishanColors.current
    val latencyLabel = if (result.latencyMs >= 1000) {
        String.format("%.1fs", result.latencyMs / 1000.0)
    } else {
        "${result.latencyMs}ms"
    }
    val f = result.interpretedFilters
    val chips = buildList {
        if (!f.dateFrom.isNullOrBlank() && !f.dateTo.isNullOrBlank()) add("日期 ${f.dateFrom} ~ ${f.dateTo}")
        else if (!f.dateFrom.isNullOrBlank()) add("自 ${f.dateFrom} 起")
        else if (!f.dateTo.isNullOrBlank()) add("截至 ${f.dateTo}")
        if (!f.agent.isNullOrBlank()) add("Agent：${f.agent}")
        if (!f.status.isNullOrBlank()) add("状态：${CalendarCore.statusLabel(f.status)}")
        addAll(f.keywords.take(5))
    }

    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(14.dp),
        color = yc.primarySoft,
        border = BorderStroke(1.dp, yc.primary.copy(alpha = 0.28f))
    ) {
        Column(
            modifier = Modifier.padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(5.dp)
                ) {
                    Icon(
                        Icons.Rounded.AutoAwesome,
                        contentDescription = null,
                        tint = yc.primary,
                        modifier = Modifier.size(16.dp)
                    )
                    Text(
                        "AI 语义总结",
                        style = MaterialTheme.typography.titleSmall,
                        fontWeight = FontWeight.SemiBold,
                        color = yc.primary
                    )
                }
                Text(
                    "${result.providerName} · $latencyLabel",
                    style = MaterialTheme.typography.labelSmall,
                    color = yc.muted
                )
            }

            Text(
                text = result.answer,
                style = MaterialTheme.typography.bodyMedium,
                color = yc.textPrimary
            )

            if (chips.isNotEmpty()) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    for (chip in chips) {
                        TagPill(text = chip, accentColor = yc.primary)
                    }
                }
            }

            Text(
                text = "匹配 ${result.total} 项任务 · ${result.model}",
                style = MaterialTheme.typography.labelSmall,
                color = yc.muted
            )
        }
    }
}

@Composable
private fun SemanticResultCard(
    item: SemanticSearchItem,
    onClick: () -> Unit
) {
    val yc = LocalYishanColors.current
    val task = item.task
    val ev = item.latestEvent
    val title = task?.title?.ifBlank { ev.title } ?: ev.title.ifBlank { "(无标题)" }
    val agent = task?.agent ?: ev.agent ?: "未知 Agent"
    val project = task?.project ?: ev.project
    val status = task?.status ?: ev.status
    val scoreColor = when {
        item.score >= 80 -> yc.completed
        item.score >= 55 -> yc.running
        else -> yc.cancelled
    }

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
                Box(
                    modifier = Modifier
                        .clip(RoundedCornerShape(999.dp))
                        .background(scoreColor.bg)
                        .padding(horizontal = 8.dp, vertical = 2.dp)
                ) {
                    Text(
                        text = "${item.score}% 相关",
                        color = scoreColor.fg,
                        style = MaterialTheme.typography.labelSmall,
                        fontWeight = FontWeight.SemiBold
                    )
                }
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

            if (item.reason.isNotBlank()) {
                Surface(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(8.dp),
                    color = yc.primarySoft
                ) {
                    Text(
                        text = item.reason,
                        style = MaterialTheme.typography.bodySmall,
                        color = yc.textSecondary,
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
                    )
                }
            }

            Row(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                StatusBadge(status = status)
                TagPill(text = "共 ${item.matchedEventCount} 条日志", accentColor = yc.primary)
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
