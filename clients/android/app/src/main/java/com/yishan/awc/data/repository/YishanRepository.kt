package com.yishan.awc.data.repository

import com.yishan.awc.data.local.AppPreferences
import com.yishan.awc.data.local.StoredSettings
import com.yishan.awc.data.model.AgentRecord
import com.yishan.awc.data.model.AuthMeResult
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
import com.yishan.awc.data.model.LoginResponse
import com.yishan.awc.data.model.SemanticSearchRequest
import com.yishan.awc.data.model.SemanticSearchResponse
import com.yishan.awc.data.model.TaskItem
import com.yishan.awc.data.model.ThemeMode
import com.yishan.awc.data.remote.ConditionalResult
import com.yishan.awc.data.remote.YishanApiClient
import kotlinx.coroutines.flow.Flow

class YishanRepository(
    private val api: YishanApiClient,
    private val prefs: AppPreferences
) {
    val settingsFlow: Flow<StoredSettings> = prefs.settingsFlow

    suspend fun readSettings(): StoredSettings = prefs.readSnapshot()

    fun clearCache() = api.clearCache()

    suspend fun checkHealth(serverUrl: String): HealthInfo = api.health(serverUrl)

    suspend fun login(serverUrl: String, username: String, password: String): LoginResponse {
        val result = api.login(serverUrl, username, password)
        api.clearCache()
        prefs.saveConnection(serverUrl, username, result.token)
        return result
    }

    suspend fun saveLocalNoAuthConnection(serverUrl: String) {
        api.clearCache()
        prefs.saveConnection(serverUrl, "local", "")
    }

    suspend fun logout(serverUrl: String, token: String) {
        if (serverUrl.isNotBlank() && token.isNotBlank()) {
            runCatching { api.logout(serverUrl, token) }
        }
        api.clearCache()
        prefs.clearToken()
    }

    suspend fun clearSessionToken() {
        api.clearCache()
        prefs.clearToken()
    }

    suspend fun setThemeMode(mode: ThemeMode) = prefs.setThemeMode(mode)
    suspend fun setAutoRefresh(enabled: Boolean) = prefs.setAutoRefresh(enabled)
    suspend fun setLatestFirst(enabled: Boolean) = prefs.setLatestFirst(enabled)

    suspend fun me(serverUrl: String, token: String): AuthMeResult = api.me(serverUrl, token)

    suspend fun fetchOverview(
        serverUrl: String,
        token: String,
        filters: CalendarFilterParams,
        force: Boolean = false
    ): ConditionalResult<CalendarOverviewResponse> =
        api.calendarOverview(serverUrl, token, filters, bypassCache = force)

    suspend fun fetchWindow(
        serverUrl: String,
        token: String,
        from: String,
        to: String,
        scopeFrom: String,
        scopeTo: String,
        filters: CalendarFilterParams,
        force: Boolean = false
    ): ConditionalResult<CalendarWindowResponse> =
        api.calendarWindow(
            baseUrl = serverUrl,
            token = token,
            from = from,
            to = to,
            scopeFrom = scopeFrom,
            scopeTo = scopeTo,
            includePreviews = true,
            filters = filters,
            bypassCache = force
        )

    suspend fun fetchDay(
        serverUrl: String,
        token: String,
        date: String,
        filters: CalendarFilterParams,
        force: Boolean = false
    ): ConditionalResult<CalendarDayResponse> =
        api.calendarDay(serverUrl, token, date, filters, bypassCache = force)

    suspend fun searchCalendar(
        serverUrl: String,
        token: String,
        filters: CalendarFilterParams,
        limit: Int = 30,
        offset: Int = 0,
        force: Boolean = false
    ): ConditionalResult<CalendarSearchResponse> =
        api.calendarSearch(serverUrl, token, filters, limit, offset, bypassCache = force)

    suspend fun fetchTaskDetail(
        serverUrl: String,
        token: String,
        taskId: String,
        force: Boolean = false
    ): ConditionalResult<TaskItem> =
        api.getTask(serverUrl, token, taskId, bypassCache = force)

    suspend fun deleteEvent(serverUrl: String, token: String, eventId: String): DeleteEventResult {
        val res = api.deleteEvent(serverUrl, token, eventId)
        api.clearCache()
        return res
    }

    suspend fun deleteTask(serverUrl: String, token: String, taskId: String): DeleteTaskResult {
        val res = api.deleteTask(serverUrl, token, taskId)
        api.clearCache()
        return res
    }

    suspend fun batchDeleteEvents(
        serverUrl: String,
        token: String,
        eventIds: List<String>
    ): BatchDeleteResult {
        val res = api.batchDeleteEvents(serverUrl, token, eventIds)
        api.clearCache()
        return res
    }

    suspend fun listAgents(serverUrl: String, token: String): List<AgentRecord> =
        api.listAgents(serverUrl, token)

    suspend fun approveAgent(serverUrl: String, token: String, agentId: String): AgentRecord =
        api.approveAgent(serverUrl, token, agentId)

    suspend fun rejectAgent(serverUrl: String, token: String, agentId: String): AgentRecord =
        api.rejectAgent(serverUrl, token, agentId)

    suspend fun revokeAgent(serverUrl: String, token: String, agentId: String): AgentRecord =
        api.revokeAgent(serverUrl, token, agentId)

    suspend fun deleteAgent(serverUrl: String, token: String, agentId: String): DeleteAgentResult =
        api.deleteAgent(serverUrl, token, agentId)

    suspend fun listLlmProviders(serverUrl: String, token: String): List<LlmProviderItem> =
        api.listLlmProviders(serverUrl, token)

    suspend fun createLlmProvider(
        serverUrl: String,
        token: String,
        payload: LlmProviderCreateRequest
    ): LlmProviderItem =
        api.createLlmProvider(serverUrl, token, payload)

    suspend fun patchLlmProvider(
        serverUrl: String,
        token: String,
        providerId: String,
        payload: LlmProviderPatchRequest
    ): LlmProviderItem =
        api.patchLlmProvider(serverUrl, token, providerId, payload)

    suspend fun deleteLlmProvider(
        serverUrl: String,
        token: String,
        providerId: String
    ): DeleteLlmProviderResult =
        api.deleteLlmProvider(serverUrl, token, providerId)

    suspend fun setDefaultLlmProvider(
        serverUrl: String,
        token: String,
        providerId: String
    ): LlmProviderItem =
        api.setDefaultLlmProvider(serverUrl, token, providerId)

    suspend fun testLlmProvider(
        serverUrl: String,
        token: String,
        payload: LlmProviderTestRequest
    ): LlmProviderTestResponse =
        api.testLlmProvider(serverUrl, token, payload)

    suspend fun semanticSearch(
        serverUrl: String,
        token: String,
        payload: SemanticSearchRequest
    ): SemanticSearchResponse =
        api.semanticSearch(serverUrl, token, payload)
}
