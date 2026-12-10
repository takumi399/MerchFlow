<template>
  <section class="narrative-pane" aria-label="Agent 推理与合规审校流">
    <div class="narrative-scroll">
      <!-- User Brief Prompt Bubble (No banned kicker/eyebrow above title) -->
      <div class="brief-card">
        <div class="brief-top">
          <h2 class="brief-title">{{ task.title || product.title || '营销文案生成任务' }}</h2>
          <span
            class="status-pill"
            :class="`is-${(task.status || 'pending').toLowerCase()}`"
          >
            {{ statusLabel(task.status) }}
          </span>
        </div>
        <div class="brief-meta">
          <span v-if="product.category" class="meta-tag">{{ product.category }}</span>
          <span v-if="product.price" class="meta-tag mono tabular-nums">{{ product.price }}</span>
          <span v-if="viralStyleLabel" class="meta-tag is-style">{{ viralStyleLabel }}</span>
          <span
            v-for="p in task.platforms || state.all_platforms || []"
            :key="p"
            class="meta-tag"
          >
            {{ platformLabel(p) }}
          </span>
        </div>

        <div v-if="productImages.length" class="brief-thumbs">
          <img
            v-for="(url, idx) in productImages"
            :key="url"
            :src="url"
            :alt="`商品实拍图 ${idx + 1}`"
            class="brief-thumb"
          />
        </div>

        <div class="brief-receipt mono tabular-nums">
          <span>{{ totalTokens.toLocaleString() }} tok</span>
          <span>·</span>
          <span>¥{{ Number(task.total_cost_cny || 0).toFixed(4) }}</span>
          <span>·</span>
          <span :class="{ 'is-saved': (task.saved_tokens || 0) > 0 }">
            缓存省 {{ (task.saved_tokens || 0).toLocaleString() }}
          </span>
          <span>·</span>
          <span>自修正 {{ displayRevisionRound }} 轮</span>
        </div>
      </div>

      <!-- SSE Connection Dropped Banner -->
      <button
        v-if="store.sseState === 'error'"
        type="button"
        class="sse-reconnect-banner"
        @click="handleReconnect"
      >
        <AppIcon name="alert" :size="14" />
        <span>实时连接中断 · 点击重新连接</span>
        <AppIcon name="refresh" :size="13" class="reconnect-icon" />
      </button>

      <!-- Error Notice -->
      <div v-if="displayErrorMessage" class="narrative-error">
        <AppIcon name="alert" :size="15" />
        <span>{{ displayErrorMessage }}</span>
      </div>

      <!-- Agent Narrative Timeline -->
      <div class="story-stream">
        <!-- Step 1: Ingest -->
        <div v-if="product.title" class="story-step">
          <span class="step-marker is-done">
            <AppIcon name="check" :size="11" :stroke-width="2.4" />
          </span>
          <div class="step-body">
            <button
              type="button"
              class="step-header"
              :aria-expanded="showHighlights"
              @click="showHighlights = !showHighlights"
            >
              <span class="step-title">
                {{ productImages.length ? `视觉识图解析完成（${productImages.length} 张实拍图）` : '已接入并解析商品档案' }}
              </span>
              <span class="step-sub mono tabular-nums">{{ ingestLatency }}ms</span>
              <AppIcon :name="showHighlights ? 'chevron-down' : 'chevron-right'" :size="13" />
            </button>
            <div v-if="showHighlights" class="step-ingest-details">
              <div v-if="product.ocr_text" class="ocr-line">
                <strong>识图 OCR：</strong>{{ product.ocr_text }}
              </div>
              <ul v-if="productHighlights.length" class="step-list">
                <li v-for="(h, i) in productHighlights" :key="i">{{ h }}</li>
              </ul>
              <ul v-if="productVisualCues.length" class="step-list is-cues">
                <li v-for="(c, i) in productVisualCues" :key="`c-${i}`">{{ c }}</li>
              </ul>
            </div>
          </div>
        </div>

        <!-- Step 2: Hybrid RAG -->
        <div v-if="citations.length" class="story-step">
          <span class="step-marker is-done">
            <AppIcon name="book" :size="11" />
          </span>
          <div class="step-body">
            <button
              type="button"
              class="step-header"
              :aria-expanded="showCitations"
              @click="showCitations = !showCitations"
            >
              <span class="step-title">RAG 召回 {{ citations.length }} 条品牌规范与法规红线</span>
              <AppIcon :name="showCitations ? 'chevron-down' : 'chevron-right'" :size="13" />
            </button>

            <div class="citation-pills">
              <span
                v-for="(c, idx) in citations.slice(0, 3)"
                :key="c?.chunk_id || idx"
                class="cit-pill"
              >
                <span>{{ c?.doc_title || c?.title || '未命名依据' }}</span>
                <span v-if="scoreOf(c) !== null" class="mono tabular-nums">
                  {{ scoreOf(c).toFixed(2) }}
                </span>
              </span>
            </div>

            <div v-if="showCitations" class="citation-drawer">
              <div
                v-for="(c, idx) in citations"
                :key="c?.chunk_id || idx"
                class="cit-detail"
              >
                <div class="cit-detail-head">
                  <span class="cat-badge" :class="`is-${c?.category}`">
                    {{ categoryLabel(c?.category) }}
                  </span>
                  <strong>{{ c?.doc_title || c?.title || '未命名依据' }}</strong>
                  <span v-if="scoreOf(c) !== null" class="mono tabular-nums cit-s">
                    {{ scoreOf(c).toFixed(2) }}
                  </span>
                </div>
                <p>{{ c?.content }}</p>
              </div>
            </div>
          </div>
        </div>

        <!-- Step 3: Analyze Selling Points -->
        <div v-if="sellingPoints.length || isWaiting" class="story-step">
          <span class="step-marker is-done">
            <AppIcon name="sparkles" :size="11" />
          </span>
          <div class="step-body">
            <div class="step-header-row">
              <span class="step-title">
                {{ sellingPoints.length ? `提炼出 ${sellingPoints.length} 条核心卖点` : '暂无核心卖点（可手动补充）' }}
              </span>
              <button
                v-if="isWaiting"
                type="button"
                class="link-btn"
                @click="togglePointsEditor"
              >
                <AppIcon name="edit" :size="12" />
                <span>{{ editingPoints ? '收起微调' : '微调卖点' }}</span>
              </button>
            </div>

            <ol v-if="!editingPoints && sellingPoints.length" class="selling-ol">
              <li v-for="(sp, idx) in sellingPoints" :key="idx">{{ sp }}</li>
            </ol>

            <div v-else-if="editingPoints" class="points-editor">
              <div
                v-for="(_, idx) in draftPoints"
                :key="idx"
                class="point-edit-row"
              >
                <textarea
                  v-model="draftPoints[idx]"
                  rows="2"
                  class="field-textarea point-edit-textarea"
                  placeholder="输入核心卖点…"
                ></textarea>
                <button
                  v-if="draftPoints.length > 1"
                  type="button"
                  class="btn btn-ghost btn-sm"
                  @click="draftPoints.splice(idx, 1)"
                >
                  <AppIcon name="x" :size="13" />
                </button>
              </div>
              <div class="points-edit-actions">
                <button
                  type="button"
                  class="btn btn-ghost btn-sm"
                  @click="draftPoints.push('')"
                >
                  <AppIcon name="plus" :size="12" />
                  <span>添加</span>
                </button>
                <input
                  v-model="analysisFeedback"
                  type="text"
                  class="field-input feedback-mini"
                  placeholder="补充下游指令（可选）"
                />
                <button
                  type="button"
                  class="btn btn-primary btn-sm"
                  :disabled="submitting"
                  @click="submitAnalyzeRerun"
                >
                  <AppIcon name="refresh" :size="12" />
                  <span>保存卖点并重新生成</span>
                </button>
              </div>
            </div>
          </div>
        </div>

        <!-- Step 4: Audit Self-Correction Loop (Signature Story) -->
        <div v-if="auditRuns.length" class="story-step">
          <span
            class="step-marker"
            :class="lastAuditPassed ? 'is-ok' : 'is-danger'"
          >
            <AppIcon :name="lastAuditPassed ? 'shield' : 'alert'" :size="11" />
          </span>
          <div class="step-body">
            <!-- Round 0 Rejection Alert -->
            <div v-if="rejectedAudit" class="audit-alert-box">
              <div class="alert-head">
                <span class="alert-tag">第 0 轮合规自检拦截</span>
                <span class="mono tabular-nums">
                  评分 {{ rejectedAudit.output_json?.score ?? 0 }}/100 ·
                  {{ (rejectedAudit.output_json?.violations || []).length }} 项违规
                </span>
              </div>
              <ul class="alert-list">
                <li
                  v-for="(v, idx) in visibleViolations"
                  :key="idx"
                >
                  <strong v-if="v.platform">[{{ platformLabel(v.platform) }}]</strong>
                  {{ v.message || v.detail || v.rule }}
                </li>
              </ul>
              <button
                v-if="allViolations.length > 4"
                type="button"
                class="violations-more-btn"
                @click="showAllViolations = !showAllViolations"
              >
                {{ showAllViolations ? '收起多余违规项' : `展开其余 ${allViolations.length - 4} 项违规明细` }}
              </button>
              <div class="alert-auto-note">
                <AppIcon :name="didAutoRewrite ? 'refresh' : 'alert'" :size="12" />
                <span>
                  {{
                    didAutoRewrite
                      ? '已自动携修改意见打回 copywrite 节点重写'
                      : '当前未触发自动重写，请人工复核违规项后修改'
                  }}
                </span>
              </div>
            </div>

            <!-- Final Audit Pass -->
            <div v-if="passedAudit" class="audit-pass-box">
              <AppIcon name="check-circle" :size="14" />
              <span>
                {{ rejectedAudit ? `第 ${passedAudit.output_json?.revision_round ?? 1} 轮自修正完成` : '合规质检一次通过' }}
                · 评分 <strong class="mono tabular-nums">{{ passedAudit.output_json?.score ?? 100 }}/100</strong>
                （0 项违规）
              </span>
            </div>

            <div v-if="staleCount > 0" class="stale-note">
              已有 {{ staleCount }} 条历史节点因上游改写已标记为历史版本（<code class="mono">STALE</code>）
            </div>
          </div>
        </div>

        <!-- Running Progress Indicator -->
        <div v-if="(task.status === 'RUNNING' || task.status === 'PENDING') && store.sseState !== 'error'" class="story-step">
          <span class="step-marker is-running">
            <AppIcon name="loader" :size="11" class="spin" />
          </span>
          <div class="step-body">
            <div class="running-line">
              正在执行节点 <code class="mono">{{ task.current_node || 'ingest' }}</code>…
            </div>
          </div>
        </div>

        <!-- Expandable Engineering Trace & Live SSE Log -->
        <div class="trace-collapse">
          <button
            type="button"
            class="trace-trigger"
            :aria-expanded="showTrace"
            @click="userToggledTrace = true; showTrace = !showTrace"
          >
            <AppIcon :name="showTrace ? 'chevron-down' : 'chevron-right'" :size="14" />
            <span class="tabular-nums">
              节点执行明细 ({{ nodeRuns.length }}) 与 SSE 事件流 ({{ events.length }})
            </span>
          </button>

          <div v-if="showTrace" class="trace-box">
            <div class="trace-subtabs">
              <button
                type="button"
                class="subtab-btn"
                :class="{ 'is-active': traceTab === 'nodes' }"
                @click="traceTab = 'nodes'"
              >
                节点流水 ({{ nodeRuns.length }})
              </button>
              <button
                type="button"
                class="subtab-btn"
                :class="{ 'is-active': traceTab === 'sse' }"
                @click="traceTab = 'sse'"
              >
                SSE 实时流 ({{ events.length }})
              </button>
            </div>

            <div v-if="traceTab === 'nodes'" class="node-table">
              <div
                v-for="(r, idx) in nodeRuns"
                :key="r.id || idx"
                class="node-row"
                :class="{ 'is-stale': r.status === 'STALE', 'is-failed': r.status === 'FAILED' }"
              >
                <button
                  type="button"
                  class="node-row-btn"
                  :aria-expanded="Boolean(expandedNodes[r.id || idx])"
                  @click="expandedNodes[r.id || idx] = !expandedNodes[r.id || idx]"
                >
                  <span class="mono tabular-nums n-seq">#{{ r.run_seq || idx + 1 }}</span>
                  <span class="n-name">
                    <strong>{{ nodeLabel(r.node_name) }}</strong>
                    <span v-if="r.branch_key" class="n-branch">{{ platformLabel(r.branch_key) }}</span>
                    <span v-if="r.model" class="n-model mono">{{ r.model }}</span>
                    <span v-if="r.status === 'FAILED'" class="n-tag is-failed">失败</span>
                    <span v-if="r.cache_hit" class="n-tag is-cache">CACHE</span>
                    <span v-if="r.status === 'STALE'" class="n-tag is-stale">STALE</span>
                    <span v-if="r.output_json?.fallback_used" class="n-tag is-warn">FALLBACK</span>
                  </span>
                  <span class="n-metrics mono tabular-nums">
                    {{ r.latency_ms ?? 0 }}ms · {{ (r.prompt_tokens || 0) + (r.completion_tokens || 0) }} tok · ¥{{ Number(r.cost_cny || 0).toFixed(4) }}
                  </span>
                </button>
                <div v-if="expandedNodes[r.id || idx]" class="node-expand-body">
                  <div v-if="r.status === 'FAILED' || r.error_message" class="node-error-box">
                    {{ formatTaskErrorMessage(r.error_message) || '该节点执行失败，未返回详细错误日志。' }}
                  </div>
                  <pre v-if="r.output_json != null || r.status !== 'FAILED'" class="node-json mono">{{ formatJson(r.output_json) }}</pre>
                </div>
              </div>
            </div>

            <div v-else class="sse-table">
              <div
                v-for="evt in [...events].reverse().slice(0, 35)"
                :key="evt.id"
                class="sse-item mono"
              >
                <span class="tabular-nums sse-seq">#{{ evt.id }}</span>
                <span class="sse-evt">{{ evt.event_type }}</span>
                <span class="sse-node">{{ evt.payload?.node_name || evt.payload?.action || '' }}</span>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <!-- Pinned Bottom HITL Command Bar (when WAITING_REVIEW) -->
    <div v-if="isWaiting" class="hitl-bar">
      <div class="hitl-input-wrap">
        <input
          v-model="platformFeedback"
          type="text"
          class="hitl-input"
          :placeholder="`对「${platformLabel(activePlatform)}」提修改要求（仅重跑本平台，不浪费其余平台）…`"
          @keydown.enter.prevent="submitPlatformRerun"
        />
        <div class="hitl-actions">
          <button
            type="button"
            class="btn btn-sm"
            :disabled="submitting"
            @click="submitPlatformRerun"
          >
            <AppIcon name="refresh" :size="13" />
            <span>仅重跑{{ platformLabel(activePlatform) }}</span>
          </button>
          <button
            type="button"
            class="btn btn-primary btn-sm"
            :disabled="submitting"
            @click="$emit('submit-review', { action: 'approve' })"
          >
            <AppIcon v-if="submitting" name="loader" :size="13" class="spin" />
            <AppIcon v-else name="check" :size="13" />
            <span>审核通过并导出</span>
          </button>
        </div>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { KNOWLEDGE_CATEGORY_MAP, PLATFORM_LABEL_MAP, VIRAL_STYLE_LABEL_MAP } from '../api/client'
import { useWorkbenchStore } from '../stores/workbench'
import { useToast } from '../composables/useToast'
import AppIcon from './ui/AppIcon.vue'

const props = defineProps({
  task: { type: Object, required: true },
  state: { type: Object, default: () => ({}) },
  nodeRuns: { type: Array, default: () => [] },
  events: { type: Array, default: () => [] },
  activePlatform: { type: String, default: 'xiaohongshu' },
  submitting: { type: Boolean, default: false },
  errorMessage: { type: String, default: '' },
})

const emit = defineEmits(['submit-review'])
const store = useWorkbenchStore()
const toast = useToast()

const showHighlights = ref(false)
const showCitations = ref(false)
const editingPoints = ref(false)
const draftPoints = ref([])
const analysisFeedback = ref('')
const platformFeedback = ref('')
const showTrace = ref(false)
const userToggledTrace = ref(false)
const showAllViolations = ref(false)
const traceTab = ref('nodes')
const expandedNodes = reactive({})

const isWaiting = computed(() => props.task?.status === 'WAITING_REVIEW')
const product = computed(() => (props.state?.product && typeof props.state.product === 'object' ? props.state.product : {}))
const productImages = computed(() => {
  const imgs = product.value?.image_urls ?? props.state?.image_urls
  return Array.isArray(imgs) ? imgs : []
})
const productHighlights = computed(() =>
  Array.isArray(product.value?.highlights) ? product.value.highlights : []
)
const productVisualCues = computed(() =>
  Array.isArray(product.value?.visual_cues) ? product.value.visual_cues : []
)
const viralStyleLabel = computed(() => {
  const key = props.state?.viral_style
  return key ? VIRAL_STYLE_LABEL_MAP[key] || '' : ''
})
const citations = computed(() =>
  Array.isArray(props.state?.rag_citations) ? props.state.rag_citations : []
)
const sellingPoints = computed(() =>
  Array.isArray(props.state?.selling_points) ? props.state.selling_points : []
)

function formatTaskErrorMessage(raw) {
  const text = typeof raw === 'string' ? raw.trim() : ''
  if (!text) return ''
  if (/Blocked non-public IP/i.test(text) || (/SSRF/i.test(text) && /private|loopback|reserved|non-public/i.test(text))) {
    return '出于安全策略，已拦截内网、回环或保留地址的网页抓取（仅支持公开可访问的 HTTP/HTTPS 链接）。'
  }
  return text
}

const taskFailureMessage = computed(() => {
  if (props.task?.status !== 'FAILED' && !props.task?.error_message) return ''
  const formatted = formatTaskErrorMessage(props.task?.error_message)
  if (formatted) return formatted
  return '任务执行失败，请检查模型配置或输入参数后重试。'
})

const displayErrorMessage = computed(() => {
  if (taskFailureMessage.value) return taskFailureMessage.value
  return formatTaskErrorMessage(props.errorMessage)
})

watch(
  sellingPoints,
  (pts) => {
    draftPoints.value = pts.map((p) => (typeof p === 'string' ? p : String(p ?? '')))
  },
  { immediate: true }
)

watch(
  () => props.task?.status,
  (status, prev) => {
    if (userToggledTrace.value) return
    if (status === 'RUNNING' || status === 'PENDING') {
      showTrace.value = true
    } else if (prev === 'RUNNING' && status === 'WAITING_REVIEW') {
      showTrace.value = false
    }
  },
  { immediate: true }
)

const totalTokens = computed(
  () => (props.task?.total_prompt_tokens || 0) + (props.task?.total_completion_tokens || 0)
)

const ingestLatency = computed(() => {
  const run = props.nodeRuns.find((r) => r.node_name === 'ingest')
  return run?.latency_ms ?? 0
})

const auditRuns = computed(() =>
  props.nodeRuns.filter((r) => r.node_name === 'audit' && r.status !== 'STALE')
)

const rejectedAudit = computed(() =>
  auditRuns.value.find((r) => r.output_json?.passed === false) || null
)

const allViolations = computed(() => {
  const list = rejectedAudit.value?.output_json?.violations
  return Array.isArray(list) ? list : []
})

const visibleViolations = computed(() =>
  showAllViolations.value ? allViolations.value : allViolations.value.slice(0, 4)
)

const passedAudit = computed(() => {
  const passes = auditRuns.value.filter((r) => r.output_json?.passed === true)
  return passes.length ? passes[passes.length - 1] : null
})

const didAutoRewrite = computed(() => {
  if (!rejectedAudit.value) return false
  if (props.state?.max_audit_rounds === 0) return false
  if (passedAudit.value) return true
  if (auditRuns.value.length > 1) return true
  return ['RUNNING', 'PENDING'].includes(props.task?.status)
})

const displayRevisionRound = computed(() =>
  Math.max(
    Number(props.task?.revision_round ?? 0),
    Number(props.state?.revision_round ?? 0),
    Number(passedAudit.value?.output_json?.revision_round ?? 0)
  )
)

const lastAuditPassed = computed(() => {
  if (!auditRuns.value.length) return true
  return Boolean(auditRuns.value[auditRuns.value.length - 1].output_json?.passed)
})

const staleCount = computed(
  () => props.nodeRuns.filter((r) => r.status === 'STALE').length
)

function statusLabel(status) {
  const map = {
    PENDING: '排队中',
    RUNNING: '运行中',
    WAITING_REVIEW: '待定稿',
    COMPLETED: '已归档',
    FAILED: '失败',
  }
  return map[status] || status
}

function platformLabel(key) {
  return PLATFORM_LABEL_MAP[key] || key
}

function categoryLabel(cat) {
  return KNOWLEDGE_CATEGORY_MAP[cat] || cat
}

function nodeLabel(name) {
  const map = {
    ingest: '商品接入',
    rag_retrieve: 'RAG 检索',
    analyze: '卖点提炼',
    copywrite: '文案生成',
    audit: '合规质检',
    human_review: '人工审核',
    export: '导出归档',
  }
  return map[name] || name
}

function scoreOf(c) {
  if (!c || typeof c !== 'object') return null
  const v = c.score ?? c.hybrid_score
  return typeof v === 'number' && Number.isFinite(v) ? v : null
}

function formatJson(obj) {
  try {
    return JSON.stringify(obj ?? {}, null, 2)
  } catch {
    return String(obj)
  }
}

async function handleReconnect() {
  await store.reconnectStream()
}

function togglePointsEditor() {
  editingPoints.value = !editingPoints.value
  if (editingPoints.value && !draftPoints.value.length) {
    draftPoints.value = ['']
  }
}

function submitAnalyzeRerun() {
  if (props.submitting) return
  const cleaned = draftPoints.value.map((s) => String(s || '').trim()).filter(Boolean)
  if (!cleaned.length) {
    toast.warning('请至少保留一条卖点')
    return
  }
  emit(
    'submit-review',
    {
      action: 'rerun_from_analyze',
      edited_analysis: {
        selling_points: cleaned,
        target_audience: props.state?.target_audience || '',
        tone_guidance: props.state?.tone_guidance || '',
      },
      feedback: analysisFeedback.value.trim() || undefined,
    },
    () => {
      editingPoints.value = false
      analysisFeedback.value = ''
    }
  )
}

function submitPlatformRerun() {
  if (props.submitting) return
  emit(
    'submit-review',
    {
      action: 'rerun_platform',
      platforms: [props.activePlatform],
      feedback: platformFeedback.value.trim() || undefined,
    },
    () => {
      platformFeedback.value = ''
    }
  )
}
</script>

<style scoped>
.narrative-pane {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 0;
  min-width: 0;
  background: var(--bg);
}

.narrative-scroll {
  flex: 1;
  overflow-y: auto;
  padding: 20px 24px 28px;
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.brief-card {
  background: var(--surface-subtle);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.brief-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.brief-title {
  margin: 0;
  font-size: var(--text-md);
  font-weight: 650;
  color: var(--ink);
  line-height: 1.35;
}

.brief-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.meta-tag {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: var(--radius-pill);
  background: var(--surface);
  border: 1px solid var(--border);
  color: var(--ink-secondary);
}

.meta-tag.is-style {
  background: var(--accent-soft);
  border-color: var(--accent-border);
  color: var(--accent-hover);
  font-weight: 600;
}

.brief-thumbs {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}

.brief-thumb {
  width: 52px;
  height: 52px;
  border-radius: var(--radius-sm);
  object-fit: cover;
  border: 1px solid var(--border);
}

.step-ingest-details {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.ocr-line {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  padding: 6px 9px;
}

.step-list.is-cues {
  color: var(--ink-muted);
}

.brief-receipt {
  padding-top: 8px;
  border-top: 1px solid var(--border);
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  font-size: 11px;
  color: var(--ink-muted);
}

.brief-receipt .is-saved {
  color: var(--ok);
  font-weight: 650;
}

.sse-reconnect-banner {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border-radius: var(--radius-md);
  background: var(--warn-bg);
  border: 1px solid var(--warn-border);
  color: var(--warn);
  font-size: var(--text-xs);
  font-weight: 600;
  cursor: pointer;
  text-align: left;
  transition: background-color var(--dur-fast) var(--ease-out);
}

.sse-reconnect-banner:hover {
  background: var(--surface-subtle);
}

.reconnect-icon {
  margin-left: auto;
}

.narrative-error {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 12px;
  border-radius: var(--radius-md);
  background: var(--danger-bg);
  border: 1px solid var(--danger-border);
  color: var(--danger);
  font-size: var(--text-xs);
  overflow-wrap: anywhere;
}

.story-stream {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.story-step {
  display: flex;
  align-items: flex-start;
  gap: 11px;
}

.step-marker {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  margin-top: 1px;
  background: var(--surface);
  border: 1px solid var(--border-strong);
  color: var(--ink-secondary);
}

.step-marker.is-done {
  background: var(--surface-subtle);
  color: var(--ink);
}

.step-marker.is-ok {
  background: var(--ok-bg);
  border-color: var(--ok-border);
  color: var(--ok);
}

.step-marker.is-danger {
  background: var(--danger-bg);
  border-color: var(--danger-border);
  color: var(--danger);
}

.step-marker.is-running {
  background: var(--info-bg);
  border-color: var(--info-border);
  color: var(--info);
}

.step-body {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.step-header {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  border: none;
  background: transparent;
  padding: 2px 0;
  color: var(--ink);
  cursor: pointer;
  text-align: left;
}

.step-header-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.step-title {
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--ink);
}

.step-sub {
  font-size: 11px;
  color: var(--ink-muted);
}

.link-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: none;
  background: transparent;
  color: var(--accent);
  font-size: var(--text-xs);
  font-weight: 600;
  cursor: pointer;
  padding: 2px 4px;
}

.link-btn:hover {
  text-decoration: underline;
}

.step-list,
.selling-ol {
  margin: 0;
  padding-left: 18px;
  font-size: var(--text-sm);
  color: var(--ink-secondary);
  line-height: 1.65;
}

.citation-pills {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.cit-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 3px 9px;
  border-radius: var(--radius-pill);
  background: var(--surface);
  border: 1px solid var(--border);
  font-size: 11px;
  color: var(--ink-secondary);
}

.citation-drawer {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 10px 12px;
  border-radius: var(--radius-md);
  background: var(--surface);
  border: 1px solid var(--border);
}

.cit-detail-head {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-xs);
}

.cit-detail-head strong {
  flex: 1;
}

.cit-s {
  color: var(--accent);
  font-weight: 600;
}

.cit-detail p {
  margin: 4px 0 0;
  font-size: var(--text-xs);
  color: var(--ink-muted);
  line-height: 1.5;
}

.cat-badge {
  font-size: 10px;
  font-weight: 650;
  padding: 1px 6px;
  border-radius: var(--radius-pill);
}

.cat-badge.is-brand_guideline {
  background: var(--accent-soft);
  color: var(--accent-hover);
}

.cat-badge.is-forbidden_rule {
  background: var(--danger-bg);
  color: var(--danger);
}

.cat-badge.is-high_conv_example {
  background: var(--ok-bg);
  color: var(--ok);
}

.points-editor {
  display: flex;
  flex-direction: column;
  gap: 7px;
  padding: 10px;
  border-radius: var(--radius-md);
  background: var(--surface);
  border: 1px solid var(--border);
}

.point-edit-row {
  display: flex;
  align-items: flex-start;
  gap: 6px;
}

.point-edit-textarea {
  flex: 1;
  min-width: 0;
  font-size: var(--text-xs);
  padding: 7px 10px;
}

.points-edit-actions {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.feedback-mini {
  flex: 1;
  min-width: 140px;
  height: 30px;
  font-size: var(--text-xs);
}

.audit-alert-box {
  padding: 11px 13px;
  border-radius: var(--radius-md);
  background: var(--danger-bg);
  border: 1px solid var(--danger-border);
  color: var(--danger);
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.alert-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  font-size: var(--text-xs);
  font-weight: 650;
}

.alert-list {
  margin: 0;
  padding-left: 16px;
  font-size: var(--text-xs);
  line-height: 1.55;
}

.alert-auto-note {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: 11px;
  font-weight: 600;
}

.violations-more-btn {
  align-self: flex-start;
  border: none;
  background: transparent;
  padding: 2px 0;
  color: var(--danger);
  font-size: 11px;
  font-weight: 650;
  text-decoration: underline;
  text-underline-offset: 3px;
  cursor: pointer;
}

.audit-pass-box {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  padding: 8px 12px;
  border-radius: var(--radius-md);
  background: var(--ok-bg);
  border: 1px solid var(--ok-border);
  color: var(--ok);
  font-size: var(--text-xs);
  font-weight: 550;
}

.stale-note {
  font-size: 11px;
  color: var(--ink-muted);
}

.running-line {
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}

.trace-collapse {
  margin-top: 4px;
  padding-top: 12px;
  border-top: 1px solid var(--border);
}

.trace-trigger {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  border: none;
  background: transparent;
  padding: 4px 0;
  color: var(--ink-muted);
  font-size: var(--text-xs);
  font-weight: 550;
  cursor: pointer;
}

.trace-trigger:hover {
  color: var(--ink);
}

.trace-box {
  margin-top: 8px;
  border: 1px solid var(--border);
  border-radius: var(--radius-md);
  background: var(--surface);
  overflow: hidden;
}

.trace-subtabs {
  display: flex;
  gap: 4px;
  padding: 6px 8px;
  border-bottom: 1px solid var(--border);
  background: var(--surface-subtle);
}

.subtab-btn {
  border: none;
  background: transparent;
  font-size: 11px;
  font-weight: 600;
  color: var(--ink-muted);
  padding: 4px 10px;
  border-radius: var(--radius-pill);
  cursor: pointer;
}

.subtab-btn.is-active {
  background: var(--surface);
  color: var(--ink);
}

.node-table,
.sse-table {
  max-height: 260px;
  overflow-y: auto;
}

.node-row {
  border-bottom: 1px solid var(--border);
}

.node-row:last-child {
  border-bottom: none;
}

.node-row.is-stale {
  opacity: 0.55;
}

.node-row-btn {
  width: 100%;
  border: none;
  background: transparent;
  padding: 7px 10px;
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 11px;
  color: var(--ink);
  cursor: pointer;
  text-align: left;
}

.node-row-btn:hover {
  background: var(--surface-subtle);
}

.n-seq {
  color: var(--ink-muted);
  width: 24px;
}

.n-name {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 5px;
  flex-wrap: wrap;
}

.n-branch {
  color: var(--info);
  font-weight: 600;
}

.n-model {
  font-size: 10px;
  padding: 1px 6px;
  border-radius: var(--radius-sm);
  background: var(--surface-subtle);
  border: 1px solid var(--border);
  color: var(--ink-secondary);
}

.n-tag {
  font-size: 10px;
  font-weight: 700;
  padding: 1px 5px;
  border-radius: var(--radius-pill);
}

.n-tag.is-cache {
  background: var(--ok-bg);
  color: var(--ok);
}

.n-tag.is-stale {
  background: var(--surface-hover);
  color: var(--ink-muted);
}

.n-tag.is-warn {
  background: var(--warn-bg);
  color: var(--warn);
}

.n-tag.is-failed {
  background: var(--danger-bg);
  color: var(--danger);
}

.n-metrics {
  color: var(--ink-muted);
}

.node-expand-body {
  border-top: 1px solid var(--border);
  background: var(--surface-subtle);
}

.node-error-box {
  padding: 8px 10px;
  background: var(--danger-bg);
  color: var(--danger);
  font-size: var(--text-xs);
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.node-json {
  margin: 0;
  padding: 8px 10px;
  background: var(--surface-subtle);
  font-size: 11px;
  color: var(--ink-secondary);
  max-height: 160px;
  overflow: auto;
  white-space: pre-wrap;
  word-break: break-word;
}

.sse-item {
  display: grid;
  grid-template-columns: 34px 1fr auto;
  gap: 6px;
  padding: 5px 10px;
  border-bottom: 1px solid var(--border);
  font-size: 11px;
}

.sse-seq {
  color: var(--ink-muted);
}

.sse-evt {
  font-weight: 600;
}

.sse-node {
  color: var(--accent);
}

/* Pinned Bottom HITL Command Bar */
.hitl-bar {
  padding: 12px 24px 16px;
  border-top: 1px solid var(--border);
  background: var(--bg);
}

.hitl-input-wrap {
  background: var(--surface);
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-card);
  padding: 10px 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
  transition: border-color var(--dur-fast) var(--ease-out), box-shadow var(--dur-fast) var(--ease-out);
}

.hitl-input-wrap:focus-within {
  border-color: var(--accent);
  box-shadow: 0 0 0 3px var(--accent-soft);
}

.hitl-input {
  width: 100%;
  border: none;
  background: transparent;
  font-size: var(--text-sm);
  color: var(--ink);
  padding: 2px;
}

.hitl-input:focus {
  outline: none;
}

.hitl-input::placeholder {
  color: var(--ink-placeholder);
}

.hitl-actions {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  flex-wrap: wrap;
}

@media (max-width: 640px) {
  .narrative-scroll {
    padding: 14px 12px 20px;
  }
  .hitl-bar {
    padding: 10px 12px 14px;
  }
}
</style>
