<script setup lang="ts">
import { computed } from 'vue';
import { statusLabel } from '../core/calendar';

const props = defineProps<{ status?: string | null; prefix?: string }>();
const cls = computed(() => 'badge ' + (props.status ? 'st-' + props.status : 'neutral'));
const text = computed(() => (props.prefix || '') + statusLabel(props.status));
</script>

<template><span :class="cls">{{ text }}</span></template>