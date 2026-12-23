<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import { useCalendarStore } from '../stores/calendar';
import Icon from './Icon.vue';

defineEmits<{ filters: [] }>();
const store = useCalendarStore();
const connection = computed(() => store.statusText.split(/[（·]/)[0].trim());
const search = ref<HTMLInputElement>();
function focusSearch(event: KeyboardEvent) {
  if (event.key !== '/' || event.metaKey || event.ctrlKey || event.altKey || store.gateVisible ||
    document.querySelector('dialog[open]') || (event.target as HTMLElement)?.closest('input, textarea, select, [contenteditable]')) return;
  event.preventDefault();
  search.value?.focus();
}
onMounted(() => window.addEventListener('keydown', focusSearch));
onBeforeUnmount(() => window.removeEventListener('keydown', focusSearch));
</script>

<template>
  <header class="topbar">
    <div class="brand">
      <img src="/yishan.svg" alt="" width="34" height="34">
      <h1>Yishan_AWC</h1>
    </div>
    <div class="search-wrap" role="search">
      <Icon name="search" />
      <input ref="search" id="search-input" type="search" placeholder="搜索任务、摘要或成果" aria-label="搜索标题、摘要或成果"
        autocomplete="off" :value="store.searchInput" @input="store.onSearchInput(($event.target as HTMLInputElement).value)"
        @keydown.esc.prevent="store.clearSearch()">
      <button v-if="store.searchInput" id="search-clear" type="button" aria-label="清除搜索" @click="store.clearSearch()"><Icon name="close" /></button>
      <kbd v-else>/</kbd>
    </div>
    <div class="controls">
      <span class="status-line" role="status" :title="store.statusText">
        <span id="status-dot" class="dot" :class="store.statusKind"></span>
        <span id="status-text">{{ connection }}<span class="sr-only">{{ store.statusText.slice(connection.length) }}</span></span>
      </span>
      <label class="auto-refresh" title="每 60 秒刷新一次">
        <input id="auto-refresh" v-model="store.autoRefresh" type="checkbox" role="switch" aria-label="每 60 秒自动刷新">
        <span>自动刷新</span>
      </label>
      <button id="refresh-btn" type="button" class="btn refresh-btn" :class="{ spinning: store.loading || store.refreshing }"
        title="刷新数据" aria-label="刷新数据" @click="store.refreshClick()"><Icon name="refresh" /><span>刷新</span></button>
      <button v-if="store.authRequired && store.loaded" id="agents-btn" type="button" class="btn agents-btn"
        title="Agent 准入审批与白名单管理" @click="store.openAgentsModal()">
        <Icon name="shield" /><span>Agent 准入</span>
        <span v-if="store.pendingAgentCount" class="pending-badge">{{ store.pendingAgentCount }}</span>
      </button>
      <button v-if="store.authRequired" id="key-btn" type="button" class="btn ghost" @click="store.showGate(true)">{{ store.loaded ? '重新登录' : '登录' }}</button>
      <button v-if="store.authRequired && store.loaded" id="logout-btn" type="button" class="btn ghost" @click="store.logout()">退出登录</button>
    </div>
    <button type="button" class="btn filter-trigger" :class="{ active: store.hasFilters }" @click="$emit('filters')"><Icon name="filter" />筛选</button>
  </header>
</template>
