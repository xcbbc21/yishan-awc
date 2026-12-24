package com.yishan.awc.data.remote

import com.yishan.awc.data.model.CalendarFilterParams
import kotlinx.coroutines.test.runTest
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

class YishanApiClientTest {

    private lateinit var server: MockWebServer
    private lateinit var client: YishanApiClient
    private lateinit var baseUrl: String

    @Before
    fun setUp() {
        server = MockWebServer()
        server.start()
        baseUrl = server.url("/").toString().trimEnd('/')
        client = YishanApiClient()
    }

    @After
    fun tearDown() {
        server.shutdown()
    }

    @Test
    fun healthEndpointDecodesFields() = runTest {
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setBody("""{"ok":true,"service":"yishan_awc","version":"0.5.0","schema_version":6,"auth_required":true}""")
        )
        val info = client.health(baseUrl)
        assertTrue(info.ok)
        assertEquals("yishan_awc", info.service)
        assertEquals("0.5.0", info.version)
        assertEquals(6, info.schemaVersion)
        assertTrue(info.authRequired)
    }

    @Test
    fun loginParsesTokenAndHandlesRateLimit() = runTest {
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setBody("""{"token":"tok_abc","expires_at":"2027-01-24T00:00:00Z","role":"super_admin","name":"superadmin"}""")
        )
        val res = client.login(baseUrl, "superadmin", "secret123")
        assertEquals("tok_abc", res.token)
        assertEquals("super_admin", res.role)

        server.enqueue(
            MockResponse()
                .setResponseCode(429)
                .addHeader("Retry-After", "120")
                .setBody("""{"detail":"Too many login attempts"}""")
        )
        val err = runCatching { client.login(baseUrl, "admin", "wrong") }.exceptionOrNull() as ApiException
        assertEquals(429, err.statusCode)
        assertTrue(err.message.contains("2 分钟"))
    }

    @Test
    fun overviewDecodesTupleArraysAndUsesEtagCache() = runTest {
        val body = """
            {
              "total_tasks": 12,
              "total_events": 34,
              "agents": [["Antigravity", 8], ["Codex", 4]],
              "projects": [["yishan-awc", 10]],
              "status_totals": {"running": 2, "blocked": 1, "completed": 9, "failed": 0, "cancelled": 0},
              "open_tasks": []
            }
        """.trimIndent()
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .addHeader("ETag", "\"etag-v1\"")
                .setBody(body)
        )
        server.enqueue(
            MockResponse()
                .setResponseCode(304)
        )

        val first = client.calendarOverview(baseUrl, "tok_1", CalendarFilterParams())
        assertFalse(first.notModified)
        assertEquals(12, first.data.totalTasks)
        assertEquals("Antigravity", first.data.agents[0].name)
        assertEquals(8, first.data.agents[0].count)

        val second = client.calendarOverview(baseUrl, "tok_1", CalendarFilterParams())
        assertTrue(second.notModified)
        assertEquals(34, second.data.totalEvents)

        server.takeRequest()
        val secondReq = server.takeRequest()
        assertEquals("\"etag-v1\"", secondReq.getHeader("If-None-Match"))
        assertEquals("Bearer tok_1", secondReq.getHeader("Authorization"))
    }

    @Test
    fun deleteEventAndApproveAgentWorkWithBearerHeader() = runTest {
        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setBody("""{"deleted":true,"event_id":"e1","task_id":"t1","task_exists":false,"remaining_events":0,"applied_events":0}""")
        )
        val del = client.deleteEvent(baseUrl, "tok_admin", "e1")
        assertTrue(del.deleted)
        assertFalse(del.taskExists)

        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setBody("""{"agent_id":"a1","agent_name":"Antigravity","instance_label":"MacXingc","status":"approved","note":"","created_at":"2026-12-24T00:00:00Z"}""")
        )
        val agent = client.approveAgent(baseUrl, "tok_admin", "a1")
        assertEquals("approved", agent.status)
        assertEquals("Antigravity", agent.agentName)
    }
}
