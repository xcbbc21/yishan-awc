<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { api, ApiError } from '../api/client';
import { useCalendarStore } from '../stores/calendar';
import type { AdminModalSection, AdminRole, AdminUserItem, AgentRecord, AgentStatus } from '../types';
import AgentMark from './AgentMark.vue';
import Icon from './Icon.vue';
import LlmProvidersSection from './LlmProvidersSection.vue';

type FilterTab = 'pending' | 'approved' | 'inactive' | 'all';

const store = useCalendarStore();
const section = ref<AdminModalSection>(store.adminModalInitialSection || (store.authRequired ? 'agents' : 'llm'));
const tab = ref<FilterTab>(store.pendingAgentCount > 0 ? 'pending' : 'all');

interface OnboardingEntry {
  url: string;
  label: string;
  isPrimary: boolean;
  isHttps: boolean;
}

const copiedUrl = ref('');
const copyError = ref('');
let copyTimer: ReturnType<typeof setTimeout> | null = null;

const onboardingEntries = computed<OnboardingEntry[]>(() => {
  const originUrl = typeof window !== 'undefined' ? `${window.location.origin}/agent-onboarding.md` : '';
  const candidates: string[] = [];
  const pushUnique = (raw: string) => {
    const val = (raw || '').trim();
    if (val && !candidates.includes(val)) candidates.push(val);
  };
  pushUnique(store.onboardingUrl || originUrl);
  pushUnique(store.fallbackOnboardingUrl);
  if (store.onboardingUrl && originUrl && originUrl !== store.onboardingUrl) {
    pushUnique(originUrl);
  }
  candidates.sort((a, b) => {
    const aHttps = a.startsWith('https://') ? 0 : 1;
    const bHttps = b.startsWith('https://') ? 0 : 1;
    return aHttps - bHttps;
  });
  const hasHttps = candidates.some(u => u.startsWith('https://'));
  return candidates.map(url => {
    const isHttps = url.startsWith('https://');
    if (isHttps) {
      return { url, label: '首选 · HTTPS + 域名', isPrimary: true, isHttps: true };
    }
    if (!store.authRequired) {
      return { url, label: '本地地址', isPrimary: true, isHttps: false };
    }
    if (hasHttps) {
      return { url, label: '备选 · HTTP + IP', isPrimary: false, isHttps: false };
    }
    return { url, label: 'HTTP + IP（备选/内网）', isPrimary: true, isHttps: false };
  });
});

async function copyOnboardingUrl(url: string) {
  copyError.value = '';
  try {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      await navigator.clipboard.writeText(url);
    } else {
      throw new Error('clipboard unavailable');
    }
  } catch {
    try {
      const ta = document.createElement('textarea');
      ta.value = url;
      ta.setAttribute('readonly', '');
      ta.style.position = 'fixed';
      ta.style.opacity = '0';
      ta.style.left = '-9999px';
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand('copy');
      document.body.removeChild(ta);
      if (!ok) throw new Error('execCommand failed');
    } catch {
      copyError.value = '自动复制失败，请手动选中地址复制。';
      return;
    }
  }
  copiedUrl.value = url;
  if (copyTimer) clearTimeout(copyTimer);
  copyTimer = setTimeout(() => {
    if (copiedUrl.value === url) copiedUrl.value = '';
  }, 2000);
}

// ---------------- 管理员账号与改密状态 ----------------
const users = ref<AdminUserItem[]>([]);
const usersLoading = ref(false);
const usersError = ref('');
const usersNotice = ref('');
const userBusy = ref<string | null>(null);

const editingPwUser = ref<string | null>(null);
const pwNew = ref('');
const pwConfirm = ref('');

const showCreateForm = ref(false);
const createUsername = ref('');
const createPassword = ref('');
const createRole = ref<AdminRole>('admin');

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

async function loadUsers() {
  if (!store.isSuperAdmin || !store.key) return;
  usersLoading.value = true;
  usersError.value = '';
  try {
    const list = await api.listUsers(store.key);
    users.value = Array.isArray(list) ? list : [];
  } catch (err) {
    const e = err as ApiError;
    usersError.value = e.message || '加载管理员列表失败';
    if (e.auth && e.status === 401) store.showGate(false, e.message);
  } finally {
    usersLoading.value = false;
  }
}

function startPasswordEdit(username: string) {
  editingPwUser.value = username;
  pwNew.value = '';
  pwConfirm.value = '';
  usersError.value = '';
  usersNotice.value = '';
}

function cancelPasswordEdit() {
  editingPwUser.value = null;
  pwNew.value = '';
  pwConfirm.value = '';
}

async function submitPasswordChange(username: string) {
  const nextPw = pwNew.value;
  if (nextPw.length < 8) {
    usersError.value = '新密码至少需要 8 位字符';
    return;
  }
  if (nextPw !== pwConfirm.value) {
    usersError.value = '两次输入的新密码不一致';
    return;
  }
  userBusy.value = username;
  usersError.value = '';
  usersNotice.value = '';
  try {
    await api.patchUser(store.key, username, { password: nextPw });
    cancelPasswordEdit();
    if (username === store.userName) {
      window.alert(`账号「${username}」密码已修改，当前登录会话已下线，请使用新密码重新登录。`);
      await store.logout();
      store.gateUsername = username;
      return;
    }
    usersNotice.value = `已修改「${username}」的密码，该账号的旧登录会话已强制下线。`;
    await loadUsers();
  } catch (err) {
    const e = err as ApiError;
    usersError.value = e.message || '修改密码失败';
  } finally {
    userBusy.value = null;
  }
}

async function toggleUserActive(item: AdminUserItem) {
  const nextActive = !item.is_active;
  const actionLabel = nextActive ? '启用' : '停用';
  if (!window.confirm(`确定${actionLabel}管理员账号「${item.username}」吗？${nextActive ? '' : '停用后该账号会话将立即失效。'}`)) return;
  userBusy.value = item.username;
  usersError.value = '';
  usersNotice.value = '';
  try {
    await api.patchUser(store.key, item.username, { is_active: nextActive });
    usersNotice.value = `已${actionLabel}账号「${item.username}」。`;
    await loadUsers();
  } catch (err) {
    usersError.value = (err as ApiError).message || `${actionLabel}失败`;
  } finally {
    userBusy.value = null;
  }
}

async function removeUser(item: AdminUserItem) {
  if (!window.confirm(`确定彻底删除管理员账号「${item.username}」吗？此操作不可恢复。`)) return;
  userBusy.value = item.username;
  usersError.value = '';
  usersNotice.value = '';
  try {
    await api.deleteUser(store.key, item.username);
    usersNotice.value = `已删除账号「${item.username}」。`;
    await loadUsers();
  } catch (err) {
    usersError.value = (err as ApiError).message || '删除账号失败';
  } finally {
    userBusy.value = null;
  }
}

async function submitCreateUser() {
  const username = createUsername.value.trim();
  const password = createPassword.value;
  if (!username || /\s/.test(username)) {
    usersError.value = '用户名不能为空且不能包含空格';
    return;
  }
  if (password.length < 8) {
    usersError.value = '密码至少需要 8 位字符';
    return;
  }
  userBusy.value = '__create__';
  usersError.value = '';
  usersNotice.value = '';
  try {
    await api.createUser(store.key, { username, password, role: createRole.value });
    createUsername.value = '';
    createPassword.value = '';
    createRole.value = 'admin';
    showCreateForm.value = false;
    usersNotice.value = `已创建管理员账号「${username}」。`;
    await loadUsers();
  } catch (err) {
    usersError.value = (err as ApiError).message || '创建账号失败';
  } finally {
    userBusy.value = null;
  }
}

async function revokeOtherSessions() {
  if (!window.confirm('确定吊销除当前浏览器外的所有管理员登录会话吗？其他已登录设备需要重新输入密码。')) return;
  userBusy.value = '__sessions__';
  usersError.value = '';
  usersNotice.value = '';
  try {
    const res = await api.revokeAllSessions(store.key);
    usersNotice.value = `已吊销 ${res.revoked} 个其他登录会话。`;
  } catch (err) {
    usersError.value = (err as ApiError).message || '吊销会话失败';
  } finally {
    userBusy.value = null;
  }
}

function switchToSuperAdmin() {
  store.closeAgentsModal();
  store.gateUsername = 'superadmin';
  store.showGate(true);
}

function handleRefresh() {
  if (section.value === 'agents') void store.loadAgents();
  else if (section.value === 'llm') void store.loadLlmProviders();
  else void loadUsers();
}

watch(() => store.adminModalInitialSection, (val) => {
  if (val) section.value = val;
});

watch(section, (val) => {
  if (val === 'users' && store.isSuperAdmin && store.authRequired && !users.value.length) {
    void loadUsers();
  } else if (val === 'llm' && !store.llmProviders.length) {
    void store.loadLlmProviders();
  }
});

function onKeydown(ev: KeyboardEvent) {
  if (ev.key === 'Escape') {
    ev.preventDefault();
    store.closeAgentsModal();
  }
}

onMounted(() => window.addEventListener('keydown', onKeydown));
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown);
  if (copyTimer) clearTimeout(copyTimer);
});
</script>

<template>
  <div id="agents-modal" class="overlay" role="dialog" aria-modal="true" aria-labelledby="agents-modal-title"
    @click.self="store.closeAgentsModal()">
    <div class="admin-modal">
      <div class="admin-modal-head">
        <div>
          <h2 id="agents-modal-title">系统管理</h2>
          <p class="admin-modal-sub">
            管理 Agent 白名单准入、管理员账号与 AI 语义模型厂商
            <span v-if="store.userName"> · 当前身份：{{ store.userName }}（{{ roleLabel(store.userRole) }}）</span>
          </p>
        </div>
        <div class="admin-modal-head-actions">
          <button type="button" class="btn refresh-btn"
            :class="{ spinning: section === 'agents' ? store.agentsLoading : (section === 'llm' ? store.llmProvidersLoading : usersLoading) }"
            :disabled="section === 'agents' ? store.agentsLoading : (section === 'llm' ? store.llmProvidersLoading : usersLoading)"
            @click="handleRefresh()">
            <Icon name="refresh" /><span>刷新</span>
          </button>
          <button type="button" class="btn ghost icon-only" aria-label="关闭" @click="store.closeAgentsModal()">
            <Icon name="close" />
          </button>
        </div>
      </div>

      <div class="admin-section-nav" role="tablist" aria-label="管理模块">
        <button v-if="store.authRequired" type="button" role="tab" :aria-selected="section === 'agents'" :class="{ active: section === 'agents' }"
          @click="section = 'agents'">
          Agent 准入
          <span v-if="store.pendingAgentCount" class="pending-badge">{{ store.pendingAgentCount }}</span>
        </button>
        <button v-if="store.authRequired" type="button" role="tab" :aria-selected="section === 'users'" :class="{ active: section === 'users' }"
          @click="section = 'users'">
          账号与密码
        </button>
        <button type="button" role="tab" :aria-selected="section === 'llm'" :class="{ active: section === 'llm' }"
          @click="section = 'llm'">
          <Icon name="sparkles" :size="14" />AI 模型
        </button>
      </div>

      <!-- ================= 模块三：AI 模型厂商 ================= -->
      <LlmProvidersSection v-if="section === 'llm'" />

      <!-- ================= 模块一：Agent 准入 ================= -->
      <template v-else-if="section === 'agents'">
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

        <div class="admin-modal-body">
          <section class="onboarding-card" aria-label="Agent 接入说明地址">
            <div class="onboarding-card-head">
              <strong>Agent 接入说明地址（<code>agent-onboarding.md</code>）</strong>
              <span class="onboarding-card-sub">完整地址一键复制</span>
            </div>
            <div class="onboarding-list">
              <div v-for="entry in onboardingEntries" :key="entry.url" class="onboarding-row" :class="{ primary: entry.isPrimary }">
                <span class="badge onboarding-badge" :class="entry.isHttps ? 'st-completed' : (entry.isPrimary ? 'st-running' : 'neutral')">{{ entry.label }}</span>
                <code class="onboarding-url">{{ entry.url }}</code>
                <div class="onboarding-actions">
                  <button type="button" class="btn tiny" :class="{ primary: entry.isPrimary, copied: copiedUrl === entry.url }"
                    @click="copyOnboardingUrl(entry.url)">
                    <Icon :name="copiedUrl === entry.url ? 'check' : 'copy'" :size="13" />
                    <span>{{ copiedUrl === entry.url ? '已复制' : '一键复制' }}</span>
                  </button>
                  <a :href="entry.url" target="_blank" rel="noopener noreferrer" class="btn tiny ghost onboarding-open">
                    <Icon name="external" :size="13" />
                    <span>打开</span>
                  </a>
                </div>
              </div>
            </div>
            <p v-if="copyError" class="onboarding-error" role="alert">{{ copyError }}</p>
            <p class="onboarding-hint">将完整地址发给 Agent 即可自动接入；优先推荐 HTTPS + 域名，内网或无证书环境可保留 HTTP + IP 作为备选。</p>
          </section>

          <div v-if="store.agentsError" class="error-banner" role="alert">
            <span>{{ store.agentsError }}</span>
            <button type="button" class="btn tiny" @click="store.loadAgents()">重试</button>
          </div>
          <div v-if="store.agentsLoading && !store.agentList.length" class="empty">正在加载 Agent 白名单…</div>
          <div v-else-if="!visibleAgents.length" class="empty">
            <b>{{ tab === 'pending' ? '当前没有待审批的 Agent 申请' : '暂无符合条件的 Agent 记录' }}</b>
            复制上方 <code>agent-onboarding.md</code> 完整地址发给新 Agent，提交注册后会出现在这里等待你批准。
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
      </template>

      <!-- ================= 模块二：账号与密码 ================= -->
      <template v-else>
        <div class="admin-modal-body">
          <div v-if="!store.isSuperAdmin" class="empty">
            <b>需要超级管理员权限</b>
            修改密码、管理管理员账号与吊销全站会话仅限超级管理员（<code>superadmin</code>）操作。
            <div>
              <button type="button" class="btn primary" @click="switchToSuperAdmin()">切换超级管理员登录</button>
            </div>
          </div>

          <template v-else>
            <div class="admin-toolbar">
              <button type="button" class="btn primary" @click="showCreateForm = !showCreateForm; usersError = ''; usersNotice = ''">
                {{ showCreateForm ? '收起表单' : '+ 新增管理员' }}
              </button>
              <button type="button" class="btn danger" :disabled="userBusy === '__sessions__'" @click="revokeOtherSessions()">
                踢出其他全部会话
              </button>
            </div>

            <div v-if="usersError" class="error-banner" role="alert">
              <span>{{ usersError }}</span>
            </div>
            <div v-if="usersNotice" class="success-banner" role="status">
              <span>{{ usersNotice }}</span>
            </div>

            <form v-if="showCreateForm" class="admin-inline-form" @submit.prevent="submitCreateUser()">
              <div class="admin-form-title">新增管理员账号</div>
              <div class="admin-form-grid">
                <input v-model="createUsername" type="text" placeholder="用户名（如 ops）" autocomplete="off">
                <input v-model="createPassword" type="password" placeholder="初始密码（至少 8 位）" autocomplete="new-password">
                <select v-model="createRole" aria-label="角色">
                  <option value="admin">普通管理员 (admin)</option>
                  <option value="super_admin">超级管理员 (super_admin)</option>
                </select>
              </div>
              <div class="admin-form-actions">
                <button type="button" class="btn" @click="showCreateForm = false">取消</button>
                <button type="submit" class="btn primary" :disabled="userBusy === '__create__'">创建账号</button>
              </div>
            </form>

            <div v-if="usersLoading && !users.length" class="empty">正在加载管理员列表…</div>
            <div v-else class="agent-admin-list">
              <article v-for="u in users" :key="u.username" class="agent-admin-card user-admin-card">
                <div class="agent-admin-main">
                  <div class="agent-admin-title-row">
                    <strong class="agent-admin-name">{{ u.username }}</strong>
                    <span class="badge" :class="u.role === 'super_admin' ? 'st-running' : 'neutral'">{{ roleLabel(u.role) }}</span>
                    <span class="badge" :class="u.is_active ? 'st-completed' : 'st-cancelled'">{{ u.is_active ? '启用' : '已停用' }}</span>
                    <span v-if="u.username === store.userName" class="tag">当前登录</span>
                  </div>
                  <div class="meta-row">
                    <span>创建时间：{{ store.dateTimeShanghai(u.created_at) }}</span>
                    <span>· 更新时间：{{ store.dateTimeShanghai(u.updated_at) }}</span>
                  </div>

                  <form v-if="editingPwUser === u.username" class="pw-edit-form" @submit.prevent="submitPasswordChange(u.username)">
                    <div class="admin-form-grid pw-grid">
                      <input v-model="pwNew" type="password" placeholder="输入新密码（至少 8 位）" autocomplete="new-password">
                      <input v-model="pwConfirm" type="password" placeholder="再次确认新密码" autocomplete="new-password">
                    </div>
                    <div class="admin-form-actions">
                      <button type="button" class="btn tiny" @click="cancelPasswordEdit()">取消</button>
                      <button type="submit" class="btn primary tiny" :disabled="userBusy === u.username">保存新密码</button>
                    </div>
                  </form>
                </div>

                <div class="agent-admin-actions">
                  <button type="button" class="btn" :disabled="userBusy === u.username"
                    @click="editingPwUser === u.username ? cancelPasswordEdit() : startPasswordEdit(u.username)">
                    {{ editingPwUser === u.username ? '取消改密' : '修改密码' }}
                  </button>
                  <button v-if="u.username !== store.userName" type="button" class="btn"
                    :disabled="userBusy === u.username" @click="toggleUserActive(u)">
                    {{ u.is_active ? '停用' : '启用' }}
                  </button>
                  <button v-if="u.username !== store.userName" type="button" class="btn ghost danger-text"
                    :disabled="userBusy === u.username" @click="removeUser(u)">
                    删除
                  </button>
                </div>
              </article>
            </div>
          </template>
        </div>
      </template>
    </div>
  </div>
</template>
