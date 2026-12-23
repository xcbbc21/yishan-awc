<script setup lang="ts">
import { computed } from 'vue';
import { artifactLabel, artifactsOf, validateArtifactUrl } from '../core/calendar';
import type { WorkEvent } from '../types';

const props = defineProps<{ event: WorkEvent }>();

const artifacts = computed(() => artifactsOf(props.event).map(a => {
  const label = artifactLabel(a);
  const rawUrl = typeof a.url === 'string' ? a.url : (typeof a.href === 'string' ? a.href : null);
  const safe = validateArtifactUrl(rawUrl);
  return { label, rawUrl, safe };
}));
</script>

<template>
  <div v-if="event.summary" class="event-summary">{{ event.summary }}</div>
  <div v-if="event.outcome" class="kv"><b>成果</b>{{ event.outcome }}</div>
  <div v-if="event.blocker" class="kv"><b>阻塞原因</b>{{ event.blocker }}</div>
  <div v-if="event.next_action" class="kv"><b>下一步</b>{{ event.next_action }}</div>
  <div v-if="artifacts.length" class="artifacts">
    <span class="arts-label">产出：</span>
    <template v-for="(a, idx) in artifacts" :key="idx">
      <a
        v-if="a.safe"
        class="artifact-link"
        :href="a.safe"
        :target="a.safe.startsWith('mailto:') ? undefined : '_blank'"
        :rel="a.safe.startsWith('mailto:') ? undefined : 'noopener noreferrer'"
      >{{ a.label || a.safe }}</a>
      <span v-else class="artifact-text" :title="a.rawUrl ? '链接协议不受支持，已按纯文本显示' : undefined">{{ a.label || '（无标题产出）' }}</span>
    </template>
  </div>
  <div v-if="event.late || event.applied === false" class="flag">迟到事件：已保留历史，未更新任务最新快照</div>
</template>