<script setup lang="ts">
import { computed } from 'vue';
const props = defineProps<{ name: string }>();
const colors: Record<string, string> = {
  Codex: '#26293b', ChatGPT: '#089678', Gemini: '#427df1', Antigravity: '#e07030',
  WorkBuddy: '#8553d8', '豆包': '#198bca', Claude: '#c8633e',
};
const color = computed(() => colors[props.name] || '#637088');
</script>
<template>
  <span class="agent-mark" :style="{ '--agent': color }" aria-hidden="true">
    <svg v-if="name === 'Gemini'" viewBox="0 0 20 20" fill="currentColor"><path d="M10 0Q11 9 20 10 11 11 10 20 9 11 0 10 9 9 10 0"/></svg>
    <svg v-else-if="name === 'Codex'" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="m3 5 5 5-5 5m7 0h7"/></svg>
    <svg v-else-if="name === 'ChatGPT'" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.4"><ellipse v-for="i in 3" :key="i" :transform="'rotate(' + i*60 + ' 10 10)'" cx="10" cy="10" rx="4.5" ry="8.5"/></svg>
    <svg v-else-if="name === '豆包'" viewBox="0 0 20 20" fill="currentColor"><path d="M10 2C-1 2-1 14 5 15l-1 4 6-3C22 16 22 2 10 2"/><path stroke="white" stroke-width="2" stroke-linecap="round" d="M7.5 8v2m5-2v2"/></svg>
    <template v-else>{{ name.slice(0, 1).toUpperCase() }}</template>
  </span>
</template>
