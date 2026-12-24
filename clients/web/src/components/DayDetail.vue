<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useCalendarStore } from '../stores/calendar';
import { eventBadgeText, timeShanghai } from '../core/calendar';
import AgentMark from './AgentMark.vue';
import Icon from './Icon.vue';
import BatchBar from './BatchBar.vue';
import EventBody from './EventBody.vue';
import StatusBadge from './StatusBadge.vue';

const store = useCalendarStore();

const PAGE_SIZE = 30;
const visibleLimit = ref(PAGE_SIZE);

const day = computed(() => store.selectedDay);
const events = computed(() => store.detailDayEvents);
const groups = computed(() => {
  const list = store.detailDaySummary.groups;
  return store.latestFirst ? [...list].sort((a, b) => b.latestEvent.occurred_at.localeCompare(a.latestEvent.occurred_at)) : list;
});

watch(() => [store.selectedDay, store.selectedHour, store.filters.agent, store.filters.project, store.filters.status, store.latestFirst], () => {
  visibleLimit.value = PAGE_SIZE;
});

const visibleGroups = computed(() => (store.batchMode ? groups.value : groups.value.slice(0, visibleLimit.value)));
const remainingGroups = computed(() => (store.batchMode ? 0 : Math.max(0, groups.value.length - visibleLimit.value)));

function expandedOf(taskId: string) {
  return store.batchMode || store.expandedTaskCards.has(taskId);
}
function deleteLabel(e: { title?: string; event_type: string; occurred_at: string }) {
  return (e.title || store.eventTypeLabel(e.event_type)) + ' · ' + timeShanghai(e.occurred_at);
}
function sameStatus(g: { currentStatus: string | null; latestStatus: string }) {
  return !!g.currentStatus && g.currentStatus === g.latestStatus;
}
</script>

<template>
  <div v-if="!day" class="empty">请选择日期</div>
  <template v-else-if="!events.length">
    <div class="empty">
      <Icon name="calendar" :size="30" />
      <b>{{ store.hasFilters ? '当天没有符合筛选的工作记录' : '当天暂无工作记录' }}</b>
      <button v-if="store.hasFilters" type="button" class="btn" @click="store.clearFilters()">清除筛选</button>
      <button v-else-if="day !== store.todayKey" type="button" class="btn" @click="store.goToday()">回到今天</button>
    </div>
  </template>
  <template v-else>
    <BatchBar v-if="store.batchMode" :events="events" />
    <div
      v-for="g in visibleGroups"
      :key="g.taskId"
      class="card task-card"
      :class="expandedOf(g.taskId) ? 'expanded' : 'collapsed'"
      :data-task-id="g.taskId"
    >
      <div class="task-byline">
        <AgentMark :name="g.latestEvent.agent || g.task?.agent || '?'" />
        <span>{{ g.latestEvent.agent || g.task?.agent || '未知 Agent' }}</span>
        <time>{{ timeShanghai(g.latestEvent.occurred_at) }}</time>
        <StatusBadge v-if="sameStatus(g) || !g.currentStatus" :status="g.latestStatus" />
        <template v-else>
          <StatusBadge :status="g.latestStatus" prefix="当时 " />
          <StatusBadge :status="g.currentStatus" prefix="当前 " />
        </template>
      </div>
      <button type="button" class="task-link" title="查看完整时间线与任务详情" @click="store.openTask(g.taskId)">{{ g.task?.title || g.latestEvent.title || '(无标题)' }}<Icon name="next" :size="15" /></button>
      <div v-if="g.task?.project || g.latestEvent.project" class="meta-row"><Icon name="folder" :size="14" />{{ g.task?.project || g.latestEvent.project }}</div>
      <template v-if="!expandedOf(g.taskId)">
        <div v-if="g.latestEvent.summary || g.latestEvent.outcome" class="task-summary-preview" :title="g.latestEvent.summary || g.latestEvent.outcome || undefined">{{ g.latestEvent.summary || g.latestEvent.outcome }}</div>
        <div v-else class="task-summary-empty">暂无任务摘要</div>
      </template>
      <button v-if="!store.batchMode" type="button" class="task-toggle" :title="expandedOf(g.taskId) ? '收起日志' : '展开日志'" :aria-expanded="expandedOf(g.taskId)"
        @click="store.toggleExpand(g.taskId)">
        共 {{ g.events.length }} 条日志 <Icon name="down" :size="14" />
      </button>
      <template v-if="expandedOf(g.taskId)">
        <div v-for="e in g.events" :key="e.event_id" class="event-item">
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
            <span class="event-time">{{ timeShanghai(e.occurred_at) }}</span>
            <span class="badge" :class="'st-' + e.status">{{ eventBadgeText(e) }}</span>
            <span v-if="e.late" class="flag">迟到</span>
            <button
              v-if="!store.batchMode"
              type="button"
              class="btn danger tiny del-btn"
              title="删除这条日志"
              @click.stop="store.deleteEvent(e.event_id, deleteLabel(e))"
            >删除日志</button>
          </div>
          <div v-if="e.title && e.title !== (g.task && g.task.title)" class="event-title">{{ e.title }}</div>
          <EventBody :event="e" />
        </div>
        <button type="button" class="btn ghost card-more" @click="store.openTask(g.taskId)">查看完整时间线 →</button>
      </template>
    </div>
    <button v-if="remainingGroups > 0" type="button" class="btn ghost card-more" @click="visibleLimit += PAGE_SIZE">
      加载更多任务（剩余 {{ remainingGroups }} 项）
    </button>
  </template>
</template>
