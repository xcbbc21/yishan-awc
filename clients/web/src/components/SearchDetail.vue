<script setup lang="ts">
import { useCalendarStore } from '../stores/calendar';
import { dateTimeShanghai, eventBadgeText } from '../core/calendar';
import EventBody from './EventBody.vue';
import StatusBadge from './StatusBadge.vue';

const store = useCalendarStore();
</script>

<template>
  <div v-if="store.searchLoading && !store.searchItems.length" class="loading-line">正在搜索…</div>
  <div v-else-if="!store.searchItems.length" class="empty">
    <b>没有匹配的工作记录</b>试试更短的关键词，或清除筛选。<br>
    <button type="button" class="btn" @click="store.clearFilters()">清除筛选</button>
  </div>
  <template v-else>
    <div
      v-for="r in store.searchItems"
      :key="r.task_id"
      :data-task-id="r.task_id"
      class="card clickable"
      @click="store.openTask(r.task_id)"
    >
      <div class="card-title-row">
        <button type="button" class="task-link" @click.stop="store.openTask(r.task_id)">{{ (r.task && r.task.title) || r.latest_event.title || '(无标题)' }}</button>
      </div>
      <div class="meta-row">
        <span class="tag">{{ r.latest_event.agent || (r.task && r.task.agent) || '未知 Agent' }}</span>
        <span v-if="r.task && r.task.project" class="tag">{{ r.task.project }}</span>
        <span class="tag">匹配 {{ r.matched_event_count }} 条事件</span>
      </div>
      <div class="status-pair">
        <StatusBadge v-if="r.task" :status="r.task.status" prefix="任务当前状态：" />
      </div>
      <div class="event-item">
        <div class="event-line">
          <span class="event-time">{{ dateTimeShanghai(r.latest_event.occurred_at) }}</span>
          <span class="badge" :class="'st-' + r.latest_event.status">{{ eventBadgeText(r.latest_event) }}</span>
        </div>
        <EventBody :event="r.latest_event" />
      </div>
    </div>
    <button
      v-if="store.searchHasMore"
      type="button"
      class="btn ghost card-more"
      :disabled="store.searchLoadingMore"
      @click="store.loadMoreSearch()"
    >
      {{ store.searchLoadingMore ? '加载中…' : `加载更多（剩余 ${Math.max(0, store.searchTotal - store.searchItems.length)} 项）` }}
    </button>
  </template>
</template>
