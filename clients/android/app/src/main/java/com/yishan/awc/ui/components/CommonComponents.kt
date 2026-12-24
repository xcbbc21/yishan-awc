package com.yishan.awc.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Close
import androidx.compose.material.icons.rounded.Link
import androidx.compose.material.icons.rounded.OpenInNew
import androidx.compose.material.icons.rounded.WarningAmber
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalUriHandler
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.yishan.awc.core.CalendarCore
import com.yishan.awc.data.model.CalendarFilterParams
import com.yishan.awc.data.model.CountedOption
import com.yishan.awc.data.model.SafeArtifact
import com.yishan.awc.data.model.TaskStatus
import com.yishan.awc.ui.theme.LocalYishanColors
import com.yishan.awc.ui.theme.agentBrandColor

@Composable
fun AgentMark(
    name: String,
    modifier: Modifier = Modifier,
    size: Dp = 24.dp
) {
    val safeName = name.ifBlank { "?" }
    val brandColor = agentBrandColor(safeName)
    val initial = safeName.take(1).uppercase()
    Box(
        modifier = modifier
            .size(size)
            .clip(RoundedCornerShape(7.dp))
            .background(brandColor.copy(alpha = 0.14f)),
        contentAlignment = Alignment.Center
    ) {
        Text(
            text = initial,
            color = brandColor,
            fontSize = (size.value * 0.52f).sp,
            fontWeight = FontWeight.Bold,
            maxLines = 1
        )
    }
}

@Composable
fun StatusBadge(
    status: String?,
    modifier: Modifier = Modifier,
    prefix: String = ""
) {
    val yc = LocalYishanColors.current
    val palette = yc.statusPalette(status)
    val label = prefix + CalendarCore.statusLabel(status)
    Box(
        modifier = modifier
            .clip(RoundedCornerShape(999.dp))
            .background(palette.bg)
            .padding(horizontal = 8.dp, vertical = 2.dp),
        contentAlignment = Alignment.Center
    ) {
        Text(
            text = label,
            color = palette.fg,
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.SemiBold,
            maxLines = 1
        )
    }
}

@Composable
fun EventBadge(
    eventType: String?,
    status: String?,
    modifier: Modifier = Modifier
) {
    val yc = LocalYishanColors.current
    val palette = yc.statusPalette(status)
    val label = CalendarCore.eventBadgeText(eventType, status)
    Box(
        modifier = modifier
            .clip(RoundedCornerShape(999.dp))
            .background(palette.bg)
            .padding(horizontal = 8.dp, vertical = 2.dp),
        contentAlignment = Alignment.Center
    ) {
        Text(
            text = label,
            color = palette.fg,
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.SemiBold,
            maxLines = 1
        )
    }
}

@Composable
fun TagPill(
    text: String,
    modifier: Modifier = Modifier,
    accentColor: Color? = null
) {
    val yc = LocalYishanColors.current
    val bg = accentColor?.copy(alpha = 0.14f) ?: yc.surface3
    val fg = accentColor ?: yc.textSecondary
    Box(
        modifier = modifier
            .clip(RoundedCornerShape(6.dp))
            .background(bg)
            .padding(horizontal = 7.dp, vertical = 2.dp)
    ) {
        Text(
            text = text,
            color = fg,
            style = MaterialTheme.typography.labelSmall,
            maxLines = 1,
            overflow = TextOverflow.Ellipsis
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ArtifactChipRow(
    artifacts: List<SafeArtifact>,
    modifier: Modifier = Modifier
) {
    if (artifacts.isEmpty()) return
    val yc = LocalYishanColors.current
    val uriHandler = LocalUriHandler.current
    FlowRow(
        modifier = modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp)
    ) {
        for (art in artifacts) {
            val clickableUrl = art.safeUrl
            Surface(
                shape = RoundedCornerShape(8.dp),
                color = if (clickableUrl != null) yc.primarySoft else yc.surface2,
                border = BorderStroke(
                    1.dp,
                    if (clickableUrl != null) yc.primary.copy(alpha = 0.28f) else yc.line
                ),
                modifier = if (clickableUrl != null) {
                    Modifier.clickable {
                        runCatching { uriHandler.openUri(clickableUrl) }
                    }
                } else {
                    Modifier
                }
            ) {
                Row(
                    modifier = Modifier.padding(horizontal = 8.dp, vertical = 4.dp),
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    Icon(
                        imageVector = if (clickableUrl != null) Icons.Rounded.OpenInNew else Icons.Rounded.Link,
                        contentDescription = null,
                        tint = if (clickableUrl != null) yc.primary else yc.muted,
                        modifier = Modifier.size(13.dp)
                    )
                    Text(
                        text = art.label.ifBlank { art.safeUrl ?: "产出" },
                        color = if (clickableUrl != null) yc.primary else yc.textSecondary,
                        style = MaterialTheme.typography.labelSmall,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                }
            }
        }
    }
}

@Composable
fun KeyValueNoteBox(
    label: String,
    value: String,
    accentColor: Color,
    backgroundColor: Color,
    modifier: Modifier = Modifier
) {
    Column(
        modifier = modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(8.dp))
            .background(backgroundColor)
            .padding(horizontal = 10.dp, vertical = 7.dp),
        verticalArrangement = Arrangement.spacedBy(2.dp)
    ) {
        Text(
            text = label,
            color = accentColor,
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.SemiBold
        )
        Text(
            text = value,
            color = LocalYishanColors.current.textPrimary,
            style = MaterialTheme.typography.bodySmall
        )
    }
}

@Composable
fun ErrorBanner(
    message: String,
    onRetry: (() -> Unit)? = null,
    modifier: Modifier = Modifier
) {
    val yc = LocalYishanColors.current
    Surface(
        modifier = modifier.fillMaxWidth(),
        shape = RoundedCornerShape(12.dp),
        color = yc.dangerBg,
        border = BorderStroke(1.dp, yc.danger.copy(alpha = 0.25f))
    ) {
        Row(
            modifier = Modifier.padding(horizontal = 12.dp, vertical = 10.dp),
            verticalAlignment = Alignment.CenterVertically
        ) {
            Icon(
                imageVector = Icons.Rounded.WarningAmber,
                contentDescription = null,
                tint = yc.danger,
                modifier = Modifier.size(18.dp)
            )
            Spacer(Modifier.width(8.dp))
            Text(
                text = message,
                color = yc.danger,
                style = MaterialTheme.typography.bodySmall,
                modifier = Modifier.weight(1f)
            )
            if (onRetry != null) {
                TextButton(onClick = onRetry) {
                    Text("重试", color = yc.danger, fontWeight = FontWeight.SemiBold)
                }
            }
        }
    }
}

@Composable
fun EmptyStateCard(
    title: String,
    subtitle: String = "",
    actionLabel: String? = null,
    onAction: (() -> Unit)? = null,
    modifier: Modifier = Modifier
) {
    val yc = LocalYishanColors.current
    Surface(
        modifier = modifier.fillMaxWidth(),
        shape = RoundedCornerShape(14.dp),
        color = yc.card,
        border = BorderStroke(1.dp, yc.line)
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 20.dp, vertical = 28.dp),
            horizontalAlignment = Alignment.CenterHorizontally,
            verticalArrangement = Arrangement.spacedBy(6.dp)
        ) {
            Text(
                text = title,
                color = yc.textPrimary,
                style = MaterialTheme.typography.titleMedium
            )
            if (subtitle.isNotBlank()) {
                Text(
                    text = subtitle,
                    color = yc.muted,
                    style = MaterialTheme.typography.bodySmall
                )
            }
            if (actionLabel != null && onAction != null) {
                Spacer(Modifier.height(6.dp))
                OutlinedButton(onClick = onAction) {
                    Text(actionLabel)
                }
            }
        }
    }
}

@Composable
fun ConfirmDangerDialog(
    title: String,
    message: String,
    confirmLabel: String = "确认删除",
    onConfirm: () -> Unit,
    onDismiss: () -> Unit
) {
    val yc = LocalYishanColors.current
    AlertDialog(
        onDismissRequest = onDismiss,
        title = { Text(title, fontWeight = FontWeight.SemiBold) },
        text = { Text(message, style = MaterialTheme.typography.bodyMedium) },
        confirmButton = {
            Button(
                onClick = onConfirm,
                colors = ButtonDefaults.buttonColors(containerColor = yc.danger, contentColor = Color.White)
            ) {
                Text(confirmLabel)
            }
        },
        dismissButton = {
            TextButton(onClick = onDismiss) {
                Text("取消")
            }
        }
    )
}

@OptIn(ExperimentalMaterial3Api::class, ExperimentalLayoutApi::class)
@Composable
fun FilterBottomSheet(
    filters: CalendarFilterParams,
    agentOptions: List<CountedOption>,
    projectOptions: List<CountedOption>,
    statusTotals: Map<String, Int>,
    onToggleStatus: (TaskStatus) -> Unit,
    onSelectAgent: (String?) -> Unit,
    onSelectProject: (String?) -> Unit,
    onClearAll: () -> Unit,
    onDismiss: () -> Unit
) {
    val yc = LocalYishanColors.current
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)

    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
        containerColor = yc.card
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 20.dp)
                .padding(bottom = 28.dp),
            verticalArrangement = Arrangement.spacedBy(14.dp)
        ) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = "筛选工作日志",
                    style = MaterialTheme.typography.titleLarge,
                    color = yc.textPrimary,
                    modifier = Modifier.weight(1f)
                )
                if (filters.hasActiveFilters) {
                    TextButton(onClick = onClearAll) {
                        Text("清除全部", color = yc.primary)
                    }
                }
            }

            // Status filter
            Text("任务状态", style = MaterialTheme.typography.titleSmall, color = yc.muted)
            FlowRow(
                horizontalArrangement = Arrangement.spacedBy(8.dp),
                verticalArrangement = Arrangement.spacedBy(6.dp)
            ) {
                for (st in TaskStatus.ALL) {
                    val selected = filters.status == st
                    val count = statusTotals[st.apiValue] ?: 0
                    val palette = yc.statusPalette(st.apiValue)
                    FilterChip(
                        selected = selected,
                        onClick = { onToggleStatus(st) },
                        label = {
                            Row(
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.spacedBy(5.dp)
                            ) {
                                Box(
                                    Modifier
                                        .size(7.dp)
                                        .clip(CircleShape)
                                        .background(palette.dot)
                                )
                                Text("${CalendarCore.statusLabel(st.apiValue)} ($count)")
                            }
                        },
                        colors = FilterChipDefaults.filterChipColors(
                            selectedContainerColor = yc.primarySoft,
                            selectedLabelColor = yc.primary
                        )
                    )
                }
            }

            if (agentOptions.isNotEmpty()) {
                HorizontalDivider(color = yc.line)
                Text("Agent", style = MaterialTheme.typography.titleSmall, color = yc.muted)
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    FilterChip(
                        selected = filters.agent == null,
                        onClick = { onSelectAgent(null) },
                        label = { Text("全部 Agent") },
                        colors = FilterChipDefaults.filterChipColors(
                            selectedContainerColor = yc.primarySoft,
                            selectedLabelColor = yc.primary
                        )
                    )
                    for (opt in agentOptions) {
                        val selected = filters.agent == opt.name
                        FilterChip(
                            selected = selected,
                            onClick = { onSelectAgent(if (selected) null else opt.name) },
                            label = { Text("${opt.name} (${opt.count})") },
                            colors = FilterChipDefaults.filterChipColors(
                                selectedContainerColor = yc.primarySoft,
                                selectedLabelColor = yc.primary
                            )
                        )
                    }
                }
            }

            if (projectOptions.isNotEmpty()) {
                HorizontalDivider(color = yc.line)
                Text("项目", style = MaterialTheme.typography.titleSmall, color = yc.muted)
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    FilterChip(
                        selected = filters.project == null,
                        onClick = { onSelectProject(null) },
                        label = { Text("全部项目") },
                        colors = FilterChipDefaults.filterChipColors(
                            selectedContainerColor = yc.primarySoft,
                            selectedLabelColor = yc.primary
                        )
                    )
                    for (opt in projectOptions) {
                        val selected = filters.project == opt.name
                        FilterChip(
                            selected = selected,
                            onClick = { onSelectProject(if (selected) null else opt.name) },
                            label = { Text("${opt.name} (${opt.count})") },
                            colors = FilterChipDefaults.filterChipColors(
                                selectedContainerColor = yc.primarySoft,
                                selectedLabelColor = yc.primary
                            )
                        )
                    }
                }
            }

            Spacer(Modifier.height(4.dp))
            Button(
                onClick = onDismiss,
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(10.dp)
            ) {
                Text("完成")
            }
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ActiveFilterChipsRow(
    filters: CalendarFilterParams,
    onClearStatus: () -> Unit,
    onClearAgent: () -> Unit,
    onClearProject: () -> Unit,
    modifier: Modifier = Modifier
) {
    val hasBar = filters.status != null || filters.agent != null || filters.project != null
    if (!hasBar) return
    val yc = LocalYishanColors.current
    FlowRow(
        modifier = modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp)
    ) {
        if (filters.agent != null) {
            RemovableChip(label = "Agent: ${filters.agent}", onRemove = onClearAgent, yc = yc)
        }
        if (filters.project != null) {
            RemovableChip(label = "项目: ${filters.project}", onRemove = onClearProject, yc = yc)
        }
        if (filters.status != null) {
            RemovableChip(
                label = "状态: ${CalendarCore.statusLabel(filters.status.apiValue)}",
                onRemove = onClearStatus,
                yc = yc
            )
        }
    }
}

@Composable
private fun RemovableChip(
    label: String,
    onRemove: () -> Unit,
    yc: com.yishan.awc.ui.theme.YishanExtendedColors
) {
    Row(
        modifier = Modifier
            .clip(RoundedCornerShape(999.dp))
            .background(yc.primarySoft)
            .border(1.dp, yc.primary.copy(alpha = 0.25f), RoundedCornerShape(999.dp))
            .clickable(onClick = onRemove)
            .padding(horizontal = 10.dp, vertical = 4.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(4.dp)
    ) {
        Text(
            text = label,
            color = yc.primary,
            style = MaterialTheme.typography.labelSmall,
            fontWeight = FontWeight.SemiBold
        )
        Icon(
            imageVector = Icons.Rounded.Close,
            contentDescription = "移除筛选",
            tint = yc.primary,
            modifier = Modifier.size(13.dp)
        )
    }
}
