package com.yishan.awc.core

import com.yishan.awc.data.model.CalendarFilterParams
import com.yishan.awc.data.model.MonthCell
import com.yishan.awc.data.model.OpenTaskItem
import com.yishan.awc.data.model.SafeArtifact
import com.yishan.awc.data.model.TaskGroup
import com.yishan.awc.data.model.TaskItem
import com.yishan.awc.data.model.WorkEvent
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import java.net.URI
import java.time.DayOfWeek
import java.time.Instant
import java.time.LocalDate
import java.time.OffsetDateTime
import java.time.YearMonth
import java.time.ZoneId
import java.time.ZonedDateTime
import java.time.format.DateTimeFormatter
import java.time.temporal.ChronoUnit
import java.util.Locale

/**
 * Pure business logic matching clients/web/src/core/calendar.ts.
 * All calendar day attributions and time displays strictly use Asia/Shanghai (UTC+8).
 */
object CalendarCore {
    val SHANGHAI_ZONE: ZoneId = ZoneId.of("Asia/Shanghai")

    private val DATE_FMT: DateTimeFormatter = DateTimeFormatter.ofPattern("yyyy-MM-dd")
    private val TIME_FMT: DateTimeFormatter = DateTimeFormatter.ofPattern("HH:mm")
    private val DATE_TIME_FMT: DateTimeFormatter = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm")

    val WEEKDAY_LABELS: List<String> = listOf("周一", "周二", "周三", "周四", "周五", "周六", "周日")

    val STATUS_LABELS: Map<String, String> = mapOf(
        "running" to "进行中",
        "blocked" to "阻塞",
        "completed" to "已完成",
        "failed" to "失败",
        "cancelled" to "已取消"
    )

    val EVENT_TYPE_LABELS: Map<String, String> = mapOf(
        "started" to "开始",
        "progress" to "进展",
        "blocked" to "阻塞",
        "finished" to "结束"
    )

    val STATUS_WEIGHT: Map<String, Int> = mapOf(
        "blocked" to 0,
        "running" to 1,
        "failed" to 2,
        "completed" to 3,
        "cancelled" to 4
    )

    fun todayKeyShanghai(now: Instant = Instant.now()): String =
        now.atZone(SHANGHAI_ZONE).toLocalDate().format(DATE_FMT)

    fun parseIsoToShanghai(isoString: String?): ZonedDateTime? {
        if (isoString.isNullOrBlank()) return null
        val trimmed = isoString.trim()
        return runCatching { Instant.parse(trimmed).atZone(SHANGHAI_ZONE) }
            .recoverCatching { OffsetDateTime.parse(trimmed).atZoneSameInstant(SHANGHAI_ZONE) }
            .recoverCatching { ZonedDateTime.parse(trimmed).withZoneSameInstant(SHANGHAI_ZONE) }
            .getOrNull()
    }

    fun dateKeyShanghai(isoString: String?): String? =
        parseIsoToShanghai(isoString)?.toLocalDate()?.format(DATE_FMT)

    fun timeShanghai(isoString: String?): String =
        parseIsoToShanghai(isoString)?.format(TIME_FMT) ?: "--:--"

    fun dateTimeShanghai(isoString: String?): String =
        parseIsoToShanghai(isoString)?.format(DATE_TIME_FMT) ?: "时间未知"

    fun hourShanghai(isoString: String?): Int? =
        parseIsoToShanghai(isoString)?.hour

    fun parseDateKey(key: String?): LocalDate? {
        if (key.isNullOrBlank()) return null
        return runCatching { LocalDate.parse(key.trim(), DATE_FMT) }.getOrNull()
    }

    fun formatDateKey(date: LocalDate): String = date.format(DATE_FMT)

    fun addDaysToKey(key: String, deltaDays: Long): String? =
        parseDateKey(key)?.plusDays(deltaDays)?.format(DATE_FMT)

    fun addMonths(year: Int, month: Int, deltaMonths: Long): Pair<Int, Int> {
        val next = YearMonth.of(year, month).plusMonths(deltaMonths)
        return next.year to next.monthValue
    }

    fun daysInMonth(year: Int, month: Int): Int = YearMonth.of(year, month).lengthOfMonth()

    fun weekdayLabel(key: String): String {
        val date = parseDateKey(key) ?: return ""
        return WEEKDAY_LABELS[date.dayOfWeek.value - 1]
    }

    fun weekStartKey(key: String): String? {
        val date = parseDateKey(key) ?: return null
        val diff = (date.dayOfWeek.value - DayOfWeek.MONDAY.value).toLong()
        return date.minusDays(diff).format(DATE_FMT)
    }

    fun weekKeysOf(key: String): List<String> {
        val start = weekStartKey(key)?.let(::parseDateKey) ?: return emptyList()
        return (0L..6L).map { start.plusDays(it).format(DATE_FMT) }
    }

    fun monthGrid(year: Int, month: Int): List<MonthCell> {
        val ym = YearMonth.of(year, month)
        val firstDay = ym.atDay(1)
        val offset = firstDay.dayOfWeek.value - 1 // Monday = 0
        val daysCount = ym.lengthOfMonth()
        val totalCells = ((offset + daysCount + 6) / 7) * 7
        val start = firstDay.minusDays(offset.toLong())
        return (0 until totalCells).map { idx ->
            val dt = start.plusDays(idx.toLong())
            MonthCell(
                dateKey = dt.format(DATE_FMT),
                dayOfMonth = dt.dayOfMonth,
                inMonth = dt.year == year && dt.monthValue == month
            )
        }
    }

    fun daysBetweenKeys(fromKey: String, toKey: String): Int {
        val from = parseDateKey(fromKey) ?: return 0
        val to = parseDateKey(toKey) ?: return 0
        return ChronoUnit.DAYS.between(from, to).toInt()
    }

    fun formatRangeLabel(startKey: String, endKey: String): String {
        val a = parseDateKey(startKey) ?: return ""
        val b = parseDateKey(endKey) ?: return ""
        val left = "${a.year}年${a.monthValue}月${a.dayOfMonth}日"
        val right = if (a.year == b.year) {
            "${b.monthValue}月${b.dayOfMonth}日"
        } else {
            "${b.year}年${b.monthValue}月${b.dayOfMonth}日"
        }
        return "$left – $right"
    }

    fun sortEventsAsc(events: List<WorkEvent>): List<WorkEvent> =
        events.sortedWith(compareBy<WorkEvent>({ it.occurredAt }, { it.receivedAt.orEmpty() }))

    fun hourlyEventCounts(events: List<WorkEvent>): IntArray {
        val counts = IntArray(24)
        for (ev in events) {
            val h = hourShanghai(ev.occurredAt)
            if (h != null && h in 0..23) {
                counts[h] += 1
            }
        }
        return counts
    }

    fun groupDayByTask(
        dayEvents: List<WorkEvent>,
        tasks: List<TaskItem>,
        latestFirst: Boolean = false
    ): List<TaskGroup> {
        val taskMap = tasks.associateBy { it.taskId }
        val grouped = LinkedHashMap<String, MutableList<WorkEvent>>()
        for (ev in sortEventsAsc(dayEvents)) {
            grouped.getOrPut(ev.taskId) { mutableListOf() }.add(ev)
        }
        val list = grouped.map { (tid, evs) ->
            val latest = evs.last()
            val task = taskMap[tid]
            TaskGroup(
                taskId = tid,
                events = evs,
                latestEvent = latest,
                latestStatus = latest.status,
                currentStatus = task?.status,
                task = task
            )
        }
        return if (latestFirst) {
            list.sortedByDescending { it.latestEvent.occurredAt }
        } else {
            list.sortedWith(
                compareBy<TaskGroup> { STATUS_WEIGHT[it.latestStatus] ?: 9 }
                    .thenByDescending { it.latestEvent.occurredAt }
            )
        }
    }

    fun buildOpenTasks(
        tasks: List<TaskItem>,
        todayKey: String,
        filters: CalendarFilterParams = CalendarFilterParams()
    ): List<OpenTaskItem> {
        val needle = filters.query.trim().lowercase(Locale.ROOT)
        return tasks.asSequence()
            .filter { it.status == "running" || it.status == "blocked" }
            .filter { filters.status == null || it.status == filters.status.apiValue }
            .filter { filters.agent == null || (it.agent ?: "") == filters.agent }
            .filter { filters.project == null || (it.project ?: "") == filters.project }
            .filter { t ->
                if (needle.isEmpty()) true
                else listOf(t.title, t.summary, t.outcome, t.blocker, t.nextAction, t.project, t.agent)
                    .any { !it.isNullOrBlank() && it.lowercase(Locale.ROOT).contains(needle) }
            }
            .map { t ->
                val createdDay = dateKeyShanghai(t.createdAt ?: t.occurredAt) ?: todayKey
                val elapsed = maxOf(1, daysBetweenKeys(createdDay, todayKey) + 1)
                OpenTaskItem(
                    task = t,
                    createdDay = createdDay,
                    elapsedDays = elapsed,
                    crossDay = createdDay < todayKey
                )
            }
            .sortedWith(
                compareBy<OpenTaskItem> { if (it.task.status == "blocked") 0 else 1 }
                    .thenByDescending { it.elapsedDays }
                    .thenByDescending { it.task.occurredAt }
            )
            .toList()
    }

    fun statusLabel(status: String?): String =
        if (status != null) STATUS_LABELS[status] ?: status else "未知"

    fun eventTypeLabel(eventType: String?): String =
        if (eventType != null) EVENT_TYPE_LABELS[eventType] ?: eventType else ""

    fun eventBadgeText(eventType: String?, status: String?): String {
        val t = eventTypeLabel(eventType)
        val s = statusLabel(status)
        return when {
            t.isBlank() -> s
            t == s -> s
            else -> "$t · $s"
        }
    }

    fun agentStatusLabel(status: String): String = when (status) {
        "pending" -> "待审批"
        "approved" -> "已批准"
        "rejected" -> "已拒绝"
        "revoked" -> "已吊销"
        else -> status
    }

    fun roleLabel(role: String?): String = when (role) {
        "super_admin" -> "超级管理员"
        "admin" -> "管理员"
        "local" -> "本地免认证"
        else -> role.orEmpty().ifBlank { "管理员" }
    }

    fun validateArtifactUrl(raw: String?): String? {
        val trimmed = raw?.trim().orEmpty()
        if (trimmed.isEmpty()) return null
        val uri = runCatching { URI(trimmed) }.getOrNull() ?: return null
        val scheme = uri.scheme?.lowercase(Locale.ROOT) ?: return null
        if (scheme !in setOf("http", "https", "mailto")) return null
        return trimmed
    }

    fun parseArtifacts(artifacts: List<JsonObject>): List<SafeArtifact> {
        val labelKeys = listOf("title", "name", "label", "filename", "path", "url")
        return artifacts.map { obj ->
            val label = labelKeys.firstNotNullOfOrNull { k ->
                (obj[k] as? JsonPrimitive)?.contentOrNull?.trim()?.takeIf { it.isNotEmpty() }
            } ?: obj.toString()
            val rawUrl = ((obj["url"] ?: obj["href"]) as? JsonPrimitive)?.contentOrNull?.trim()
                ?.takeIf { it.isNotEmpty() }
            SafeArtifact(
                label = label,
                rawUrl = rawUrl,
                safeUrl = validateArtifactUrl(rawUrl)
            )
        }
    }

    /**
     * Normalizes user-entered server URL:
     * - Trims whitespace & trailing slashes
     * - Prepends http:// if user omits scheme (common for IP:port or LAN addresses)
     * - Validates http/https scheme and non-empty host
     */
    fun normalizeServerUrl(raw: String): String? {
        val trimmed = raw.trim().trimEnd('/')
        if (trimmed.isEmpty()) return null
        val withScheme = if ("://" in trimmed) trimmed else "http://$trimmed"
        val uri = runCatching { URI(withScheme) }.getOrNull() ?: return null
        val scheme = uri.scheme?.lowercase(Locale.ROOT) ?: return null
        if (scheme != "http" && scheme != "https") return null
        if (uri.host.isNullOrBlank()) return null
        return withScheme.trimEnd('/')
    }
}
