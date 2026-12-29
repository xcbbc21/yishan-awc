<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue';
import { useCalendarStore } from '../stores/calendar';
import Icon from './Icon.vue';
import { weekdayLabel, parseKey } from '../core/calendar';
import DayDetail from './DayDetail.vue';
import SearchDetail from './SearchDetail.vue';
import SemanticSearchDetail from './SemanticSearchDetail.vue';
import TaskDetail from './TaskDetail.vue';

const store = useCalendarStore();
const panel = ref<HTMLElement | null>(null);

const detailTitle = computed(() => {
  if (store.detailMode === 'task') return '任务详情';
  if (store.detailMode === 'semantic') return 'AI 语义查询';
  if (store.detailMode === 'search') return '搜索结果';
  if (store.detailMode === 'loading') return '工作详情';
  const date = parseKey(store.selectedDay);
  return date ? date.m + '月' + date.d + '日' : '当日工作';
});

const detailSubtitle = computed(() => {
  if (store.detailMode === 'task') return '任务摘要与完整时间线';
  if (store.detailMode === 'semantic') {
    if (store.semanticLoading) return '正在理解语义并检索历史记录…';
    if (store.semanticResult) return `匹配 ${store.semanticResult.total} 项任务 · ${store.semanticResult.model}`;
    return '自然语言理解与智能总结';
  }
  if (store.detailMode === 'search') return '全部日期 · ' + store.searchTotal + ' 项任务';
  if (store.detailMode === 'loading') return '加载中…';
  const s = store.detailDaySummary;
  return s.taskCount + ' 项任务 · ' + s.eventCount + ' 条事件';
});

const canBatch = computed(() => store.detailMode === 'task' ? store.selectedTaskEvents.length :
  store.detailMode === 'day' && store.detailDayEvents.length);
const hourLabel = computed(() => String(store.selectedHour).padStart(2, '0') + ':00 – ' +
  String(Number(store.selectedHour) + 1).padStart(2, '0') + ':00');

// 记录列表项在视口中的位置。返回时按任务定位，刷新导致列表重排也能接着看。
let origin: { id: string; top: number } | undefined;
function rememberOrigin(event: MouseEvent) {
  const card = (event.target as HTMLElement).closest<HTMLElement>('[data-task-id]');
  if (card?.dataset.taskId) origin = { id: card.dataset.taskId, top: card.getBoundingClientRect().top };
}
async function backToList() {
  store.backToDay();
  await nextTick();
  if (!origin || !panel.value) return;
  const card = panel.value.querySelector<HTMLElement>('[data-task-id="' + CSS.escape(origin.id) + '"]');
  if (card) {
    const delta = card.getBoundingClientRect().top - origin.top;
    if (window.matchMedia('(max-width: 860px)').matches) window.scrollBy(0, delta);
    else panel.value.scrollTop += delta;
    card.querySelector<HTMLElement>('.task-link')?.focus({ preventScroll: true });
  }
  origin = undefined;
}

watch(() => [store.detailMode, store.selectedDay, store.selectedTaskId, store.selectedHour,
  store.filters.query, store.filters.agent, store.filters.project, store.filters.status, store.latestFirst],
  () => {
    if (store.selectedTaskId && origin?.id !== store.selectedTaskId) origin = undefined;
    if (panel.value) panel.value.scrollTop = 0;
    if (window.matchMedia('(max-width: 860px)').matches && (store.selectedTaskId || store.selectedHour !== null)) {
      panel.value?.scrollIntoView({ block: 'start' });
    }
  }, { flush: 'post' },
);
</script>

<template>
  <aside ref="panel" class="panel detail-panel" aria-label="每日工作与任务详情">
    <div class="detail-head">
      <div class="detail-top">
        <h2 id="detail-title">{{ detailTitle }}</h2>
        <template v-if="store.detailMode === 'day'">
          <span class="weekday">{{ weekdayLabel(store.selectedDay) }}</span>
          <span v-if="store.todayKey === store.selectedDay" class="today-label">今天</span>
        </template>
        <button v-if="store.selectedTaskId" id="back-btn" type="button" class="btn tiny" @click="backToList">
          <Icon name="prev" :size="14" />{{ store.searchMode === 'semantic' ? '返回语义结果' : (store.filters.query ? '返回搜索结果' : '返回当日') }}
        </button>
      </div>
      <button v-if="store.selectedHour !== null && !store.selectedTaskId" type="button" class="hour-label" @click="store.selectHour(null)">{{ hourLabel }} <Icon name="close" :size="14" /></button>
      <div class="detail-tools">
        <span id="detail-subtitle" aria-live="polite">{{ detailSubtitle }}</span>
        <button v-if="store.detailMode === 'day' && store.detailDaySummary.taskCount > 1 && !store.batchMode"
          class="btn tiny ghost" type="button" :aria-pressed="store.latestFirst" title="切换状态优先或按最新事件排序" @click="store.latestFirst = !store.latestFirst">
          <Icon name="sort" :size="15" />{{ store.latestFirst ? '最新优先' : '状态优先' }}
        </button>
        <button v-if="canBatch && !store.batchMode" id="batch-btn" type="button" class="btn tiny ghost batch-toggle"
          title="批量选择并删除日志" @click="store.toggleBatchMode()"><Icon name="batch" :size="15" />批量</button>
      </div>
    </div>
    <div id="detail-content" @click.capture="rememberOrigin">
      <div v-if="store.detailMode === 'loading'" class="loading-line">正在加载…</div>
      <TaskDetail v-else-if="store.detailMode === 'task'" />
      <SemanticSearchDetail v-else-if="store.detailMode === 'semantic'" />
      <SearchDetail v-else-if="store.detailMode === 'search'" />
      <DayDetail v-else />
    </div>
  </aside>
</template>