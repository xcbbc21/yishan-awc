<script setup lang="ts">
import { onMounted, ref } from 'vue';
import { useCalendarStore } from '../stores/calendar';

const store = useCalendarStore();
const inputEl = ref<HTMLInputElement | null>(null);

function onOverlayKeydown(ev: KeyboardEvent) {
  if (ev.key === 'Escape' && store.gateCancellable) {
    ev.preventDefault();
    store.hideGate();
  }
}

onMounted(() => {
  inputEl.value?.focus();
});
</script>

<template>
  <div id="key-gate" class="overlay" role="dialog" aria-modal="true" aria-labelledby="gate-title" @keydown="onOverlayKeydown">
    <div class="gate">
      <div class="gate-brand">
        <span class="logo" aria-hidden="true">一</span>
        <div>
          <h2 id="gate-title">登录 Yishan_AWC</h2>
          <p id="gate-desc" class="gate-desc">登录后保存可撤销的会话 Token，默认 30 天有效</p>
        </div>
      </div>
      <label class="sr-only" for="gate-username">管理员账号</label>
      <input
        id="gate-username"
        v-model="store.gateUsername"
        type="text"
        placeholder="管理员账号（默认 admin / superadmin）"
        autocomplete="username"
        style="margin-bottom: 10px;"
        @keydown.enter="inputEl?.focus()"
      >
      <label class="sr-only" for="gate-input">管理员密码</label>
      <input
        id="gate-input"
        ref="inputEl"
        v-model="store.gateInput"
        type="password"
        placeholder="请输入管理员密码"
        autocomplete="current-password"
        aria-describedby="gate-desc"
        :aria-invalid="store.gateError ? 'true' : 'false'"
        @keydown.enter="store.submitKey()"
      >
      <div id="gate-error" class="gate-error" role="alert">{{ store.gateError }}</div>
      <div class="gate-actions">
        <button v-if="store.gateCancellable" id="gate-cancel" type="button" class="btn" @click="store.hideGate()">取消</button>
        <button id="gate-submit" type="button" class="btn primary" @click="store.submitKey()">登录</button>
      </div>
      <p class="gate-tip">支持 <code>admin</code>、<code>superadmin</code> 或已创建的管理员账号登录</p>
    </div>
  </div>
</template>