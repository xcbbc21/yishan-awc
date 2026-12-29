<script setup lang="ts">
const paths = {
  calendar: 'M5 5h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V7q0-2 2-2ZM7 3v4m10-4v4M3 10h18M8 14h1m3 0h1m3 0h1M8 17h1m3 0h1',
  week: 'M5 4h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V6q0-2 2-2ZM3 9h18M9 9v11m6-11v11',
  day: 'M5 4h14q2 0 2 2v12q0 2-2 2H5q-2 0-2-2V6q0-2 2-2ZM7 9h10M7 14h6',
  prev: 'm14.5 6-6 6 6 6', next: 'm9.5 6 6 6-6 6', down: 'm6 9 6 6 6-6',
  grid: 'M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z',
  refresh: 'M20 11a8 8 0 1 0-2 6.3M20 5v6h-6',
  search: 'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0ZM16 16l5 5',
  filter: 'M3 7h4m4 0h10M3 17h10m4 0h4M7 5h4v4H7zM13 15h4v4h-4z',
  tasks: 'M9 5H6q-2 0-2 2v12q0 2 2 2h12q2 0 2-2V7q0-2-2-2h-3M9 3h6v4H9zM8.5 14l2.5 2.5 5-5',
  activity: 'M2 12h5l3-8 4 16 3-8h5',
  chart: 'M4 20V10m5 10V4m6 16v-7m5 7V7',
  clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 7v5l3 2',
  sort: 'M3 6h10M3 11h7m-7 5h4m10-11v14m-4-4 4 4 4-4',
  check: 'm4 12 5 5L20 6', close: 'm6 6 12 12M6 18 18 6',
  copy: 'M9 9h10q1 0 1 1v10q0 1-1 1H9q-1 0-1-1V10q0-1 1-1ZM5 15H4q-1 0-1-1V4q0-1 1-1h10q1 0 1 1v1',
  external: 'M14 4h6v6M10 14 20 4M18 13v5q0 2-2 2H6q-2 0-2-2V8q0-2 2-2h5',
  batch: 'M8 8h12v12H8zM4 15V4h11m-4 10 2 2 4-4',
  inbox: 'M3 13l3-9h12l3 9v6q0 1-1 1H4q-1 0-1-1zM3 13h6l1 2h4l1-2h6',
  folder: 'M3 6q0-1 1-1h6l2 2h8q1 0 1 1v10q0 1-1 1H4q-1 0-1-1z',
  shield: 'M12 3l7 3v6c0 4.5-3 7.8-7 9-4-1.2-7-4.5-7-9V6l7-3Zm-2.5 9.2 1.8 1.8 3.7-3.8',
  sparkles: 'M12 3l1.6 4.8a2 2 0 0 0 1.3 1.3L19.7 10.7l-4.8 1.6a2 2 0 0 0-1.3 1.3L12 18.4l-1.6-4.8a2 2 0 0 0-1.3-1.3L4.3 10.7l4.8-1.6a2 2 0 0 0 1.3-1.3L12 3ZM19 16l.8 2.2L22 19l-2.2.8L19 22l-.8-2.2L16 19l2.2-.8L19 16Z',
  cpu: 'M9 9h6v6H9zM5 7a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v10a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V7ZM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3M19 9h3m-3 6h3',
};
defineProps<{ name: keyof typeof paths; size?: number }>();
</script>

<template>
  <svg :width="size || 17" :height="size || 17" viewBox="0 0 24 24" fill="none" stroke="currentColor"
    stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path :d="paths[name]" />
  </svg>
</template>
