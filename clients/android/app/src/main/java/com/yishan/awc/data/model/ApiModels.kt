package com.yishan.awc.data.model

import kotlinx.serialization.KSerializer
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.descriptors.SerialDescriptor
import kotlinx.serialization.descriptors.buildClassSerialDescriptor
import kotlinx.serialization.encoding.Decoder
import kotlinx.serialization.encoding.Encoder
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonDecoder
import kotlinx.serialization.json.JsonEncoder
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.intOrNull
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonPrimitive

enum class TaskStatus(val apiValue: String) {
    RUNNING("running"),
    BLOCKED("blocked"),
    COMPLETED("completed"),
    FAILED("failed"),
    CANCELLED("cancelled");

    companion object {
        val ALL: List<TaskStatus> = entries
        val STAT_PILL_ORDER: List<TaskStatus> = listOf(COMPLETED, RUNNING, BLOCKED, FAILED, CANCELLED)

        fun fromApi(value: String?): TaskStatus? =
            entries.firstOrNull { it.apiValue == value }
    }
}

enum class CalendarViewMode {
    MONTH,
    WEEK,
    DAY
}

enum class ThemeMode(val storageValue: String, val label: String) {
    SYSTEM("system", "跟随系统"),
    LIGHT("light", "浅色模式"),
    DARK("dark", "深色模式");

    companion object {
        fun fromStorage(value: String?): ThemeMode =
            entries.firstOrNull { it.storageValue == value } ?: SYSTEM
    }
}

@Serializable(with = CountedOptionSerializer::class)
data class CountedOption(
    val name: String,
    val count: Int
)

object CountedOptionSerializer : KSerializer<CountedOption> {
    override val descriptor: SerialDescriptor = buildClassSerialDescriptor("CountedOption")

    override fun deserialize(decoder: Decoder): CountedOption {
        val jsonDecoder = decoder as? JsonDecoder
            ?: error("CountedOptionSerializer only supports JSON")
        val arr = jsonDecoder.decodeJsonElement().jsonArray
        val name = arr.getOrNull(0)?.jsonPrimitive?.content.orEmpty()
        val count = arr.getOrNull(1)?.jsonPrimitive?.intOrNull ?: 0
        return CountedOption(name = name, count = count)
    }

    override fun serialize(encoder: Encoder, value: CountedOption) {
        val jsonEncoder = encoder as? JsonEncoder
            ?: error("CountedOptionSerializer only supports JSON")
        jsonEncoder.encodeJsonElement(
            JsonArray(listOf(JsonPrimitive(value.name), JsonPrimitive(value.count)))
        )
    }
}

@Serializable
data class HealthInfo(
    val ok: Boolean = false,
    val service: String = "",
    val version: String = "",
    @SerialName("schema_version") val schemaVersion: Int = 0,
    @SerialName("auth_required") val authRequired: Boolean = true
)

@Serializable
data class LoginRequest(
    val username: String,
    val password: String
)

@Serializable
data class LoginResponse(
    val token: String,
    @SerialName("expires_at") val expiresAt: String = "",
    val role: String = "admin",
    val name: String = "admin"
)

@Serializable
data class LogoutResponse(
    val ok: Boolean = true
)

@Serializable
data class AuthMeResult(
    val username: String = "",
    val name: String = "",
    val role: String = "",
    @SerialName("auth_type") val authType: String = "",
    @SerialName("expires_at") val expiresAt: String? = null,
    @SerialName("agent_id") val agentId: String? = null
)

@Serializable
data class WorkEvent(
    @SerialName("schema_version") val schemaVersion: String? = null,
    @SerialName("task_id") val taskId: String,
    @SerialName("event_id") val eventId: String,
    @SerialName("event_type") val eventType: String,
    val status: String,
    @SerialName("occurred_at") val occurredAt: String,
    val title: String,
    val summary: String = "",
    val kind: String? = null,
    val project: String? = null,
    val outcome: String? = null,
    val blocker: String? = null,
    @SerialName("next_action") val nextAction: String? = null,
    val artifacts: List<JsonObject> = emptyList(),
    @SerialName("session_ref") val sessionRef: String? = null,
    @SerialName("parent_task_id") val parentTaskId: String? = null,
    val agent: String? = null,
    @SerialName("received_at") val receivedAt: String? = null,
    val applied: Boolean? = null,
    val late: Boolean? = null
)

@Serializable
data class TaskItem(
    @SerialName("task_id") val taskId: String,
    @SerialName("event_id") val eventId: String? = null,
    @SerialName("event_type") val eventType: String? = null,
    val status: String,
    @SerialName("occurred_at") val occurredAt: String = "",
    val title: String = "",
    val summary: String = "",
    val kind: String? = null,
    val project: String? = null,
    val outcome: String? = null,
    val blocker: String? = null,
    @SerialName("next_action") val nextAction: String? = null,
    val artifacts: List<JsonObject> = emptyList(),
    @SerialName("session_ref") val sessionRef: String? = null,
    @SerialName("parent_task_id") val parentTaskId: String? = null,
    val agent: String? = null,
    @SerialName("created_at") val createdAt: String? = null,
    @SerialName("updated_at") val updatedAt: String? = null,
    @SerialName("finished_at") val finishedAt: String? = null,
    val events: List<WorkEvent>? = null
)

@Serializable
data class CalendarOverviewResponse(
    @SerialName("total_tasks") val totalTasks: Int = 0,
    @SerialName("total_events") val totalEvents: Int = 0,
    val agents: List<CountedOption> = emptyList(),
    val projects: List<CountedOption> = emptyList(),
    @SerialName("status_totals") val statusTotals: Map<String, Int> = emptyMap(),
    @SerialName("open_tasks") val openTasks: List<TaskItem> = emptyList()
)

@Serializable
data class CalendarWindowPreview(
    @SerialName("task_id") val taskId: String,
    val title: String = "",
    @SerialName("latest_status") val latestStatus: String = "running",
    @SerialName("occurred_at") val occurredAt: String = ""
)

@Serializable
data class CalendarWindowDay(
    @SerialName("task_count") val taskCount: Int = 0,
    @SerialName("event_count") val eventCount: Int = 0,
    @SerialName("status_counts") val statusCounts: Map<String, Int> = emptyMap(),
    val previews: List<CalendarWindowPreview> = emptyList()
)

@Serializable
data class CalendarScopeStats(
    @SerialName("task_count") val taskCount: Int = 0,
    @SerialName("event_count") val eventCount: Int = 0,
    @SerialName("current_status_counts") val currentStatusCounts: Map<String, Int> = emptyMap()
)

@Serializable
data class CalendarWindowResponse(
    val from: String = "",
    val to: String = "",
    @SerialName("scope_from") val scopeFrom: String = "",
    @SerialName("scope_to") val scopeTo: String = "",
    val days: Map<String, CalendarWindowDay> = emptyMap(),
    @SerialName("scope_stats") val scopeStats: CalendarScopeStats = CalendarScopeStats()
)

@Serializable
data class CalendarDayResponse(
    val date: String = "",
    val events: List<WorkEvent> = emptyList(),
    val tasks: List<TaskItem> = emptyList(),
    @SerialName("task_event_counts") val taskEventCounts: Map<String, Int> = emptyMap()
)

@Serializable
data class CalendarSearchItem(
    @SerialName("task_id") val taskId: String,
    val task: TaskItem? = null,
    @SerialName("matched_event_count") val matchedEventCount: Int = 0,
    @SerialName("latest_event") val latestEvent: WorkEvent
)

@Serializable
data class CalendarSearchResponse(
    val total: Int = 0,
    val limit: Int = 30,
    val offset: Int = 0,
    @SerialName("has_more") val hasMore: Boolean = false,
    val items: List<CalendarSearchItem> = emptyList()
)

@Serializable
data class BatchDeleteEventsRequest(
    @SerialName("event_ids") val eventIds: List<String>
)

@Serializable
data class DeleteEventResult(
    val deleted: Boolean = false,
    @SerialName("event_id") val eventId: String = "",
    @SerialName("task_id") val taskId: String = "",
    @SerialName("task_exists") val taskExists: Boolean = false,
    @SerialName("remaining_events") val remainingEvents: Int = 0,
    @SerialName("applied_events") val appliedEvents: Int = 0
)

@Serializable
data class DeleteTaskResult(
    val deleted: Boolean = false,
    @SerialName("task_id") val taskId: String = "",
    @SerialName("deleted_events") val deletedEvents: Int = 0
)

@Serializable
data class BatchDeleteResult(
    val deleted: Boolean = false,
    @SerialName("deleted_events") val deletedEvents: Int = 0,
    @SerialName("deleted_event_ids") val deletedEventIds: List<String> = emptyList(),
    @SerialName("task_ids") val taskIds: List<String> = emptyList(),
    @SerialName("removed_tasks") val removedTasks: List<String> = emptyList(),
    @SerialName("remaining_tasks") val remainingTasks: List<String> = emptyList(),
    @SerialName("remaining_events") val remainingEvents: Int = 0,
    @SerialName("not_found") val notFound: List<String> = emptyList()
)

@Serializable
data class AgentRecord(
    @SerialName("agent_id") val agentId: String,
    @SerialName("agent_name") val agentName: String,
    @SerialName("instance_label") val instanceLabel: String = "",
    val status: String,
    val note: String = "",
    @SerialName("created_at") val createdAt: String = "",
    @SerialName("decided_by") val decidedBy: String? = null,
    @SerialName("decided_at") val decidedAt: String? = null,
    @SerialName("last_seen_at") val lastSeenAt: String? = null
)

@Serializable
data class DeleteAgentResult(
    val ok: Boolean = false,
    @SerialName("agent_id") val agentId: String = ""
)

data class CalendarFilterParams(
    val agent: String? = null,
    val project: String? = null,
    val status: TaskStatus? = null,
    val query: String = ""
) {
    val hasActiveFilters: Boolean
        get() = agent != null || project != null || status != null || query.isNotBlank()
}

data class TaskGroup(
    val taskId: String,
    val events: List<WorkEvent>,
    val latestEvent: WorkEvent,
    val latestStatus: String,
    val currentStatus: String?,
    val task: TaskItem?
)

data class OpenTaskItem(
    val task: TaskItem,
    val createdDay: String,
    val elapsedDays: Int,
    val crossDay: Boolean
)

data class MonthCell(
    val dateKey: String,
    val dayOfMonth: Int,
    val inMonth: Boolean
)

data class SafeArtifact(
    val label: String,
    val rawUrl: String?,
    val safeUrl: String?
)

enum class SearchMode(val label: String) {
    KEYWORD("关键词"),
    SEMANTIC("AI 语义")
}

enum class LlmProtocol(val apiValue: String, val label: String) {
    OPENAI_COMPATIBLE("openai_compatible", "OpenAI 兼容"),
    ANTHROPIC("anthropic", "Anthropic"),
    GEMINI("gemini", "Gemini");

    companion object {
        fun fromApi(value: String?): LlmProtocol =
            entries.firstOrNull { it.apiValue == value } ?: OPENAI_COMPATIBLE
    }
}

data class LlmProviderPreset(
    val id: String,
    val label: String,
    val name: String,
    val protocol: LlmProtocol,
    val baseUrl: String,
    val model: String,
    val requiresKey: Boolean = true
) {
    companion object {
        val CATALOG: List<LlmProviderPreset> = listOf(
            LlmProviderPreset("openai", "OpenAI", "OpenAI", LlmProtocol.OPENAI_COMPATIBLE, "https://api.openai.com/v1", "gpt-4o-mini"),
            LlmProviderPreset("deepseek", "DeepSeek", "DeepSeek", LlmProtocol.OPENAI_COMPATIBLE, "https://api.deepseek.com/v1", "deepseek-chat"),
            LlmProviderPreset("qwen", "通义千问", "通义千问", LlmProtocol.OPENAI_COMPATIBLE, "https://dashscope.aliyuncs.com/compatible-mode/v1", "qwen-plus"),
            LlmProviderPreset("zhipu", "智谱 GLM", "智谱 GLM", LlmProtocol.OPENAI_COMPATIBLE, "https://open.bigmodel.cn/api/paas/v4", "glm-4-flash"),
            LlmProviderPreset("kimi", "Kimi", "Moonshot Kimi", LlmProtocol.OPENAI_COMPATIBLE, "https://api.moonshot.cn/v1", "moonshot-v1-8k"),
            LlmProviderPreset("siliconflow", "硅基流动", "硅基流动", LlmProtocol.OPENAI_COMPATIBLE, "https://api.siliconflow.cn/v1", "Qwen/Qwen2.5-72B-Instruct"),
            LlmProviderPreset("openrouter", "OpenRouter", "OpenRouter", LlmProtocol.OPENAI_COMPATIBLE, "https://openrouter.ai/api/v1", "openai/gpt-4o-mini"),
            LlmProviderPreset("anthropic", "Anthropic", "Anthropic Claude", LlmProtocol.ANTHROPIC, "https://api.anthropic.com/v1", "claude-3-5-sonnet-latest"),
            LlmProviderPreset("gemini", "Gemini", "Google Gemini", LlmProtocol.GEMINI, "https://generativelanguage.googleapis.com/v1beta", "gemini-2.5-flash"),
            LlmProviderPreset("ollama", "Ollama 本地", "Ollama 本地", LlmProtocol.OPENAI_COMPATIBLE, "http://127.0.0.1:11434/v1", "qwen2.5:14b", requiresKey = false),
            LlmProviderPreset("custom", "自定义", "", LlmProtocol.OPENAI_COMPATIBLE, "", "", requiresKey = false)
        )
    }
}

@Serializable
data class LlmProviderItem(
    val id: String,
    val name: String,
    val protocol: String = "openai_compatible",
    @SerialName("base_url") val baseUrl: String,
    val model: String,
    @SerialName("has_api_key") val hasApiKey: Boolean = false,
    @SerialName("api_key_masked") val apiKeyMasked: String = "",
    @SerialName("extra_headers") val extraHeaders: Map<String, String> = emptyMap(),
    @SerialName("timeout_seconds") val timeoutSeconds: Int = 35,
    @SerialName("is_default") val isDefault: Boolean = false,
    val enabled: Boolean = true,
    @SerialName("created_at") val createdAt: String = "",
    @SerialName("updated_at") val updatedAt: String = ""
)

@Serializable
data class LlmProviderCreateRequest(
    val name: String,
    val protocol: String = "openai_compatible",
    @SerialName("base_url") val baseUrl: String,
    val model: String,
    @SerialName("api_key") val apiKey: String = "",
    @SerialName("extra_headers") val extraHeaders: Map<String, String> = emptyMap(),
    @SerialName("timeout_seconds") val timeoutSeconds: Int = 35,
    @SerialName("is_default") val isDefault: Boolean = false,
    val enabled: Boolean = true
)

@Serializable
data class LlmProviderPatchRequest(
    val name: String? = null,
    val protocol: String? = null,
    @SerialName("base_url") val baseUrl: String? = null,
    val model: String? = null,
    @SerialName("api_key") val apiKey: String? = null,
    @SerialName("extra_headers") val extraHeaders: Map<String, String>? = null,
    @SerialName("timeout_seconds") val timeoutSeconds: Int? = null,
    @SerialName("is_default") val isDefault: Boolean? = null,
    val enabled: Boolean? = null
)

@Serializable
data class DeleteLlmProviderResult(
    val ok: Boolean = false,
    val id: String = ""
)

@Serializable
data class LlmProviderTestRequest(
    @SerialName("provider_id") val providerId: String? = null,
    val protocol: String? = null,
    @SerialName("base_url") val baseUrl: String? = null,
    val model: String? = null,
    @SerialName("api_key") val apiKey: String? = null,
    @SerialName("extra_headers") val extraHeaders: Map<String, String>? = null,
    @SerialName("timeout_seconds") val timeoutSeconds: Int? = null
)

@Serializable
data class LlmProviderTestResponse(
    val ok: Boolean = false,
    @SerialName("latency_ms") val latencyMs: Int = 0,
    val model: String = "",
    @SerialName("reply_preview") val replyPreview: String = "",
    val error: String? = null
)

@Serializable
data class SemanticSearchRequest(
    val query: String,
    @SerialName("provider_id") val providerId: String? = null,
    val agent: String? = null,
    val project: String? = null,
    val status: String? = null,
    val limit: Int = 20
)

@Serializable
data class SemanticInterpretedFilters(
    @SerialName("date_from") val dateFrom: String? = null,
    @SerialName("date_to") val dateTo: String? = null,
    val agent: String? = null,
    val status: String? = null,
    val keywords: List<String> = emptyList(),
    @SerialName("intent_summary") val intentSummary: String = ""
)

@Serializable
data class SemanticSearchItem(
    @SerialName("task_id") val taskId: String,
    val score: Int = 0,
    val reason: String = "",
    val task: TaskItem? = null,
    @SerialName("latest_event") val latestEvent: WorkEvent,
    @SerialName("matched_event_count") val matchedEventCount: Int = 0
)

@Serializable
data class SemanticSearchResponse(
    val query: String = "",
    @SerialName("provider_id") val providerId: String = "",
    @SerialName("provider_name") val providerName: String = "",
    val model: String = "",
    val answer: String = "",
    @SerialName("interpreted_filters") val interpretedFilters: SemanticInterpretedFilters = SemanticInterpretedFilters(),
    val total: Int = 0,
    val items: List<SemanticSearchItem> = emptyList(),
    @SerialName("latency_ms") val latencyMs: Int = 0,
    val mode: String = "single_pass"
)
