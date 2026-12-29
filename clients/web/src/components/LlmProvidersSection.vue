<script setup lang="ts">
import { onMounted, reactive, ref } from 'vue';
import { api, ApiError } from '../api/client';
import { useCalendarStore } from '../stores/calendar';
import type { LlmProtocol, LlmProviderItem, LlmProviderTestResult } from '../types';
import Icon from './Icon.vue';

interface ProviderPreset {
  id: string;
  label: string;
  name: string;
  protocol: LlmProtocol;
  base_url: string;
  model: string;
  requiresKey: boolean;
}

const PRESETS: ProviderPreset[] = [
  { id: 'openai', label: 'OpenAI', name: 'OpenAI', protocol: 'openai_compatible', base_url: 'https://api.openai.com/v1', model: 'gpt-4o-mini', requiresKey: true },
  { id: 'deepseek', label: 'DeepSeek', name: 'DeepSeek', protocol: 'openai_compatible', base_url: 'https://api.deepseek.com/v1', model: 'deepseek-chat', requiresKey: true },
  { id: 'qwen', label: '通义千问', name: '通义千问', protocol: 'openai_compatible', base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1', model: 'qwen-plus', requiresKey: true },
  { id: 'zhipu', label: '智谱 GLM', name: '智谱 GLM', protocol: 'openai_compatible', base_url: 'https://open.bigmodel.cn/api/paas/v4', model: 'glm-4-flash', requiresKey: true },
  { id: 'kimi', label: 'Kimi', name: 'Moonshot Kimi', protocol: 'openai_compatible', base_url: 'https://api.moonshot.cn/v1', model: 'moonshot-v1-8k', requiresKey: true },
  { id: 'siliconflow', label: '硅基流动', name: '硅基流动', protocol: 'openai_compatible', base_url: 'https://api.siliconflow.cn/v1', model: 'Qwen/Qwen2.5-72B-Instruct', requiresKey: true },
  { id: 'openrouter', label: 'OpenRouter', name: 'OpenRouter', protocol: 'openai_compatible', base_url: 'https://openrouter.ai/api/v1', model: 'openai/gpt-4o-mini', requiresKey: true },
  { id: 'anthropic', label: 'Anthropic', name: 'Anthropic Claude', protocol: 'anthropic', base_url: 'https://api.anthropic.com/v1', model: 'claude-3-5-sonnet-latest', requiresKey: true },
  { id: 'gemini', label: 'Gemini', name: 'Google Gemini', protocol: 'gemini', base_url: 'https://generativelanguage.googleapis.com/v1beta', model: 'gemini-2.5-flash', requiresKey: true },
  { id: 'ollama', label: 'Ollama 本地', name: 'Ollama 本地', protocol: 'openai_compatible', base_url: 'http://127.0.0.1:11434/v1', model: 'qwen2.5:14b', requiresKey: false },
  { id: 'custom', label: '自定义', name: '', protocol: 'openai_compatible', base_url: '', model: '', requiresKey: false },
];

const store = useCalendarStore();

const showForm = ref(false);
const editingId = ref<string | null>(null);
const editingHasKey = ref(false);
const clearKey = ref(false);
const showAdvanced = ref(false);

const formError = ref('');
const notice = ref('');
const saving = ref(false);
const testingForm = ref(false);
const formTestResult = ref<LlmProviderTestResult | null>(null);
const cardTestResults = reactive<Record<string, LlmProviderTestResult>>({});
const cardTestingId = ref<string | null>(null);

const form = reactive({
  name: '',
  protocol: 'openai_compatible' as LlmProtocol,
  base_url: '',
  model: '',
  api_key: '',
  timeout_seconds: 35,
  is_default: false,
  enabled: true,
  extra_headers_text: '',
});

function protocolLabel(protocol: LlmProtocol): string {
  if (protocol === 'anthropic') return 'Anthropic';
  if (protocol === 'gemini') return 'Gemini';
  return 'OpenAI 兼容';
}

function resetForm() {
  editingId.value = null;
  editingHasKey.value = false;
  clearKey.value = false;
  showAdvanced.value = false;
  formError.value = '';
  formTestResult.value = null;
  form.name = '';
  form.protocol = 'openai_compatible';
  form.base_url = '';
  form.model = '';
  form.api_key = '';
  form.timeout_seconds = 35;
  form.is_default = store.llmProviders.length === 0;
  form.enabled = true;
  form.extra_headers_text = '';
}

function openCreateForm() {
  notice.value = '';
  resetForm();
  showForm.value = true;
}

function applyPreset(preset: ProviderPreset) {
  formError.value = '';
  formTestResult.value = null;
  if (!editingId.value) {
    form.name = preset.name;
  } else if (!form.name.trim()) {
    form.name = preset.name;
  }
  form.protocol = preset.protocol;
  form.base_url = preset.base_url;
  form.model = preset.model;
  if (!preset.requiresKey && !editingId.value) {
    form.api_key = '';
  }
}

function startEdit(item: LlmProviderItem) {
  notice.value = '';
  formError.value = '';
  formTestResult.value = null;
  editingId.value = item.id;
  editingHasKey.value = item.has_api_key;
  clearKey.value = false;
  form.name = item.name;
  form.protocol = item.protocol;
  form.base_url = item.base_url;
  form.model = item.model;
  form.api_key = '';
  form.timeout_seconds = item.timeout_seconds || 35;
  form.is_default = item.is_default;
  form.enabled = item.enabled;
  const hasHeaders = item.extra_headers && Object.keys(item.extra_headers).length > 0;
  form.extra_headers_text = hasHeaders ? JSON.stringify(item.extra_headers, null, 2) : '';
  showAdvanced.value = hasHeaders;
  showForm.value = true;
}

function closeForm() {
  showForm.value = false;
  resetForm();
}

function parseHeaders(): Record<string, string> | null {
  const raw = form.extra_headers_text.trim();
  if (!raw) return {};
  try {
    const parsed = JSON.parse(raw);
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) {
      formError.value = '自定义请求头必须是 JSON 对象，例如 {"X-App": "yishan"}';
      return null;
    }
    const out: Record<string, string> = {};
    for (const [k, v] of Object.entries(parsed)) {
      out[String(k)] = String(v);
    }
    return out;
  } catch {
    formError.value = '自定义请求头 JSON 格式无效';
    return null;
  }
}

async function testFormConnectivity() {
  formError.value = '';
  formTestResult.value = null;
  if (!form.base_url.trim() || !form.model.trim()) {
    formError.value = '请先填写 Base URL 和模型名称后再测试';
    return;
  }
  const headers = parseHeaders();
  if (headers === null) return;
  testingForm.value = true;
  try {
    const apiKeyPayload = clearKey.value
      ? ''
      : (form.api_key.trim() ? form.api_key.trim() : (editingId.value ? undefined : ''));
    const res = await api.testLlmProvider(store.key, {
      provider_id: editingId.value || undefined,
      protocol: form.protocol,
      base_url: form.base_url.trim(),
      model: form.model.trim(),
      api_key: apiKeyPayload,
      extra_headers: headers,
      timeout_seconds: Number(form.timeout_seconds) || 35,
    });
    formTestResult.value = res;
  } catch (err) {
    const e = err as ApiError;
    formError.value = e.message || '测试失败';
  } finally {
    testingForm.value = false;
  }
}

async function submitForm() {
  formError.value = '';
  notice.value = '';
  const name = form.name.trim();
  const baseUrl = form.base_url.trim();
  const model = form.model.trim();
  if (!name || !baseUrl || !model) {
    formError.value = '请填写配置名称、Base URL 和模型名称';
    return;
  }
  const headers = parseHeaders();
  if (headers === null) return;

  saving.value = true;
  try {
    if (editingId.value) {
      const payload: Parameters<typeof api.patchLlmProvider>[2] = {
        name,
        protocol: form.protocol,
        base_url: baseUrl,
        model,
        extra_headers: headers,
        timeout_seconds: Math.max(5, Math.min(180, Number(form.timeout_seconds) || 35)),
        is_default: form.is_default,
        enabled: form.enabled,
      };
      if (clearKey.value) payload.api_key = '';
      else if (form.api_key.trim()) payload.api_key = form.api_key.trim();
      await api.patchLlmProvider(store.key, editingId.value, payload);
      notice.value = `已更新模型配置「${name}」。`;
    } else {
      await api.createLlmProvider(store.key, {
        name,
        protocol: form.protocol,
        base_url: baseUrl,
        model,
        api_key: form.api_key.trim(),
        extra_headers: headers,
        timeout_seconds: Math.max(5, Math.min(180, Number(form.timeout_seconds) || 35)),
        is_default: form.is_default,
        enabled: form.enabled,
      });
      notice.value = `已添加模型配置「${name}」。`;
    }
    closeForm();
    await store.loadLlmProviders();
  } catch (err) {
    const e = err as ApiError;
    formError.value = e.message || '保存模型配置失败';
  } finally {
    saving.value = false;
  }
}

async function testCard(item: LlmProviderItem) {
  cardTestingId.value = item.id;
  delete cardTestResults[item.id];
  try {
    const res = await api.testLlmProvider(store.key, { provider_id: item.id });
    cardTestResults[item.id] = res;
  } catch (err) {
    const e = err as ApiError;
    cardTestResults[item.id] = { ok: false, latency_ms: 0, model: item.model, reply_preview: '', error: e.message || '测试失败' };
  } finally {
    cardTestingId.value = null;
  }
}

async function makeDefault(item: LlmProviderItem) {
  store.llmBusyId = item.id;
  notice.value = '';
  try {
    await api.setDefaultLlmProvider(store.key, item.id);
    notice.value = `已将「${item.name}」设为默认语义查询模型。`;
    await store.loadLlmProviders();
  } catch (err) {
    store.llmProvidersError = (err as ApiError).message || '设置默认失败';
  } finally {
    store.llmBusyId = null;
  }
}

async function removeProvider(item: LlmProviderItem) {
  if (!window.confirm(`确定删除模型配置「${item.name}」吗？删除后不可恢复。`)) return;
  store.llmBusyId = item.id;
  notice.value = '';
  try {
    await api.deleteLlmProvider(store.key, item.id);
    delete cardTestResults[item.id];
    if (editingId.value === item.id) closeForm();
    notice.value = `已删除模型配置「${item.name}」。`;
    await store.loadLlmProviders();
  } catch (err) {
    store.llmProvidersError = (err as ApiError).message || '删除失败';
  } finally {
    store.llmBusyId = null;
  }
}

onMounted(() => {
  if (!store.llmProviders.length) {
    void store.loadLlmProviders();
  }
});
</script>

<template>
  <div class="admin-modal-body">
    <div class="admin-toolbar">
      <button type="button" class="btn primary" @click="showForm ? closeForm() : openCreateForm()">
        {{ showForm ? '收起表单' : '+ 添加模型厂商' }}
      </button>
      <span class="llm-toolbar-tip">API Key 加密保存在服务端，Web 与手机端共享同一套配置。</span>
    </div>

    <div v-if="store.llmProvidersError" class="error-banner" role="alert">
      <span>{{ store.llmProvidersError }}</span>
      <button type="button" class="btn tiny" @click="store.loadLlmProviders()">重试</button>
    </div>
    <div v-if="notice" class="success-banner" role="status">
      <span>{{ notice }}</span>
    </div>

    <!-- 新增 / 编辑表单 -->
    <form v-if="showForm" class="admin-inline-form llm-form" @submit.prevent="submitForm()">
      <div class="admin-form-title">{{ editingId ? '编辑模型厂商配置' : '新增自定义模型厂商' }}</div>

      <div class="llm-preset-bar" aria-label="主流厂商快捷预设">
        <button
          v-for="preset in PRESETS"
          :key="preset.id"
          type="button"
          class="llm-preset-chip"
          @click="applyPreset(preset)"
        >{{ preset.label }}</button>
      </div>

      <div v-if="formError" class="error-banner" role="alert">
        <span>{{ formError }}</span>
      </div>
      <div v-if="formTestResult" :class="formTestResult.ok ? 'success-banner' : 'error-banner'" role="status">
        <span v-if="formTestResult.ok">
          连通成功 · {{ formTestResult.model }} · {{ formTestResult.latency_ms }}ms（回复：{{ formTestResult.reply_preview }}）
        </span>
        <span v-else>
          连通失败：{{ formTestResult.error }}
        </span>
      </div>

      <div class="admin-form-grid llm-grid-2">
        <label class="llm-field">
          <span>配置名称</span>
          <input v-model="form.name" type="text" placeholder="例如：DeepSeek 主力" autocomplete="off">
        </label>
        <label class="llm-field">
          <span>接口协议</span>
          <select v-model="form.protocol">
            <option value="openai_compatible">OpenAI 兼容（DeepSeek / 通义 / Kimi / Ollama 等）</option>
            <option value="anthropic">Anthropic 原生（Claude）</option>
            <option value="gemini">Google Gemini 原生</option>
          </select>
        </label>
      </div>

      <div class="admin-form-grid llm-grid-2">
        <label class="llm-field">
          <span>Base URL</span>
          <input v-model="form.base_url" type="url" placeholder="https://api.openai.com/v1" autocomplete="off">
        </label>
        <label class="llm-field">
          <span>模型名称（Model）</span>
          <input v-model="form.model" type="text" placeholder="例如：deepseek-chat / qwen-plus" autocomplete="off">
        </label>
      </div>

      <div class="admin-form-grid llm-grid-key">
        <label class="llm-field">
          <span>API Key（本地免密模型可留空）</span>
          <input
            v-model="form.api_key"
            type="password"
            :disabled="clearKey"
            :placeholder="editingId && editingHasKey ? '留空则保留现有密钥' : 'sk-...'"
            autocomplete="new-password"
          >
        </label>
        <label class="llm-field">
          <span>超时（秒）</span>
          <input v-model.number="form.timeout_seconds" type="number" min="5" max="180">
        </label>
      </div>

      <div class="llm-flags-row">
        <label class="llm-check">
          <input v-model="form.is_default" type="checkbox">
          <span>设为默认模型</span>
        </label>
        <label class="llm-check">
          <input v-model="form.enabled" type="checkbox">
          <span>启用</span>
        </label>
        <label v-if="editingId && editingHasKey" class="llm-check">
          <input v-model="clearKey" type="checkbox" @change="clearKey && (form.api_key = '')">
          <span>清空已存密钥</span>
        </label>
        <button type="button" class="btn tiny ghost" @click="showAdvanced = !showAdvanced">
          {{ showAdvanced ? '隐藏高级选项' : '高级请求头 (JSON)' }}
        </button>
      </div>

      <div v-if="showAdvanced" class="llm-field llm-advanced">
        <span>自定义 HTTP 请求头（JSON 对象，可选）</span>
        <textarea
          v-model="form.extra_headers_text"
          rows="3"
          placeholder='{"HTTP-Referer": "https://example.com"}'
        ></textarea>
      </div>

      <div class="admin-form-actions">
        <button type="button" class="btn" :disabled="testingForm || saving" @click="testFormConnectivity()">
          {{ testingForm ? '测试中…' : '测试连通性' }}
        </button>
        <button type="button" class="btn" :disabled="saving" @click="closeForm()">取消</button>
        <button type="submit" class="btn primary" :disabled="saving || testingForm">
          {{ saving ? '保存中…' : '保存配置' }}
        </button>
      </div>
    </form>

    <!-- 厂商列表 -->
    <div v-if="store.llmProvidersLoading && !store.llmProviders.length" class="empty">正在加载 AI 模型配置…</div>
    <div v-else-if="!store.llmProviders.length" class="empty">
      <Icon name="sparkles" :size="22" />
      <b>暂未配置任何 LLM 模型厂商</b>
      点击上方「+ 添加模型厂商」，支持 OpenAI、DeepSeek、通义千问、智谱 GLM、Kimi、Anthropic、Gemini、本地 Ollama 及任意自定义接口。
    </div>
    <div v-else class="agent-admin-list">
      <article v-for="item in store.llmProviders" :key="item.id" class="agent-admin-card llm-provider-card">
        <div class="agent-admin-main">
          <div class="agent-admin-title-row">
            <strong class="agent-admin-name">{{ item.name }}</strong>
            <span v-if="item.is_default" class="badge st-completed">默认</span>
            <span class="badge st-running">{{ protocolLabel(item.protocol) }}</span>
            <span v-if="!item.enabled" class="badge st-cancelled">已停用</span>
          </div>
          <div class="meta-row">
            <span class="tag mono">{{ item.model }}</span>
            <span class="tag mono">{{ item.base_url }}</span>
          </div>
          <div class="meta-row llm-meta-line">
            <span>密钥：{{ item.has_api_key ? item.api_key_masked : '免密钥' }}</span>
            <span>· 超时：{{ item.timeout_seconds }}s</span>
            <span v-if="Object.keys(item.extra_headers || {}).length">· 自定义头 {{ Object.keys(item.extra_headers).length }} 项</span>
          </div>
          <div
            v-if="cardTestResults[item.id]"
            class="llm-card-test"
            :class="cardTestResults[item.id].ok ? 'ok' : 'err'"
          >
            <span v-if="cardTestResults[item.id].ok">
              连通正常 · {{ cardTestResults[item.id].latency_ms }}ms · 回复：{{ cardTestResults[item.id].reply_preview }}
            </span>
            <span v-else>
              测试失败：{{ cardTestResults[item.id].error }}
            </span>
          </div>
        </div>
        <div class="agent-admin-actions">
          <button
            v-if="!item.is_default && item.enabled"
            type="button"
            class="btn tiny"
            :disabled="store.llmBusyId === item.id"
            @click="makeDefault(item)"
          >设为默认</button>
          <button
            type="button"
            class="btn tiny"
            :disabled="cardTestingId === item.id || store.llmBusyId === item.id"
            @click="testCard(item)"
          >{{ cardTestingId === item.id ? '测试中…' : '测试' }}</button>
          <button
            type="button"
            class="btn tiny"
            :disabled="store.llmBusyId === item.id"
            @click="startEdit(item)"
          >编辑</button>
          <button
            type="button"
            class="btn tiny ghost danger-text"
            :disabled="store.llmBusyId === item.id"
            @click="removeProvider(item)"
          >删除</button>
        </div>
      </article>
    </div>
  </div>
</template>
