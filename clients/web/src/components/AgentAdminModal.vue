<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue';
import { useCalendarStore } from '../stores/calendar';
import type { AgentRecord, AgentStatus } from '../types';
import AgentMark from './AgentMark.vue';
import Icon from './Icon.vue';

type FilterTab = 'pending' | 'approved' | 'inactive' | 'all';

const store = useCalendarStore();
const tab = ref<FilterTab>(store.pendingAgentCount > 0 ? 'pending' : 'all');

const counts = computed(() => {
  const list = store.agentList;
  return {
    pending: list.filter(a => a.status === 'pending').length,
    approved: list.filter(a => a.status === 'approved').length,
    inactive: list.filter(a => a.status === 'rejected' || a.status === 'revoked').length,
    all: list.length,
  };
});

const visibleAgents = computed<AgentRecord[]>(() => {
  const list = store.agentList;
  if (tab.value === 'pending') return list.filter(a => a.status === 'pending');
  if (tab.value === 'approved') return list.filter(a => a.status === 'approved');
  if (tab.value === 'inactive') return list.filter(a => a.status === 'rejected' || a.status === 'revoked');
  return list;
});

function statusText(status: AgentStatus): string {
  switch (status) {
    case 'pending': return '待审批';
    case 'approved': return '已批准';
    case 'rejected': return '已拒绝';
    case 'revoked': return '已吊销';
  }
}

function statusClass(status: AgentStatus): string {
  switch (status) {
    case 'pending': return 'st-blocked';
    case 'approved': return 'st-completed';
    case 'rejected': return 'st-failed';
    case 'revoked': return 'st-cancelled';
  }
}

function roleLabel(role: string): string {
  if (role === 'super_admin') return '超级管理员';
  if (role === 'admin') return '管理员';
  return role || '管理员';
}

function onKeydown(ev: KeyboardEvent) {
  if (ev.key === 'Escape') {
    ev.preventDefault();
    store.closeAgentsModal();
  }
}

onMounted(() => window.addEventListener('keydown', onKeydown));
onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown));
</script>

<template>
  <div id="agents-modal" class="overlay" role="dialog" aria-modal="true" aria-labelledby="agents-modal-title"
    @click.self="store.closeAgentsModal()">
    <div class="admin-modal">
      <div class="admin-modal-head">
        <div>
          <h2 id="agents-modal-title">Agent 准入管理</h2>
          <p class="admin-modal-sub">
            审批通过的 Agent 才可向当前实例上报工作日志
            <span v-if="store.userName"> · 当前身份：{{ store.userName }}（{{ roleLabel(store.userRole) }}）</span>
          </p>
        </div>
        <div class="admin-modal-head-actions">
          <button type="button" class="btn refresh-btn" :class="{ spinning: store.agentsLoading }"
            :disabled="store.agentsLoading" @click="store.loadAgents()">
            <Icon name="refresh" /><span>刷新</span>
          </button>
          <button type="button" class="btn ghost icon-only" aria-label="关闭" @click="store.closeAgentsModal()">
            <Icon name="close" />
          </button>
        </div>
      </div>

      <div class="admin-tabs" role="tablist" aria-label="按审批状态筛选">
        <button type="button" role="tab" :aria-selected="tab === 'pending'" :class="{ active: tab === 'pending' }"
          @click="tab = 'pending'">待审批 <span class="tab-count">{{ counts.pending }}</span></button>
        <button type="button" role="tab" :aria-selected="tab === 'approved'" :class="{ active: tab === 'approved' }"
          @click="tab = 'approved'">已批准 <span class="tab-count">{{ counts.approved }}</span></button>
        <button type="button" role="tab" :aria-selected="tab === 'inactive'" :class="{ active: tab === 'inactive' }"
          @click="tab = 'inactive'">已拒绝 / 吊销 <span class="tab-count">{{ counts.inactive }}</span></button>
        <button type="button" role="tab" :aria-selected="tab === 'all'" :class="{ active: tab === 'all' }"
          @click="tab = 'all'">全部 <span class="tab-count">{{ counts.all }}</span></button>
      </div>

      <div v-if="store.agentsError" class="error-banner" role="alert">
        <span>{{ store.agentsError }}</span>
        <button type="button" class="btn tiny" @click="store.loadAgents()">重试</button>
      </div>

      <div class="admin-modal-body">
        <div v-if="store.agentsLoading && !store.agentList.length" class="empty">正在加载 Agent 白名单…</div>
        <div v-else-if="!visibleAgents.length" class="empty">
          <b>{{ tab === 'pending' ? '当前没有待审批的 Agent 申请' : '暂无符合条件的 Agent 记录' }}</b>
          新 Agent 运行 <code>scripts/onboard.py</code> 提交注册后，会出现在这里等待你批准。
          <div style="margin-top: 10px;">
            <a href="/agent-onboarding.md" target="_blank" rel="noopener noreferrer" class="artifact-link">查看当前实例的 Agent 接入指引 →</a>
          </div>
        </div>
        <div v-else class="agent-admin-list">
          <article v-for="item in visibleAgents" :key="item.agent_id" class="agent-admin-card">
            <div class="agent-admin-main">
              <div class="agent-admin-title-row">
                <AgentMark :name="item.agent_name" />
                <strong class="agent-admin-name">{{ item.agent_name }}</strong>
                <span v-if="item.instance_label" class="tag">{{ item.instance_label }}</span>
                <span class="badge" :class="statusClass(item.status)">{{ statusText(item.status) }}</span>
              </div>
              <p v-if="item.note" class="agent-admin-note">留言：{{ item.note }}</p>
              <div class="meta-row">
                <span>申请时间：{{ store.dateTimeShanghai(item.created_at) }}</span>
                <span v-if="item.decided_by">· 处理人：{{ item.decided_by }}</span>
                <span v-if="item.decided_at">（{{ store.dateTimeShanghai(item.decided_at) }}）</span>
                <span v-if="item.last_seen_at">· 最近上报：{{ store.dateTimeShanghai(item.last_seen_at) }}</span>
              </div>
              <div class="meta-row">
                <span class="tag mono">ID: {{ item.agent_id }}</span>
              </div>
            </div>
            <div class="agent-admin-actions">
              <template v-if="item.status === 'pending'">
                <button type="button" class="btn primary" :disabled="store.agentsBusyId === item.agent_id"
                  @click="store.approveAgent(item.agent_id)">批准</button>
                <button type="button" class="btn danger" :disabled="store.agentsBusyId === item.agent_id"
                  @click="store.rejectAgent(item.agent_id)">拒绝</button>
              </template>
              <button v-else-if="item.status === 'approved'" type="button" class="btn danger"
                :disabled="store.agentsBusyId === item.agent_id"
                @click="store.revokeAgent(item.agent_id, item.instance_label ? `${item.agent_name} (${item.instance_label})` : item.agent_name)">吊销</button>
              <button v-if="store.isSuperAdmin" type="button" class="btn ghost danger-text"
                :disabled="store.agentsBusyId === item.agent_id"
                @click="store.deleteAgent(item.agent_id, item.instance_label ? `${item.agent_name} (${item.instance_label})` : item.agent_name)">删除</button>
            </div>
          </article>
        </div>
      </div>
    </div>
  </div>
</template>
