package com.yishan.awc.ui.screens

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.rounded.ArrowBack
import androidx.compose.material.icons.rounded.Checklist
import androidx.compose.material.icons.rounded.ContentCopy
import androidx.compose.material.icons.rounded.DeleteOutline
import androidx.compose.material.icons.rounded.ExpandLess
import androidx.compose.material.icons.rounded.ExpandMore
import androidx.compose.material.icons.rounded.Folder
import androidx.compose.material.icons.rounded.Refresh
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Checkbox
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalClipboardManager
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.yishan.awc.core.CalendarCore
import com.yishan.awc.data.model.TaskItem
import com.yishan.awc.data.model.WorkEvent
import com.yishan.awc.ui.components.AgentMark
import com.yishan.awc.ui.components.ArtifactChipRow
import com.yishan.awc.ui.components.ConfirmDangerDialog
import com.yishan.awc.ui.components.EmptyStateCard
import com.yishan.awc.ui.components.EventBadge
import com.yishan.awc.ui.components.KeyValueNoteBox
import com.yishan.awc.ui.components.StatusBadge
import com.yishan.awc.ui.components.TagPill
import com.yishan.awc.ui.theme.LocalYishanColors
import com.yishan.awc.ui.viewmodel.MainUiState

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun TaskDetailScreen(
    state: MainUiState,
    onBack: () -> Unit,
    onRefresh: () -> Unit,
    onDeleteEvent: (String) -> Unit,
    onBatchDeleteEvents: (List<String>) -> Unit,
    onDeleteTask: (String) -> Unit,
    onCopiedNotice: (String) -> Unit
) {
    val yc = LocalYishanColors.current
    val taskId = state.selectedTaskId ?: return
    val task = state.selectedTaskDetail
    val events = remember(task, state.dayEvents, taskId) {
        val raw = task?.events ?: state.dayEvents.filter { it.taskId == taskId }
        CalendarCore.sortEventsAsc(raw)
    }

    var batchMode by remember(taskId) { mutableStateOf(false) }
    var selectedIds by remember(taskId) { mutableStateOf(setOf<String>()) }
    var metaExpanded by remember(taskId) { mutableStateOf(false) }
    var confirmDeleteTask by remember { mutableStateOf(false) }
    var confirmDeleteEvent by remember { mutableStateOf<WorkEvent?>(null) }
    var confirmBatchDelete by remember { mutableStateOf(false) }

    BackHandler(onBack = onBack)

    if (confirmDeleteTask) {
        ConfirmDangerDialog(
            title = "删除整个任务",
            message = "确定删除任务「${task?.title.orEmpty().ifBlank { taskId }}」及其全部 ${events.size} 条日志吗？此操作不可恢复。",
            confirmLabel = "删除任务",
            onConfirm = {
                confirmDeleteTask = false
                onDeleteTask(taskId)
            },
            onDismiss = { confirmDeleteTask = false }
        )
    }

    confirmDeleteEvent?.let { ev ->
        val isLast = events.size <= 1
        ConfirmDangerDialog(
            title = "删除单条日志",
            message = if (isLast) {
                "这是该任务的最后一条日志，删除后任务也将一并移除，确定继续吗？"
            } else {
                "确定删除 ${CalendarCore.dateTimeShanghai(ev.occurredAt)} 的日志吗？服务端将自动重算任务快照。"
            },
            onConfirm = {
                confirmDeleteEvent = null
                onDeleteEvent(ev.eventId)
            },
            onDismiss = { confirmDeleteEvent = null }
        )
    }

    if (confirmBatchDelete) {
        ConfirmDangerDialog(
            title = "批量删除日志",
            message = "确定删除选中的 ${selectedIds.size} 条日志吗？如果删空全部日志，任务将一并移除。",
            confirmLabel = "删除 ${selectedIds.size} 条",
            onConfirm = {
                val ids = selectedIds.toList()
                confirmBatchDelete = false
                batchMode = false
                selectedIds = emptySet()
                onBatchDeleteEvents(ids)
            },
            onDismiss = { confirmBatchDelete = false }
        )
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(yc.canvas)
            .navigationBarsPadding()
    ) {
        TopAppBar(
            colors = TopAppBarDefaults.topAppBarColors(
                containerColor = yc.card,
                titleContentColor = yc.textPrimary
            ),
            navigationIcon = {
                IconButton(onClick = onBack) {
                    Icon(Icons.AutoMirrored.Rounded.ArrowBack, contentDescription = "返回")
                }
            },
            title = {
                Text(
                    text = "任务时间线",
                    style = MaterialTheme.typography.titleLarge,
                    maxLines = 1
                )
            },
            actions = {
                if (events.isNotEmpty()) {
                    IconButton(
                        onClick = {
                            batchMode = !batchMode
                            if (!batchMode) selectedIds = emptySet()
                        }
                    ) {
                        Icon(
                            imageVector = Icons.Rounded.Checklist,
                            contentDescription = "批量管理",
                            tint = if (batchMode) yc.primary else yc.textSecondary
                        )
                    }
                }
                IconButton(onClick = onRefresh) {
                    Icon(Icons.Rounded.Refresh, contentDescription = "刷新", tint = yc.textSecondary)
                }
                IconButton(
                    onClick = { confirmDeleteTask = true },
                    enabled = !state.detailBusy
                ) {
                    Icon(Icons.Rounded.DeleteOutline, contentDescription = "删除任务", tint = yc.danger)
                }
            }
        )

        if (state.selectedTaskLoading || state.detailBusy) {
            LinearProgressIndicator(
                modifier = Modifier.fillMaxWidth(),
                color = yc.primary,
                trackColor = yc.primarySoft
            )
        }

        if (batchMode && events.isNotEmpty()) {
            val allSelected = selectedIds.size == events.size
            Surface(
                modifier = Modifier.fillMaxWidth(),
                color = yc.primarySoft,
                border = BorderStroke(1.dp, yc.primary.copy(alpha = 0.2f))
            ) {
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(horizontal = 14.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    TextButton(
                        onClick = {
                            selectedIds = if (allSelected) emptySet() else events.map { it.eventId }.toSet()
                        }
                    ) {
                        Text(if (allSelected) "取消全选" else "全选 (${events.size})", color = yc.primary)
                    }
                    Spacer(Modifier.weight(1f))
                    Button(
                        onClick = { confirmBatchDelete = true },
                        enabled = selectedIds.isNotEmpty() && !state.detailBusy,
                        colors = ButtonDefaults.buttonColors(containerColor = yc.danger, contentColor = Color.White),
                        shape = RoundedCornerShape(9.dp)
                    ) {
                        Text("删除已选 (${selectedIds.size})")
                    }
                }
            }
        }

        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            contentPadding = PaddingValues(horizontal = 14.dp, vertical = 12.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            if (task == null && events.isEmpty() && !state.selectedTaskLoading) {
                item(key = "not_found") {
                    EmptyStateCard(
                        title = "任务不存在或已被移除",
                        actionLabel = "返回",
                        onAction = onBack
                    )
                }
            } else {
                item(key = "snapshot") {
                    TaskSnapshotCard(
                        taskId = taskId,
                        task = task,
                        fallbackLatest = events.lastOrNull(),
                        metaExpanded = metaExpanded,
                        onToggleMeta = { metaExpanded = !metaExpanded },
                        onCopiedTaskId = { onCopiedNotice("已复制任务 ID") }
                    )
                }

                item(key = "timeline_header") {
                    Text(
                        text = "事件时间线 · ${events.size} 条（Asia/Shanghai）",
                        style = MaterialTheme.typography.titleSmall,
                        color = yc.muted,
                        modifier = Modifier.padding(top = 4.dp)
                    )
                }

                itemsIndexed(events, key = { _, ev -> ev.eventId }) { index, ev ->
                    TimelineEventCard(
                        event = ev,
                        taskTitle = task?.title.orEmpty(),
                        isLast = index == events.lastIndex,
                        batchMode = batchMode,
                        checked = ev.eventId in selectedIds,
                        onCheckedChange = { checked ->
                            selectedIds = if (checked) selectedIds + ev.eventId else selectedIds - ev.eventId
                        },
                        onRequestDelete = { confirmDeleteEvent = ev }
                    )
                }

                item(key = "bottom_space") { Spacer(Modifier.height(16.dp)) }
            }
        }
    }
}

@Composable
private fun TaskSnapshotCard(
    taskId: String,
    task: TaskItem?,
    fallbackLatest: WorkEvent?,
    metaExpanded: Boolean,
    onToggleMeta: () -> Unit,
    onCopiedTaskId: () -> Unit
) {
    val yc = LocalYishanColors.current
    val clipboard = LocalClipboardManager.current

    val agent = task?.agent ?: fallbackLatest?.agent ?: "未知 Agent"
    val status = task?.status ?: fallbackLatest?.status
    val title = task?.title?.ifBlank { fallbackLatest?.title.orEmpty() }
        ?: fallbackLatest?.title?.ifBlank { "(无标题)" } ?: "(无标题)"
    val project = task?.project ?: fallbackLatest?.project
    val summary = task?.summary?.ifBlank { fallbackLatest?.summary.orEmpty() } ?: fallbackLatest?.summary.orEmpty()
    val outcome = task?.outcome ?: fallbackLatest?.outcome
    val blocker = task?.blocker ?: fallbackLatest?.blocker
    val nextAction = task?.nextAction ?: fallbackLatest?.nextAction
    val artifacts = CalendarCore.parseArtifacts(task?.artifacts ?: fallbackLatest?.artifacts.orEmpty())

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
                AgentMark(name = agent, size = 26.dp)
                Text(agent, style = MaterialTheme.typography.titleSmall, color = yc.textSecondary)
                Spacer(Modifier.weight(1f))
                StatusBadge(status = status)
            }

            Text(
                text = title,
                style = MaterialTheme.typography.titleLarge,
                color = yc.textPrimary
            )

            if (!project.isNullOrBlank()) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(5.dp)
                ) {
                    Icon(Icons.Rounded.Folder, contentDescription = null, tint = yc.muted, modifier = Modifier.size(14.dp))
                    Text(project, style = MaterialTheme.typography.labelMedium, color = yc.muted)
                }
            }

            if (summary.isNotBlank()) {
                Text(summary, style = MaterialTheme.typography.bodyMedium, color = yc.textSecondary)
            }
            if (!outcome.isNullOrBlank()) {
                KeyValueNoteBox("最新成果", outcome, yc.completed.fg, yc.completed.bg)
            }
            if (!blocker.isNullOrBlank()) {
                KeyValueNoteBox("阻塞原因", blocker, yc.blocked.fg, yc.blocked.bg)
            }
            if (!nextAction.isNullOrBlank()) {
                KeyValueNoteBox("下一步", nextAction, yc.running.fg, yc.running.bg)
            }
            if (artifacts.isNotEmpty()) {
                ArtifactChipRow(artifacts = artifacts)
            }

            HorizontalDivider(color = yc.line)

            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable(onClick = onToggleMeta),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = "任务编号与时间信息",
                    style = MaterialTheme.typography.labelMedium,
                    color = yc.muted,
                    modifier = Modifier.weight(1f)
                )
                Icon(
                    imageVector = if (metaExpanded) Icons.Rounded.ExpandLess else Icons.Rounded.ExpandMore,
                    contentDescription = null,
                    tint = yc.muted,
                    modifier = Modifier.size(18.dp)
                )
            }

            if (metaExpanded) {
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    Row(
                        modifier = Modifier
                            .clip(RoundedCornerShape(6.dp))
                            .background(yc.surface2)
                            .clickable {
                                clipboard.setText(AnnotatedString(taskId))
                                onCopiedTaskId()
                            }
                            .padding(horizontal = 8.dp, vertical = 5.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.spacedBy(6.dp)
                    ) {
                        Text(
                            text = taskId,
                            style = MaterialTheme.typography.labelSmall.copy(fontFamily = FontFamily.Monospace),
                            color = yc.textSecondary,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis,
                            modifier = Modifier.weight(1f)
                        )
                        Icon(Icons.Rounded.ContentCopy, contentDescription = "复制任务 ID", tint = yc.muted, modifier = Modifier.size(13.dp))
                    }
                    MetaTimeRow("创建时间", task?.createdAt?.let(CalendarCore::dateTimeShanghai) ?: "—")
                    MetaTimeRow("更新时间", task?.updatedAt?.let(CalendarCore::dateTimeShanghai) ?: "—")
                    MetaTimeRow("结束时间", task?.finishedAt?.let(CalendarCore::dateTimeShanghai) ?: "—")
                    MetaTimeRow(
                        "最新事件",
                        (task?.occurredAt ?: fallbackLatest?.occurredAt)?.let(CalendarCore::dateTimeShanghai) ?: "—"
                    )
                }
            }
        }
    }
}

@Composable
private fun MetaTimeRow(label: String, value: String) {
    val yc = LocalYishanColors.current
    Row(modifier = Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(label, style = MaterialTheme.typography.labelSmall, color = yc.muted)
        Text(value, style = MaterialTheme.typography.labelSmall, color = yc.textSecondary)
    }
}

@Composable
private fun TimelineEventCard(
    event: WorkEvent,
    taskTitle: String,
    isLast: Boolean,
    batchMode: Boolean,
    checked: Boolean,
    onCheckedChange: (Boolean) -> Unit,
    onRequestDelete: () -> Unit
) {
    val yc = LocalYishanColors.current
    val palette = yc.statusPalette(event.status)
    val isLate = event.late == true || event.applied == false

    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(10.dp)
    ) {
        // Vertical dot & connector indicator
        Column(
            horizontalAlignment = Alignment.CenterHorizontally,
            modifier = Modifier.padding(top = 14.dp)
        ) {
            Box(
                modifier = Modifier
                    .size(11.dp)
                    .clip(CircleShape)
                    .background(palette.dot)
            )
            if (!isLast) {
                Box(
                    modifier = Modifier
                        .padding(top = 4.dp)
                        .width(2.dp)
                        .height(52.dp)
                        .background(yc.lineStrong)
                )
            }
        }

        Surface(
            modifier = Modifier
                .weight(1f)
                .then(
                    if (batchMode) Modifier.clickable { onCheckedChange(!checked) } else Modifier
                ),
            shape = RoundedCornerShape(14.dp),
            color = yc.card,
            border = BorderStroke(
                width = if (checked) 1.5.dp else 1.dp,
                color = if (checked) yc.primary else yc.line
            )
        ) {
            Column(
                modifier = Modifier.padding(13.dp),
                verticalArrangement = Arrangement.spacedBy(7.dp)
            ) {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    if (batchMode) {
                        Checkbox(
                            checked = checked,
                            onCheckedChange = onCheckedChange,
                            modifier = Modifier.size(22.dp)
                        )
                    }
                    Text(
                        text = CalendarCore.dateTimeShanghai(event.occurredAt),
                        style = MaterialTheme.typography.labelMedium,
                        fontWeight = FontWeight.SemiBold,
                        color = yc.textPrimary
                    )
                    EventBadge(eventType = event.eventType, status = event.status)
                    Spacer(Modifier.weight(1f))
                    if (!batchMode) {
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
                }

                if (isLate) {
                    TagPill(text = "迟到未覆盖快照", accentColor = yc.blocked.fg)
                }

                if (event.title.isNotBlank() && event.title != taskTitle) {
                    Text(
                        text = event.title,
                        style = MaterialTheme.typography.titleSmall,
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

                if (!event.receivedAt.isNullOrBlank()) {
                    Text(
                        text = "服务端接收：${CalendarCore.dateTimeShanghai(event.receivedAt)}",
                        style = MaterialTheme.typography.labelSmall,
                        color = yc.faint
                    )
                }
            }
        }
    }
}
