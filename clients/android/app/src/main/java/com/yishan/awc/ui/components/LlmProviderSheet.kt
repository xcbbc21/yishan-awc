package com.yishan.awc.ui.components

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.Visibility
import androidx.compose.material.icons.rounded.VisibilityOff
import androidx.compose.material3.Button
import androidx.compose.material3.Checkbox
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.SegmentedButton
import androidx.compose.material3.SegmentedButtonDefaults
import androidx.compose.material3.SingleChoiceSegmentedButtonRow
import androidx.compose.material3.Surface
import androidx.compose.material3.Switch
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import com.yishan.awc.data.model.LlmProtocol
import com.yishan.awc.data.model.LlmProviderItem
import com.yishan.awc.data.model.LlmProviderPreset
import com.yishan.awc.data.model.LlmProviderTestRequest
import com.yishan.awc.data.model.LlmProviderTestResponse
import com.yishan.awc.ui.theme.LocalYishanColors

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun LlmProviderSheet(
    editing: LlmProviderItem?,
    hasNoProviders: Boolean,
    saving: Boolean,
    testing: Boolean,
    formError: String,
    testResult: LlmProviderTestResponse?,
    onTest: (LlmProviderTestRequest) -> Unit,
    onSave: (
        editingId: String?,
        name: String,
        protocol: String,
        baseUrl: String,
        model: String,
        apiKey: String?,
        timeoutSeconds: Int,
        isDefault: Boolean,
        enabled: Boolean
    ) -> Unit,
    onDismiss: () -> Unit
) {
    val yc = LocalYishanColors.current
    val sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)

    var name by remember(editing?.id) { mutableStateOf(editing?.name.orEmpty()) }
    var protocol by remember(editing?.id) {
        mutableStateOf(LlmProtocol.fromApi(editing?.protocol))
    }
    var baseUrl by remember(editing?.id) { mutableStateOf(editing?.baseUrl.orEmpty()) }
    var model by remember(editing?.id) { mutableStateOf(editing?.model.orEmpty()) }
    var apiKey by remember(editing?.id) { mutableStateOf("") }
    var clearKey by remember(editing?.id) { mutableStateOf(false) }
    var showKey by remember(editing?.id) { mutableStateOf(false) }
    var timeoutText by remember(editing?.id) { mutableStateOf((editing?.timeoutSeconds ?: 35).toString()) }
    var isDefault by remember(editing?.id) { mutableStateOf(editing?.isDefault ?: hasNoProviders) }
    var enabled by remember(editing?.id) { mutableStateOf(editing?.enabled ?: true) }
    var localValidation by remember(editing?.id) { mutableStateOf("") }

    ModalBottomSheet(
        onDismissRequest = onDismiss,
        sheetState = sheetState,
        containerColor = yc.card
    ) {
        Column(
            modifier = Modifier
                .fillMaxWidth()
                .imePadding()
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 18.dp, vertical = 6.dp),
            verticalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            Text(
                text = if (editing == null) "添加自定义模型厂商" else "编辑模型厂商",
                style = MaterialTheme.typography.titleLarge,
                color = yc.textPrimary
            )

            // 快捷预设
            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text("主流厂商快捷预设", style = MaterialTheme.typography.labelMedium, color = yc.muted)
                Row(
                    modifier = Modifier
                        .fillMaxWidth()
                        .horizontalScroll(rememberScrollState()),
                    horizontalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    for (preset in LlmProviderPreset.CATALOG) {
                        FilterChip(
                            selected = baseUrl.isNotBlank() && baseUrl.trimEnd('/') == preset.baseUrl.trimEnd('/'),
                            onClick = {
                                if (editing == null || name.isBlank()) name = preset.name
                                protocol = preset.protocol
                                baseUrl = preset.baseUrl
                                model = preset.model
                                if (!preset.requiresKey && editing == null) apiKey = ""
                                localValidation = ""
                            },
                            label = { Text(preset.label, style = MaterialTheme.typography.labelSmall) },
                            colors = FilterChipDefaults.filterChipColors(
                                selectedContainerColor = yc.primarySoft,
                                selectedLabelColor = yc.primary
                            )
                        )
                    }
                }
            }

            // 协议选择
            SingleChoiceSegmentedButtonRow(modifier = Modifier.fillMaxWidth()) {
                LlmProtocol.entries.forEachIndexed { idx, p ->
                    SegmentedButton(
                        selected = protocol == p,
                        onClick = { protocol = p },
                        shape = SegmentedButtonDefaults.itemShape(idx, LlmProtocol.entries.size),
                        colors = SegmentedButtonDefaults.colors(
                            activeContainerColor = yc.primarySoft,
                            activeContentColor = yc.primary,
                            inactiveContainerColor = yc.surface2,
                            inactiveContentColor = yc.muted
                        )
                    ) {
                        Text(p.label, style = MaterialTheme.typography.labelSmall, maxLines = 1)
                    }
                }
            }

            OutlinedTextField(
                value = name,
                onValueChange = { name = it; localValidation = "" },
                label = { Text("配置名称") },
                placeholder = { Text("例如：DeepSeek 主力") },
                singleLine = true,
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(10.dp)
            )

            OutlinedTextField(
                value = baseUrl,
                onValueChange = { baseUrl = it; localValidation = "" },
                label = { Text("Base URL") },
                placeholder = { Text("https://api.deepseek.com/v1") },
                singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Uri),
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(10.dp)
            )

            OutlinedTextField(
                value = model,
                onValueChange = { model = it; localValidation = "" },
                label = { Text("模型名称 (Model)") },
                placeholder = { Text("deepseek-chat / qwen-plus") },
                singleLine = true,
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(10.dp)
            )

            OutlinedTextField(
                value = apiKey,
                onValueChange = { apiKey = it },
                enabled = !clearKey,
                label = { Text("API Key（本地免密模型可留空）") },
                placeholder = {
                    Text(if (editing?.hasApiKey == true) "留空则保留现有密钥" else "sk-...")
                },
                singleLine = true,
                visualTransformation = if (showKey) VisualTransformation.None else PasswordVisualTransformation(),
                trailingIcon = {
                    IconButton(onClick = { showKey = !showKey }) {
                        Icon(
                            imageVector = if (showKey) Icons.Rounded.VisibilityOff else Icons.Rounded.Visibility,
                            contentDescription = if (showKey) "隐藏密钥" else "显示密钥"
                        )
                    }
                },
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(10.dp)
            )

            if (editing?.hasApiKey == true) {
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    Checkbox(
                        checked = clearKey,
                        onCheckedChange = {
                            clearKey = it
                            if (it) apiKey = ""
                        }
                    )
                    Text("清空已保存的 API Key（${editing.apiKeyMasked}）", style = MaterialTheme.typography.bodySmall, color = yc.textSecondary)
                }
            }

            OutlinedTextField(
                value = timeoutText,
                onValueChange = { timeoutText = it.filter { ch -> ch.isDigit() }.take(3) },
                label = { Text("请求超时（秒，5-180）") },
                singleLine = true,
                keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                modifier = Modifier.fillMaxWidth(),
                shape = RoundedCornerShape(10.dp)
            )

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text("设为默认模型", style = MaterialTheme.typography.bodyMedium, color = yc.textPrimary)
                Switch(checked = isDefault, onCheckedChange = { isDefault = it })
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text("启用此配置", style = MaterialTheme.typography.bodyMedium, color = yc.textPrimary)
                Switch(checked = enabled, onCheckedChange = { enabled = it })
            }

            val errText = localValidation.ifBlank { formError }
            if (errText.isNotBlank()) {
                Surface(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(10.dp),
                    color = yc.failed.bg,
                    border = BorderStroke(1.dp, yc.failed.dot.copy(alpha = 0.4f))
                ) {
                    Text(
                        text = errText,
                        color = yc.failed.fg,
                        style = MaterialTheme.typography.bodySmall,
                        modifier = Modifier.padding(10.dp)
                    )
                }
            }

            testResult?.let { res ->
                val bg = if (res.ok) yc.completed.bg else yc.failed.bg
                val fg = if (res.ok) yc.completed.fg else yc.failed.fg
                val border = if (res.ok) yc.completed.dot else yc.failed.dot
                Surface(
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(10.dp),
                    color = bg,
                    border = BorderStroke(1.dp, border.copy(alpha = 0.4f))
                ) {
                    Text(
                        text = if (res.ok) {
                            "连通成功 · ${res.model} · ${res.latencyMs}ms（回复：${res.replyPreview}）"
                        } else {
                            "连通失败：${res.error ?: "未知错误"}"
                        },
                        color = fg,
                        style = MaterialTheme.typography.bodySmall,
                        fontWeight = FontWeight.Medium,
                        modifier = Modifier.padding(10.dp)
                    )
                }
            }

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                OutlinedButton(
                    onClick = {
                        if (baseUrl.isBlank() || model.isBlank()) {
                            localValidation = "请先填写 Base URL 和模型名称再测试"
                            return@OutlinedButton
                        }
                        localValidation = ""
                        val keyPayload = when {
                            clearKey -> ""
                            apiKey.isNotBlank() -> apiKey.trim()
                            editing != null -> null
                            else -> ""
                        }
                        onTest(
                            LlmProviderTestRequest(
                                providerId = editing?.id,
                                protocol = protocol.apiValue,
                                baseUrl = baseUrl.trim(),
                                model = model.trim(),
                                apiKey = keyPayload,
                                timeoutSeconds = (timeoutText.toIntOrNull() ?: 35).coerceIn(5, 180)
                            )
                        )
                    },
                    enabled = !testing && !saving,
                    shape = RoundedCornerShape(10.dp),
                    modifier = Modifier.weight(1f)
                ) {
                    if (testing) {
                        CircularProgressIndicator(modifier = Modifier.size(16.dp), strokeWidth = 2.dp)
                        Spacer(Modifier.width(6.dp))
                    }
                    Text(if (testing) "测试中…" else "测试连通性")
                }

                Button(
                    onClick = {
                        if (name.isBlank() || baseUrl.isBlank() || model.isBlank()) {
                            localValidation = "请填写配置名称、Base URL 和模型名称"
                            return@Button
                        }
                        localValidation = ""
                        val keyPayload = when {
                            clearKey -> ""
                            apiKey.isNotBlank() -> apiKey.trim()
                            editing != null -> null
                            else -> ""
                        }
                        onSave(
                            editing?.id,
                            name.trim(),
                            protocol.apiValue,
                            baseUrl.trim(),
                            model.trim(),
                            keyPayload,
                            (timeoutText.toIntOrNull() ?: 35).coerceIn(5, 180),
                            isDefault,
                            enabled
                        )
                    },
                    enabled = !saving && !testing,
                    shape = RoundedCornerShape(10.dp),
                    modifier = Modifier.weight(1f)
                ) {
                    if (saving) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(16.dp),
                            strokeWidth = 2.dp,
                            color = yc.card
                        )
                        Spacer(Modifier.width(6.dp))
                    }
                    Text(if (saving) "保存中…" else "保存配置")
                }
            }

            Spacer(Modifier.height(18.dp))
        }
    }
}
