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
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.Logout
import androidx.compose.material.icons.rounded.ContentCopy
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.TopAppBar
import androidx.compose.material3.TopAppBarDefaults
import androidx.compose.material3.pulltorefresh.PullToRefreshBox
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.yishan.awc.core.CalendarCore
import com.yishan.awc.data.model.AgentRecord
import com.yishan.awc.data.model.ThemeMode
import com.yishan.awc.ui.components.AgentMark
import com.yishan.awc.ui.components.ConfirmDangerDialog
import com.yishan.awc.ui.components.EmptyStateCard
import com.yishan.awc.ui.components.ErrorBanner
import com.yishan.awc.ui.components.TagPill
import com.yishan.awc.ui.theme.LocalYishanColors
import com.yishan.awc.ui.viewmodel.MainUiState

private enum class AgentFilterTab(val label: String) {
    PENDING("待审批"),
    APPROVED("已批准"),
    INACTIVE("已拒绝/吊销"),
    ALL("全部")
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ManageScreen(
    state: MainUiState,
    onRefreshAgents: () -> Unit,
    onApproveAgent: (String) -> Unit,
    onRejectAgent: (String) -> Unit,
    onRevokeAgent: (String) -> Unit,
    onDeleteAgent: (String) -> Unit,
    onSetThemeMode: (ThemeMode) -> Unit,
    onSetAutoRefresh: (Boolean) -> Unit,
    onSetLatestFirst: (Boolean) -> Unit,
    onLogout: () -> Unit,
    onCopiedNotice: (String) -> Unit
) {
    val yc = LocalYishanColors.current
    var selectedFilter by rememberSaveable { mutableStateOf(AgentFilterTab.ALL) }
    var confirmRevoke by remember { mutableStateOf<AgentRecord?>(null) }
    var confirmDelete by remember { mutableStateOf<AgentRecord?>(null) }
    var confirmLogout by remember { mutableStateOf(false) }

    confirmRevoke?.let { agent ->
        val display = if (agent.instanceLabel.isNotBlank()) "${agent.agentName} (${agent.instanceLabel})" else agent.agentName
        ConfirmDangerDialog(
            title = "吊销 Agent 权限",
            message = "确定吊销「$display」的上报权限吗？吊销后该实例继续上报将返回 403。",
            confirmLabel = "吊销",
            onConfirm = {
                confirmRevoke = null
                onRevokeAgent(agent.agentId)
            },
            onDismiss = { confirmRevoke = null }
        )
    }

    confirmDelete?.let { agent ->
        val display = if (agent.instanceLabel.isNotBlank()) "${agent.agentName} (${agent.instanceLabel})" else agent.agentName
        ConfirmDangerDialog(
            title = "彻底删除 Agent",
            message = "确定删除「$display」的白名单记录吗？该操作不可恢复（不会删除历史日志）。",
            confirmLabel = "彻底删除",
            onConfirm = {
                confirmDelete = null
                onDeleteAgent(agent.agentId)
            },
            onDismiss = { confirmDelete = null }
        )
    }

    if (confirmLogout) {
        ConfirmDangerDialog(
            title = "退出并切换服务器",
            message = "确定退出当前登录状态并返回服务端连接页吗？",
            confirmLabel = "退出登录",
            onConfirm = {
                confirmLogout = false
                onLogout()
            },
            onDismiss = { confirmLogout = false }
        )
    }

    val pendingCount = state.agents.count { it.status == "pending" }
    val approvedCount = state.agents.count { it.status == "approved" }
    val inactiveCount = state.agents.count { it.status == "rejected" || it.status == "revoked" }
    val filteredAgents = when (selectedFilter) {
        AgentFilterTab.PENDING -> state.agents.filter { it.status == "pending" }
        AgentFilterTab.APPROVED -> state.agents.filter { it.status == "approved" }
        AgentFilterTab.INACTIVE -> state.agents.filter { it.status == "rejected" || it.status == "revoked" }
        AgentFilterTab.ALL -> state.agents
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
            title = { Text("管理与设置", style = MaterialTheme.typography.titleLarge) },
            actions = {
                IconButton(onClick = onRefreshAgents) {
                    Icon(Icons.Rounded.Refresh, contentDescription = "刷新 Agent 列表", tint = yc.textSecondary)
                }
            }
        )

        PullToRefreshBox(
            isRefreshing = state.agentsLoading,
            onRefresh = onRefreshAgents,
            modifier = Modifier.fillMaxSize()
        ) {
            LazyColumn(
                modifier = Modifier.fillMaxSize(),
                contentPadding = PaddingValues(horizontal = 14.dp, vertical = 12.dp),
                verticalArrangement = Arrangement.spacedBy(12.dp)
            ) {
                // Connection status card
                item(key = "connection") {
                    ConnectionCard(state = state, onRequestLogout = { confirmLogout = true })
                }

                // Preferences card
                item(key = "preferences") {
                    PreferencesCard(
                        themeMode = state.themeMode,
                        autoRefresh = state.autoRefresh,
                        latestFirst = state.latestFirst,
                        onSetThemeMode = onSetThemeMode,
                        onSetAutoRefresh = onSetAutoRefresh,
                        onSetLatestFirst = onSetLatestFirst
                    )
                }

                // Agent Whitelist Header & Filter Tabs
                item(key = "agent_header") {
                    Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text(
                            text = "Agent 准入白名单",
                            style = MaterialTheme.typography.titleMedium,
                            color = yc.textPrimary
                        )
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .horizontalScroll(rememberScrollState()),
                            horizontalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            val counts = mapOf(
                                AgentFilterTab.PENDING to pendingCount,
                                AgentFilterTab.APPROVED to approvedCount,
                                AgentFilterTab.INACTIVE to inactiveCount,
                                AgentFilterTab.ALL to state.agents.size
                            )
                            for (tab in AgentFilterTab.entries) {
                                FilterChip(
                                    selected = selectedFilter == tab,
                                    onClick = { selectedFilter = tab },
                                    label = { Text("${tab.label} (${counts[tab] ?: 0})") },
                                    colors = FilterChipDefaults.filterChipColors(
                                        selectedContainerColor = yc.primarySoft,
                                        selectedLabelColor = yc.primary
                                    )
                                )
                            }
                        }
                    }
                }

                if (state.agentsError.isNotBlank()) {
                    item(key = "agents_error") {
                        ErrorBanner(message = state.agentsError, onRetry = onRefreshAgents)
                    }
                }

                if (filteredAgents.isEmpty() && !state.agentsLoading) {
                    item(key = "agents_empty") {
                        EmptyStateCard(
                            title = if (selectedFilter == AgentFilterTab.PENDING) {
                                "暂无待审批的 Agent 申请"
                            } else {
                                "暂无符合条件的 Agent 记录"
                            },
                            subtitle = "新 Agent 运行 scripts/onboard.py 提交注册后，会出现在这里等待批准。"
                        )
                    }
                } else {
                    items(filteredAgents, key = { it.agentId }) { agent ->
                        AgentAdminCard(
                            agent = agent,
                            isSuperAdmin = state.isSuperAdmin,
                            busy = state.agentsBusyId == agent.agentId,
                            onApprove = { onApproveAgent(agent.agentId) },
                            onReject = { onRejectAgent(agent.agentId) },
                            onRevoke = { confirmRevoke = agent },
                            onDelete = { confirmDelete = agent },
                            onCopiedId = { onCopiedNotice("已复制 Agent ID") }
                        )
                    }
                }

                item(key = "bottom_space") { Spacer(Modifier.height(14.dp)) }
            }
        }
    }
}

@Composable
private fun ConnectionCard(
    state: MainUiState,
    onRequestLogout: () -> Unit
) {
    val yc = LocalYishanColors.current
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(16.dp),
        color = yc.card,
        border = BorderStroke(1.dp, yc.line)
    ) {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(10.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                Box(
                    modifier = Modifier
                        .size(9.dp)
                        .clip(CircleShape)
                        .background(yc.completed.dot)
                )
                Text(
                    text = "已连接服务端",
                    style = MaterialTheme.typography.titleMedium,
                    color = yc.textPrimary,
                    modifier = Modifier.weight(1f)
                )
                TagPill(
                    text = CalendarCore.roleLabel(state.userRole),
                    accentColor = yc.primary
                )
            }

            Text(
                text = state.serverUrl,
                style = MaterialTheme.typography.bodySmall.copy(fontFamily = FontFamily.Monospace),
                color = yc.textSecondary,
                maxLines = 1,
                overflow = TextOverflow.Ellipsis
            )

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = "账号：${state.userName.ifBlank { "local" }} · ${state.totalTasks} 任务 / ${state.totalEvents} 事件",
                    style = MaterialTheme.typography.labelSmall,
                    color = yc.muted
                )
                state.serverHealth?.version?.takeIf { it.isNotBlank() }?.let { ver ->
                    Text("v$ver", style = MaterialTheme.typography.labelSmall, color = yc.muted)
                }
            }

            HorizontalDivider(color = yc.line)

            OutlinedButton(
                onClick = onRequestLogout,
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(10.dp),
                colors = ButtonDefaults.outlinedButtonColors(contentColor = yc.danger),
                border = BorderStroke(1.dp, yc.danger.copy(alpha = 0.35f))
            ) {
                Icon(Icons.AutoMirrored.Rounded.Logout, contentDescription = null, modifier = Modifier.size(16.dp))
                Spacer(Modifier.width(6.dp))
                Text("切换服务器 / 退出登录")
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun PreferencesCard(
    themeMode: ThemeMode,
    autoRefresh: Boolean,
    latestFirst: Boolean,
    onSetThemeMode: (ThemeMode) -> Unit,
    onSetAutoRefresh: (Boolean) -> Unit,
    onSetLatestFirst: (Boolean) -> Unit
) {
    val yc = LocalYishanColors.current
    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(16.dp),
        color = yc.card,
        border = BorderStroke(1.dp, yc.line)
    ) {
        Column(
            modifier = Modifier.padding(16.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Text("外观与偏好", style = MaterialTheme.typography.titleMedium, color = yc.textPrimary)

            SingleChoiceSegmentedButtonRow(modifier = Modifier.fillMaxWidth()) {
                ThemeMode.entries.forEachIndexed { idx, mode ->
                    SegmentedButton(
                        selected = themeMode == mode,
                        onClick = { onSetThemeMode(mode) },
                        shape = SegmentedButtonDefaults.itemShape(idx, ThemeMode.entries.size),
                        colors = SegmentedButtonDefaults.colors(
                            activeContainerColor = yc.primarySoft,
                            activeContentColor = yc.primary,
                            inactiveContainerColor = yc.surface2,
                            inactiveContentColor = yc.muted
                        )
                    ) {
                        Text(mode.label, style = MaterialTheme.typography.labelSmall, maxLines = 1)
                    }
                }
            }

            HorizontalDivider(color = yc.line)

            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text("自动刷新（每 60 秒）", style = MaterialTheme.typography.bodyMedium, color = yc.textPrimary)
                    Text("结合服务端 ETag 缓存，无变更时几乎零流量", style = MaterialTheme.typography.labelSmall, color = yc.muted)
                }
                Switch(checked = autoRefresh, onCheckedChange = onSetAutoRefresh)
            }

            HorizontalDivider(color = yc.line)

            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text("当日日志按最新时间排序", style = MaterialTheme.typography.bodyMedium, color = yc.textPrimary)
                    Text("关闭时按状态优先（阻塞 / 进行中置顶）", style = MaterialTheme.typography.labelSmall, color = yc.muted)
                }
                Switch(checked = latestFirst, onCheckedChange = onSetLatestFirst)
            }
        }
    }
}

@Composable
private fun AgentAdminCard(
    agent: AgentRecord,
    isSuperAdmin: Boolean,
    busy: Boolean,
    onApprove: () -> Unit,
    onReject: () -> Unit,
    onRevoke: () -> Unit,
    onDelete: () -> Unit,
    onCopiedId: () -> Unit
) {
    val yc = LocalYishanColors.current
    val clipboard = LocalClipboardManager.current
    val statusColor = when (agent.status) {
        "pending" -> yc.blocked
        "approved" -> yc.completed
        "rejected" -> yc.failed
        else -> yc.cancelled
    }

    Surface(
        modifier = Modifier.fillMaxWidth(),
        shape = RoundedCornerShape(14.dp),
        color = yc.card,
        border = BorderStroke(
            width = if (agent.status == "pending") 1.3.dp else 1.dp,
            color = if (agent.status == "pending") yc.blocked.dot.copy(alpha = 0.6f) else yc.line
        )
    ) {
        Column(
            modifier = Modifier.padding(14.dp),
            verticalArrangement = Arrangement.spacedBy(8.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(8.dp)
            ) {
                AgentMark(name = agent.agentName, size = 26.dp)
                Column(modifier = Modifier.weight(1f)) {
                    Row(
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        Text(
                            text = agent.agentName,
                            style = MaterialTheme.typography.titleMedium,
                            color = yc.textPrimary
                        )
                        if (agent.instanceLabel.isNotBlank()) {
                            TagPill(text = agent.instanceLabel)
                        }
                    }
                }
                Box(
                    modifier = Modifier
                        .clip(RoundedCornerShape(999.dp))
                        .background(statusColor.bg)
                        .padding(horizontal = 9.dp, vertical = 3.dp)
                ) {
                    Text(
                        text = CalendarCore.agentStatusLabel(agent.status),
                        color = statusColor.fg,
                        style = MaterialTheme.typography.labelSmall,
                        fontWeight = FontWeight.SemiBold
                    )
                }
            }

            if (agent.note.isNotBlank()) {
                Text("留言：${agent.note}", style = MaterialTheme.typography.bodySmall, color = yc.textSecondary)
            }

            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                Text(
                    text = "申请时间：${CalendarCore.dateTimeShanghai(agent.createdAt)}",
                    style = MaterialTheme.typography.labelSmall,
                    color = yc.muted
                )
                if (!agent.decidedBy.isNullOrBlank()) {
                    val at = agent.decidedAt?.let { "（${CalendarCore.dateTimeShanghai(it)}）" }.orEmpty()
                    Text(
                        text = "处理人：${agent.decidedBy}$at",
                        style = MaterialTheme.typography.labelSmall,
                        color = yc.muted
                    )
                }
                if (!agent.lastSeenAt.isNullOrBlank()) {
                    Text(
                        text = "最近上报：${CalendarCore.dateTimeShanghai(agent.lastSeenAt)}",
                        style = MaterialTheme.typography.labelSmall,
                        color = yc.muted
                    )
                }
            }

            Row(
                modifier = Modifier
                    .clip(RoundedCornerShape(6.dp))
                    .background(yc.surface2)
                    .clickable {
                        clipboard.setText(AnnotatedString(agent.agentId))
                        onCopiedId()
                    }
                    .padding(horizontal = 8.dp, vertical = 4.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(5.dp)
            ) {
                Text(
                    text = "ID: ${agent.agentId}",
                    style = MaterialTheme.typography.labelSmall.copy(fontFamily = FontFamily.Monospace),
                    color = yc.muted,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis,
                    modifier = Modifier.weight(1f, fill = false)
                )
                Icon(Icons.Rounded.ContentCopy, contentDescription = "复制 ID", tint = yc.muted, modifier = Modifier.size(12.dp))
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                when (agent.status) {
                    "pending" -> {
                        Button(
                            onClick = onApprove,
                            enabled = !busy,
                            shape = RoundedCornerShape(9.dp),
                            modifier = Modifier.weight(1f)
                        ) {
                            Text("批准")
                        }
                        OutlinedButton(
                            onClick = onReject,
                            enabled = !busy,
                            shape = RoundedCornerShape(9.dp),
                            colors = ButtonDefaults.outlinedButtonColors(contentColor = yc.danger),
                            border = BorderStroke(1.dp, yc.danger.copy(alpha = 0.4f)),
                            modifier = Modifier.weight(1f)
                        ) {
                            Text("拒绝")
                        }
                    }
                    "approved" -> {
                        OutlinedButton(
                            onClick = onRevoke,
                            enabled = !busy,
                            shape = RoundedCornerShape(9.dp),
                            colors = ButtonDefaults.outlinedButtonColors(contentColor = yc.danger),
                            border = BorderStroke(1.dp, yc.danger.copy(alpha = 0.4f))
                        ) {
                            Text("吊销权限")
                        }
                    }
                }
                Spacer(Modifier.weight(1f))
                if (isSuperAdmin) {
                    TextButton(
                        onClick = onDelete,
                        enabled = !busy,
                        colors = ButtonDefaults.textButtonColors(contentColor = yc.danger)
                    ) {
                        Text("删除")
                    }
                }
            }
        }
    }
}
