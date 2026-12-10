<template>
  <section class="artifact-well" aria-label="生成文案成品画布">
    <div class="artifact-sheet">
      <!-- Artifact Header Toolbar -->
      <header class="artifact-bar">
        <div class="plat-tabs" role="tablist" aria-label="发布平台切换">
          <button
            v-for="plat in platformKeys"
            :key="plat"
            type="button"
            role="tab"
            :aria-selected="activePlatform === plat"
            class="plat-tab"
            :class="{ 'is-active': activePlatform === plat }"
            @click="$emit('update:activePlatform', plat)"
          >
            {{ platformLabel(plat) }}
          </button>
        </div>

        <div class="bar-tools">
          <span
            v-if="auditScore !== null"
            class="score-pill mono tabular-nums"
            :class="auditPassed ? 'is-ok' : 'is-danger'"
          >
            {{ auditScore }}/100 {{ auditPassed ? '合规' : '待修' }}
          </span>

          <div v-if="currentCopy && isWaiting" class="mode-switch" role="group" aria-label="画布视图模式">
            <button
              type="button"
              class="ms-btn"
              :class="{ 'is-active': viewMode === 'preview' }"
              @click="viewMode = 'preview'"
            >
              <AppIcon name="eye" :size="13" />
              <span>预览</span>
            </button>
            <button
              type="button"
              class="ms-btn"
              :class="{ 'is-active': viewMode === 'edit' }"
              @click="viewMode = 'edit'"
            >
              <AppIcon name="edit" :size="13" />
              <span>编辑</span>
            </button>
          </div>

          <button
            v-if="currentCopy"
            type="button"
            class="btn btn-ghost btn-sm"
            @click="copyCurrentText"
          >
            <AppIcon name="copy" :size="13" />
            <span>复制</span>
          </button>
        </div>
      </header>

      <!-- Artifact Body -->
      <div class="artifact-scroll">
        <!-- Running Skeleton -->
        <div v-if="!currentCopy && (taskStatus === 'RUNNING' || taskStatus === 'PENDING')" class="artifact-loading">
          <div class="skeleton-line" style="width: 35%"></div>
          <div class="skeleton-line" style="width: 78%; height: 24px; margin-top: 14px"></div>
          <div class="skeleton-line" style="width: 92%; margin-top: 18px"></div>
          <div class="skeleton-line" style="width: 86%; margin-top: 10px"></div>
          <div class="skeleton-line" style="width: 64%; margin-top: 10px"></div>
          <p class="loading-caption">Agent 正在撰写与质检当前平台文案…</p>
        </div>

        <!-- Failed Empty State -->
        <div v-else-if="!currentCopy && taskStatus === 'FAILED'" class="artifact-failed-empty">
          <div class="failed-icon-wrap">
            <AppIcon name="alert" :size="22" />
          </div>
          <h3 class="failed-empty-title">任务执行失败，未能生成可用文案</h3>
          <p class="failed-empty-desc">
            {{ formattedTaskError || '流程在生成或质检阶段中断，请检查模型接口配置或输入内容后重新创建任务。' }}
          </p>
          <button
            type="button"
            class="btn btn-primary btn-sm"
            @click="$emit('new-task')"
          >
            <AppIcon name="plus" :size="13" />
            <span>新建任务重试</span>
          </button>
        </div>

        <!-- Empty State -->
        <div v-else-if="!currentCopy" class="artifact-empty">
          当前平台暂无已生成文案。
        </div>

        <!-- PREVIEW MODE: Authentic Platform Rendering -->
        <div v-else-if="viewMode === 'preview'" class="preview-canvas">
          <!-- Xiaohongshu Authentic Note Card -->
          <article v-if="activePlatform === 'xiaohongshu'" class="xhs-note">
            <!-- Real Uploaded Photo Cover when available -->
            <div v-if="productImages.length" class="xhs-photo-cover">
              <img
                :src="productImages[activePhotoIdx]"
                :alt="product.title || '商品实拍封面'"
                class="xhs-cover-img"
              />
              <div class="xhs-photo-badges">
                <span class="xhs-photo-cat">{{ product.category || '实拍种草' }}</span>
                <span v-if="product.price" class="xhs-photo-price mono tabular-nums">{{ product.price }}</span>
              </div>
              <div v-if="productImages.length > 1" class="xhs-photo-dots">
                <button
                  v-for="(u, pIdx) in productImages"
                  :key="u"
                  type="button"
                  class="photo-dot"
                  :class="{ 'is-active': activePhotoIdx === pIdx }"
                  :aria-label="`切换第 ${pIdx + 1} 张实拍图`"
                  @click="activePhotoIdx = pIdx"
                ></button>
              </div>
            </div>

            <!-- Editorial Typographic Cover fallback when no image uploaded -->
            <div v-else class="xhs-cover">
              <div class="xhs-cover-meta">
                <span class="xhs-cat">{{ product.category || '好物测评' }}</span>
                <span v-if="product.price" class="xhs-price mono tabular-nums">{{ product.price }}</span>
              </div>
              <h2 class="xhs-cover-title">{{ currentCopy.title }}</h2>
              <div v-if="productHighlights.length" class="xhs-cover-points">
                <span v-for="(h, i) in productHighlights.slice(0, 2)" :key="i" class="xhs-cover-point">
                  <AppIcon name="check" :size="12" />
                  <span>{{ h }}</span>
                </span>
              </div>
            </div>

            <div class="xhs-body-wrap">
              <h2 v-if="productImages.length" class="xhs-note-title">{{ currentCopy.title }}</h2>
              <div class="xhs-paragraphs">
                <p v-for="(para, idx) in bodyParagraphs" :key="idx">{{ para }}</p>
              </div>
              <div v-if="currentCopy.tags?.length" class="xhs-tags">
                <span v-for="(tag, idx) in currentCopy.tags" :key="idx" class="xhs-tag">
                  #{{ cleanTag(tag) }}
                </span>
              </div>
            </div>

            <div class="xhs-engage-bar">
              <span class="engage-stat"><AppIcon name="heart" :size="14" /> 种草收藏</span>
              <span class="engage-stat"><AppIcon name="star" :size="14" /> 笔记精选</span>
              <span class="engage-stat"><AppIcon name="message" :size="14" /> 合规已校验</span>
              <button
                v-if="isWaiting"
                type="button"
                class="btn btn-ghost btn-sm edit-inline-btn"
                @click="viewMode = 'edit'"
              >
                <AppIcon name="edit" :size="12" />
                <span>微调文案</span>
              </button>
            </div>
          </article>

          <!-- Taobao PDP Authentic Sheet -->
          <article v-else-if="activePlatform === 'taobao'" class="tb-sheet">
            <div class="tb-hero" :class="{ 'has-thumb': productImages.length }">
              <img
                v-if="productImages.length"
                :src="productImages[0]"
                :alt="product.title || '淘宝商品主图'"
                class="tb-thumb"
              />
              <div class="tb-hero-copy">
                <div class="tb-price-row">
                  <span v-if="product.price" class="tb-price mono tabular-nums">{{ product.price }}</span>
                  <span class="tb-badge">官方合规详情文案</span>
                </div>
                <h2 class="tb-title">{{ currentCopy.title }}</h2>
              </div>
            </div>

            <div v-if="sellingPoints.length" class="tb-points-box">
              <div class="tb-box-label">核心买点直击</div>
              <div class="tb-points-list">
                <div v-for="(sp, idx) in sellingPoints" :key="idx" class="tb-point-row">
                  <AppIcon name="check-circle" :size="14" />
                  <span>{{ sp }}</span>
                </div>
              </div>
            </div>

            <div class="tb-copy-blocks">
              <p v-for="(para, idx) in bodyParagraphs" :key="idx">{{ para }}</p>
            </div>

            <div v-if="currentCopy.tags?.length" class="tb-tags">
              <span v-for="(tag, idx) in currentCopy.tags" :key="idx" class="tb-tag">
                {{ tag }}
              </span>
            </div>
          </article>

          <!-- WeChat Official Account Editorial Article -->
          <article v-else class="wx-article">
            <h2 class="wx-title">{{ currentCopy.title }}</h2>
            <div class="wx-byline">
              <span class="wx-author">MerchFlow 品牌编辑部</span>
              <span>·</span>
              <span>{{ product.category || '深度种草' }}</span>
              <span v-if="product.price" class="mono tabular-nums">· {{ product.price }}</span>
            </div>

            <div class="wx-prose">
              <p v-for="(para, idx) in bodyParagraphs" :key="idx">{{ para }}</p>
            </div>

            <div v-if="currentCopy.tags?.length" class="wx-tags">
              <span v-for="(tag, idx) in currentCopy.tags" :key="idx" class="wx-tag">
                # {{ tag }}
              </span>
            </div>
          </article>

          <!-- RAG Grounding Footnote -->
          <div v-if="currentCopy.citations_used?.length" class="artifact-citations">
            <span class="cit-foot-label">知识库溯源依据：</span>
            <span
              v-for="(c, idx) in currentCopy.citations_used"
              :key="idx"
              class="cit-foot-chip"
            >
              {{ c }}
            </span>
          </div>
        </div>

        <!-- EDIT MODE (Direct WYSIWYG Sheet Editor when WAITING_REVIEW) -->
        <div v-else class="edit-canvas">
          <div class="edit-group">
            <div class="edit-label-row">
              <label class="edit-label" :for="`art-title-${activePlatform}`">标题</label>
              <span class="mono tabular-nums edit-count">{{ (currentCopy.title || '').length }} 字</span>
            </div>
            <input
              :id="`art-title-${activePlatform}`"
              v-model="currentCopy.title"
              type="text"
              class="field-input edit-title-input"
              placeholder="输入平台标题…"
            />
          </div>

          <div class="edit-group">
            <div class="edit-label-row">
              <label class="edit-label" :for="`art-body-${activePlatform}`">正文内容</label>
              <span class="mono tabular-nums edit-count">{{ (currentCopy.body || '').length }} 字</span>
            </div>
            <textarea
              :id="`art-body-${activePlatform}`"
              v-model="currentCopy.body"
              rows="12"
              class="field-textarea edit-body-input"
              placeholder="输入平台正文…"
            ></textarea>
          </div>

          <div class="edit-group">
            <label class="edit-label">话题 / 属性标签</label>
            <div class="edit-tags-wrap">
              <span
                v-for="(tag, tIdx) in currentCopy.tags || []"
                :key="tIdx"
                class="edit-tag-chip"
              >
                <span>#{{ cleanTag(tag) }}</span>
                <button
                  type="button"
                  class="tag-x"
                  aria-label="删除标签"
                  @click="currentCopy.tags.splice(tIdx, 1)"
                >
                  <AppIcon name="x" :size="11" />
                </button>
              </span>
              <input
                v-model="newTagInput"
                type="text"
                class="tag-add-input"
                placeholder="输入标签回车…"
                @keydown.enter.prevent="appendTag"
              />
            </div>
          </div>

          <div class="edit-commit-bar">
            <button
              type="button"
              class="btn"
              @click="viewMode = 'preview'"
            >
              返回预览
            </button>
            <button
              type="button"
              class="btn btn-primary"
              :disabled="submitting"
              @click="handleSaveAndExport"
            >
              <AppIcon v-if="submitting" name="loader" :size="14" class="spin" />
              <AppIcon v-else name="check" :size="14" />
              <span>保存修改并导出</span>
            </button>
          </div>
        </div>
      </div>

      <!-- Completed Export Bar -->
      <footer v-if="taskStatus === 'COMPLETED'" class="artifact-export-bar">
        <div class="export-status">
          <AppIcon name="check-circle" :size="15" />
          <span>已审核归档，可下载交付物</span>
        </div>
        <div class="export-links">
          <a
            class="btn btn-primary btn-sm"
            :href="getExportUrl(taskId, 'xlsx')"
            download
          >
            <AppIcon name="download" :size="13" />
            <span>导出 Excel (.xlsx)</span>
          </a>
          <a
            class="btn btn-sm"
            :href="getExportUrl(taskId, 'md')"
            download
          >
            <AppIcon name="file-text" :size="13" />
            <span>导出 Markdown (.md)</span>
          </a>
        </div>
      </footer>
    </div>
  </section>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { getExportUrl, PLATFORM_LABEL_MAP } from '../api/client'
import { useToast } from '../composables/useToast'
import AppIcon from './ui/AppIcon.vue'

const props = defineProps({
  task: { type: Object, default: () => ({}) },
  taskId: { type: String, required: true },
  taskStatus: { type: String, default: '' },
  taskError: { type: String, default: '' },
  state: { type: Object, default: () => ({}) },
  activePlatform: { type: String, default: 'xiaohongshu' },
  submitting: { type: Boolean, default: false },
})

const emit = defineEmits(['update:activePlatform', 'submit-review', 'new-task'])
const toast = useToast()

const viewMode = ref('preview')
const activePhotoIdx = ref(0)
const newTagInput = ref('')
const editableCopies = reactive({})

const isWaiting = computed(() => props.taskStatus === 'WAITING_REVIEW')
const product = computed(() => (props.state?.product && typeof props.state.product === 'object' ? props.state.product : {}))
const productImages = computed(() => {
  const imgs = product.value?.image_urls ?? props.state?.image_urls
  return Array.isArray(imgs) ? imgs : []
})
const productHighlights = computed(() =>
  Array.isArray(product.value?.highlights) ? product.value.highlights : []
)
const sellingPoints = computed(() =>
  Array.isArray(props.state?.selling_points) ? props.state.selling_points : []
)
const auditScore = computed(() =>
  typeof props.state?.audit_score === 'number' ? props.state.audit_score : null
)
const auditPassed = computed(() => props.state?.audit_passed !== false)

const formattedTaskError = computed(() => {
  const raw = typeof props.taskError === 'string' ? props.taskError.trim() : ''
  if (!raw) return ''
  if (/Blocked non-public IP/i.test(raw) || (/SSRF/i.test(raw) && /private|loopback|reserved|non-public/i.test(raw))) {
    return '出于安全策略，已拦截内网、回环或保留地址的网页抓取（仅支持公开可访问的 HTTP/HTTPS 链接）。'
  }
  return raw
})

const platformKeys = computed(() => {
  const fromTask = Array.isArray(props.task?.platforms) ? props.task.platforms : []
  const fromState = Array.isArray(props.state?.all_platforms) ? props.state.all_platforms : []
  const fromCopies = Object.keys(editableCopies)
  const merged = []
  for (const key of [...fromTask, ...fromState, ...fromCopies]) {
    if (key && !merged.includes(key)) {
      merged.push(key)
    }
  }
  return merged.length ? merged : ['xiaohongshu', 'taobao', 'wechat']
})

const currentCopy = computed(() => editableCopies[props.activePlatform] || null)

const bodyParagraphs = computed(() => {
  const raw = currentCopy.value?.body
  const text = typeof raw === 'string' ? raw : String(raw ?? '')
  return text
    .split(/\n+/)
    .map((line) => line.trim())
    .filter(Boolean)
})

watch(
  () => [props.taskId, productImages.value.length],
  ([newTaskId, len], oldVal) => {
    const oldTaskId = oldVal?.[0]
    if (newTaskId !== oldTaskId || activePhotoIdx.value >= len || activePhotoIdx.value < 0) {
      activePhotoIdx.value = 0
    }
  },
  { immediate: true }
)

watch(
  () => props.state,
  (st) => {
    if (viewMode.value === 'edit') return
    const copies = st?.copies && typeof st.copies === 'object' && !Array.isArray(st.copies) ? st.copies : {}
    for (const k of Object.keys(editableCopies)) {
      if (!(k in copies)) delete editableCopies[k]
    }
    for (const [k, v] of Object.entries(copies)) {
      editableCopies[k] = {
        title: typeof v?.title === 'string' ? v.title : String(v?.title ?? ''),
        body: typeof v?.body === 'string' ? v.body : String(v?.body ?? ''),
        tags: Array.isArray(v?.tags) ? [...v.tags] : [],
        citations_used: Array.isArray(v?.citations_used) ? [...v.citations_used] : [],
      }
    }
    const keys = platformKeys.value
    if (keys.length && !keys.includes(props.activePlatform)) {
      emit('update:activePlatform', keys[0])
    }
  },
  { immediate: true, deep: true }
)

watch(
  () => props.taskStatus,
  (status) => {
    if (status === 'RUNNING' || status === 'COMPLETED') {
      viewMode.value = 'preview'
    }
  }
)

function platformLabel(key) {
  return PLATFORM_LABEL_MAP[key] || key
}

function cleanTag(tag) {
  return String(tag || '').replace(/^#+/, '')
}

function appendTag() {
  const val = newTagInput.value.trim().replace(/^#/, '')
  if (!val || !currentCopy.value) return
  if (!currentCopy.value.tags.includes(val)) {
    currentCopy.value.tags.push(val)
  }
  newTagInput.value = ''
}

async function copyCurrentText() {
  if (!currentCopy.value) return
  const tagsLine = (currentCopy.value.tags || []).map((t) => `#${t}`).join(' ')
  const full = [currentCopy.value.title, '', currentCopy.value.body, '', tagsLine]
    .filter((line) => line !== undefined)
    .join('\n')
    .trim()
  try {
    await navigator.clipboard.writeText(full)
    toast.success(`已复制「${platformLabel(props.activePlatform)}」文案`)
  } catch {
    toast.warning('剪贴板写入受限，请手动复制')
  }
}

function handleSaveAndExport() {
  const out = {}
  for (const [k, v] of Object.entries(editableCopies)) {
    out[k] = {
      title: v.title,
      body: v.body,
      tags: [...(v.tags || [])],
      citations_used: [...(v.citations_used || [])],
    }
  }
  emit('submit-review', {
    action: 'edit_copy',
    edited_copies: out,
  })
}
</script>

<style scoped>
.artifact-well {
  height: 100%;
  min-height: 0;
  padding: 16px 20px 20px 8px;
  background: var(--bg);
  display: flex;
}

.artifact-sheet {
  flex: 1;
  min-width: 0;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-xl);
  box-shadow: var(--shadow-card);
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.artifact-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding: 0 20px;
  min-height: 52px;
  border-bottom: 1px solid var(--border);
  flex-wrap: wrap;
}

.plat-tabs {
  display: flex;
  align-items: center;
  gap: 18px;
}

.plat-tab {
  position: relative;
  border: none;
  background: transparent;
  padding: 15px 2px;
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--ink-muted);
  cursor: pointer;
}

.plat-tab:hover {
  color: var(--ink);
}

.plat-tab.is-active {
  color: var(--ink);
}

.plat-tab.is-active::after {
  content: '';
  position: absolute;
  left: 0;
  right: 0;
  bottom: -1px;
  height: 2px;
  background: var(--accent);
  border-radius: 2px;
}

.bar-tools {
  display: flex;
  align-items: center;
  gap: 8px;
}

.score-pill {
  font-size: 11px;
  font-weight: 650;
  padding: 3px 9px;
  border-radius: var(--radius-pill);
}

.score-pill.is-ok {
  background: var(--ok-bg);
  color: var(--ok);
}

.score-pill.is-danger {
  background: var(--danger-bg);
  color: var(--danger);
}

.mode-switch {
  display: inline-flex;
  padding: 2px;
  border-radius: var(--radius-pill);
  background: var(--surface-subtle);
  border: 1px solid var(--border);
}

.ms-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: none;
  background: transparent;
  padding: 4px 10px;
  border-radius: var(--radius-pill);
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--ink-muted);
  cursor: pointer;
}

.ms-btn.is-active {
  background: var(--surface);
  color: var(--ink);
  box-shadow: var(--shadow-sm);
}

.artifact-scroll {
  flex: 1;
  overflow-y: auto;
  padding: 24px 28px 32px;
}

.artifact-loading,
.artifact-empty {
  padding: 40px 10px;
  max-width: 60ch;
  margin: 0 auto;
}

.loading-caption {
  margin-top: 20px;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.artifact-empty {
  text-align: center;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.artifact-failed-empty {
  padding: 44px 20px;
  max-width: 50ch;
  margin: 0 auto;
  text-align: center;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
}

.failed-icon-wrap {
  width: 44px;
  height: 44px;
  border-radius: 50%;
  background: var(--danger-bg);
  border: 1px solid var(--danger-border);
  color: var(--danger);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.failed-empty-title {
  margin: 4px 0 0;
  font-size: var(--text-md);
  font-weight: 650;
  color: var(--ink);
}

.failed-empty-desc {
  margin: 0 0 6px;
  font-size: var(--text-xs);
  line-height: 1.6;
  color: var(--ink-secondary);
  overflow-wrap: anywhere;
}

.preview-canvas {
  max-width: 66ch;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 20px;
  min-width: 0;
}

/* Xiaohongshu Authentic Note Preview */
.xhs-note {
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  overflow: hidden;
  background: var(--surface);
  min-width: 0;
  overflow-wrap: anywhere;
}

.xhs-photo-cover {
  position: relative;
  background: var(--surface-subtle);
  border-bottom: 1px solid var(--border);
  max-height: 360px;
  overflow: hidden;
}

.xhs-cover-img {
  width: 100%;
  max-height: 360px;
  object-fit: cover;
  display: block;
}

.xhs-photo-badges {
  position: absolute;
  left: 14px;
  right: 14px;
  bottom: 12px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  pointer-events: none;
}

.xhs-photo-cat,
.xhs-photo-price {
  padding: 4px 10px;
  border-radius: var(--radius-pill);
  background: var(--bg-glass);
  backdrop-filter: blur(8px);
  border: 1px solid var(--border);
  font-size: var(--text-xs);
  font-weight: 650;
  color: var(--ink);
}

.xhs-photo-dots {
  position: absolute;
  top: 12px;
  right: 12px;
  display: flex;
  gap: 5px;
  padding: 4px 7px;
  border-radius: var(--radius-pill);
  background: var(--bg-glass);
}

.photo-dot {
  width: 7px;
  height: 7px;
  padding: 0;
  border: none;
  border-radius: 50%;
  background: var(--ink-placeholder);
  cursor: pointer;
}

.photo-dot.is-active {
  background: var(--accent);
}

.xhs-cover {
  padding: 22px 24px;
  background: var(--xhs-tint);
  border-bottom: 1px solid var(--xhs-border);
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.xhs-cover-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.xhs-cat {
  font-size: 11px;
  font-weight: 650;
  color: var(--xhs-ink);
}

.xhs-price {
  font-size: var(--text-sm);
  font-weight: 700;
  color: var(--ink);
}

.xhs-cover-title {
  margin: 0;
  font-size: var(--text-xl);
  font-weight: 700;
  color: var(--ink);
  line-height: 1.35;
}

.xhs-cover-points {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.xhs-cover-point {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.xhs-body-wrap {
  padding: 22px 24px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.xhs-note-title {
  margin: 0;
  font-size: var(--text-lg);
  font-weight: 700;
  color: var(--ink);
}

.xhs-paragraphs p,
.tb-copy-blocks p {
  margin: 0 0 10px;
  font-size: var(--text-base);
  line-height: 1.75;
  color: var(--ink-secondary);
}

.xhs-paragraphs p:last-child,
.tb-copy-blocks p:last-child {
  margin-bottom: 0;
}

.xhs-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.xhs-tag {
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--xhs-ink);
  background: var(--xhs-tint);
  padding: 3px 10px;
  border-radius: var(--radius-pill);
}

.xhs-engage-bar {
  display: flex;
  align-items: center;
  gap: 16px;
  padding: 12px 24px;
  border-top: 1px solid var(--border);
  background: var(--surface-subtle);
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.engage-stat {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}

.edit-inline-btn {
  margin-left: auto;
}

/* Taobao PDP Preview */
.tb-sheet {
  display: flex;
  flex-direction: column;
  gap: 18px;
}

.tb-hero {
  padding: 18px 20px;
  border-radius: var(--radius-lg);
  background: var(--tb-tint);
  border: 1px solid var(--tb-border);
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.tb-hero.has-thumb {
  flex-direction: row;
  align-items: center;
  gap: 14px;
}

.tb-thumb {
  width: 78px;
  height: 78px;
  border-radius: var(--radius-md);
  object-fit: cover;
  border: 1px solid var(--tb-border);
  flex-shrink: 0;
}

.tb-hero-copy {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.tb-price-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.tb-price {
  font-size: var(--text-xl);
  font-weight: 700;
  color: var(--tb-ink);
}

.tb-badge {
  font-size: 11px;
  font-weight: 650;
  color: var(--tb-ink);
}

.tb-title {
  margin: 0;
  font-size: var(--text-lg);
  font-weight: 700;
  color: var(--ink);
  line-height: 1.4;
}

.tb-points-box {
  padding: 14px 18px;
  border-radius: var(--radius-md);
  border: 1px solid var(--border);
  background: var(--surface-subtle);
}

.tb-box-label {
  font-size: var(--text-xs);
  font-weight: 650;
  color: var(--ink-muted);
  margin-bottom: 8px;
}

.tb-points-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.tb-point-row {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  font-size: var(--text-sm);
  color: var(--ink);
}

.tb-point-row svg {
  color: var(--tb-ink);
  margin-top: 3px;
  flex-shrink: 0;
}

.tb-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.tb-tag {
  font-size: var(--text-xs);
  padding: 3px 10px;
  border-radius: var(--radius-sm);
  background: var(--surface-subtle);
  border: 1px solid var(--border);
  color: var(--ink-secondary);
}

/* WeChat Editorial Article Preview */
.wx-article {
  display: flex;
  flex-direction: column;
  gap: 16px;
  min-width: 0;
  overflow-wrap: anywhere;
}

.wx-title {
  margin: 0;
  font-family: var(--font-serif);
  font-size: var(--text-2xl);
  font-weight: 700;
  line-height: 1.3;
  letter-spacing: -0.015em;
  color: var(--ink);
}

.wx-byline {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: var(--text-xs);
  color: var(--ink-muted);
  padding-bottom: 14px;
  border-bottom: 1px solid var(--border);
}

.wx-author {
  font-weight: 650;
  color: var(--wx-ink);
}

.wx-prose,
.wx-body {
  font-family: var(--font-serif);
  min-width: 0;
  overflow-wrap: anywhere;
}

.wx-prose p {
  margin: 0 0 14px;
  font-size: var(--text-md);
  line-height: 1.85;
  color: var(--ink);
}

.wx-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding-top: 8px;
}

.wx-tag {
  font-size: var(--text-xs);
  color: var(--wx-ink);
  background: var(--wx-tint);
  padding: 3px 10px;
  border-radius: var(--radius-pill);
}

/* Citations Footnote */
.artifact-citations {
  padding-top: 14px;
  border-top: 1px solid var(--border);
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
}

.cit-foot-label {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.cit-foot-chip {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: var(--radius-sm);
  background: var(--surface-subtle);
  color: var(--ink-secondary);
}

/* Edit Mode */
.edit-canvas {
  max-width: 66ch;
  margin: 0 auto;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.edit-group {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.edit-label-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.edit-label {
  font-size: var(--text-xs);
  font-weight: 650;
  color: var(--ink-secondary);
}

.edit-count {
  font-size: 11px;
  color: var(--ink-muted);
}

.edit-title-input {
  font-size: var(--text-md);
  font-weight: 650;
}

.edit-body-input {
  line-height: 1.75;
}

.edit-tags-wrap {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.edit-tag-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 3px 9px;
  border-radius: var(--radius-pill);
  background: var(--accent-soft);
  color: var(--accent-hover);
  font-size: var(--text-xs);
  font-weight: 600;
}

.tag-x {
  border: none;
  background: transparent;
  color: inherit;
  cursor: pointer;
  padding: 0;
  display: inline-flex;
}

.tag-add-input {
  height: 26px;
  padding: 0 9px;
  border-radius: var(--radius-pill);
  border: 1px dashed var(--border-strong);
  background: transparent;
  font-size: var(--text-xs);
  width: 136px;
}

.tag-add-input:focus {
  outline: none;
  border-style: solid;
  border-color: var(--accent);
}

.edit-commit-bar {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  padding-top: 8px;
}

/* Completed Export Footer */
.artifact-export-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 20px;
  border-top: 1px solid var(--ok-border);
  background: var(--ok-bg);
  flex-wrap: wrap;
}

.export-status {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-xs);
  font-weight: 650;
  color: var(--ok);
}

.export-links {
  display: flex;
  gap: 8px;
}

.export-links a {
  text-decoration: none;
}

@media (max-width: 980px) {
  .artifact-well {
    padding: 0 12px 24px;
    height: auto;
    min-width: 0;
  }
  .artifact-bar {
    padding: 8px 14px;
  }
  .plat-tab {
    padding: 8px 2px;
    white-space: nowrap;
  }
  .artifact-scroll {
    padding: 16px 14px 24px;
  }
  .xhs-engage-bar {
    flex-wrap: wrap;
    padding: 10px 14px;
  }
}
</style>
