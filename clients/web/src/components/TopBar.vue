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
    <div class="search-wrap" :class="{ 'semantic-active': store.searchMode === 'semantic' }" role="search">
      <Icon :name="store.searchMode === 'semantic' ? 'sparkles' : 'search'" />
      <input
        v-if="store.searchMode === 'keyword'"
        ref="search"
        id="search-input"
        type="search"
        placeholder="搜索任务、摘要或成果"
        aria-label="搜索标题、摘要或成果"
        autocomplete="off"
        :value="store.searchInput"
        @input="store.onSearchInput(($event.target as HTMLInputElement).value)"
        @keydown.esc.prevent="store.clearSearch()"
      >
      <input
        v-else
        ref="search"
        id="search-input"
        type="search"
        placeholder="用自然语言提问，回车发起 AI 语义查询…"
        aria-label="自然语言 AI 语义查询"
        autocomplete="off"
        :value="store.semanticInput"
        @input="store.semanticInput = ($event.target as HTMLInputElement).value"
        @keydown.enter.prevent="store.runSemanticSearch()"
        @keydown.esc.prevent="store.clearSemanticSearch()"
      >
      <button
        v-if="store.searchMode === 'keyword' && store.searchInput"
        id="search-clear"
        type="button"
        aria-label="清除搜索"
        @click="store.clearSearch()"
      ><Icon name="close" /></button>
      <button
        v-else-if="store.searchMode === 'semantic' && (store.semanticInput || store.semanticResult)"
        id="search-clear"
        type="button"
        aria-label="清除语义查询"
        @click="store.clearSemanticSearch()"
      ><Icon name="close" /></button>
      <kbd v-else-if="store.searchMode === 'keyword'">/</kbd>
      <button
        v-if="store.searchMode === 'semantic'"
        id="semantic-submit-btn"
        type="button"
        class="btn primary tiny semantic-submit"
        :disabled="store.semanticLoading || !store.semanticInput.trim()"
        @click="store.runSemanticSearch()"
      >{{ store.semanticLoading ? '查询中' : 'AI 查询' }}</button>
      <div class="search-mode-switch" role="tablist" aria-label="搜索模式">
        <button
          id="search-mode-keyword"
          type="button"
          role="tab"
          :aria-selected="store.searchMode === 'keyword'"
          :class="{ active: store.searchMode === 'keyword' }"
          @click="store.setSearchMode('keyword')"
        >关键词</button>
        <button
          id="search-mode-semantic"
          type="button"
          role="tab"
          :aria-selected="store.searchMode === 'semantic'"
          :class="{ active: store.searchMode === 'semantic' }"
          @click="store.setSearchMode('semantic')"
        ><Icon name="sparkles" :size="12" />AI 语义</button>
      </div>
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
        title="Agent 准入、管理员账号与 AI 模型配置" @click="store.openAgentsModal('agents')">
        <Icon name="shield" /><span>系统管理</span>
        <span v-if="store.pendingAgentCount" class="pending-badge">{{ store.pendingAgentCount }}</span>
      </button>
      <button v-else-if="!store.authRequired && store.loaded" id="llm-config-btn" type="button" class="btn agents-btn"
        title="配置自定义 LLM 模型厂商" @click="store.openAgentsModal('llm')">
        <Icon name="cpu" /><span>AI 模型</span>
      </button>
      <button v-if="store.authRequired" id="key-btn" type="button" class="btn ghost" @click="store.showGate(true)">{{ store.loaded ? '重新登录' : '登录' }}</button>
      <button v-if="store.authRequired && store.loaded" id="logout-btn" type="button" class="btn ghost" @click="store.logout()">退出登录</button>
    </div>
    <button type="button" class="btn filter-trigger" :class="{ active: store.hasFilters }" @click="$emit('filters')"><Icon name="filter" />筛选</button>
  </header>
</template>
