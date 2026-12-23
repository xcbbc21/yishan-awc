<script setup lang="ts">
import { computed } from 'vue';
import { useCalendarStore } from '../stores/calendar';
import type { WorkEvent } from '../types';

const props = defineProps<{ events: WorkEvent[] }>();
const store = useCalendarStore();
const ids = computed(() => props.events.map(e => String(e.event_id)));
const allChecked = computed(() => ids.value.length > 0 && ids.value.every(id => store.selectedEventIds.has(id)));
const selectedCount = computed(() => store.selectedEventIds.size);

function toggleAll(ev: Event) {
  store.selectAllEvents(ids.value, (ev.target as HTMLInputElement).checked);
}
</script>

<template>
  <div class="batch-bar">
    <label><input type="checkbox" :checked="allChecked" :disabled="ids.length === 0" @change="toggleAll"> 全选当前</label>
    <span class="batch-count">已选 {{ selectedCount }} 条</span>
    <button type="button" class="btn danger tiny" :disabled="selectedCount === 0" @click="store.batchDeleteSelected()">删除选中（{{ selectedCount }}）</button>
    <button type="button" class="btn ghost tiny" @click="store.exitBatch()">退出批量</button>
  </div>
</template>