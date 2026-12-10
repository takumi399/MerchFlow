<template>
  <section class="hero-stage" aria-label="AI 文案创作台" @paste="onPaste">
    <div class="hero-container">
      <h1 class="hero-title">把一件商品，变成全平台合规爆款文案</h1>
      <p class="hero-sub">
        上传商品实拍图、粘贴卖点或选用示例，Agent 自动识图提炼、检索法规红线、生成并自检修正爆款文案。
      </p>

      <!-- Centered Floating Composer Box -->
      <div class="composer-box">
        <!-- Source Mode Pills -->
        <div class="composer-modes" role="tablist" aria-label="输入方式">
          <button
            v-for="m in sourceModes"
            :key="m.value"
            type="button"
            role="tab"
            :aria-selected="form.source_type === m.value"
            class="mode-pill"
            :class="{ 'is-active': form.source_type === m.value }"
            @click="form.source_type = m.value"
          >
            <AppIcon :name="m.icon" :size="14" />
            <span>{{ m.label }}</span>
          </button>
        </div>

        <!-- Input Surface -->
        <div class="composer-input-area">
          <!-- Mode 1: Image Upload (deepseek-flash Vision) -->
          <template v-if="form.source_type === 'image'">
            <div
              class="image-dropzone"
              :class="{ 'is-dragging': isDragging }"
              @dragover.prevent="isDragging = true"
              @dragleave.prevent="onDragLeave"
              @drop.prevent="onDropFiles"
            >
              <input
                ref="fileInputRef"
                type="file"
                accept="image/jpeg,image/png,image/webp,image/gif"
                multiple
                class="sr-file-input"
                aria-label="选择商品图片"
                @change="onFileSelected"
              />

              <div v-if="uploadedImages.length" class="thumb-strip">
                <div v-for="(img, idx) in uploadedImages" :key="img.id" class="thumb-card">
                  <img :src="img.url" :alt="`商品图 ${idx + 1}`" class="thumb-img" />
                  <button
                    type="button"
                    class="thumb-remove"
                    aria-label="移除图片"
                    @click="uploadedImages.splice(idx, 1)"
                  >
                    <AppIcon name="x" :size="12" />
                  </button>
                </div>

                <button
                  v-if="uploadedImages.length < 3"
                  type="button"
                  class="thumb-add-tile"
                  :disabled="uploadingImages"
                  @click="fileInputRef?.click()"
                >
                  <AppIcon v-if="uploadingImages" name="loader" :size="16" class="spin" />
                  <AppIcon v-else name="plus" :size="16" />
                  <span>{{ uploadingImages ? '上传中' : '加图' }}</span>
                </button>
              </div>

              <button
                v-else
                type="button"
                class="drop-empty-btn"
                :disabled="uploadingImages"
                @click="fileInputRef?.click()"
              >
                <AppIcon v-if="uploadingImages" name="loader" :size="20" class="spin" />
                <AppIcon v-else name="upload" :size="20" />
                <span class="drop-title">
                  {{ uploadingImages ? '正在上传图片…' : '点击选择、拖拽或 Ctrl+V 粘贴商品图（最多 3 张）' }}
                </span>
                <span class="drop-sub">
                  支持 JPG / PNG / WebP，由 {{ store.health?.primary_vision_model || store.health?.primary_fast_model || 'deepseek-flash' }} 自动识图提取包装信息、材质与视觉卖点
                </span>
              </button>
            </div>

            <input
              v-model="form.image_note"
              type="text"
              class="seamless-note"
              placeholder="可选：补充价格、促销活动或隐含卖点（如：¥199 买正装送替换芯，主打敏感肌修护）"
              @keydown.enter.prevent="handleSubmit"
            />
          </template>

          <!-- Mode 2: Text -->
          <template v-else-if="form.source_type === 'text'">
            <textarea
              v-model="form.raw_text"
              rows="4"
              class="seamless-textarea"
              placeholder="输入或粘贴商品名称、价格、成分参数、目标人群与促销卖点……"
              @keydown.meta.enter.prevent="handleSubmit"
              @keydown.ctrl.enter.prevent="handleSubmit"
            ></textarea>
          </template>

          <!-- Mode 3: URL -->
          <template v-else-if="form.source_type === 'url'">
            <input
              v-model="form.source_url"
              type="url"
              class="seamless-url"
              placeholder="https://example.com/product/..."
              @keydown.enter.prevent="handleSubmit"
            />
            <div class="ssrf-note">
              <AppIcon name="shield" :size="13" />
              <span>已启用 SSRF 多跳防护：禁用自动重定向，逐跳解析 DNS 并拦截内网与元数据 IP。</span>
            </div>
          </template>

          <!-- Mode 4: Sample -->
          <template v-else>
            <div v-if="!store.samples.length" class="sample-empty-box">
              <span>{{ store.samplesError || '暂无内置商品样本，请重试加载或切换其他输入方式。' }}</span>
              <button type="button" class="btn btn-sm" @click="store.fetchSamples()">
                <AppIcon name="refresh" :size="12" />
                <span>重试加载</span>
              </button>
            </div>
            <template v-else>
              <div class="sample-picker-row">
                <select v-model="form.sample_id" class="field-select sample-select" aria-label="选择内置商品样本">
                  <option v-for="s in store.samples" :key="s.id" :value="s.id">
                    {{ s.title }} · {{ s.price }}（{{ s.category }}）
                  </option>
                </select>
              </div>
              <p v-if="selectedSample" class="sample-snippet">
                {{ selectedSample.raw_text }}
              </p>
              <div v-if="selectedSample && isAuditDemoSample(selectedSample.id)" class="audit-hint">
                <AppIcon name="shield" :size="13" />
                <span>此商品包含典型广告法极限词原稿，运行后可现场观测「第0轮拦截 → 自动重写通过」闭环。</span>
              </div>
            </template>
          </template>
        </div>

        <!-- Bottom Action Bar inside Composer -->
        <div class="composer-bar">
          <div class="bar-left">
            <button
              v-for="p in PLATFORM_OPTIONS"
              :key="p.key"
              type="button"
              class="plat-chip"
              :class="{ 'is-selected': form.platforms.includes(p.key) }"
              :aria-pressed="form.platforms.includes(p.key)"
              @click="togglePlatform(p.key)"
            >
              <AppIcon v-if="form.platforms.includes(p.key)" name="check" :size="12" />
              <span>{{ p.label }}</span>
            </button>

            <label class="style-select-wrap" title="爆款风格策略">
              <AppIcon name="sparkles" :size="12" />
              <select v-model="form.viral_style" class="style-select" aria-label="爆款风格">
                <option v-for="st in VIRAL_STYLE_OPTIONS" :key="st.key" :value="st.key">
                  {{ st.label }}
                </option>
              </select>
            </label>

            <label class="cache-chip" title="开启节点级缓存复用">
              <button
                type="button"
                role="switch"
                :aria-checked="form.use_cache"
                aria-label="开启节点级缓存复用"
                class="switch-btn"
                :class="{ 'is-on': form.use_cache }"
                @click="form.use_cache = !form.use_cache"
              ></button>
              <span>缓存</span>
            </label>
          </div>

          <button
            type="button"
            class="btn btn-primary submit-circle"
            :disabled="store.submittingTask || (form.source_type === 'image' && uploadingImages)"
            @click="handleSubmit"
          >
            <AppIcon v-if="store.submittingTask" name="loader" :size="15" class="spin" />
            <AppIcon v-else name="arrow-up" :size="15" />
            <span>{{ store.submittingTask ? '启动中…' : '生成营销方案' }}</span>
          </button>
        </div>
      </div>

      <!-- One-Click Quick Prompts -->
      <div class="quick-prompts">
        <span class="quick-label">快速试跑：</span>
        <button
          v-for="q in quickPresets"
          :key="q.sampleId"
          type="button"
          class="quick-chip"
          :disabled="store.submittingTask"
          @click="runPreset(q.sampleId)"
        >
          <AppIcon name="sparkles" :size="12" />
          <span>{{ q.label }}</span>
        </button>
      </div>

      <!-- Continue Recent Work (when tasks exist) -->
      <div v-if="recentTasks.length" class="recent-strip">
        <span class="recent-label">继续近期创作：</span>
        <button
          v-for="t in recentTasks"
          :key="t.id"
          type="button"
          class="recent-chip"
          @click="openRecentTask(t.id)"
        >
          <span class="recent-dot" :class="`is-${(t.status || '').toLowerCase()}`"></span>
          <span class="recent-title">{{ t.title }}</span>
        </button>
      </div>
    </div>
  </section>
</template>

<script setup>
import { computed, reactive, ref, watch } from 'vue'
import { PLATFORM_OPTIONS, VIRAL_STYLE_OPTIONS, formatApiError, uploadProductImages } from '../api/client'
import { useWorkbenchStore } from '../stores/workbench'
import { useToast } from '../composables/useToast'
import AppIcon from './ui/AppIcon.vue'

const store = useWorkbenchStore()
const toast = useToast()

const sourceModes = [
  { value: 'image', label: '商品识图', icon: 'image' },
  { value: 'sample', label: '内置样本', icon: 'package' },
  { value: 'text', label: '商品文本', icon: 'file-text' },
  { value: 'url', label: '网页链接', icon: 'link' },
]

const fileInputRef = ref(null)
const isDragging = ref(false)
const uploadingImages = ref(false)
const uploadedImages = ref([])

const form = reactive({
  source_type: 'sample',
  sample_id: 'sample-01',
  source_url: '',
  raw_text: '',
  image_note: '',
  viral_style: 'contrast_hook',
  platforms: ['xiaohongshu', 'taobao', 'wechat'],
  use_cache: true,
})

const quickPresets = [
  { sampleId: 'sample-01', label: '玻尿酸精华（演示合规自修正）' },
  { sampleId: 'sample-02', label: '声境 S3 降噪耳机' },
  { sampleId: 'sample-03', label: '云脊 Pro 工学椅（演示违禁词拦截）' },
]

watch(
  () => store.samples,
  (list) => {
    if (!Array.isArray(list) || list.length === 0) {
      form.sample_id = ''
      return
    }
    if (!list.some((s) => s.id === form.sample_id)) {
      form.sample_id = list[0].id
    }
  },
  { immediate: true }
)

const selectedSample = computed(() =>
  store.samples.find((s) => s.id === form.sample_id)
)

const recentTasks = computed(() => store.tasks.slice(0, 3))

function isAuditDemoSample(id) {
  return ['sample-01', 'sample-03', 'sample-05'].includes(id)
}

function togglePlatform(key) {
  const idx = form.platforms.indexOf(key)
  if (idx === -1) {
    form.platforms.push(key)
  } else if (form.platforms.length > 1) {
    form.platforms.splice(idx, 1)
  } else {
    toast.warning('至少保留一个分发平台')
  }
}

const ALLOWED_IMAGE_MIMES = new Set(['image/jpeg', 'image/png', 'image/webp', 'image/gif'])

async function processImageFiles(fileList) {
  if (uploadingImages.value) return
  const incoming = Array.from(fileList || []).filter((f) => ALLOWED_IMAGE_MIMES.has(f.type))
  if (!incoming.length) {
    toast.warning('请选择图片文件（JPG / PNG / WebP / GIF）')
    return
  }
  const remain = 3 - uploadedImages.value.length
  if (remain <= 0) {
    toast.warning('最多上传 3 张商品图片')
    return
  }
  const batch = incoming.slice(0, remain)
  uploadingImages.value = true
  try {
    const res = await uploadProductImages(batch)
    uploadedImages.value.push(...res)
  } catch (err) {
    toast.error(formatApiError(err, '图片上传失败'))
  } finally {
    uploadingImages.value = false
  }
}

async function onFileSelected(e) {
  await processImageFiles(e.target.files)
  e.target.value = ''
}

function onDragLeave(e) {
  if (!e.currentTarget.contains(e.relatedTarget)) {
    isDragging.value = false
  }
}

async function onDropFiles(e) {
  isDragging.value = false
  await processImageFiles(e.dataTransfer?.files)
}

async function onPaste(e) {
  const hasText = Boolean(e.clipboardData?.getData('text/plain'))
  if (form.source_type !== 'image' && hasText) {
    return
  }
  const items = Array.from(e.clipboardData?.items || [])
  const imageFiles = items
    .filter((item) => item.kind === 'file' && ALLOWED_IMAGE_MIMES.has(item.type))
    .map((item) => item.getAsFile())
    .filter(Boolean)
  if (imageFiles.length > 0) {
    e.preventDefault()
    if (form.source_type !== 'image') {
      form.source_type = 'image'
    }
    await processImageFiles(imageFiles)
  }
}

async function openRecentTask(id) {
  try {
    await store.selectTask(id)
  } catch (err) {
    toast.error(formatApiError(err, '加载任务详情失败'))
  }
}

async function runPreset(sampleId) {
  if (store.submittingTask) return
  try {
    await store.createAndRunTask({
      source_type: 'sample',
      sample_id: sampleId,
      viral_style: form.viral_style,
      platforms: ['xiaohongshu', 'taobao', 'wechat'],
      use_cache: true,
    })
  } catch (err) {
    toast.error(formatApiError(err, '启动任务失败'))
  }
}

async function handleSubmit() {
  if (store.submittingTask || (form.source_type === 'image' && uploadingImages.value)) return
  const payload = {
    source_type: form.source_type,
    platforms: [...form.platforms],
    viral_style: form.viral_style,
    use_cache: form.use_cache,
  }
  if (form.source_type === 'image') {
    if (!uploadedImages.value.length) return toast.warning('请先上传至少 1 张商品图片')
    payload.image_urls = uploadedImages.value.map((i) => i.url)
    if (form.image_note.trim()) payload.raw_text = form.image_note.trim()
  } else if (form.source_type === 'sample') {
    if (!form.sample_id) return toast.warning('请选择商品样本')
    payload.sample_id = form.sample_id
  } else if (form.source_type === 'url') {
    if (!form.source_url.trim()) return toast.warning('请输入公开商品链接')
    payload.source_url = form.source_url.trim()
  } else {
    if (!form.raw_text.trim()) return toast.warning('请输入商品描述或卖点')
    payload.raw_text = form.raw_text.trim()
  }

  try {
    await store.createAndRunTask(payload)
  } catch (err) {
    toast.error(formatApiError(err, store.errorMessage || '创建任务失败'))
  }
}
</script>

<style scoped>
.hero-stage {
  flex: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 40px 20px 64px;
}

.hero-container {
  width: 100%;
  max-width: 760px;
  display: flex;
  flex-direction: column;
  align-items: center;
}

.hero-title {
  margin: 0;
  font-size: var(--text-2xl);
  font-weight: 700;
  letter-spacing: -0.025em;
  color: var(--ink);
  text-align: center;
  line-height: 1.25;
}

.hero-sub {
  margin: 10px 0 28px;
  font-size: var(--text-base);
  color: var(--ink-muted);
  text-align: center;
  max-width: 58ch;
}

.composer-box {
  width: 100%;
  background: var(--surface);
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-xl);
  box-shadow: var(--shadow-float);
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
  transition: border-color var(--dur-fast) var(--ease-out), box-shadow var(--dur-fast) var(--ease-out);
}

.composer-box:focus-within {
  border-color: var(--accent);
  box-shadow: var(--shadow-float), 0 0 0 3px var(--accent-soft);
}

.composer-modes {
  display: inline-flex;
  align-self: flex-start;
  gap: 4px;
  padding: 3px;
  border-radius: var(--radius-pill);
  background: var(--surface-subtle);
  flex-wrap: wrap;
}

.mode-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  border: none;
  background: transparent;
  color: var(--ink-muted);
  font-size: var(--text-xs);
  font-weight: 600;
  padding: 5px 12px;
  border-radius: var(--radius-pill);
  cursor: pointer;
  transition: all var(--dur-fast) var(--ease-out);
}

.mode-pill:hover {
  color: var(--ink);
}

.mode-pill.is-active {
  background: var(--surface);
  color: var(--ink);
  box-shadow: var(--shadow-sm);
}

.composer-input-area {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.image-dropzone {
  position: relative;
  border: 1px dashed var(--border-strong);
  border-radius: var(--radius-lg);
  background: var(--surface-subtle);
  padding: 14px;
  transition: border-color var(--dur-fast) var(--ease-out), background-color var(--dur-fast) var(--ease-out);
}

.image-dropzone.is-dragging {
  border-color: var(--accent);
  background: var(--accent-soft);
}

.sr-file-input {
  position: absolute;
  width: 1px;
  height: 1px;
  opacity: 0;
  pointer-events: none;
}

.drop-empty-btn {
  width: 100%;
  border: none;
  background: transparent;
  padding: 14px 10px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  color: var(--ink-secondary);
  cursor: pointer;
}

.drop-title {
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--ink);
}

.drop-sub {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.thumb-strip {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}

.thumb-card {
  position: relative;
  width: 84px;
  height: 84px;
  border-radius: var(--radius-md);
  overflow: hidden;
  border: 1px solid var(--border);
  background: var(--surface);
}

.thumb-img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.thumb-remove {
  position: absolute;
  top: 4px;
  right: 4px;
  width: 20px;
  height: 20px;
  border-radius: 50%;
  border: none;
  background: var(--btn-ink);
  color: var(--on-ink);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.thumb-add-tile {
  width: 84px;
  height: 84px;
  border-radius: var(--radius-md);
  border: 1px dashed var(--border-strong);
  background: var(--surface);
  color: var(--ink-muted);
  font-size: var(--text-xs);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 4px;
  cursor: pointer;
}

.thumb-add-tile:hover {
  border-color: var(--accent);
  color: var(--accent);
}

.seamless-note,
.seamless-textarea,
.seamless-url {
  width: 100%;
  border: none;
  background: transparent;
  color: var(--ink);
  font-size: var(--text-base);
  line-height: 1.6;
  padding: 4px 2px;
  resize: none;
}

.seamless-textarea,
.seamless-url {
  font-size: var(--text-md);
}

.seamless-note:focus,
.seamless-textarea:focus,
.seamless-url:focus {
  outline: none;
}

.seamless-note::placeholder,
.seamless-textarea::placeholder,
.seamless-url::placeholder {
  color: var(--ink-placeholder);
}

.ssrf-note,
.audit-hint {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-xs);
  padding: 7px 10px;
  border-radius: var(--radius-md);
}

.ssrf-note {
  background: var(--info-bg);
  color: var(--info);
}

.audit-hint {
  background: var(--warn-bg);
  color: var(--warn);
}

.sample-select {
  font-weight: 550;
}

.sample-empty-box {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 14px;
  border-radius: var(--radius-md);
  border: 1px dashed var(--border-strong);
  background: var(--surface-subtle);
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.sample-snippet {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--ink-secondary);
  line-height: 1.6;
  padding: 0 2px;
  display: -webkit-box;
  -webkit-line-clamp: 3;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.composer-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  padding-top: 10px;
  border-top: 1px solid var(--border);
  flex-wrap: wrap;
}

.bar-left {
  display: flex;
  align-items: center;
  gap: 6px;
  flex-wrap: wrap;
}

.plat-chip {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 28px;
  padding: 0 11px;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border);
  background: var(--surface-subtle);
  color: var(--ink-secondary);
  font-size: var(--text-xs);
  font-weight: 550;
  cursor: pointer;
  transition: all var(--dur-fast) var(--ease-out);
}

.plat-chip:hover {
  border-color: var(--border-strong);
}

.plat-chip.is-selected {
  background: var(--accent-soft);
  border-color: var(--accent-border);
  color: var(--accent-hover);
  font-weight: 650;
}

.style-select-wrap {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  height: 28px;
  padding: 0 9px;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--ink-secondary);
  font-size: var(--text-xs);
}

.style-select {
  border: none;
  background: transparent;
  color: var(--ink);
  font-size: var(--text-xs);
  font-weight: 600;
  cursor: pointer;
  padding-right: 2px;
}

.style-select:focus {
  outline: none;
}

.cache-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  margin-left: 2px;
  font-size: var(--text-xs);
  color: var(--ink-muted);
  cursor: pointer;
}

.submit-circle {
  height: 36px;
  padding: 0 16px;
}

.quick-prompts {
  margin-top: 18px;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  flex-wrap: wrap;
}

.quick-label,
.recent-label {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.quick-chip {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 30px;
  padding: 0 12px;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--ink-secondary);
  font-size: var(--text-xs);
  cursor: pointer;
  transition: all var(--dur-fast) var(--ease-out);
}

.quick-chip:hover:not(:disabled) {
  border-color: var(--accent-border);
  color: var(--accent-hover);
  background: var(--accent-soft);
}

.recent-strip {
  margin-top: 24px;
  padding-top: 16px;
  border-top: 1px solid var(--border);
  width: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  flex-wrap: wrap;
}

.recent-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 28px;
  padding: 0 11px;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border);
  background: transparent;
  color: var(--ink-secondary);
  font-size: var(--text-xs);
  cursor: pointer;
}

.recent-chip:hover {
  background: var(--surface);
  border-color: var(--border-strong);
  color: var(--ink);
}

.recent-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--ink-muted);
}

.recent-dot.is-waiting_review {
  background: var(--warn);
}

.recent-dot.is-completed {
  background: var(--ok);
}

.recent-title {
  max-width: 190px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
</style>
