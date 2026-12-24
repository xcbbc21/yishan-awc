<script setup lang="ts">
import { computed } from 'vue';
import { useCalendarStore } from '../stores/calendar';
import { artifactLabel, artifactsOf, dateTimeShanghai, eventBadgeText, validateArtifactUrl } from '../core/calendar';
import type { WorkEvent } from '../types';
import AgentMark from './AgentMark.vue';
import BatchBar from './BatchBar.vue';
import EventBody from './EventBody.vue';
import StatusBadge from './StatusBadge.vue';

const store = useCalendarStore();

const task = computed(() => store.selectedTask);
const taskEvents = computed(() => store.selectedTaskEvents);
const latest = computed<WorkEvent | null>(() => {
  if (task.value) return task.value as unknown as WorkEvent;
  return taskEvents.value[taskEvents.value.length - 1] || null;
});
const title = computed(() => (task.value && task.value.title) || (latest.value && latest.value.title) || '(无标题)');
const latestArtifacts = computed(() => artifactsOf(latest.value).map(a => {
  const label = artifactLabel(a);
  const rawUrl = typeof a.url === 'string' ? a.url : (typeof a.href === 'string' ? a.href : null);
  const safe = validateArtifactUrl(rawUrl);
  return { label, rawUrl, safe };
}));

function deleteLabel(e: WorkEvent) {
  return e.title || store.eventTypeLabel(e.event_type);
}
</script>

<template>
  <div v-if="store.selectedTaskLoading && !task && !taskEvents.length" class="loading-line">正在加载任务详情…</div>
  <div v-else-if="!task && !taskEvents.length" class="empty">任务不存在或已被移除</div>
  <template v-else>
    <div class="card snapshot">
      <div class="task-byline">
        <AgentMark :name="latest?.agent || '?'" />
        <span>{{ latest?.agent || '未知 Agent' }}</span>
        <StatusBadge :status="latest?.status" />
      </div>
      <h3 class="event-title">{{ title }}</h3>
      <span v-if="latest?.project" class="tag">{{ latest.project }}</span>
      <template v-if="latest">
        <div v-if="latest.summary" class="event-summary">{{ latest.summary }}</div>
        <div v-if="latest.outcome" class="kv"><b>最新成果</b>{{ latest.outcome }}</div>
        <div v-if="latest.blocker" class="kv"><b>阻塞原因</b>{{ latest.blocker }}</div>
        <div v-if="latest.next_action" class="kv"><b>下一步</b>{{ latest.next_action }}</div>
        <div v-if="latestArtifacts.length" class="artifacts">
          <span class="arts-label">产出：</span>
          <template v-for="(a, idx) in latestArtifacts" :key="idx">
            <a
              v-if="a.safe"
              class="artifact-link"
              :href="a.safe"
              :target="a.safe.startsWith('mailto:') ? undefined : '_blank'"
              :rel="a.safe.startsWith('mailto:') ? undefined : 'noopener noreferrer'"
            >{{ a.label || a.safe }}</a>
            <span v-else class="artifact-text" :title="a.rawUrl ? '链接协议不受支持，已按纯文本显示' : undefined">{{ a.label || '（无标题产出）' }}</span>
          </template>
        </div>
      </template>
      <div class="task-info">
        <details>
          <summary>任务编号和时间</summary>
          <span class="tag mono">{{ store.selectedTaskId }}</span>
          <dl class="detail-meta-grid">
            <dt>创建时间</dt><dd>{{ task && task.created_at ? dateTimeShanghai(task.created_at) : '—' }}</dd>
            <dt>更新时间</dt><dd>{{ task && task.updated_at ? dateTimeShanghai(task.updated_at) : '—' }}</dd>
            <dt>结束时间</dt><dd>{{ task && task.finished_at ? dateTimeShanghai(task.finished_at) : '—' }}</dd>
            <dt>最新事件时间</dt><dd>{{ latest && latest.occurred_at ? dateTimeShanghai(latest.occurred_at) : '—' }}</dd>
          </dl>
        </details>
        <button v-if="!store.batchMode" type="button" class="btn danger tiny"
          title="删除整个任务及其全部日志" @click.stop="store.deleteTask(String(store.selectedTaskId), title)">删除任务</button>
      </div>
    </div>

    <BatchBar v-if="store.batchMode && taskEvents.length" :events="taskEvents" />
    <div class="section-label">事件时间线 · {{ taskEvents.length }} 条</div>
    <div class="timeline">
      <div v-for="e in taskEvents" :key="e.event_id" class="tl-item" :class="['tl-' + e.status, { late: e.late }]">
        <div class="event-line">
          <input
            v-if="store.batchMode"
            class="event-check"
            type="checkbox"
            title="选择这条日志"
            aria-label="选择这条日志"
            :checked="store.selectedEventIds.has(String(e.event_id))"
            @change="store.setEventSelected(String(e.event_id), ($event.target as HTMLInputElement).checked)"
            @click.stop
          >
          <span class="event-time">{{ dateTimeShanghai(e.occurred_at) }}</span>
          <span class="badge" :class="'st-' + e.status">{{ eventBadgeText(e) }}</span>
          <span v-if="e.applied === false || e.late" class="flag">迟到未覆盖快照</span>
          <button
            v-if="!store.batchMode"
            type="button"
            class="btn danger tiny del-btn"
            title="删除这条日志"
            @click.stop="store.deleteEvent(e.event_id, deleteLabel(e))"
          >删除日志</button>
        </div>
        <div v-if="e.title && e.title !== title" class="event-title">{{ e.title }}</div>
        <EventBody :event="e" />
        <div class="muted tl-received">服务端接收：{{ dateTimeShanghai(e.received_at) }}</div>
      </div>
    </div>
  </template>
</template>