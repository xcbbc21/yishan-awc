package com.yishan.awc.ui.theme

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.Immutable
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.sp
import com.yishan.awc.data.model.ThemeMode

@Immutable
data class StatusPalette(
    val fg: Color,
    val bg: Color,
    val dot: Color
)

@Immutable
data class YishanExtendedColors(
    val isDark: Boolean,
    val canvas: Color,
    val card: Color,
    val surface2: Color,
    val surface3: Color,
    val textPrimary: Color,
    val textSecondary: Color,
    val muted: Color,
    val faint: Color,
    val line: Color,
    val lineStrong: Color,
    val primary: Color,
    val primarySoft: Color,
    val danger: Color,
    val dangerBg: Color,
    val running: StatusPalette,
    val blocked: StatusPalette,
    val completed: StatusPalette,
    val failed: StatusPalette,
    val cancelled: StatusPalette
) {
    fun statusPalette(status: String?): StatusPalette = when (status) {
        "running" -> running
        "blocked" -> blocked
        "completed" -> completed
        "failed" -> failed
        "cancelled" -> cancelled
        else -> cancelled
    }
}

private val LightExtendedColors = YishanExtendedColors(
    isDark = false,
    canvas = Color(0xFFF6F7FB),
    card = Color(0xFFFFFFFF),
    surface2 = Color(0xFFF6F8FB),
    surface3 = Color(0xFFEEF2F7),
    textPrimary = Color(0xFF0F172A),
    textSecondary = Color(0xFF334155),
    muted = Color(0xFF64748B),
    faint = Color(0xFF94A3B8),
    line = Color(0xFFE4E9F1),
    lineStrong = Color(0xFFCFD8E5),
    primary = Color(0xFF594AE5),
    primarySoft = Color(0xFFEEECFF),
    danger = Color(0xFFB91C1C),
    dangerBg = Color(0xFFFEF2F2),
    running = StatusPalette(Color(0xFF2363CF), Color(0xFFE6EFFF), Color(0xFF4084F5)),
    blocked = StatusPalette(Color(0xFFB45309), Color(0xFFFFF1D6), Color(0xFFF59E0B)),
    completed = StatusPalette(Color(0xFF087954), Color(0xFFE2F8EE), Color(0xFF19B689)),
    failed = StatusPalette(Color(0xFFBE123C), Color(0xFFFFE6EA), Color(0xFFEF4444)),
    cancelled = StatusPalette(Color(0xFF526075), Color(0xFFEAEEF4), Color(0xFF94A3B8))
)

private val DarkExtendedColors = YishanExtendedColors(
    isDark = true,
    canvas = Color(0xFF0E111A),
    card = Color(0xFF171B27),
    surface2 = Color(0xFF1E2434),
    surface3 = Color(0xFF272E42),
    textPrimary = Color(0xFFF1F5F9),
    textSecondary = Color(0xFFCBD5E1),
    muted = Color(0xFF94A3B8),
    faint = Color(0xFF64748B),
    line = Color(0xFF283044),
    lineStrong = Color(0xFF39435D),
    primary = Color(0xFF8378FF),
    primarySoft = Color(0xFF25214D),
    danger = Color(0xFFF87171),
    dangerBg = Color(0xFF3A1B22),
    running = StatusPalette(Color(0xFF7CB2FF), Color(0xFF192B47), Color(0xFF5A9BFF)),
    blocked = StatusPalette(Color(0xFFFBBF24), Color(0xFF3A2A12), Color(0xFFF59E0B)),
    completed = StatusPalette(Color(0xFF34D399), Color(0xFF12352B), Color(0xFF19B689)),
    failed = StatusPalette(Color(0xFFFB7185), Color(0xFF3E1824), Color(0xFFEF4444)),
    cancelled = StatusPalette(Color(0xFF94A3B8), Color(0xFF242B3A), Color(0xFF64748B))
)

val LocalYishanColors = staticCompositionLocalOf { LightExtendedColors }

private val LightColorScheme = lightColorScheme(
    primary = Color(0xFF594AE5),
    onPrimary = Color.White,
    primaryContainer = Color(0xFFEEECFF),
    onPrimaryContainer = Color(0xFF2F239C),
    secondary = Color(0xFF334155),
    onSecondary = Color.White,
    secondaryContainer = Color(0xFFEEF2F7),
    onSecondaryContainer = Color(0xFF0F172A),
    background = Color(0xFFF6F7FB),
    onBackground = Color(0xFF0F172A),
    surface = Color(0xFFFFFFFF),
    onSurface = Color(0xFF0F172A),
    surfaceVariant = Color(0xFFF6F8FB),
    onSurfaceVariant = Color(0xFF64748B),
    outline = Color(0xFFE4E9F1),
    outlineVariant = Color(0xFFCFD8E5),
    error = Color(0xFFBE123C),
    onError = Color.White,
    errorContainer = Color(0xFFFFE6EA),
    onErrorContainer = Color(0xFF881337)
)

private val DarkColorScheme = darkColorScheme(
    primary = Color(0xFF8378FF),
    onPrimary = Color(0xFF120C44),
    primaryContainer = Color(0xFF25214D),
    onPrimaryContainer = Color(0xFFDDD8FF),
    secondary = Color(0xFFCBD5E1),
    onSecondary = Color(0xFF0F172A),
    secondaryContainer = Color(0xFF272E42),
    onSecondaryContainer = Color(0xFFF1F5F9),
    background = Color(0xFF0E111A),
    onBackground = Color(0xFFF1F5F9),
    surface = Color(0xFF171B27),
    onSurface = Color(0xFFF1F5F9),
    surfaceVariant = Color(0xFF1E2434),
    onSurfaceVariant = Color(0xFF94A3B8),
    outline = Color(0xFF283044),
    outlineVariant = Color(0xFF39435D),
    error = Color(0xFFFB7185),
    onError = Color(0xFF4C0519),
    errorContainer = Color(0xFF3E1824),
    onErrorContainer = Color(0xFFFFD6DF)
)

private val YishanTypography = Typography(
    headlineSmall = TextStyle(fontSize = 22.sp, lineHeight = 28.sp, fontWeight = FontWeight.Bold),
    titleLarge = TextStyle(fontSize = 18.sp, lineHeight = 24.sp, fontWeight = FontWeight.SemiBold),
    titleMedium = TextStyle(fontSize = 15.sp, lineHeight = 21.sp, fontWeight = FontWeight.SemiBold),
    titleSmall = TextStyle(fontSize = 13.sp, lineHeight = 18.sp, fontWeight = FontWeight.SemiBold),
    bodyLarge = TextStyle(fontSize = 15.sp, lineHeight = 22.sp, fontWeight = FontWeight.Normal),
    bodyMedium = TextStyle(fontSize = 14.sp, lineHeight = 20.sp, fontWeight = FontWeight.Normal),
    bodySmall = TextStyle(fontSize = 12.sp, lineHeight = 17.sp, fontWeight = FontWeight.Normal),
    labelLarge = TextStyle(fontSize = 13.sp, lineHeight = 18.sp, fontWeight = FontWeight.Medium),
    labelMedium = TextStyle(fontSize = 12.sp, lineHeight = 16.sp, fontWeight = FontWeight.Medium),
    labelSmall = TextStyle(fontSize = 11.sp, lineHeight = 14.sp, fontWeight = FontWeight.Medium)
)

fun agentBrandColor(name: String): Color = when (name) {
    "Codex" -> Color(0xFF475569)
    "ChatGPT" -> Color(0xFF089678)
    "Gemini" -> Color(0xFF427DF1)
    "Antigravity" -> Color(0xFFE07030)
    "WorkBuddy" -> Color(0xFF8553D8)
    "豆包" -> Color(0xFF198BCA)
    "Claude" -> Color(0xFFC8633E)
    else -> Color(0xFF637088)
}

@Composable
fun YishanAwcTheme(
    themeMode: ThemeMode = ThemeMode.SYSTEM,
    content: @Composable () -> Unit
) {
    val dark = when (themeMode) {
        ThemeMode.SYSTEM -> isSystemInDarkTheme()
        ThemeMode.LIGHT -> false
        ThemeMode.DARK -> true
    }
    val extended = if (dark) DarkExtendedColors else LightExtendedColors
    val colorScheme = if (dark) DarkColorScheme else LightColorScheme

    CompositionLocalProvider(LocalYishanColors provides extended) {
        MaterialTheme(
            colorScheme = colorScheme,
            typography = YishanTypography,
            content = content
        )
    }
}
