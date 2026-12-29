<script setup lang="ts">
import { computed } from 'vue';
import { useCalendarStore } from '../stores/calendar';
import { dateTimeShanghai, eventBadgeText, statusLabel } from '../core/calendar';
import EventBody from './EventBody.vue';
import Icon from './Icon.vue';
import StatusBadge from './StatusBadge.vue';

const store = useCalendarStore();

const examples = [
  '本周有哪些阻塞或未完成的任务？',
  '最近完成了哪些重要成果？',
  '帮我总结近期各 Agent 的工作进展',
];

const interpretedChips = computed(() => {
  const f = store.semanticResult?.interpreted_filters;
  if (!f) return [];
  const chips: string[] = [];
  if (f.date_from && f.date_to) chips.push(`日期 ${f.date_from} ~ ${f.date_to}`);
  else if (f.date_from) chips.push(`自 ${f.date_from} 起`);
  else if (f.date_to) chips.push(`截至 ${f.date_to}`);
  if (f.agent) chips.push(`Agent：${f.agent}`);
  if (f.status) chips.push(`状态：${statusLabel(f.status)}`);
  for (const kw of (f.keywords || []).slice(0, 6)) {
    chips.push(kw);
  }
  return chips;
});

function formatLatency(ms: number): string {
  if (ms >= 1000) return `${(ms / 1000).toFixed(1)}s`;
  return `${ms}ms`;
}

function scoreClass(score: number): string {
  if (score >= 80) return 'high';
  if (score >= 55) return 'mid';
  return 'low';
}

function onProviderChange(ev: Event) {
  const id = (ev.target as HTMLSelectElement).value;
  store.selectSemanticProvider(id);
  if (store.semanticResult?.query) {
    void store.runSemanticSearch(store.semanticResult.query);
  }
}
</script>

<template>
  <div class="semantic-panel">
    <!-- 顶部模型切换条 -->
    <div class="semantic-toolbar">
      <div v-if="store.enabledLlmProviders.length" class="semantic-model-pick">
        <Icon name="cpu" :size="14" />
        <select
          aria-label="选择语义查询模型"
          :value="store.activeLlmProvider?.id || ''"
          @change="onProviderChange"
        >
          <option v-for="p in store.enabledLlmProviders" :key="p.id" :value="p.id">
            {{ p.name }} · {{ p.model }}{{ p.is_default ? '（默认）' : '' }}
          </option>
        </select>
      </div>
      <button type="button" class="btn tiny ghost semantic-manage-btn" @click="store.openAgentsModal('llm')">
        <Icon name="cpu" :size="13" /><span>管理模型</span>
      </button>
    </div>

    <!-- 未配置模型厂商引导 -->
    <div v-if="!store.llmProvidersLoading && !store.enabledLlmProviders.length" class="empty semantic-empty">
      <Icon name="sparkles" :size="24" />
      <b>尚未配置 LLM 模型厂商</b>
      添加任意 OpenAI 兼容接口、DeepSeek、通义千问、Anthropic、Gemini 或本地 Ollama，即可启用自然语言语义检索与智能总结。<br>
      <button type="button" class="btn primary" @click="store.openAgentsModal('llm')">前往配置模型厂商</button>
    </div>

    <template v-else>
      <!-- 错误提示 -->
      <div v-if="store.semanticError" class="error-banner semantic-error" role="alert">
        <span>{{ store.semanticError }}</span>
        <div class="semantic-error-actions">
          <button type="button" class="btn tiny" @click="store.runSemanticSearch()">重试</button>
          <button type="button" class="btn tiny ghost" @click="store.openAgentsModal('llm')">检查配置</button>
        </div>
      </div>

      <!-- 加载中 -->
      <div v-if="store.semanticLoading" class="semantic-loading-card">
        <span class="semantic-spinner" aria-hidden="true"></span>
        <div>
          <strong>正在理解问题并检索相关工作记录…</strong>
          <p>当前模型：{{ store.activeLlmProvider?.name }}（{{ store.activeLlmProvider?.model }}）</p>
        </div>
      </div>

      <!-- 查询结果 -->
      <template v-else-if="store.semanticResult">
        <section class="semantic-summary-card" aria-label="AI 智能总结">
          <div class="semantic-summary-head">
            <span class="semantic-summary-title">
              <Icon name="sparkles" :size="15" />
              <strong>AI 语义总结</strong>
            </span>
            <span class="semantic-meta-badge">
              {{ store.semanticResult.provider_name }} · {{ store.semanticResult.model }} · {{ formatLatency(store.semanticResult.latency_ms) }}
            </span>
          </div>
          <p class="semantic-answer">{{ store.semanticResult.answer }}</p>
          <div v-if="interpretedChips.length" class="semantic-chips">
            <span v-for="chip in interpretedChips" :key="chip" class="semantic-chip">{{ chip }}</span>
          </div>
          <div class="semantic-mode-note">
            <span>检索模式：{{ store.semanticResult.mode === 'two_stage' ? '两阶段意图召回 + 语义精排' : (store.semanticResult.mode === 'single_pass' ? '全量直排总结' : '无候选记录') }}</span>
            <span>· 匹配 {{ store.semanticResult.total }} 项任务</span>
          </div>
        </section>

        <div v-if="!store.semanticResult.items.length" class="empty">
          <b>未找到高度匹配的任务</b>试试换一种问法，或放宽左侧筛选条件。
        </div>

        <template v-else>
          <div
            v-for="item in store.semanticResult.items"
            :key="item.task_id"
            :data-task-id="item.task_id"
            class="card clickable semantic-card"
            @click="store.openTask(item.task_id)"
          >
            <div class="card-title-row semantic-card-head">
              <button type="button" class="task-link" @click.stop="store.openTask(item.task_id)">
                {{ (item.task && item.task.title) || item.latest_event.title || '(无标题)' }}
              </button>
              <span class="semantic-score" :class="scoreClass(item.score)">{{ item.score }}% 相关</span>
            </div>
            <p v-if="item.reason" class="semantic-reason">{{ item.reason }}</p>
            <div class="meta-row">
              <span class="tag">{{ item.latest_event.agent || (item.task && item.task.agent) || '未知 Agent' }}</span>
              <span v-if="item.task && item.task.project" class="tag">{{ item.task.project }}</span>
              <span class="tag">共 {{ item.matched_event_count }} 条事件</span>
            </div>
            <div class="status-pair">
              <StatusBadge v-if="item.task" :status="item.task.status" prefix="任务当前状态：" />
            </div>
            <div class="event-item">
              <div class="event-line">
                <span class="event-time">{{ dateTimeShanghai(item.latest_event.occurred_at) }}</span>
                <span class="badge" :class="'st-' + item.latest_event.status">{{ eventBadgeText(item.latest_event) }}</span>
              </div>
              <EventBody :event="item.latest_event" />
            </div>
          </div>
        </template>
      </template>

      <!-- 初始空态：示例问题 -->
      <div v-else class="empty semantic-empty">
        <Icon name="sparkles" :size="24" />
        <b>用自然语言检索历史工作记录</b>
        无需记住准确关键词。在上方输入问题后按回车，或点击下方示例直接体验。
        <div class="semantic-examples">
          <button
            v-for="ex in examples"
            :key="ex"
            type="button"
            class="semantic-example-chip"
            @click="store.runSemanticSearch(ex)"
          >{{ ex }}</button>
        </div>
      </div>
    </template>
  </div>
</template>
