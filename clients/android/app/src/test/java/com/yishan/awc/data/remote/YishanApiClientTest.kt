package com.yishan.awc.data.remote

import com.yishan.awc.data.model.CalendarFilterParams
import com.yishan.awc.data.model.LlmProviderCreateRequest
import com.yishan.awc.data.model.LlmProviderTestRequest
import com.yishan.awc.data.model.SemanticSearchRequest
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

    @Test
    fun llmProvidersCrudAndSemanticSearchDecodeCorrectly() = runTest {
        server.enqueue(
            MockResponse()
                .setResponseCode(201)
                .setBody(
                    """
                    {
                      "id": "p1",
                      "name": "DeepSeek",
                      "protocol": "openai_compatible",
                      "base_url": "https://api.deepseek.com/v1",
                      "model": "deepseek-chat",
                      "has_api_key": true,
                      "api_key_masked": "sk-1****abcd",
                      "extra_headers": {},
                      "timeout_seconds": 35,
                      "is_default": true,
                      "enabled": true,
                      "created_at": "2026-12-29T04:00:00Z",
                      "updated_at": "2026-12-29T04:00:00Z"
                    }
                    """.trimIndent()
                )
        )
        val created = client.createLlmProvider(
            baseUrl,
            "tok_admin",
            LlmProviderCreateRequest(
                name = "DeepSeek",
                protocol = "openai_compatible",
                baseUrl = "https://api.deepseek.com/v1",
                model = "deepseek-chat",
                apiKey = "sk-123456abcd"
            )
        )
        assertEquals("p1", created.id)
        assertTrue(created.hasApiKey)
        assertEquals("sk-1****abcd", created.apiKeyMasked)
        val createReq = server.takeRequest()
        assertEquals("/api/v1/llm/providers", createReq.path)
        assertEquals("POST", createReq.method)
        assertEquals("Bearer tok_admin", createReq.getHeader("Authorization"))

        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setBody("""{"ok":true,"latency_ms":215,"model":"deepseek-chat","reply_preview":"OK","error":null}""")
        )
        val testRes = client.testLlmProvider(baseUrl, "tok_admin", LlmProviderTestRequest(providerId = "p1"))
        assertTrue(testRes.ok)
        assertEquals(215, testRes.latencyMs)

        server.enqueue(
            MockResponse()
                .setResponseCode(200)
                .setBody(
                    """
                    {
                      "query": "上周证书续期",
                      "provider_id": "p1",
                      "provider_name": "DeepSeek",
                      "model": "deepseek-chat",
                      "answer": "共找到 1 项已完成任务。",
                      "interpreted_filters": {"date_from":"2026-12-20","date_to":"2026-12-27","keywords":["证书","HTTPS"],"intent_summary":"查证书续期"},
                      "total": 1,
                      "items": [
                        {
                          "task_id": "t1",
                          "score": 95,
                          "reason": "标题与成果均提到 SSL 证书续签",
                          "task": {"task_id":"t1","status":"completed","occurred_at":"2026-12-22T02:00:00Z","title":"域名证书续期","summary":"已完成"},
                          "latest_event": {"task_id":"t1","event_id":"e1","event_type":"finished","status":"completed","occurred_at":"2026-12-22T02:00:00Z","title":"域名证书续期","summary":"完成续签"},
                          "matched_event_count": 2
                        }
                      ],
                      "latency_ms": 840,
                      "mode": "single_pass"
                    }
                    """.trimIndent()
                )
        )
        val semRes = client.semanticSearch(baseUrl, "tok_admin", SemanticSearchRequest(query = "上周证书续期", providerId = "p1"))
        assertEquals(1, semRes.total)
        assertEquals(95, semRes.items[0].score)
        assertEquals("single_pass", semRes.mode)
        assertEquals("2026-12-20", semRes.interpretedFilters.dateFrom)
    }
}
