<script setup lang="ts">
import { computed } from 'vue';
import { useCalendarStore } from '../stores/calendar';
import { daySummary, eventBadgeText, statusLabel, timeShanghai, weekdayLabel } from '../core/calendar';
import ActivityChart from './ActivityChart.vue';
import Icon from './Icon.vue';
import StatusBadge from './StatusBadge.vue';

const store = useCalendarStore();
const scope = computed(() => store.calendarScope);

const STAT_PILL_ORDER = ['completed', 'running', 'blocked', 'failed', 'cancelled'] as const;
const CHIP_ORDER = ['running', 'blocked', 'completed', 'failed', 'cancelled'] as const;
const VIEW_ARIA: Record<string, string> = { month: '月历', week: '周日历', day: '当日日程' };

const cellViews = computed(() => {
  const taskMap = store.filtered.taskMap;
  return scope.value.cells.map((cell: { key: string; day: number; inMonth: boolean }) => {
    const dayEvents = store.byDay.get(cell.key) || [];
    const summary = daySummary(dayEvents, taskMap);
    return { cell, summary };
  });
});

const dayAgenda = computed(() => daySummary(scope.value.scopeEvents, store.filtered.taskMap));

function cellTitle(cv: typeof cellViews.value[number]) {
  const { cell, summary } = cv;
  const statuses = CHIP_ORDER.filter(st => summary.statusCounts[st])
    .map(st => statusLabel(st) + ' ' + summary.statusCounts[st]);
  return [cell.key + ' ' + weekdayLabel(cell.key), summary.taskCount + ' 项任务 / ' + summary.eventCount + ' 条事件', ...statuses].join(' · ');
}
function cellClasses(cv: { cell: { key: string; inMonth: boolean } }) {
  return {
    out: !cv.cell.inMonth && store.view !== 'week',
    selected: cv.cell.key === store.selectedDay,
    today: cv.cell.key === store.todayKey,
  };
}
</script>

<template>
  <section class="calendar-panel" :class="'period-' + store.view" :aria-label="VIEW_ARIA[store.view] || '日历'">
    <div v-if="store.error" id="error-banner" class="error-banner">
      <span id="error-text">{{ store.error }}</span>
      <button type="button" class="btn" @click="store.refreshClick()">重试</button>
    </div>
    <div class="cal-head">
      <div class="month-nav" aria-label="时间范围切换">
        <h2 id="month-label" aria-live="polite">{{ scope.calLabel }}</h2>
        <button id="prev-month" type="button" aria-label="上一个时间段" @click="store.navigateCalendar(-1)"><Icon name="prev" /></button>
        <button id="next-month" type="button" aria-label="下一个时间段" @click="store.navigateCalendar(1)"><Icon name="next" /></button>
        <button id="today-btn" type="button" class="btn" @click="store.goToday()">今天</button>
      </div>
      <div class="view-switch" role="group" aria-label="日历视图">
        <button v-for="v in (['month', 'week', 'day'] as const)" :id="'view-' + v" :key="v" type="button"
          :class="{ active: store.view === v }" :aria-pressed="store.view === v"
          :title="{ month: '月视图', week: '周视图', day: '日视图' }[v]" @click="store.setView(v)">
          <Icon :name="v === 'month' ? 'calendar' : v" :size="16" />{{ { month: '月', week: '周', day: '日' }[v] }}
        </button>
      </div>
    </div>
    <div v-if="store.hasFilters" id="active-filters">
      <button v-if="store.filters.agent !== 'all'" type="button" @click="store.setAgentFilter('all')">{{ store.filters.agent }} <Icon name="close" :size="14" /></button>
      <button v-if="store.filters.project !== 'all'" type="button" @click="store.setProjectFilter('all')">{{ store.filters.project }} <Icon name="close" :size="14" /></button>
      <button v-if="store.filters.status && store.filters.status !== 'all'" type="button" @click="store.toggleStatus(store.filters.status)">{{ statusLabel(store.filters.status) }} <Icon name="close" :size="14" /></button>
      <button v-if="store.filters.query" id="search-banner" type="button" @click="store.clearSearch()">搜索「{{ store.filters.query }}」<Icon name="close" :size="14" /></button>
    </div>
    <div class="calendar-sheet">
      <div id="month-stats" class="stats-line">
        <span class="stat-pill"><Icon name="tasks" />{{ scope.scopePrefix }}任务 <b>{{ scope.stats.taskCount }}</b></span>
        <span class="stat-pill"><Icon name="activity" />{{ scope.scopePrefix }}事件 <b>{{ scope.stats.eventCount }}</b></span>
        <template v-for="st in STAT_PILL_ORDER" :key="st">
          <button v-if="scope.stats.currentStatusCounts[st]" type="button" class="stat-pill stat-status"
            :aria-pressed="store.filters.status === st" :title="'筛选当前' + statusLabel(st) + '的任务'" @click="store.toggleStatus(st)">
            <i class="stat-dot" :class="'b-' + st"></i>{{ statusLabel(st) }} <b>{{ scope.stats.currentStatusCounts[st] }}</b>
          </button>
        </template>
      </div>
      <div v-if="store.view === 'month'" class="weekdays" aria-hidden="true">
        <span>周一</span><span>周二</span><span>周三</span><span>周四</span><span>周五</span><span>周六</span><span>周日</span>
      </div>
      <div id="calendar-grid" class="grid" :class="'view-' + store.view">
        <template v-if="store.view === 'day'">
          <div class="day-agenda">
            <div class="agenda-head">
              <span class="section-eyebrow">当日日程</span>
              <span class="muted">按任务分组 · 点击任意记录查看完整时间线</span>
            </div>
            <div v-if="!dayAgenda.groups.length" class="empty">当天暂无工作记录</div>
            <div
              v-for="g in dayAgenda.groups"
              :key="g.taskId"
              class="agenda-card"
              :class="'acc-' + (g.currentStatus || g.latestStatus)"
            >
              <div class="card-title-row">
                <button type="button" class="task-link" title="查看完整时间线" @click="store.openTask(g.taskId)">{{ (g.task && g.task.title) || g.latestEvent.title || '(无标题)' }}</button>
                <StatusBadge :status="g.currentStatus || g.latestStatus" prefix="当前：" />
              </div>
              <div class="meta-row">
                <span class="tag">{{ g.latestEvent.agent || (g.task && g.task.agent) || '未知 Agent' }}</span>
                <span v-if="g.task && g.task.project" class="tag">项目：{{ g.task.project }}</span>
                <span v-else-if="g.latestEvent.project" class="tag">项目：{{ g.latestEvent.project }}</span>
              </div>
              <div
                v-for="e in g.events"
                :key="e.event_id"
                class="agenda-row"
                role="button"
                tabindex="0"
                :aria-label="'查看任务完整时间线：' + ((g.task && g.task.title) || g.latestEvent.title || '(无标题)')"
                @click="store.openTask(g.taskId)"
                @keydown.enter.prevent="store.openTask(g.taskId)"
                @keydown.space.prevent="store.openTask(g.taskId)"
              >
                <span class="event-time">{{ timeShanghai(e.occurred_at) }}</span>
                <span class="badge" :class="'st-' + e.status">{{ eventBadgeText(e) }}</span>
                <span class="agenda-summary">{{ e.summary || e.outcome || e.title || '(无摘要)' }}</span>
                <span v-if="e.late" class="flag">迟到</span>
              </div>
            </div>
          </div>
        </template>
        <template v-else>
          <button
            v-for="cv in cellViews"
            :key="cv.cell.key"
            type="button"
            class="day"
            :class="cellClasses(cv)"
            :data-date="cv.cell.key"
            :title="cellTitle(cv)"
            :aria-label="cellTitle(cv)"
            :aria-pressed="cv.cell.key === store.selectedDay ? 'true' : 'false'"
            @click="store.selectDay(cv.cell.key)"
          >
            <div class="day-top">
              <span v-if="store.view === 'week'" class="weekday">{{ weekdayLabel(cv.cell.key) }}</span>
              <span class="day-num">{{ cv.cell.day }}</span>
              <span v-if="cv.cell.key === store.todayKey" class="today-tag">今天</span>
            </div>
            <template v-if="cv.summary.taskCount">
              <div class="day-metrics">
                <span class="m-task">{{ cv.summary.taskCount }} 任务</span>
                <span class="m-event">{{ cv.summary.eventCount }} 事件</span>
              </div>
              <div class="day-chips">
                <template v-for="st in CHIP_ORDER" :key="st">
                  <span v-if="cv.summary.statusCounts[st]" class="mini-chip" :class="'b-' + st" :style="{ flexGrow: cv.summary.statusCounts[st] }">
                    <span class="sr-only">{{ cv.summary.statusCounts[st] }} {{ statusLabel(st) }}</span>
                  </span>
                </template>
              </div>
              <div v-if="store.view === 'week'" class="week-events">
                <span v-for="g in cv.summary.groups.slice(0, 2)" :key="g.taskId" class="week-event-row">
                  <i class="stat-dot" :class="'b-' + g.latestStatus"></i>
                  <span>{{ g.task?.title || g.latestEvent.title }}</span>
                  <time>{{ timeShanghai(g.latestEvent.occurred_at) }}</time>
                </span>
                <small v-if="cv.summary.taskCount > 2">另有 {{ cv.summary.taskCount - 2 }} 项任务</small>
              </div>
            </template>
            <div v-else-if="cv.cell.inMonth || store.view === 'week'" class="day-metrics muted">—</div>
          </button>
        </template>
      </div>
    </div>
    <ActivityChart v-if="!store.filters.query && store.view !== 'day'" />
  </section>
</template>
