<script setup lang="ts">
import { computed } from 'vue';
import { useCalendarStore } from '../stores/calendar';
import Icon from './Icon.vue';

const store = useCalendarStore();
const peak = computed(() => Math.max(1, ...store.hours.map(hour => hour.length)));
const clock = (h: number) => String(h).padStart(2, '0') + ':00';
</script>

<template>
  <section class="activity" aria-label="当日事件按小时分布">
    <div class="activity-head">
      <h3><Icon name="chart" />当日活动</h3>
      <span>{{ store.selectedDay.slice(5).replace('-', '/') }} · {{ store.dayEvents.length }} 条事件</span>
      <button v-if="store.selectedHour !== null" type="button" class="btn ghost" @click="store.selectHour(null)">查看全天</button>
      <span v-else class="zone" title="Asia/Shanghai"><span v-if="store.dayEvents.length">点击柱形筛选时段 · </span>上海时间</span>
    </div>
    <div class="hour-chart">
      <button v-for="(events, h) in store.hours" :key="h" type="button" class="hour"
        :disabled="!events.length" :class="{ populated: events.length, dim: store.selectedHour !== null && store.selectedHour !== h }"
        :aria-label="clock(h) + ' 至 ' + clock(h+1) + '，' + events.length + ' 条事件'"
        :aria-pressed="h === store.selectedHour" @click="store.selectHour(h)">
        <span class="bar-track">
          <span class="bar" :style="{ height: events.length / peak * 100 + '%' }"></span>
        </span>
        <span v-if="events.length" class="hour-tip">{{ clock(h) }} · {{ events.length }} 条</span>
        <span class="tick">{{ h % 3 === 0 ? clock(h) : '' }}</span>
      </button>
      <span v-if="!store.dayEvents.length" class="no-activity">当天暂无活动</span>
    </div>
  </section>
</template>
