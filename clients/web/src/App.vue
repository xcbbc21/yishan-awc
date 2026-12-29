<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue';
import { useCalendarStore } from './stores/calendar';
import TopBar from './components/TopBar.vue';
import SidebarPanel from './components/SidebarPanel.vue';
import CalendarPanel from './components/CalendarPanel.vue';
import DetailPanel from './components/DetailPanel.vue';
import KeyGate from './components/KeyGate.vue';
import AgentAdminModal from './components/AgentAdminModal.vue';

const store = useCalendarStore();
const filterDialog = ref<HTMLDialogElement>();
const narrow = window.matchMedia('(max-width: 1150px)');
const compact = ref(narrow.matches);
function updateLayout() {
  filterDialog.value?.close();
  compact.value = narrow.matches;
}
let resizeObserver: ResizeObserver | null = null;

function syncTopbarHeight() {
  const tb = document.querySelector('.topbar');
  if (!tb) return;
  document.documentElement.style.setProperty('--topbar-h', Math.ceil(tb.getBoundingClientRect().height) + 'px');
}

onMounted(async () => {
  narrow.addEventListener('change', updateLayout);
  syncTopbarHeight();
  window.addEventListener('resize', syncTopbarHeight);
  if (typeof ResizeObserver !== 'undefined') {
    const tb = document.querySelector('.topbar');
    if (tb) {
      resizeObserver = new ResizeObserver(syncTopbarHeight);
      resizeObserver.observe(tb);
    }
  }
  await store.start();
});

onBeforeUnmount(() => {
  narrow.removeEventListener('change', updateLayout);
  window.removeEventListener('resize', syncTopbarHeight);
  if (resizeObserver) resizeObserver.disconnect();
  store.stop();
});
</script>

<template>
  <div :inert="store.gateVisible || store.agentsModalOpen">
    <TopBar @filters="filterDialog?.showModal()" />
    <div class="layout" :class="{ 'detail-first': store.detailMode === 'search' || store.detailMode === 'semantic' || store.detailMode === 'task' }">
      <dialog v-if="compact" ref="filterDialog" aria-label="筛选和未结事项" @click.self="filterDialog?.close()">
        <SidebarPanel @close="filterDialog?.close()" />
      </dialog>
      <SidebarPanel v-else />
      <CalendarPanel />
      <DetailPanel />
    </div>
  </div>
  <AgentAdminModal v-if="store.agentsModalOpen" />
  <KeyGate v-if="store.gateVisible" />
</template>