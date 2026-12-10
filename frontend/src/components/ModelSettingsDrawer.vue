<template>
  <SlideDrawer
    :model-value="modelValue"
    title="模型与接口配置"
    subtitle="任意 OpenAI 兼容接口 · 自动拉取可用模型或手动输入自定义模型"
    width="540px"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div v-if="loading" class="loading-box">
      <AppIcon name="loader" :size="18" class="spin" />
      <span>正在读取当前模型配置…</span>
    </div>

    <div v-else class="settings-body">
      <!-- Active Mode Summary Banner (reflects saved server state) -->
      <section class="runtime-banner" :class="savedSummary.mode === 'live' ? 'is-live' : 'is-mock'">
        <div class="runtime-left">
          <span class="runtime-dot" :class="savedSummary.mode === 'live' ? 'is-on' : 'is-mock'"></span>
          <div class="runtime-info">
            <div class="runtime-title">
              {{ savedSummary.mode === 'live' ? 'Live LLM 运行中' : 'Mock 演示模式' }}
            </div>
            <div class="runtime-sub mono">
              文字 {{ savedSummary.primary_llm_model || '-' }} · 图文 {{ savedSummary.primary_vision_model || '-' }}
            </div>
          </div>
        </div>
        <div class="runtime-badges">
          <span v-if="hasUnsavedChanges" class="unsaved-badge">未保存修改</span>
          <span class="status-pill" :class="savedSummary.mode === 'live' ? 'is-completed' : 'is-waiting_review'">
            {{ savedSummary.provider || inferredProvider }}
          </span>
        </div>
      </section>

      <!-- Section 1: Universal OpenAI-compatible Endpoint & Model Discovery -->
      <section class="section-block">
        <div class="section-head">
          <h3 class="section-title">1. 通用接口连接 (OpenAI 兼容)</h3>
          <span class="section-hint">填写任意官方 / 聚合 / 自建中转 URL 与 Key</span>
        </div>

        <label class="field-label">
          <span>API Base URL</span>
          <input
            v-model="form.primary_llm_base_url"
            type="url"
            class="field-input mono"
            placeholder="https://api.deepseek.com 或 https://your-gateway.com/v1"
            @input="onPrimaryUrlInput"
          />
        </label>

        <div class="field-label">
          <div class="label-row">
            <span>API Key</span>
            <span v-if="meta.primary_api_key_configured && !clearPrimaryKey" class="key-badge mono">
              已保存 {{ meta.primary_api_key_masked }}
            </span>
            <span v-else class="key-badge is-empty">未配置</span>
          </div>
          <div class="key-input-wrap">
            <input
              v-model="form.primary_llm_api_key"
              :type="showPrimaryKey ? 'text' : 'password'"
              class="field-input mono key-input"
              autocomplete="off"
              :placeholder="
                meta.primary_api_key_configured && !clearPrimaryKey
                  ? `已配置 ${meta.primary_api_key_masked}，留空保持不变`
                  : '输入 API Key（如 sk-...）'
              "
              @input="clearPrimaryKey = false"
            />
            <button
              type="button"
              class="btn btn-ghost btn-sm icon-only-btn"
              :title="showPrimaryKey ? '隐藏 Key' : '显示 Key'"
              @click="showPrimaryKey = !showPrimaryKey"
            >
              <AppIcon :name="showPrimaryKey ? 'eye-off' : 'eye'" :size="14" />
            </button>
            <button
              v-if="meta.primary_api_key_configured && !clearPrimaryKey"
              type="button"
              class="btn btn-danger-ghost btn-sm"
              @click="markClearPrimaryKey"
            >
              清除 Key
            </button>
          </div>
        </div>

        <div class="fetch-row">
          <button
            type="button"
            class="btn btn-sm"
            :disabled="fetchingPrimaryModels"
            @click="handleFetchModels('primary')"
          >
            <AppIcon v-if="fetchingPrimaryModels" name="loader" :size="13" class="spin" />
            <AppIcon v-else name="refresh" :size="13" />
            <span>{{ fetchingPrimaryModels ? '正在获取…' : '获取模型列表' }}</span>
          </button>

          <span
            v-if="primaryFetchInfo"
            class="fetch-status"
            :class="primaryFetchInfo.ok ? 'is-ok' : 'is-warn'"
          >
            {{ primaryFetchInfo.message }}
            <template v-if="primaryFetchInfo.latency_ms"> · {{ primaryFetchInfo.latency_ms }} ms</template>
          </span>
          <span v-else class="fetch-status">
            支持从接口自动拉取 /models，或直接在下方手填模型名
          </span>
        </div>
      </section>

      <!-- Section 2: Role-Based Custom Model Selection (Text / Fast / Vision) -->
      <section class="section-block">
        <div class="section-head">
          <h3 class="section-title">2. 能力模型分配（支持下拉选择或直接手填）</h3>
        </div>

        <div class="role-card">
          <div class="role-head">
            <span class="role-title">文字创作模型</span>
            <span class="role-desc">负责小红书 / 淘宝 / 公众号多平台文案生成</span>
          </div>
          <ModelCombobox
            v-model="form.primary_llm_model"
            :models="primaryModels"
            placeholder="选择或输入任意文字模型（如 deepseek-flash、gpt-4o、claude-3-7-sonnet）"
          />

          <label class="checkbox-row">
            <input v-model="syncFastWithPrimary" type="checkbox" />
            <span>卖点提炼与合规质检统一使用文字创作模型</span>
          </label>

          <div v-if="!syncFastWithPrimary" class="sub-field">
            <div class="role-head">
              <span class="role-title">轻量分析 / 质检模型</span>
              <span class="role-desc">负责卖点提炼与广告法合规自检</span>
            </div>
            <ModelCombobox
              v-model="form.primary_fast_model"
              :models="primaryModels"
              placeholder="选择或输入轻量/推理模型"
            />
          </div>
        </div>

        <div class="role-card">
          <div class="role-head">
            <span class="role-title">图文视觉模型（商品识图）</span>
            <span class="role-desc">负责解析上传的商品实拍图，推荐选择支持多模态视觉的模型</span>
          </div>
          <ModelCombobox
            v-model="form.primary_vision_model"
            :models="activeVisionModelOptions"
            :prefer-vision-first="true"
            placeholder="选择或输入图文视觉模型（如 deepseek-flash、gpt-4o、qwen2.5-vl-72b）"
          />

          <button
            type="button"
            class="inline-collapse-btn"
            :aria-expanded="visionOverrideOpen"
            @click="visionOverrideOpen = !visionOverrideOpen"
          >
            <span>图文模型使用独立 API 地址 / Key（可选）</span>
            <AppIcon :name="visionOverrideOpen ? 'chevron-down' : 'chevron-right'" :size="13" />
          </button>

          <div v-if="visionOverrideOpen" class="nested-box">
            <label class="field-label">
              <span>独立图文 Base URL（留空则继承上方主接口地址）</span>
              <input
                v-model="form.vision_llm_base_url"
                type="url"
                class="field-input mono"
                placeholder="如 https://dashscope.aliyuncs.com/compatible-mode/v1"
              />
            </label>

            <div class="field-label">
              <div class="label-row">
                <span>独立图文 API Key（留空继承主 Key）</span>
                <span v-if="meta.vision_api_key_configured && !clearVisionKey" class="key-badge mono">
                  已保存 {{ meta.vision_api_key_masked }}
                </span>
                <span v-else class="key-badge is-empty">继承主 Key</span>
              </div>
              <div class="key-input-wrap">
                <input
                  v-model="form.vision_llm_api_key"
                  :type="showVisionKey ? 'text' : 'password'"
                  class="field-input mono key-input"
                  autocomplete="off"
                  :placeholder="
                    meta.vision_api_key_configured && !clearVisionKey
                      ? `已配置 ${meta.vision_api_key_masked}，留空保持不变`
                      : '可选：独立填写图文模型 API Key'
                  "
                  @input="clearVisionKey = false"
                />
                <button
                  type="button"
                  class="btn btn-ghost btn-sm icon-only-btn"
                  :title="showVisionKey ? '隐藏 Key' : '显示 Key'"
                  @click="showVisionKey = !showVisionKey"
                >
                  <AppIcon :name="showVisionKey ? 'eye-off' : 'eye'" :size="14" />
                </button>
                <button
                  v-if="meta.vision_api_key_configured && !clearVisionKey"
                  type="button"
                  class="btn btn-danger-ghost btn-sm"
                  @click="markClearVisionKey"
                >
                  清除 Key
                </button>
              </div>
            </div>

            <div class="fetch-row">
              <button
                type="button"
                class="btn btn-sm"
                :disabled="fetchingVisionModels"
                @click="handleFetchModels('vision')"
              >
                <AppIcon v-if="fetchingVisionModels" name="loader" :size="13" class="spin" />
                <span>{{ fetchingVisionModels ? '正在获取…' : '获取图文模型' }}</span>
              </button>
              <button
                type="button"
                class="btn btn-ghost btn-sm"
                :disabled="testing"
                @click="handleTest('vision')"
              >
                测试图文连通性
              </button>
            </div>
            <div
              v-if="visionFetchInfo"
              class="fetch-status"
              :class="visionFetchInfo.ok ? 'is-ok' : 'is-warn'"
            >
              {{ visionFetchInfo.message }}
            </div>
          </div>
        </div>
      </section>

      <!-- Section 3: Runtime & Failover -->
      <section class="section-block">
        <div class="section-head">
          <h3 class="section-title">3. 运行控制与容灾</h3>
        </div>

        <label class="toggle-card">
          <div>
            <div class="toggle-title">强制 Mock 演示模式</div>
            <div class="toggle-desc">开启后跳过外部 API，使用本地确定性模拟响应（零费用调试）</div>
          </div>
          <input v-model="form.force_mock_llm" type="checkbox" class="toggle-check" />
        </label>

        <div class="form-grid-2">
          <label class="field-label">
            <span>请求超时（秒）</span>
            <input
              v-model.number="form.llm_timeout_seconds"
              type="number"
              min="5"
              max="300"
              step="5"
              class="field-input mono tabular-nums"
            />
          </label>
          <label class="field-label">
            <span>最大合规自修正轮次</span>
            <input
              v-model.number="form.max_audit_rounds"
              type="number"
              min="0"
              max="5"
              step="1"
              class="field-input mono tabular-nums"
            />
          </label>
        </div>

        <button
          type="button"
          class="collapse-trigger"
          :aria-expanded="fallbackOpen"
          @click="fallbackOpen = !fallbackOpen"
        >
          <span>高级：备选容灾模型与服务商标识</span>
          <AppIcon :name="fallbackOpen ? 'chevron-down' : 'chevron-right'" :size="14" />
        </button>

        <div v-if="fallbackOpen" class="nested-box">
          <label class="field-label">
            <span>主服务商标签（用于统计分组，可自由命名）</span>
            <input
              v-model="form.primary_llm_provider"
              type="text"
              class="field-input mono"
              placeholder="如 deepseek / openrouter / custom"
              @input="providerManuallyEdited = true"
            />
          </label>

          <div class="form-grid-2">
            <label class="field-label">
              <span>备选服务商标签</span>
              <input
                v-model="form.fallback_llm_provider"
                type="text"
                class="field-input mono"
                placeholder="如 qwen"
              />
            </label>
            <label class="field-label">
              <span>备选模型</span>
              <ModelCombobox
                v-model="form.fallback_llm_model"
                :models="fallbackModels"
                placeholder="选择或输入备选模型"
              />
            </label>
          </div>

          <label class="field-label">
            <span>备选 Base URL</span>
            <input
              v-model="form.fallback_llm_base_url"
              type="url"
              class="field-input mono"
              placeholder="https://dashscope.aliyuncs.com/compatible-mode/v1"
            />
          </label>

          <div class="field-label">
            <div class="label-row">
              <span>Fallback API Key</span>
              <span v-if="meta.fallback_api_key_configured && !clearFallbackKey" class="key-badge mono">
                已保存 {{ meta.fallback_api_key_masked }}
              </span>
              <span v-else class="key-badge is-empty">未配置</span>
            </div>
            <div class="key-input-wrap">
              <input
                v-model="form.fallback_llm_api_key"
                :type="showFallbackKey ? 'text' : 'password'"
                class="field-input mono key-input"
                autocomplete="off"
                :placeholder="
                  meta.fallback_api_key_configured && !clearFallbackKey
                    ? `已配置 ${meta.fallback_api_key_masked}，留空保持不变`
                    : '可选：输入备选 API Key'
                "
                @input="clearFallbackKey = false"
              />
              <button
                type="button"
                class="btn btn-ghost btn-sm icon-only-btn"
                :title="showFallbackKey ? '隐藏 Key' : '显示 Key'"
                @click="showFallbackKey = !showFallbackKey"
              >
                <AppIcon :name="showFallbackKey ? 'eye-off' : 'eye'" :size="14" />
              </button>
              <button
                v-if="meta.fallback_api_key_configured && !clearFallbackKey"
                type="button"
                class="btn btn-danger-ghost btn-sm"
                @click="markClearFallbackKey"
              >
                清除 Key
              </button>
            </div>
          </div>

          <div class="fetch-row">
            <button
              type="button"
              class="btn btn-sm"
              :disabled="fetchingFallbackModels"
              @click="handleFetchModels('fallback')"
            >
              <AppIcon v-if="fetchingFallbackModels" name="loader" :size="13" class="spin" />
              <span>{{ fetchingFallbackModels ? '正在获取…' : '获取备选模型' }}</span>
            </button>
            <span
              v-if="fallbackFetchInfo"
              class="fetch-status"
              :class="fallbackFetchInfo.ok ? 'is-ok' : 'is-warn'"
            >
              {{ fallbackFetchInfo.message }}
            </span>
          </div>
        </div>
      </section>
    </div>

    <template #footer>
      <div class="drawer-footer-stack">
        <!-- Inline Probe Feedback (always visible above actions) -->
        <div
          v-if="probeResult"
          class="probe-banner"
          :class="probeResult.ok ? 'is-ok' : 'is-err'"
          role="status"
        >
          <AppIcon :name="probeResult.ok ? 'check-circle' : 'alert'" :size="15" />
          <div class="probe-text">
            <div class="probe-msg">{{ probeResult.message }}</div>
            <div class="probe-meta mono tabular-nums">
              {{ probeResult.provider }} / {{ probeResult.model }}
              <template v-if="probeResult.latency_ms"> · {{ probeResult.latency_ms }} ms</template>
            </div>
          </div>
        </div>

        <div class="drawer-actions">
        <div class="drawer-actions-left">
          <button
            type="button"
            class="btn btn-ghost btn-sm"
            :disabled="saving || resetting || testing"
            @click="handleReset"
          >
            {{ resetting ? '恢复中…' : '恢复默认' }}
          </button>
          <button
            type="button"
            class="btn btn-sm"
            :disabled="loading || saving || testing"
            @click="handleTest('primary')"
          >
            <AppIcon v-if="testing" name="loader" :size="13" class="spin" />
            <span>{{ testing ? '测试中…' : '测试连通性' }}</span>
          </button>
        </div>

        <button
          type="button"
          class="btn btn-primary"
          :disabled="loading || saving"
          @click="handleSave"
        >
          <AppIcon v-if="saving" name="loader" :size="14" class="spin" />
          <span>{{ saving ? '保存中…' : '保存并生效' }}</span>
        </button>
        </div>
      </div>
    </template>
  </SlideDrawer>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import {
  fetchAvailableModels,
  formatApiError,
  getLLMSettings,
  resetLLMSettings,
  testLLMConnection,
  updateLLMSettings,
} from '../api/client'
import { useWorkbenchStore } from '../stores/workbench'
import { useToast } from '../composables/useToast'
import SlideDrawer from './ui/SlideDrawer.vue'
import ModelCombobox from './ui/ModelCombobox.vue'
import AppIcon from './ui/AppIcon.vue'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
})

const emit = defineEmits(['update:modelValue'])

const store = useWorkbenchStore()
const toast = useToast()

const loading = ref(false)
const saving = ref(false)
const resetting = ref(false)
const testing = ref(false)
const visionOverrideOpen = ref(false)
const fallbackOpen = ref(false)

const showPrimaryKey = ref(false)
const showVisionKey = ref(false)
const showFallbackKey = ref(false)
const clearPrimaryKey = ref(false)
const clearVisionKey = ref(false)
const clearFallbackKey = ref(false)
const syncFastWithPrimary = ref(true)
const providerManuallyEdited = ref(false)

const fetchingPrimaryModels = ref(false)
const fetchingVisionModels = ref(false)
const fetchingFallbackModels = ref(false)
const primaryModels = ref([])
const visionModels = ref([])
const fallbackModels = ref([])
const primaryFetchInfo = ref(null)
const visionFetchInfo = ref(null)
const fallbackFetchInfo = ref(null)
const probeResult = ref(null)

const meta = reactive({
  primary_api_key_configured: false,
  primary_api_key_masked: '',
  vision_api_key_configured: false,
  vision_api_key_masked: '',
  fallback_api_key_configured: false,
  fallback_api_key_masked: '',
})

const form = reactive({
  primary_llm_provider: 'deepseek',
  primary_llm_base_url: 'https://api.deepseek.com',
  primary_llm_model: 'deepseek-flash',
  primary_fast_model: 'deepseek-flash',
  primary_vision_model: 'deepseek-flash',
  primary_llm_api_key: '',
  vision_llm_base_url: '',
  vision_llm_api_key: '',
  fallback_llm_provider: 'qwen',
  fallback_llm_base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
  fallback_llm_model: 'qwen-plus',
  fallback_llm_api_key: '',
  force_mock_llm: false,
  llm_timeout_seconds: 60,
  max_audit_rounds: 2,
})

const savedSummary = reactive({
  mode: 'mock',
  provider: 'deepseek',
  primary_llm_provider: 'deepseek',
  primary_llm_base_url: 'https://api.deepseek.com',
  primary_llm_model: 'deepseek-flash',
  primary_fast_model: 'deepseek-flash',
  primary_vision_model: 'deepseek-flash',
  vision_llm_base_url: '',
  fallback_llm_provider: 'qwen',
  fallback_llm_base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1',
  fallback_llm_model: 'qwen-plus',
  force_mock_llm: false,
  llm_timeout_seconds: 60,
  max_audit_rounds: 2,
})

const activeFastModel = computed(() =>
  syncFastWithPrimary.value ? form.primary_llm_model : form.primary_fast_model
)

const activeVisionModelOptions = computed(() => {
  if (visionModels.value.length > 0) {
    return visionModels.value
  }
  return primaryModels.value
})

function isHttpUrl(raw) {
  const trimmed = (raw || '').trim()
  if (!/^https?:\/\//i.test(trimmed)) return false
  try {
    const parsed = new URL(trimmed)
    return (parsed.protocol === 'http:' || parsed.protocol === 'https:') && Boolean(parsed.hostname)
  } catch {
    return false
  }
}

function normalizedAuditRounds() {
  if (form.max_audit_rounds === '' || form.max_audit_rounds == null) {
    return 2
  }
  const n = Number(form.max_audit_rounds)
  return Number.isNaN(n) ? 2 : n
}

const hasUnsavedChanges = computed(() => {
  if (clearPrimaryKey.value || clearVisionKey.value || clearFallbackKey.value) return true
  if (
    form.primary_llm_api_key.trim() ||
    form.vision_llm_api_key.trim() ||
    form.fallback_llm_api_key.trim()
  ) {
    return true
  }
  return (
    form.primary_llm_provider.trim() !== savedSummary.primary_llm_provider ||
    form.primary_llm_base_url.trim() !== savedSummary.primary_llm_base_url ||
    form.primary_llm_model.trim() !== savedSummary.primary_llm_model ||
    activeFastModel.value.trim() !== savedSummary.primary_fast_model ||
    form.primary_vision_model.trim() !== savedSummary.primary_vision_model ||
    form.vision_llm_base_url.trim() !== savedSummary.vision_llm_base_url ||
    form.fallback_llm_provider.trim() !== savedSummary.fallback_llm_provider ||
    form.fallback_llm_base_url.trim() !== savedSummary.fallback_llm_base_url ||
    form.fallback_llm_model.trim() !== savedSummary.fallback_llm_model ||
    Boolean(form.force_mock_llm) !== savedSummary.force_mock_llm ||
    Number(form.llm_timeout_seconds || 60) !== savedSummary.llm_timeout_seconds ||
    normalizedAuditRounds() !== savedSummary.max_audit_rounds
  )
})

function inferProviderFromUrl(rawUrl) {
  const trimmed = (rawUrl || '').trim()
  if (!trimmed) return 'custom'
  const normalized = /^[a-zA-Z][a-zA-Z0-9+.-]*:\/\//.test(trimmed)
    ? trimmed
    : `http://${trimmed}`
  try {
    const parsed = new URL(normalized)
    const host = parsed.hostname.toLowerCase()
    if (host.includes('deepseek')) return 'deepseek'
    if (host.includes('dashscope') || host.includes('aliyuncs')) return 'qwen'
    if (host.includes('openai')) return 'openai'
    if (host.includes('anthropic')) return 'anthropic'
    if (host.includes('openrouter')) return 'openrouter'
    if (host.includes('siliconflow')) return 'siliconflow'
    if (host === 'localhost' || host === '127.0.0.1') return 'local'
    if (/^\d{1,3}(\.\d{1,3}){3}$/.test(host) || host.startsWith('[') || host.includes(':')) {
      return 'custom'
    }
    const parts = host.split('.').filter((p) => p && !['api', 'www', 'v1'].includes(p))
    return parts[0] || 'custom'
  } catch {
    return form.primary_llm_provider || 'custom'
  }
}

const inferredProvider = computed(() =>
  (form.primary_llm_provider || '').trim() || inferProviderFromUrl(form.primary_llm_base_url)
)

function onPrimaryUrlInput() {
  if (!providerManuallyEdited.value) {
    form.primary_llm_provider = inferProviderFromUrl(form.primary_llm_base_url)
  }
}

function hydrateFromResponse(data) {
  const visionModel = data.primary_vision_model || data.primary_fast_model
  const auditRounds =
    data.max_audit_rounds === '' || data.max_audit_rounds == null ? 2 : Number(data.max_audit_rounds)

  form.primary_llm_provider = data.primary_llm_provider
  form.primary_llm_base_url = data.primary_llm_base_url
  form.primary_llm_model = data.primary_llm_model
  form.primary_fast_model = data.primary_fast_model
  form.primary_vision_model = visionModel
  form.primary_llm_api_key = ''

  form.vision_llm_base_url = data.vision_llm_base_url || ''
  form.vision_llm_api_key = ''

  form.fallback_llm_provider = data.fallback_llm_provider
  form.fallback_llm_base_url = data.fallback_llm_base_url
  form.fallback_llm_model = data.fallback_llm_model
  form.fallback_llm_api_key = ''

  form.force_mock_llm = Boolean(data.force_mock_llm)
  form.llm_timeout_seconds = Number(data.llm_timeout_seconds || 60)
  form.max_audit_rounds = auditRounds

  meta.primary_api_key_configured = Boolean(data.primary_api_key_configured)
  meta.primary_api_key_masked = data.primary_api_key_masked || ''
  meta.vision_api_key_configured = Boolean(data.vision_api_key_configured)
  meta.vision_api_key_masked = data.vision_api_key_masked || ''
  meta.fallback_api_key_configured = Boolean(data.fallback_api_key_configured)
  meta.fallback_api_key_masked = data.fallback_api_key_masked || ''

  savedSummary.mode =
    Boolean(data.force_mock_llm) || (!data.primary_api_key_configured && !data.fallback_api_key_configured)
      ? 'mock'
      : 'live'
  savedSummary.provider = (data.primary_llm_provider || '').trim() || inferProviderFromUrl(data.primary_llm_base_url)
  savedSummary.primary_llm_provider = (data.primary_llm_provider || '').trim()
  savedSummary.primary_llm_base_url = (data.primary_llm_base_url || '').trim()
  savedSummary.primary_llm_model = (data.primary_llm_model || '').trim()
  savedSummary.primary_fast_model = (data.primary_fast_model || '').trim()
  savedSummary.primary_vision_model = (visionModel || '').trim()
  savedSummary.vision_llm_base_url = (data.vision_llm_base_url || '').trim()
  savedSummary.fallback_llm_provider = (data.fallback_llm_provider || '').trim()
  savedSummary.fallback_llm_base_url = (data.fallback_llm_base_url || '').trim()
  savedSummary.fallback_llm_model = (data.fallback_llm_model || '').trim()
  savedSummary.force_mock_llm = Boolean(data.force_mock_llm)
  savedSummary.llm_timeout_seconds = Number(data.llm_timeout_seconds || 60)
  savedSummary.max_audit_rounds = auditRounds

  syncFastWithPrimary.value = data.primary_llm_model === data.primary_fast_model
  visionOverrideOpen.value = Boolean(
    data.vision_llm_base_url || data.vision_api_key_configured
  )
  clearPrimaryKey.value = false
  clearVisionKey.value = false
  clearFallbackKey.value = false
  showPrimaryKey.value = false
  showVisionKey.value = false
  showFallbackKey.value = false
  providerManuallyEdited.value =
    Boolean(data.primary_llm_provider) &&
    data.primary_llm_provider !== inferProviderFromUrl(data.primary_llm_base_url)
}

async function fetchSettings() {
  loading.value = true
  probeResult.value = null
  try {
    const data = await getLLMSettings()
    hydrateFromResponse(data)
  } catch (err) {
    toast.error(formatApiError(err, '读取模型配置失败'))
  } finally {
    loading.value = false
  }
}

watch(
  () => props.modelValue,
  (open) => {
    if (open) {
      fetchSettings()
    }
  }
)

function markClearPrimaryKey() {
  form.primary_llm_api_key = ''
  clearPrimaryKey.value = true
}

function markClearVisionKey() {
  form.vision_llm_api_key = ''
  clearVisionKey.value = true
}

function markClearFallbackKey() {
  form.fallback_llm_api_key = ''
  clearFallbackKey.value = true
}

async function handleFetchModels(target) {
  let baseUrl = form.primary_llm_base_url.trim()
  let apiKey = form.primary_llm_api_key.trim() || null
  let ignoreSavedKey = clearPrimaryKey.value && !form.primary_llm_api_key.trim()
  if (target === 'vision') {
    baseUrl = (form.vision_llm_base_url || form.primary_llm_base_url).trim()
    apiKey = (form.vision_llm_api_key || form.primary_llm_api_key).trim() || null
    const hasExplicitVisionKey = Boolean(form.vision_llm_api_key.trim())
    const hasSavedVisionKey = meta.vision_api_key_configured && !clearVisionKey.value
    const inheritsPrimaryKey = !hasExplicitVisionKey && !hasSavedVisionKey
    ignoreSavedKey =
      clearVisionKey.value ||
      (inheritsPrimaryKey && clearPrimaryKey.value && !form.primary_llm_api_key.trim())
  } else if (target === 'fallback') {
    baseUrl = form.fallback_llm_base_url.trim()
    apiKey = form.fallback_llm_api_key.trim() || null
    ignoreSavedKey = clearFallbackKey.value && !form.fallback_llm_api_key.trim()
  }

  if (!baseUrl) {
    return toast.warning('请先填写 Base URL 再获取模型列表')
  }
  if (!isHttpUrl(baseUrl)) {
    return toast.warning('Base URL 必须以 http:// 或 https:// 开头')
  }

  if (target === 'primary') {
    fetchingPrimaryModels.value = true
    primaryFetchInfo.value = null
  } else if (target === 'vision') {
    fetchingVisionModels.value = true
    visionFetchInfo.value = null
  } else {
    fetchingFallbackModels.value = true
    fallbackFetchInfo.value = null
  }

  try {
    const res = await fetchAvailableModels({
      target,
      base_url: baseUrl,
      api_key: apiKey,
      ignore_saved_key: ignoreSavedKey,
    })
    if (res.ok && res.models?.length) {
      if (target === 'primary') {
        primaryModels.value = res.models
      } else if (target === 'vision') {
        visionModels.value = res.models
      } else {
        fallbackModels.value = res.models
      }
    }
    const info = {
      ok: Boolean(res.ok),
      message: res.message,
      latency_ms: res.latency_ms,
    }
    if (target === 'primary') primaryFetchInfo.value = info
    else if (target === 'vision') visionFetchInfo.value = info
    else fallbackFetchInfo.value = info
  } catch (err) {
    const msg = formatApiError(err, '获取模型列表失败')
    const info = { ok: false, message: msg, latency_ms: 0 }
    if (target === 'primary') primaryFetchInfo.value = info
    else if (target === 'vision') visionFetchInfo.value = info
    else fallbackFetchInfo.value = info
  } finally {
    if (target === 'primary') fetchingPrimaryModels.value = false
    else if (target === 'vision') fetchingVisionModels.value = false
    else fetchingFallbackModels.value = false
  }
}

async function handleTest(target = 'primary') {
  const isVision = target === 'vision'
  const baseUrl = isVision
    ? (form.vision_llm_base_url || form.primary_llm_base_url).trim()
    : form.primary_llm_base_url.trim()
  const model = isVision
    ? form.primary_vision_model.trim()
    : form.primary_llm_model.trim()
  const apiKey = isVision
    ? (form.vision_llm_api_key || form.primary_llm_api_key).trim() || null
    : form.primary_llm_api_key.trim() || null
  let ignoreSavedKey = clearPrimaryKey.value && !form.primary_llm_api_key.trim()
  if (isVision) {
    const hasExplicitVisionKey = Boolean(form.vision_llm_api_key.trim())
    const hasSavedVisionKey = meta.vision_api_key_configured && !clearVisionKey.value
    const inheritsPrimaryKey = !hasExplicitVisionKey && !hasSavedVisionKey
    ignoreSavedKey =
      clearVisionKey.value ||
      (inheritsPrimaryKey && clearPrimaryKey.value && !form.primary_llm_api_key.trim())
  }

  if (!baseUrl || !model) {
    return toast.warning('请先填写 Base URL 和模型名称')
  }
  if (!isHttpUrl(baseUrl)) {
    return toast.warning('Base URL 必须以 http:// 或 https:// 开头')
  }
  testing.value = true
  probeResult.value = null
  try {
    probeResult.value = await testLLMConnection({
      target,
      provider: inferredProvider.value,
      base_url: baseUrl,
      model,
      api_key: apiKey,
      ignore_saved_key: ignoreSavedKey,
    })
  } catch (err) {
    probeResult.value = {
      ok: false,
      provider: inferredProvider.value,
      model,
      latency_ms: 0,
      message: formatApiError(err, '测试请求失败'),
    }
  } finally {
    testing.value = false
  }
}

async function handleSave() {
  if (!form.primary_llm_base_url.trim()) return toast.warning('请填写 API Base URL')
  if (!isHttpUrl(form.primary_llm_base_url)) {
    return toast.warning('API Base URL 必须以 http:// 或 https:// 开头')
  }
  if (form.vision_llm_base_url.trim() && !isHttpUrl(form.vision_llm_base_url)) {
    return toast.warning('独立图文 Base URL 必须以 http:// 或 https:// 开头')
  }
  if (form.fallback_llm_base_url.trim() && !isHttpUrl(form.fallback_llm_base_url)) {
    return toast.warning('备选 Base URL 必须以 http:// 或 https:// 开头')
  }
  if (!form.primary_llm_model.trim()) return toast.warning('请填写文字创作模型')
  const fastModel = activeFastModel.value.trim()
  if (!fastModel) return toast.warning('请填写轻量分析 / 质检模型')
  const visionModel = form.primary_vision_model.trim()
  if (!visionModel) return toast.warning('请填写图文视觉模型')

  const fallbackBaseUrl = form.fallback_llm_base_url.trim()
  const auditRounds =
    form.max_audit_rounds === '' || form.max_audit_rounds == null
      ? 2
      : Number(form.max_audit_rounds)

  saving.value = true
  try {
    const payload = {
      primary_llm_provider: inferredProvider.value,
      primary_llm_base_url: form.primary_llm_base_url.trim(),
      primary_llm_model: form.primary_llm_model.trim(),
      primary_fast_model: fastModel,
      primary_vision_model: visionModel,
      clear_primary_api_key: clearPrimaryKey.value,
      vision_llm_base_url: form.vision_llm_base_url.trim(),
      clear_vision_api_key: clearVisionKey.value,
      fallback_llm_provider: form.fallback_llm_provider.trim() || 'qwen',
      fallback_llm_model: form.fallback_llm_model.trim() || 'qwen-plus',
      clear_fallback_api_key: clearFallbackKey.value,
      force_mock_llm: form.force_mock_llm,
      llm_timeout_seconds: Number(form.llm_timeout_seconds || 60),
      max_audit_rounds: Number.isNaN(auditRounds) ? 2 : auditRounds,
    }
    if (fallbackBaseUrl) {
      payload.fallback_llm_base_url = fallbackBaseUrl
    }
    if (form.primary_llm_api_key.trim()) {
      payload.primary_llm_api_key = form.primary_llm_api_key.trim()
    }
    if (form.vision_llm_api_key.trim()) {
      payload.vision_llm_api_key = form.vision_llm_api_key.trim()
    }
    if (form.fallback_llm_api_key.trim()) {
      payload.fallback_llm_api_key = form.fallback_llm_api_key.trim()
    }

    const updated = await updateLLMSettings(payload)
    hydrateFromResponse(updated)
    await store.fetchHealth()
    toast.success(`模型配置已生效：${updated.primary_llm_model}`)
    emit('update:modelValue', false)
  } catch (err) {
    toast.error(formatApiError(err, '保存配置失败'))
  } finally {
    saving.value = false
  }
}

async function handleReset() {
  resetting.value = true
  probeResult.value = null
  primaryFetchInfo.value = null
  visionFetchInfo.value = null
  fallbackFetchInfo.value = null
  try {
    const data = await resetLLMSettings()
    hydrateFromResponse(data)
    await store.fetchHealth()
    toast.success('已恢复为环境变量默认配置')
  } catch (err) {
    toast.error(formatApiError(err, '恢复默认失败'))
  } finally {
    resetting.value = false
  }
}
</script>

<style scoped>
.loading-box {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 48px 0;
  color: var(--ink-muted);
  font-size: var(--text-sm);
}

.settings-body {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.runtime-banner {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 14px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border);
  background: var(--surface-subtle);
}

.runtime-banner.is-live {
  background: var(--ok-bg);
  border-color: var(--ok-border);
}

.runtime-banner.is-mock {
  background: var(--warn-bg);
  border-color: var(--warn-border);
}

.runtime-left {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.runtime-info {
  min-width: 0;
}

.runtime-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  flex-shrink: 0;
}

.runtime-dot.is-on {
  background: var(--ok);
}

.runtime-dot.is-mock {
  background: var(--warn);
}

.runtime-title {
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--ink);
}

.runtime-sub {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
  margin-top: 2px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.section-block {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.section-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.section-title {
  margin: 0;
  font-size: var(--text-xs);
  font-weight: 650;
  color: var(--ink-secondary);
  letter-spacing: 0.02em;
}

.section-hint {
  font-size: 11px;
  color: var(--ink-muted);
}

.form-grid-2 {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.field-label {
  display: flex;
  flex-direction: column;
  gap: 5px;
  font-size: var(--text-xs);
  font-weight: 550;
  color: var(--ink-secondary);
}

.label-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.key-badge {
  font-size: 11px;
  font-weight: 500;
  color: var(--ok);
}

.key-badge.is-empty {
  color: var(--ink-muted);
}

.key-input-wrap {
  display: flex;
  align-items: center;
  gap: 6px;
}

.key-input {
  flex: 1;
  min-width: 0;
}

.icon-only-btn {
  width: 32px;
  padding: 0;
  flex-shrink: 0;
}

.fetch-row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.fetch-status {
  font-size: 11px;
  color: var(--ink-muted);
  line-height: 1.4;
}

.fetch-status.is-ok {
  color: var(--ok);
  font-weight: 550;
}

.fetch-status.is-warn {
  color: var(--warn);
}

.role-card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border);
  background: var(--surface);
}

.role-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.role-title {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--ink);
}

.role-desc {
  font-size: 11px;
  color: var(--ink-muted);
}

.sub-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding-top: 6px;
  border-top: 1px dashed var(--border);
}

.checkbox-row {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--text-xs);
  color: var(--ink-secondary);
  cursor: pointer;
}

.checkbox-row input {
  accent-color: var(--accent);
}

.inline-collapse-btn {
  display: inline-flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  padding: 6px 0 0;
  border: none;
  border-top: 1px dashed var(--border);
  background: transparent;
  color: var(--ink-secondary);
  font-size: 11px;
  font-weight: 550;
  cursor: pointer;
  text-align: left;
}

.inline-collapse-btn:hover {
  color: var(--accent);
}

.nested-box {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 10px 12px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border);
  background: var(--surface-subtle);
}

.toggle-card {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 10px 12px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border);
  background: var(--surface-subtle);
  cursor: pointer;
}

.toggle-title {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--ink);
}

.toggle-desc {
  font-size: 11px;
  color: var(--ink-muted);
  margin-top: 2px;
}

.toggle-check {
  width: 16px;
  height: 16px;
  accent-color: var(--accent);
  flex-shrink: 0;
}

.collapse-trigger {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  padding: 9px 12px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border);
  background: var(--surface-subtle);
  color: var(--ink-secondary);
  font-size: var(--text-xs);
  font-weight: 600;
  cursor: pointer;
}

.collapse-trigger:hover {
  background: var(--surface-hover);
  color: var(--ink);
}

.probe-banner {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 10px 12px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border);
  font-size: var(--text-xs);
}

.probe-banner.is-ok {
  background: var(--ok-bg);
  border-color: var(--ok-border);
  color: var(--ok);
}

.probe-banner.is-err {
  background: var(--danger-bg);
  border-color: var(--danger-border);
  color: var(--danger);
}

.probe-text {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.probe-msg {
  font-weight: 600;
}

.probe-meta {
  font-size: 11px;
  opacity: 0.9;
}

.runtime-badges {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
}

.unsaved-badge {
  font-size: 11px;
  font-weight: 600;
  padding: 2px 7px;
  border-radius: var(--radius-pill);
  background: var(--surface);
  border: 1px solid var(--border-strong);
  color: var(--ink-secondary);
}

.drawer-footer-stack {
  width: 100%;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.drawer-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  width: 100%;
}

.drawer-actions-left {
  display: flex;
  align-items: center;
  gap: 6px;
}

.spin {
  animation: spin 1s linear infinite;
}

@keyframes spin {
  from {
    transform: rotate(0deg);
  }
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 560px) {
  .form-grid-2 {
    grid-template-columns: 1fr;
  }
}
</style>
