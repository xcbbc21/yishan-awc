<script setup lang="ts">
import { computed, ref, watch } from 'vue';
import { useCalendarStore } from '../stores/calendar';
import Icon from './Icon.vue';
import AgentMark from './AgentMark.vue';

const store = useCalendarStore();
defineEmits<{ close: [] }>();

const OPEN_PAGE = 30;
const openLimit = ref(OPEN_PAGE);
watch(() => [store.filters.agent, store.filters.project, store.filters.status, store.filters.query], () => {
  openLimit.value = OPEN_PAGE;
});
const visibleOpenTasks = computed(() => store.openTasks.slice(0, openLimit.value));
const remainingOpenTasks = computed(() => Math.max(0, store.openTasks.length - openLimit.value));
</script>

<template>
  <aside class="panel sidebar" aria-label="筛选与未结事项">
    <div class="side-head">
      <h2><Icon name="filter" />筛选</h2>
      <button id="clear-filters" type="button" class="btn ghost" :disabled="!store.hasFilters" @click="store.clearFilters()">重置</button>
      <button class="close-filters btn" type="button" aria-label="关闭筛选" @click="$emit('close')"><Icon name="close" /></button>
    </div>
    <h3>Agent <small>全部日期</small></h3>
    <div id="agent-chips" class="chips">
      <button type="button" class="chip" :class="{ active: store.filters.agent === 'all' }"
        :aria-pressed="store.filters.agent === 'all'" @click="store.setAgentFilter('all')">
        <span class="all-agents"><Icon name="grid" :size="18" /></span>全部 Agent<span class="count">{{ store.totalTasks }}</span>
      </button>
      <button v-for="[name, count] in store.filterOpts.agents" :key="name" type="button" class="chip"
        :class="{ active: store.filters.agent === name }" :aria-pressed="store.filters.agent === name"
        @click="store.setAgentFilter(store.filters.agent === name ? 'all' : name)">
        <AgentMark :name="name" /><span class="agent-name">{{ name }}</span><span class="count">{{ count }}</span>
      </button>
    </div>
    <h3>任务状态 <small>全部日期</small></h3>
    <div class="chips status-chips">
      <button v-for="st in store.STATUSES" :key="st" type="button" class="chip" :class="{ active: store.filters.status === st }"
        :aria-pressed="store.filters.status === st" :data-status="st" @click="store.toggleStatus(st)">
        <i class="stat-dot" :class="'b-' + st"></i>{{ store.statusLabel(st) }}
        <span class="count">{{ store.statusTotals[st] }}</span>
      </button>
    </div>
    <h3 class="open-heading"><Icon name="inbox" />未结事项 <span id="open-count">{{ store.openTasks.length }}</span></h3>
    <div id="open-list">
      <div v-if="!store.openTasks.length" class="muted">{{ store.loaded ? '暂无未结事项' : '连接后显示' }}</div>
      <button v-for="item in visibleOpenTasks" :key="item.task.task_id" type="button" class="open-item"
        :aria-label="'查看任务：' + item.task.title" @click="store.openTask(item.task.task_id); $emit('close')">
        <span class="open-title">{{ item.task.title || '(无标题)' }}</span>
        <span class="open-meta"><i class="stat-dot" :class="'b-' + item.task.status"></i>{{ item.task.agent }} · {{ item.crossDay ? '已持续 ' + item.elapsedDays + ' 天' : '今天' }}</span>
        <span v-if="item.task.next_action" class="open-next">下一步：{{ item.task.next_action }}</span>
      </button>
      <button v-if="remainingOpenTasks > 0" type="button" class="btn ghost card-more" @click="openLimit += OPEN_PAGE">
        显示更多未结事项（剩余 {{ remainingOpenTasks }} 项）
      </button>
    </div>
    <button class="apply-filters btn primary" type="button" @click="$emit('close')">查看结果</button>
  </aside>
</template>
