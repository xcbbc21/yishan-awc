package com.yishan.awc.data.remote

import com.yishan.awc.data.model.AgentRecord
import com.yishan.awc.data.model.AuthMeResult
import com.yishan.awc.data.model.BatchDeleteEventsRequest
import com.yishan.awc.data.model.BatchDeleteResult
import com.yishan.awc.data.model.CalendarDayResponse
import com.yishan.awc.data.model.CalendarFilterParams
import com.yishan.awc.data.model.CalendarOverviewResponse
import com.yishan.awc.data.model.CalendarSearchResponse
import com.yishan.awc.data.model.CalendarWindowResponse
import com.yishan.awc.data.model.DeleteAgentResult
import com.yishan.awc.data.model.DeleteEventResult
import com.yishan.awc.data.model.DeleteLlmProviderResult
import com.yishan.awc.data.model.DeleteTaskResult
import com.yishan.awc.data.model.HealthInfo
import com.yishan.awc.data.model.LlmProviderCreateRequest
import com.yishan.awc.data.model.LlmProviderItem
import com.yishan.awc.data.model.LlmProviderPatchRequest
import com.yishan.awc.data.model.LlmProviderTestRequest
import com.yishan.awc.data.model.LlmProviderTestResponse
import com.yishan.awc.data.model.LoginRequest
import com.yishan.awc.data.model.LoginResponse
import com.yishan.awc.data.model.LogoutResponse
import com.yishan.awc.data.model.SemanticSearchRequest
import com.yishan.awc.data.model.SemanticSearchResponse
import com.yishan.awc.data.model.TaskItem
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.KSerializer
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.contentOrNull
import okhttp3.HttpUrl.Companion.toHttpUrlOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException
import java.net.URLEncoder
import java.nio.charset.StandardCharsets
import java.util.concurrent.TimeUnit
import kotlin.math.ceil

class ApiException(
    override val message: String,
    val statusCode: Int = 0,
    val isAuthError: Boolean = false
) : Exception(message)

data class ConditionalResult<T>(
    val data: T,
    val notModified: Boolean
)

class YishanApiClient(
    private val httpClient: OkHttpClient = defaultOkHttpClient(),
    private val json: Json = defaultJson()
) {
    private val llmHttpClient: OkHttpClient = httpClient.newBuilder()
        .readTimeout(65, TimeUnit.SECONDS)
        .build()

    private data class CacheEntry(val etag: String, val rawJson: String)

    private val cacheLock = Any()
    private val etagCache = object : LinkedHashMap<String, CacheEntry>(128, 0.75f, true) {
        override fun removeEldestEntry(eldest: MutableMap.MutableEntry<String, CacheEntry>?): Boolean =
            size > ETAG_CACHE_MAX
    }

    fun clearCache() {
        synchronized(cacheLock) {
            etagCache.clear()
        }
    }

    suspend fun health(baseUrl: String): HealthInfo =
        request(
            baseUrl = baseUrl,
            path = "/health",
            serializer = HealthInfo.serializer(),
            prefix = "连接服务端失败："
        )

    suspend fun login(baseUrl: String, username: String, password: String): LoginResponse =
        withContext(Dispatchers.IO) {
            val url = buildUrl(baseUrl, "/api/v1/auth/login")
            val bodyStr = json.encodeToString(LoginRequest.serializer(), LoginRequest(username, password))
            val req = Request.Builder()
                .url(url)
                .post(bodyStr.toRequestBody(JSON_MEDIA_TYPE))
                .header("Accept", "application/json")
                .build()

            val response = try {
                httpClient.newCall(req).execute()
            } catch (e: IOException) {
                throw ApiException("无法连接到服务器：${e.localizedMessage ?: "网络错误"}")
            }

            response.use { res ->
                val text = res.body?.string().orEmpty()
                when (res.code) {
                    401 -> throw ApiException("账号或密码错误（401）", 401, isAuthError = true)
                    429 -> {
                        val retry = res.header("Retry-After")?.toIntOrNull() ?: 0
                        val wait = if (retry > 0) "${ceil(retry / 60.0).toInt()} 分钟左右" else "稍后"
                        throw ApiException("登录尝试过于频繁，请${wait}后再试（429）", 429)
                    }
                }
                if (!res.isSuccessful) {
                    val detail = extractDetail(text)
                    val msg = if (detail.isNotEmpty()) "登录失败：$detail" else "登录失败 HTTP ${res.code}"
                    throw ApiException(msg, res.code)
                }
                decodeOrThrow(LoginResponse.serializer(), text)
            }
        }

    suspend fun logout(baseUrl: String, token: String): LogoutResponse =
        request(
            baseUrl = baseUrl,
            path = "/api/v1/auth/logout",
            method = "POST",
            token = token,
            bodyJson = "",
            serializer = LogoutResponse.serializer()
        )

    suspend fun me(baseUrl: String, token: String): AuthMeResult =
        request(
            baseUrl = baseUrl,
            path = "/api/v1/auth/me",
            token = token,
            serializer = AuthMeResult.serializer()
        )

    suspend fun calendarOverview(
        baseUrl: String,
        token: String,
        filters: CalendarFilterParams = CalendarFilterParams(),
        bypassCache: Boolean = false
    ): ConditionalResult<CalendarOverviewResponse> =
        requestConditional(
            baseUrl = baseUrl,
            path = "/api/v1/calendar/overview",
            query = filterQuery(filters),
            token = token,
            bypassCache = bypassCache,
            serializer = CalendarOverviewResponse.serializer()
        )

    suspend fun calendarWindow(
        baseUrl: String,
        token: String,
        from: String,
        to: String,
        scopeFrom: String,
        scopeTo: String,
        includePreviews: Boolean = true,
        filters: CalendarFilterParams = CalendarFilterParams(),
        bypassCache: Boolean = false
    ): ConditionalResult<CalendarWindowResponse> {
        val q = LinkedHashMap<String, String>()
        q["from"] = from
        q["to"] = to
        q["scope_from"] = scopeFrom
        q["scope_to"] = scopeTo
        if (includePreviews) q["include_previews"] = "true"
        q.putAll(filterQuery(filters))
        return requestConditional(
            baseUrl = baseUrl,
            path = "/api/v1/calendar/window",
            query = q,
            token = token,
            bypassCache = bypassCache,
            serializer = CalendarWindowResponse.serializer()
        )
    }

    suspend fun calendarDay(
        baseUrl: String,
        token: String,
        date: String,
        filters: CalendarFilterParams = CalendarFilterParams(),
        bypassCache: Boolean = false
    ): ConditionalResult<CalendarDayResponse> {
        val q = LinkedHashMap<String, String>()
        q["date"] = date
        q.putAll(filterQuery(filters))
        return requestConditional(
            baseUrl = baseUrl,
            path = "/api/v1/calendar/day",
            query = q,
            token = token,
            bypassCache = bypassCache,
            serializer = CalendarDayResponse.serializer()
        )
    }

    suspend fun calendarSearch(
        baseUrl: String,
        token: String,
        filters: CalendarFilterParams,
        limit: Int = 30,
        offset: Int = 0,
        bypassCache: Boolean = false
    ): ConditionalResult<CalendarSearchResponse> {
        val q = LinkedHashMap<String, String>()
        q.putAll(filterQuery(filters))
        q["q"] = filters.query.trim()
        q["limit"] = limit.toString()
        q["offset"] = offset.toString()
        return requestConditional(
            baseUrl = baseUrl,
            path = "/api/v1/calendar/search",
            query = q,
            token = token,
            bypassCache = bypassCache,
            serializer = CalendarSearchResponse.serializer()
        )
    }

    suspend fun getTask(
        baseUrl: String,
        token: String,
        taskId: String,
        bypassCache: Boolean = false
    ): ConditionalResult<TaskItem> =
        requestConditional(
            baseUrl = baseUrl,
            path = "/api/v1/tasks/${encodePathSegment(taskId)}",
            token = token,
            bypassCache = bypassCache,
            serializer = TaskItem.serializer()
        )

    suspend fun deleteEvent(baseUrl: String, token: String, eventId: String): DeleteEventResult =
        request(
            baseUrl = baseUrl,
            path = "/api/v1/events/${encodePathSegment(eventId)}",
            method = "DELETE",
            token = token,
            prefix = "删除日志失败：",
            serializer = DeleteEventResult.serializer()
        )

    suspend fun deleteTask(baseUrl: String, token: String, taskId: String): DeleteTaskResult =
        request(
            baseUrl = baseUrl,
            path = "/api/v1/tasks/${encodePathSegment(taskId)}",
            method = "DELETE",
            token = token,
            prefix = "删除任务失败：",
            serializer = DeleteTaskResult.serializer()
        )

    suspend fun batchDeleteEvents(
        baseUrl: String,
        token: String,
        eventIds: List<String>
    ): BatchDeleteResult {
        val body = json.encodeToString(
            BatchDeleteEventsRequest.serializer(),
            BatchDeleteEventsRequest(eventIds)
        )
        return request(
            baseUrl = baseUrl,
            path = "/api/v1/events/batch-delete",
            method = "POST",
            token = token,
            bodyJson = body,
            prefix = "批量删除失败：",
            serializer = BatchDeleteResult.serializer()
        )
    }

    suspend fun listAgents(baseUrl: String, token: String, status: String? = null): List<AgentRecord> {
        val q = if (!status.isNullOrBlank()) mapOf("status" to status) else emptyMap()
        return request(
            baseUrl = baseUrl,
            path = "/api/v1/admin/agents",
            query = q,
            token = token,
            prefix = "加载 Agent 列表失败：",
            serializer = ListSerializer(AgentRecord.serializer())
        )
    }

    suspend fun approveAgent(baseUrl: String, token: String, agentId: String): AgentRecord =
        request(
            baseUrl = baseUrl,
            path = "/api/v1/admin/agents/${encodePathSegment(agentId)}/approve",
            method = "POST",
            token = token,
            bodyJson = "",
            prefix = "批准失败：",
            serializer = AgentRecord.serializer()
        )

    suspend fun rejectAgent(baseUrl: String, token: String, agentId: String): AgentRecord =
        request(
            baseUrl = baseUrl,
            path = "/api/v1/admin/agents/${encodePathSegment(agentId)}/reject",
            method = "POST",
            token = token,
            bodyJson = "",
            prefix = "拒绝失败：",
            serializer = AgentRecord.serializer()
        )

    suspend fun revokeAgent(baseUrl: String, token: String, agentId: String): AgentRecord =
        request(
            baseUrl = baseUrl,
            path = "/api/v1/admin/agents/${encodePathSegment(agentId)}/revoke",
            method = "POST",
            token = token,
            bodyJson = "",
            prefix = "吊销失败：",
            serializer = AgentRecord.serializer()
        )

    suspend fun deleteAgent(baseUrl: String, token: String, agentId: String): DeleteAgentResult =
        request(
            baseUrl = baseUrl,
            path = "/api/v1/admin/agents/${encodePathSegment(agentId)}",
            method = "DELETE",
            token = token,
            prefix = "删除 Agent 失败：",
            serializer = DeleteAgentResult.serializer()
        )

    suspend fun listLlmProviders(baseUrl: String, token: String): List<LlmProviderItem> =
        request(
            baseUrl = baseUrl,
            path = "/api/v1/llm/providers",
            token = token,
            prefix = "加载 AI 模型配置失败：",
            serializer = ListSerializer(LlmProviderItem.serializer())
        )

    suspend fun createLlmProvider(
        baseUrl: String,
        token: String,
        payload: LlmProviderCreateRequest
    ): LlmProviderItem =
        request(
            baseUrl = baseUrl,
            path = "/api/v1/llm/providers",
            method = "POST",
            token = token,
            bodyJson = json.encodeToString(LlmProviderCreateRequest.serializer(), payload),
            prefix = "创建模型配置失败：",
            serializer = LlmProviderItem.serializer()
        )

    suspend fun patchLlmProvider(
        baseUrl: String,
        token: String,
        providerId: String,
        payload: LlmProviderPatchRequest
    ): LlmProviderItem =
        request(
            baseUrl = baseUrl,
            path = "/api/v1/llm/providers/${encodePathSegment(providerId)}",
            method = "PATCH",
            token = token,
            bodyJson = json.encodeToString(LlmProviderPatchRequest.serializer(), payload),
            prefix = "更新模型配置失败：",
            serializer = LlmProviderItem.serializer()
        )

    suspend fun deleteLlmProvider(
        baseUrl: String,
        token: String,
        providerId: String
    ): DeleteLlmProviderResult =
        request(
            baseUrl = baseUrl,
            path = "/api/v1/llm/providers/${encodePathSegment(providerId)}",
            method = "DELETE",
            token = token,
            prefix = "删除模型配置失败：",
            serializer = DeleteLlmProviderResult.serializer()
        )

    suspend fun setDefaultLlmProvider(
        baseUrl: String,
        token: String,
        providerId: String
    ): LlmProviderItem =
        request(
            baseUrl = baseUrl,
            path = "/api/v1/llm/providers/${encodePathSegment(providerId)}/default",
            method = "POST",
            token = token,
            bodyJson = "",
            prefix = "设置默认模型失败：",
            serializer = LlmProviderItem.serializer()
        )

    suspend fun testLlmProvider(
        baseUrl: String,
        token: String,
        payload: LlmProviderTestRequest
    ): LlmProviderTestResponse =
        request(
            baseUrl = baseUrl,
            path = "/api/v1/llm/providers/test",
            method = "POST",
            token = token,
            bodyJson = json.encodeToString(LlmProviderTestRequest.serializer(), payload),
            prefix = "测试连通性失败：",
            clientOverride = llmHttpClient,
            serializer = LlmProviderTestResponse.serializer()
        )

    suspend fun semanticSearch(
        baseUrl: String,
        token: String,
        payload: SemanticSearchRequest
    ): SemanticSearchResponse =
        request(
            baseUrl = baseUrl,
            path = "/api/v1/calendar/semantic-search",
            method = "POST",
            token = token,
            bodyJson = json.encodeToString(SemanticSearchRequest.serializer(), payload),
            prefix = "AI 语义查询失败：",
            clientOverride = llmHttpClient,
            serializer = SemanticSearchResponse.serializer()
        )

    private fun filterQuery(filters: CalendarFilterParams): Map<String, String> {
        val out = LinkedHashMap<String, String>()
        if (!filters.agent.isNullOrBlank()) out["agent"] = filters.agent
        if (!filters.project.isNullOrBlank()) out["project"] = filters.project
        if (filters.status != null) out["status"] = filters.status.apiValue
        if (filters.query.isNotBlank()) out["q"] = filters.query.trim()
        return out
    }

    private suspend fun <T> request(
        baseUrl: String,
        path: String,
        query: Map<String, String> = emptyMap(),
        method: String = "GET",
        token: String = "",
        bodyJson: String? = null,
        prefix: String = "",
        clientOverride: OkHttpClient? = null,
        serializer: KSerializer<T>
    ): T = withContext(Dispatchers.IO) {
        val url = buildUrl(baseUrl, path, query)
        val builder = Request.Builder()
            .url(url)
            .header("Accept", "application/json")
        if (token.isNotBlank()) {
            builder.header("Authorization", "Bearer $token")
        }
        when (method) {
            "GET" -> builder.get()
            "DELETE" -> builder.delete()
            "POST" -> {
                val payload = (bodyJson ?: "").toRequestBody(JSON_MEDIA_TYPE)
                builder.post(payload)
            }
            "PATCH" -> {
                val payload = (bodyJson ?: "{}").toRequestBody(JSON_MEDIA_TYPE)
                builder.patch(payload)
            }
            else -> builder.method(method, bodyJson?.toRequestBody(JSON_MEDIA_TYPE))
        }

        val activeClient = clientOverride ?: httpClient
        val response = try {
            activeClient.newCall(builder.build()).execute()
        } catch (e: IOException) {
            throw ApiException("${prefix}网络错误：${e.localizedMessage ?: "无法连接服务器"}")
        }

        response.use { res ->
            val text = res.body?.string().orEmpty()
            if (!res.isSuccessful) {
                throw mapHttpError(res.code, method, text, prefix)
            }
            decodeOrThrow(serializer, text)
        }
    }

    private suspend fun <T> requestConditional(
        baseUrl: String,
        path: String,
        query: Map<String, String> = emptyMap(),
        token: String = "",
        bypassCache: Boolean = false,
        serializer: KSerializer<T>
    ): ConditionalResult<T> = withContext(Dispatchers.IO) {
        val url = buildUrl(baseUrl, path, query)
        val cacheKey = "$url|${token.takeLast(12)}"
        val cached = if (bypassCache) null else synchronized(cacheLock) { etagCache[cacheKey] }

        val builder = Request.Builder()
            .url(url)
            .get()
            .header("Accept", "application/json")
        if (token.isNotBlank()) {
            builder.header("Authorization", "Bearer $token")
        }
        if (cached != null) {
            builder.header("If-None-Match", cached.etag)
        }

        val activeClient = clientOverride ?: httpClient
        val response = try {
            activeClient.newCall(builder.build()).execute()
        } catch (e: IOException) {
            throw ApiException("网络错误：${e.localizedMessage ?: "无法连接服务器"}")
        }

        response.use { res ->
            if (res.code == 304 && cached != null) {
                return@withContext ConditionalResult(
                    data = decodeOrThrow(serializer, cached.rawJson),
                    notModified = true
                )
            }
            val text = res.body?.string().orEmpty()
            if (!res.isSuccessful) {
                throw mapHttpError(res.code, "GET", text, "")
            }
            val parsed = decodeOrThrow(serializer, text)
            val etag = res.header("ETag")
            if (!etag.isNullOrBlank()) {
                synchronized(cacheLock) {
                    etagCache[cacheKey] = CacheEntry(etag = etag, rawJson = text)
                }
            }
            ConditionalResult(data = parsed, notModified = false)
        }
    }

    private fun buildUrl(baseUrl: String, path: String, query: Map<String, String> = emptyMap()): String {
        val cleanBase = baseUrl.trim().trimEnd('/')
        val full = "$cleanBase$path"
        val httpUrl = full.toHttpUrlOrNull()
            ?: throw ApiException("服务端地址格式无效：$baseUrl")
        if (query.isEmpty()) return httpUrl.toString()
        val builder = httpUrl.newBuilder()
        for ((k, v) in query) {
            if (v.isNotEmpty()) builder.addQueryParameter(k, v)
        }
        return builder.build().toString()
    }

    private fun encodePathSegment(segment: String): String =
        URLEncoder.encode(segment, StandardCharsets.UTF_8.name()).replace("+", "%20")

    private fun mapHttpError(code: Int, method: String, body: String, prefix: String): ApiException {
        if (code == 401) return ApiException("登录会话已过期或无效（401）", 401, isAuthError = true)
        if (code == 403) return ApiException("需要管理员权限（403）", 403, isAuthError = true)
        var detail = extractDetail(body)
        if (method == "DELETE" && code == 404) {
            detail = "记录不存在或已被删除"
        }
        val msg = when {
            prefix.isNotEmpty() && detail.isNotEmpty() -> "$prefix$detail"
            prefix.isNotEmpty() -> "${prefix}HTTP $code"
            detail.isNotEmpty() -> detail
            else -> "请求失败 HTTP $code"
        }
        return ApiException(msg, code, isAuthError = false)
    }

    private fun extractDetail(body: String): String {
        if (body.isBlank()) return ""
        return runCatching {
            val obj = json.parseToJsonElement(body) as? JsonObject ?: return@runCatching ""
            val detail = obj["detail"] ?: return@runCatching ""
            (detail as? JsonPrimitive)?.contentOrNull ?: detail.toString()
        }.getOrDefault("")
    }

    private fun <T> decodeOrThrow(serializer: KSerializer<T>, raw: String): T =
        try {
            json.decodeFromString(serializer, raw)
        } catch (e: Exception) {
            throw ApiException("数据解析失败：${e.localizedMessage ?: "响应格式异常"}")
        }

    companion object {
        private const val ETAG_CACHE_MAX = 128
        private val JSON_MEDIA_TYPE = "application/json; charset=utf-8".toMediaType()

        fun defaultJson(): Json = Json {
            ignoreUnknownKeys = true
            coerceInputValues = true
            isLenient = true
        }

        fun defaultOkHttpClient(): OkHttpClient = OkHttpClient.Builder()
            .connectTimeout(12, TimeUnit.SECONDS)
            .readTimeout(20, TimeUnit.SECONDS)
            .writeTimeout(20, TimeUnit.SECONDS)
            .retryOnConnectionFailure(true)
            .build()
    }
}
