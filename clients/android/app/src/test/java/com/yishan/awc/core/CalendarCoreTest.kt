package com.yishan.awc.core

import com.yishan.awc.data.model.CalendarFilterParams
import com.yishan.awc.data.model.TaskItem
import com.yishan.awc.data.model.WorkEvent
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class CalendarCoreTest {

    @Test
    fun shanghaiTimezoneAttributionCrossesUtcMidnightCorrectly() {
        // 2026-12-23 16:30 UTC == 2026-12-24 00:30 Asia/Shanghai
        val utcIso = "2026-12-23T16:30:00Z"
        assertEquals("2026-12-24", CalendarCore.dateKeyShanghai(utcIso))
        assertEquals("00:30", CalendarCore.timeShanghai(utcIso))
        assertEquals("2026-12-24 00:30", CalendarCore.dateTimeShanghai(utcIso))
        assertEquals(0, CalendarCore.hourShanghai(utcIso))
    }

    @Test
    fun monthGridStartsMondayAndCoversFullWeeks() {
        // 2026-12-01 is Tuesday -> 1 leading day (Nov 30), 31 days in Dec, 3 trailing days (Jan 1-3) = 35 cells
        val cells = CalendarCore.monthGrid(2026, 12)
        assertEquals(35, cells.size)
        assertEquals("2026-11-30", cells.first().dateKey)
        assertFalse(cells.first().inMonth)
        assertEquals("2026-12-01", cells[1].dateKey)
        assertTrue(cells[1].inMonth)
        assertEquals("2026-12-31", cells[31].dateKey)
        assertEquals("2027-01-03", cells.last().dateKey)
        assertFalse(cells.last().inMonth)
    }

    @Test
    fun weekKeysAndRangeLabelWorkAcrossYearBoundary() {
        val keys = CalendarCore.weekKeysOf("2026-12-31")
        assertEquals(7, keys.size)
        assertEquals("2026-12-28", keys.first())
        assertEquals("2027-01-03", keys.last())
        assertEquals("2026年12月28日 – 2027年1月3日", CalendarCore.formatRangeLabel(keys.first(), keys.last()))
    }

    @Test
    fun eventBadgeDeduplicatesBlockedLabel() {
        assertEquals("阻塞", CalendarCore.eventBadgeText("blocked", "blocked"))
        assertEquals("进展 · 进行中", CalendarCore.eventBadgeText("progress", "running"))
        assertEquals("结束 · 已完成", CalendarCore.eventBadgeText("finished", "completed"))
    }

    @Test
    fun groupDayByTaskOrdersBlockedFirstThenRunningThenCompleted() {
        val events = listOf(
            WorkEvent(
                taskId = "t-done",
                eventId = "e1",
                eventType = "finished",
                status = "completed",
                occurredAt = "2026-12-24T10:00:00+08:00",
                title = "Done Task",
                summary = "Finished"
            ),
            WorkEvent(
                taskId = "t-run",
                eventId = "e2",
                eventType = "started",
                status = "running",
                occurredAt = "2026-12-24T09:00:00+08:00",
                title = "Running Task",
                summary = "Started"
            ),
            WorkEvent(
                taskId = "t-block",
                eventId = "e3",
                eventType = "blocked",
                status = "blocked",
                occurredAt = "2026-12-24T08:00:00+08:00",
                title = "Blocked Task",
                summary = "Waiting"
            )
        )
        val statusSorted = CalendarCore.groupDayByTask(events, emptyList(), latestFirst = false)
        assertEquals(listOf("t-block", "t-run", "t-done"), statusSorted.map { it.taskId })

        val latestSorted = CalendarCore.groupDayByTask(events, emptyList(), latestFirst = true)
        assertEquals(listOf("t-done", "t-run", "t-block"), latestSorted.map { it.taskId })
    }

    @Test
    fun buildOpenTasksComputesCrossDayAndElapsedDays() {
        val tasks = listOf(
            TaskItem(
                taskId = "t1",
                status = "running",
                occurredAt = "2026-12-24T10:00:00+08:00",
                createdAt = "2026-12-22T09:00:00+08:00",
                title = "Multi-day task",
                agent = "Antigravity"
            ),
            TaskItem(
                taskId = "t2",
                status = "blocked",
                occurredAt = "2026-12-24T11:00:00+08:00",
                createdAt = "2026-12-24T08:00:00+08:00",
                title = "Blocked today",
                agent = "Codex"
            ),
            TaskItem(
                taskId = "t3",
                status = "completed",
                occurredAt = "2026-12-24T12:00:00+08:00",
                title = "Completed"
            )
        )
        val open = CalendarCore.buildOpenTasks(tasks, "2026-12-24", CalendarFilterParams())
        assertEquals(2, open.size)
        // Blocked comes first
        assertEquals("t2", open[0].task.taskId)
        assertFalse(open[0].crossDay)
        assertEquals(1, open[0].elapsedDays)

        assertEquals("t1", open[1].task.taskId)
        assertTrue(open[1].crossDay)
        assertEquals(3, open[1].elapsedDays)
    }

    @Test
    fun artifactUrlValidationAllowsOnlySafeSchemes() {
        assertEquals("https://example.com/a", CalendarCore.validateArtifactUrl("https://example.com/a"))
        assertEquals("http://129.211.0.86/doc", CalendarCore.validateArtifactUrl("http://129.211.0.86/doc"))
        assertEquals("mailto:ops@example.com", CalendarCore.validateArtifactUrl("mailto:ops@example.com"))
        assertNull(CalendarCore.validateArtifactUrl("javascript:alert(1)"))
        assertNull(CalendarCore.validateArtifactUrl("file:///etc/passwd"))

        val parsed = CalendarCore.parseArtifacts(
            listOf(
                JsonObject(
                    mapOf(
                        "title" to JsonPrimitive("Report"),
                        "url" to JsonPrimitive("https://example.com/r")
                    )
                ),
                JsonObject(
                    mapOf(
                        "path" to JsonPrimitive("/local/file.md"),
                        "url" to JsonPrimitive("javascript:void(0)")
                    )
                )
            )
        )
        assertEquals("Report", parsed[0].label)
        assertEquals("https://example.com/r", parsed[0].safeUrl)
        assertEquals("/local/file.md", parsed[1].label)
        assertNull(parsed[1].safeUrl)
    }

    @Test
    fun normalizeServerUrlHandlesIpDomainAndInvalidInputs() {
        assertEquals("http://129.211.0.86", CalendarCore.normalizeServerUrl("129.211.0.86/"))
        assertEquals("http://129.211.0.86:8765", CalendarCore.normalizeServerUrl("  http://129.211.0.86:8765/// "))
        assertEquals("https://cal.example.com", CalendarCore.normalizeServerUrl("https://cal.example.com/"))
        assertNull(CalendarCore.normalizeServerUrl(""))
        assertNull(CalendarCore.normalizeServerUrl("ftp://example.com"))
    }
}
