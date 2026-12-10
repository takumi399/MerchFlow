<template>
  <div class="kb-canvas">
    <header class="kb-head">
      <div>
        <h1 class="kb-title">RAG 营销知识库</h1>
        <p class="kb-sub">
          管理品牌调性规范、广告法违禁词清单与高转化范例，支持语义向量 + 关键词混合召回测试。
        </p>
      </div>
      <button type="button" class="btn btn-primary" @click="drawerOpen = true">
        <AppIcon name="plus" :size="14" />
        <span>新增文档</span>
      </button>
    </header>

    <!-- Perplexity-style Centered Hybrid Search Box -->
    <section class="search-well" aria-label="RAG 混合检索试验台">
      <form class="search-box" @submit.prevent="runSearch">
        <AppIcon name="search" :size="16" class="search-icon" />
        <input
          v-model="searchForm.query"
          type="text"
          class="search-input"
          placeholder="测试 RAG 混合检索：例如「玻尿酸精华 广告法 禁用词」…"
        />
        <label class="topk-wrap">
          <span>Top</span>
          <input
            v-model.number="searchForm.top_k"
            type="number"
            min="1"
            max="15"
            class="topk-num mono tabular-nums"
          />
        </label>
        <button type="submit" class="btn btn-primary btn-sm" :disabled="store.searching">
          <AppIcon v-if="store.searching" name="loader" :size="13" class="spin" />
          <span>检索</span>
        </button>
      </form>

      <div v-if="store.searchResults.length" class="search-hits">
        <div
          v-for="(item, idx) in store.searchResults"
          :key="item.chunk_id || idx"
          class="hit-row"
        >
          <div class="hit-head">
            <span class="mono tabular-nums hit-rank">#{{ idx + 1 }}</span>
            <span class="cat-badge" :class="`is-${item.category}`">
              {{ categoryName(item.category) }}
            </span>
            <strong class="hit-title">{{ item.doc_title }}</strong>
            <span class="hit-score mono tabular-nums">
              {{ Number(item.score ?? 0).toFixed(3) }}
            </span>
          </div>
          <p class="hit-text">{{ item.content }}</p>
        </div>
      </div>
    </section>

    <!-- Category Filter + Clean Document Ledger -->
    <section class="ledger-wrap">
      <div class="ledger-bar">
        <div class="filter-pills">
          <button
            v-for="cat in categoryFilters"
            :key="cat.value"
            type="button"
            class="filter-pill"
            :class="{ 'is-active': store.categoryFilter === cat.value }"
            @click="store.setCategoryFilter(cat.value)"
          >
            {{ cat.label }}
          </button>
        </div>
        <span class="doc-count mono tabular-nums">{{ store.docs.length }} 篇文档</span>
      </div>

      <div v-if="store.errorMessage" class="kb-error">{{ store.errorMessage }}</div>

      <div v-if="store.loadingDocs" class="doc-skeletons">
        <div v-for="n in 4" :key="n" class="skeleton-line" style="height: 64px"></div>
      </div>

      <div v-else-if="!store.docs.length" class="kb-empty">
        当前分类下暂无知识文档。
      </div>

      <div v-else class="doc-list">
        <article v-for="doc in store.docs" :key="doc.id" class="doc-item">
          <div class="doc-top">
            <span class="cat-badge" :class="`is-${doc.category}`">
              {{ categoryName(doc.category) }}
            </span>
            <h3 class="doc-title">{{ doc.title }}</h3>
            <span class="doc-chunks mono tabular-nums">{{ doc.chunk_count ?? 1 }} chunks</span>

            <div class="doc-actions">
              <template v-if="pendingDeleteId === doc.id">
                <button
                  type="button"
                  class="btn btn-danger btn-sm"
                  :disabled="deletingId === doc.id"
                  @click="confirmDelete(doc.id)"
                >
                  {{ deletingId === doc.id ? '删除中…' : '确认删除' }}
                </button>
                <button
                  type="button"
                  class="btn btn-ghost btn-sm"
                  :disabled="deletingId === doc.id"
                  @click="pendingDeleteId = null"
                >
                  取消
                </button>
              </template>
              <button
                v-else
                type="button"
                class="btn btn-danger-ghost btn-sm"
                @click="pendingDeleteId = doc.id"
              >
                <AppIcon name="trash" :size="13" />
              </button>
            </div>
          </div>
          <p class="doc-body">{{ doc.content }}</p>
          <div v-if="doc.tags?.length" class="doc-tags">
            <span v-for="(tag, tIdx) in doc.tags" :key="`${tag}-${tIdx}`" class="doc-tag">{{ tag }}</span>
          </div>
        </article>
      </div>
    </section>

    <SlideDrawer
      v-model="drawerOpen"
      title="新增知识文档"
      subtitle="文档将自动切分并生成向量索引，即时生效于后续工作流"
      width="480px"
    >
      <form class="doc-form" @submit.prevent="submitNewDoc">
        <div class="field-block">
          <label class="field-label" for="kb-doc-title">文档标题</label>
          <input
            id="kb-doc-title"
            v-model="addForm.title"
            type="text"
            maxlength="255"
            class="field-input"
            placeholder="例如：2026 美妆类目小红书合规指南"
          />
        </div>
        <div class="field-block">
          <label class="field-label" for="kb-doc-cat">知识分类</label>
          <select id="kb-doc-cat" v-model="addForm.category" class="field-select">
            <option value="brand_guideline">品牌规范 (brand_guideline)</option>
            <option value="forbidden_rule">违禁词规则 (forbidden_rule)</option>
            <option value="high_conv_example">高转化案例 (high_conv_example)</option>
          </select>
        </div>
        <div class="field-block">
          <label class="field-label" for="kb-doc-tags">标签（逗号分隔，可选）</label>
          <input
            id="kb-doc-tags"
            v-model="addForm.tagsText"
            type="text"
            class="field-input"
            placeholder="美妆, 温和修护, 禁用词"
          />
        </div>
        <div class="field-block">
          <label class="field-label" for="kb-doc-content">正文内容</label>
          <textarea
            id="kb-doc-content"
            v-model="addForm.content"
            rows="7"
            class="field-textarea"
            placeholder="输入品牌语气要求、广告法禁止词列表或高转化模板内容…"
          ></textarea>
        </div>
      </form>
      <template #footer>
        <button type="button" class="btn btn-ghost" @click="drawerOpen = false">取消</button>
        <button type="button" class="btn btn-primary" :disabled="store.creatingDoc" @click="submitNewDoc">
          <AppIcon v-if="store.creatingDoc" name="loader" :size="13" class="spin" />
          <span>保存并建立索引</span>
        </button>
      </template>
    </SlideDrawer>
  </div>
</template>

<script setup>
import { onMounted, reactive, ref } from 'vue'
import { KNOWLEDGE_CATEGORY_MAP, formatApiError } from '../api/client'
import { useKnowledgeStore } from '../stores/knowledge'
import { useToast } from '../composables/useToast'
import SlideDrawer from './ui/SlideDrawer.vue'
import AppIcon from './ui/AppIcon.vue'

const store = useKnowledgeStore()
const toast = useToast()

const drawerOpen = ref(false)
const pendingDeleteId = ref(null)
const deletingId = ref(null)

const categoryFilters = [
  { label: '全部', value: '' },
  { label: '品牌规范', value: 'brand_guideline' },
  { label: '违禁词规则', value: 'forbidden_rule' },
  { label: '高转化案例', value: 'high_conv_example' },
]

const addForm = reactive({
  title: '',
  category: 'brand_guideline',
  tagsText: '',
  content: '',
})

const searchForm = reactive({
  query: '护肤 玻尿酸 广告法 禁用词',
  top_k: 5,
})

function categoryName(cat) {
  return KNOWLEDGE_CATEGORY_MAP[cat] || cat
}

async function confirmDelete(id) {
  if (deletingId.value) return
  deletingId.value = id
  try {
    await store.removeDoc(id)
    pendingDeleteId.value = null
    toast.success('知识文档已删除')
  } catch (err) {
    toast.error(formatApiError(err, '删除失败'))
  } finally {
    deletingId.value = null
  }
}

async function submitNewDoc() {
  if (store.creatingDoc) return
  if (!addForm.title.trim() || !addForm.content.trim()) {
    toast.warning('请填写文档标题和正文内容')
    return
  }
  const tags = addForm.tagsText
    .split(/[,，\s]+/)
    .map((s) => s.trim())
    .filter(Boolean)
  try {
    await store.addDoc({
      title: addForm.title.trim(),
      category: addForm.category,
      content: addForm.content.trim(),
      tags,
    })
    toast.success('知识文档已入库')
    drawerOpen.value = false
    addForm.title = ''
    addForm.tagsText = ''
    addForm.content = ''
  } catch (err) {
    toast.error(formatApiError(err, '新增失败'))
  }
}

async function runSearch() {
  if (store.searching) return
  if (!searchForm.query.trim()) return toast.warning('请输入检索关键词')
  const rawTopK = Number(searchForm.top_k)
  const topK = Number.isFinite(rawTopK) && rawTopK >= 1 ? Math.min(15, Math.floor(rawTopK)) : 4
  searchForm.top_k = topK
  try {
    await store.runSearch({
      query: searchForm.query.trim(),
      top_k: topK,
    })
  } catch (err) {
    toast.error(formatApiError(err, '检索失败'))
  }
}

onMounted(() => {
  store.fetchDocs()
})
</script>

<style scoped>
.kb-canvas {
  width: 100%;
  max-width: 980px;
  margin: 0 auto;
  padding: 28px 24px 56px;
  display: flex;
  flex-direction: column;
  gap: 22px;
}

.kb-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
  flex-wrap: wrap;
}

.kb-title {
  margin: 0;
  font-size: var(--text-xl);
  font-weight: 700;
  letter-spacing: -0.02em;
}

.kb-sub {
  margin: 4px 0 0;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.search-well {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.search-box {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
  padding: 8px 10px 8px 16px;
  border-radius: var(--radius-xl);
  background: var(--surface);
  border: 1px solid var(--border-strong);
  box-shadow: var(--shadow-card);
  transition: border-color var(--dur-fast) var(--ease-out), box-shadow var(--dur-fast) var(--ease-out);
}

.search-box:focus-within {
  border-color: var(--accent);
  box-shadow: var(--shadow-card), 0 0 0 3px var(--accent-soft);
}

.search-icon {
  color: var(--ink-muted);
  flex-shrink: 0;
}

.search-input {
  flex: 1;
  min-width: 0;
  border: none;
  background: transparent;
  font-size: var(--text-base);
  color: var(--ink);
}

.search-input:focus {
  outline: none;
}

.topk-wrap {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.topk-num {
  width: 44px;
  height: 28px;
  border: 1px solid var(--border);
  border-radius: var(--radius-sm);
  text-align: center;
  background: var(--surface-subtle);
  font-size: var(--text-xs);
}

.search-hits {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.hit-row {
  padding: 12px 16px;
  border-radius: var(--radius-md);
  background: var(--surface);
  border: 1px solid var(--border);
}

.hit-head {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  font-size: var(--text-xs);
  min-width: 0;
  overflow-wrap: anywhere;
}

.hit-rank {
  color: var(--ink-muted);
}

.hit-title {
  flex: 1;
  min-width: 0;
  font-size: var(--text-sm);
  overflow-wrap: anywhere;
}

.hit-score {
  color: var(--accent);
  font-weight: 650;
}

.hit-text {
  margin: 6px 0 0;
  font-size: var(--text-xs);
  color: var(--ink-secondary);
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.ledger-wrap {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  overflow: hidden;
}

.ledger-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 12px 18px;
  border-bottom: 1px solid var(--border);
  flex-wrap: wrap;
}

.filter-pills {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.filter-pill {
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--ink-secondary);
  font-size: var(--text-xs);
  font-weight: 600;
  padding: 5px 12px;
  border-radius: var(--radius-pill);
  cursor: pointer;
}

.filter-pill.is-active {
  background: var(--btn-ink);
  border-color: var(--btn-ink);
  color: var(--on-ink);
}

.doc-count {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.kb-error {
  margin: 12px 18px 0;
  padding: 10px 12px;
  border-radius: var(--radius-md);
  background: var(--danger-bg);
  color: var(--danger);
  font-size: var(--text-xs);
}

.doc-skeletons {
  padding: 16px 18px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.kb-empty {
  padding: 36px;
  text-align: center;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.doc-item {
  padding: 16px 18px;
  border-bottom: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.doc-item:last-child {
  border-bottom: none;
}

.doc-top {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.doc-title {
  margin: 0;
  font-size: var(--text-base);
  font-weight: 650;
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
}

.doc-chunks {
  font-size: 11px;
  color: var(--ink-muted);
}

.doc-actions {
  display: flex;
  align-items: center;
  gap: 4px;
}

.doc-body {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--ink-secondary);
  line-height: 1.6;
  overflow-wrap: anywhere;
}

.doc-tags {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.doc-tag {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: var(--radius-pill);
  background: var(--surface-subtle);
  color: var(--ink-muted);
}

.cat-badge {
  font-size: 11px;
  font-weight: 650;
  padding: 2px 8px;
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

.doc-form {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.field-block {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.field-label {
  font-size: var(--text-xs);
  font-weight: 650;
  color: var(--ink-secondary);
}
</style>
