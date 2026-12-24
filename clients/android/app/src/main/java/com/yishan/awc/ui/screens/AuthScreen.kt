package com.yishan.awc.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.rounded.CheckCircle
import androidx.compose.material.icons.rounded.Dns
import androidx.compose.material.icons.rounded.Visibility
import androidx.compose.material.icons.rounded.VisibilityOff
import androidx.compose.material3.Button
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.text.input.VisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.yishan.awc.ui.components.ErrorBanner
import com.yishan.awc.ui.theme.LocalYishanColors
import com.yishan.awc.ui.viewmodel.MainUiState

@Composable
fun AuthScreen(
    state: MainUiState,
    onProbeServer: (String) -> Unit,
    onSubmitLogin: (serverUrl: String, username: String, password: String) -> Unit
) {
    val yc = LocalYishanColors.current
    var serverUrl by rememberSaveable(state.serverUrl) { mutableStateOf(state.serverUrl) }
    var username by rememberSaveable(state.userName) {
        mutableStateOf(state.userName.ifBlank { "admin" })
    }
    var password by rememberSaveable { mutableStateOf("") }
    var passwordVisible by rememberSaveable { mutableStateOf(false) }

    val noAuthDetected = state.serverHealth != null &&
        !state.serverHealth.authRequired &&
        serverUrl.trim().trimEnd('/').equals(state.serverUrl.trimEnd('/'), ignoreCase = true)

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(yc.canvas)
            .statusBarsPadding()
            .navigationBarsPadding()
            .imePadding()
            .verticalScroll(rememberScrollState())
            .padding(horizontal = 20.dp, vertical = 28.dp),
        verticalArrangement = Arrangement.Center,
        horizontalAlignment = Alignment.CenterHorizontally
    ) {
        Surface(
            modifier = Modifier.fillMaxWidth(),
            shape = RoundedCornerShape(20.dp),
            color = yc.card,
            border = BorderStroke(1.dp, yc.line)
        ) {
            Column(
                modifier = Modifier.padding(22.dp),
                verticalArrangement = Arrangement.spacedBy(14.dp)
            ) {
                // Brand header
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(12.dp)
                ) {
                    Box(
                        modifier = Modifier
                            .size(44.dp)
                            .clip(RoundedCornerShape(12.dp))
                            .background(yc.primary),
                        contentAlignment = Alignment.Center
                    ) {
                        Text(
                            text = "一",
                            color = Color.White,
                            fontSize = 22.sp,
                            fontWeight = FontWeight.Bold
                        )
                    }
                    Column {
                        Text(
                            text = "一闪工作日历",
                            style = MaterialTheme.typography.titleLarge,
                            color = yc.textPrimary
                        )
                        Text(
                            text = "Yishan_AWC · Android 原生客户端",
                            style = MaterialTheme.typography.bodySmall,
                            color = yc.muted
                        )
                    }
                }

                // Server URL input + probe
                OutlinedTextField(
                    value = serverUrl,
                    onValueChange = { serverUrl = it },
                    label = { Text("服务端地址") },
                    placeholder = { Text("http://129.211.0.86 或 https://你的域名") },
                    leadingIcon = {
                        Icon(Icons.Rounded.Dns, contentDescription = null)
                    },
                    singleLine = true,
                    keyboardOptions = KeyboardOptions(
                        keyboardType = KeyboardType.Uri,
                        imeAction = ImeAction.Next
                    ),
                    modifier = Modifier.fillMaxWidth(),
                    shape = RoundedCornerShape(12.dp)
                )

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Text(
                        text = "支持 HTTPS 域名、HTTP+IP 及局域网地址",
                        style = MaterialTheme.typography.labelSmall,
                        color = yc.muted,
                        modifier = Modifier.weight(1f)
                    )
                    Spacer(Modifier.width(8.dp))
                    OutlinedButton(
                        onClick = { onProbeServer(serverUrl) },
                        enabled = !state.probeLoading && !state.authLoading && serverUrl.isNotBlank(),
                        shape = RoundedCornerShape(10.dp)
                    ) {
                        if (state.probeLoading) {
                            CircularProgressIndicator(
                                modifier = Modifier.size(14.dp),
                                strokeWidth = 2.dp
                            )
                            Spacer(Modifier.width(6.dp))
                        }
                        Text("检测连接", style = MaterialTheme.typography.labelMedium)
                    }
                }

                if (state.probeMessage.isNotBlank()) {
                    Surface(
                        shape = RoundedCornerShape(10.dp),
                        color = yc.completed.bg,
                        border = BorderStroke(1.dp, yc.completed.fg.copy(alpha = 0.25f))
                    ) {
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .padding(horizontal = 12.dp, vertical = 9.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            Icon(
                                imageVector = Icons.Rounded.CheckCircle,
                                contentDescription = null,
                                tint = yc.completed.fg,
                                modifier = Modifier.size(16.dp)
                            )
                            Text(
                                text = state.probeMessage,
                                color = yc.completed.fg,
                                style = MaterialTheme.typography.bodySmall
                            )
                        }
                    }
                }

                if (!noAuthDetected) {
                    OutlinedTextField(
                        value = username,
                        onValueChange = { username = it },
                        label = { Text("管理员账号") },
                        placeholder = { Text("admin 或 superadmin") },
                        singleLine = true,
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Next),
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(12.dp)
                    )

                    OutlinedTextField(
                        value = password,
                        onValueChange = { password = it },
                        label = { Text("管理员密码") },
                        placeholder = { Text("本地免认证实例可留空") },
                        singleLine = true,
                        visualTransformation = if (passwordVisible) {
                            VisualTransformation.None
                        } else {
                            PasswordVisualTransformation()
                        },
                        trailingIcon = {
                            IconButton(onClick = { passwordVisible = !passwordVisible }) {
                                Icon(
                                    imageVector = if (passwordVisible) {
                                        Icons.Rounded.VisibilityOff
                                    } else {
                                        Icons.Rounded.Visibility
                                    },
                                    contentDescription = if (passwordVisible) "隐藏密码" else "显示密码"
                                )
                            }
                        },
                        keyboardOptions = KeyboardOptions(
                            keyboardType = KeyboardType.Password,
                            imeAction = ImeAction.Done
                        ),
                        keyboardActions = KeyboardActions(
                            onDone = { onSubmitLogin(serverUrl, username, password) }
                        ),
                        modifier = Modifier.fillMaxWidth(),
                        shape = RoundedCornerShape(12.dp)
                    )
                }

                if (state.authError.isNotBlank()) {
                    ErrorBanner(message = state.authError)
                }

                Button(
                    onClick = { onSubmitLogin(serverUrl, username, password) },
                    enabled = !state.authLoading && serverUrl.isNotBlank(),
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(48.dp),
                    shape = RoundedCornerShape(12.dp)
                ) {
                    if (state.authLoading) {
                        CircularProgressIndicator(
                            modifier = Modifier.size(18.dp),
                            color = Color.White,
                            strokeWidth = 2.dp
                        )
                        Spacer(Modifier.width(8.dp))
                        Text("正在连接…")
                    } else {
                        Text(
                            text = if (noAuthDetected) "直接进入工作台" else "连接并登录",
                            fontWeight = FontWeight.SemiBold
                        )
                    }
                }

                Text(
                    text = "登录后在设备本地加密保存可撤销会话 Token（默认 30 天有效），不会存储明文密码。",
                    style = MaterialTheme.typography.labelSmall,
                    color = yc.muted
                )
            }
        }
    }
}
