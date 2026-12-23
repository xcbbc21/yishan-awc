<script setup lang="ts">
import { useCalendarStore } from '../stores/calendar';
import { dateTimeShanghai, eventBadgeText } from '../core/calendar';
import EventBody from './EventBody.vue';
import StatusBadge from './StatusBadge.vue';

const store = useCalendarStore();
</script>

<template>
  <div v-if="!store.searchList.length" class="empty">
    <b>没有匹配的工作记录</b>试试更短的关键词，或清除筛选。<br>
    <button type="button" class="btn" @click="store.clearFilters()">清除筛选</button>
  </div>
  <template v-else>
    <div
      v-for="r in store.searchList"
      :key="r.taskId"
      :data-task-id="r.taskId"
      class="card clickable"
      @click="store.openTask(r.taskId)"
    >
      <div class="card-title-row">
        <button type="button" class="task-link" @click.stop="store.openTask(r.taskId)">{{ (r.task && r.task.title) || r.latestEvent.title || '(无标题)' }}</button>
      </div>
      <div class="meta-row">
        <span class="tag">{{ r.latestEvent.agent || (r.task && r.task.agent) || '未知 Agent' }}</span>
        <span v-if="r.task && r.task.project" class="tag">{{ r.task.project }}</span>
        <span class="tag">匹配 {{ r.events.length }} 条事件</span>
      </div>
      <div class="status-pair">
        <StatusBadge v-if="r.task" :status="r.task.status" prefix="任务当前状态：" />
      </div>
      <div class="event-item">
        <div class="event-line">
          <span class="event-time">{{ dateTimeShanghai(r.latestEvent.occurred_at) }}</span>
          <span class="badge" :class="'st-' + r.latestEvent.status">{{ eventBadgeText(r.latestEvent) }}</span>
        </div>
        <EventBody :event="r.latestEvent" />
      </div>
    </div>
  </template>
</template>