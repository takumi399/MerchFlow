<template>
  <div ref="wrapRef" class="combobox-wrap" @focusout="onFocusOut">
    <div class="combobox-input-box">
      <input
        :value="modelValue"
        type="text"
        role="combobox"
        aria-autocomplete="list"
        :aria-expanded="open"
        :aria-controls="listboxId"
        :aria-activedescendant="activeOptionId"
        class="field-input mono combobox-input"
        :placeholder="placeholder"
        :disabled="disabled"
        autocomplete="off"
        @focus="onFocus"
        @input="onInput"
        @keydown.down.prevent="onArrowDown"
        @keydown.up.prevent="onArrowUp"
        @keydown.enter="onEnter"
        @keydown.escape.stop="open = false"
      />
      <button
        type="button"
        class="combobox-toggle"
        :disabled="disabled"
        :aria-expanded="open"
        :title="open ? '收起模型列表' : '选择已获取的模型'"
        @click="toggleOpen"
      >
        <AppIcon :name="open ? 'chevron-down' : 'chevron-right'" :size="14" />
      </button>
    </div>

    <div
      v-if="open && !disabled"
      :id="listboxId"
      class="combobox-menu"
      role="listbox"
      @keydown.escape.stop="open = false"
    >
      <div v-if="models.length" class="combobox-filters">
        <button
          type="button"
          class="filter-pill"
          :class="{ 'is-active': typeFilter === 'all' }"
          @mousedown.prevent
          @click="typeFilter = 'all'"
        >
          全部 {{ models.length }}
        </button>
        <button
          type="button"
          class="filter-pill"
          :class="{ 'is-active': typeFilter === 'vision' }"
          @mousedown.prevent
          @click="typeFilter = 'vision'"
        >
          图文 {{ visionCount }}
        </button>
        <button
          type="button"
          class="filter-pill"
          :class="{ 'is-active': typeFilter === 'text' }"
          @mousedown.prevent
          @click="typeFilter = 'text'"
        >
          文字 {{ textCount }}
        </button>
      </div>

      <div v-if="!models.length" class="combobox-empty">
        暂未拉取模型列表 — 可直接输入任意自定义模型名，或点击上方「获取模型列表」
      </div>

      <div v-else-if="!filteredModels.length" class="combobox-empty">
        无匹配项，当前输入将作为自定义模型使用
      </div>

      <div v-else class="combobox-list">
        <button
          v-for="(item, idx) in filteredModels"
          :id="`${listboxId}-opt-${idx}`"
          :key="`${item.id}-${idx}`"
          type="button"
          class="combobox-option"
          :class="{
            'is-selected': item.id === modelValue,
            'is-highlighted': idx === highlightedIndex,
          }"
          role="option"
          :aria-selected="item.id === modelValue"
          @click="selectModel(item.id)"
        >
          <span class="option-id mono">{{ item.id }}</span>
          <span class="option-tag" :class="item.suggested_type === 'vision' ? 'is-vision' : 'is-text'">
            {{ item.suggested_type === 'vision' ? '图文' : '文字' }}
          </span>
        </button>
      </div>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onMounted, onUnmounted, ref, useId, watch } from 'vue'
import AppIcon from './AppIcon.vue'

const props = defineProps({
  modelValue: { type: String, default: '' },
  models: { type: Array, default: () => [] },
  placeholder: { type: String, default: '输入模型名称或从下拉选择' },
  preferVisionFirst: { type: Boolean, default: false },
  disabled: { type: Boolean, default: false },
})

const emit = defineEmits(['update:modelValue'])

const listboxId = useId()
const wrapRef = ref(null)
const open = ref(false)
const typeFilter = ref('all')
const hasTypedSinceOpen = ref(false)
const highlightedIndex = ref(-1)

const visionCount = computed(
  () => props.models.filter((m) => m.suggested_type === 'vision').length
)
const textCount = computed(
  () => props.models.filter((m) => m.suggested_type !== 'vision').length
)

const filteredModels = computed(() => {
  let list = props.models.slice()
  if (typeFilter.value !== 'all') {
    list = list.filter((m) => m.suggested_type === typeFilter.value)
  }
  const query = hasTypedSinceOpen.value ? (props.modelValue || '').trim().toLowerCase() : ''
  if (query) {
    list = list.filter((m) => m.id.toLowerCase().includes(query))
  }
  if (props.preferVisionFirst && typeFilter.value === 'all') {
    list.sort((a, b) => {
      const av = a.suggested_type === 'vision' ? 0 : 1
      const bv = b.suggested_type === 'vision' ? 0 : 1
      return av - bv
    })
  }
  return list
})

const activeOptionId = computed(() => {
  if (!open.value || highlightedIndex.value < 0 || highlightedIndex.value >= filteredModels.value.length) {
    return undefined
  }
  return `${listboxId}-opt-${highlightedIndex.value}`
})

watch(
  () => props.models,
  () => {
    typeFilter.value = 'all'
    highlightedIndex.value = -1
  }
)

watch(filteredModels, () => {
  highlightedIndex.value = -1
})

watch(open, (val) => {
  if (!val) {
    highlightedIndex.value = -1
  }
})

function scrollHighlightedIntoView() {
  nextTick(() => {
    const id = activeOptionId.value
    if (!id) return
    const el = document.getElementById(id)
    if (el && typeof el.scrollIntoView === 'function') {
      el.scrollIntoView({ block: 'nearest' })
    }
  })
}

function onArrowDown() {
  if (!open.value) {
    if (props.models.length > 0) {
      open.value = true
      highlightedIndex.value = filteredModels.value.length > 0 ? 0 : -1
      scrollHighlightedIntoView()
    }
    return
  }
  const len = filteredModels.value.length
  if (!len) return
  highlightedIndex.value = (highlightedIndex.value + 1) % len
  scrollHighlightedIntoView()
}

function onArrowUp() {
  if (!open.value) {
    if (props.models.length > 0) {
      open.value = true
      const len = filteredModels.value.length
      highlightedIndex.value = len > 0 ? len - 1 : -1
      scrollHighlightedIntoView()
    }
    return
  }
  const len = filteredModels.value.length
  if (!len) return
  highlightedIndex.value = highlightedIndex.value <= 0 ? len - 1 : highlightedIndex.value - 1
  scrollHighlightedIntoView()
}

function onEnter(e) {
  if (open.value && highlightedIndex.value >= 0 && filteredModels.value[highlightedIndex.value]) {
    e.preventDefault()
    selectModel(filteredModels.value[highlightedIndex.value].id)
  }
}

function onFocus() {
  hasTypedSinceOpen.value = false
  if (props.models.length > 0) {
    open.value = true
  }
}

function onInput(e) {
  hasTypedSinceOpen.value = true
  emit('update:modelValue', e.target.value)
  if (props.models.length > 0) {
    open.value = true
  }
}

function toggleOpen() {
  hasTypedSinceOpen.value = false
  open.value = !open.value
}

function selectModel(id) {
  hasTypedSinceOpen.value = false
  highlightedIndex.value = -1
  emit('update:modelValue', id)
  open.value = false
}

function onFocusOut(e) {
  if (open.value && wrapRef.value && e.relatedTarget && !wrapRef.value.contains(e.relatedTarget)) {
    open.value = false
  }
}

function onDocMouseDown(e) {
  if (open.value && wrapRef.value && !wrapRef.value.contains(e.target)) {
    open.value = false
  }
}

onMounted(() => document.addEventListener('mousedown', onDocMouseDown))
onUnmounted(() => document.removeEventListener('mousedown', onDocMouseDown))
</script>

<style scoped>
.combobox-wrap {
  position: relative;
  width: 100%;
}

.combobox-input-box {
  position: relative;
  display: flex;
  align-items: center;
}

.combobox-input {
  padding-right: 34px;
}

.combobox-toggle {
  position: absolute;
  right: 4px;
  top: 50%;
  transform: translateY(-50%);
  width: 28px;
  height: 28px;
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--ink-muted);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}

.combobox-toggle:hover:not(:disabled) {
  background: var(--surface-subtle);
  color: var(--ink);
}

.combobox-toggle:disabled {
  opacity: 0.45;
  cursor: not-allowed;
}

.combobox-menu {
  position: absolute;
  left: 0;
  right: 0;
  top: calc(100% + 4px);
  z-index: 60;
  background: var(--surface);
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-md);
  box-shadow: var(--shadow-float);
  overflow: hidden;
}

.combobox-filters {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 6px 8px;
  border-bottom: 1px solid var(--border);
  background: var(--surface-subtle);
}

.filter-pill {
  border: 1px solid transparent;
  background: transparent;
  color: var(--ink-muted);
  font-size: 11px;
  font-weight: 600;
  padding: 2px 8px;
  border-radius: var(--radius-pill);
  cursor: pointer;
}

.filter-pill:hover {
  color: var(--ink);
}

.filter-pill.is-active {
  background: var(--surface);
  border-color: var(--border);
  color: var(--ink);
}

.combobox-empty {
  padding: 10px 12px;
  font-size: var(--text-xs);
  color: var(--ink-muted);
  line-height: 1.45;
}

.combobox-list {
  max-height: 210px;
  overflow-y: auto;
  padding: 4px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.combobox-option {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  width: 100%;
  padding: 7px 9px;
  border: none;
  border-radius: var(--radius-sm);
  background: transparent;
  color: var(--ink);
  font-size: var(--text-xs);
  text-align: left;
  cursor: pointer;
}

.combobox-option:hover,
.combobox-option.is-highlighted {
  background: var(--surface-subtle);
}

.combobox-option.is-selected {
  background: var(--accent-soft);
  color: var(--accent-hover);
}

.option-id {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-weight: 550;
}

.option-tag {
  flex-shrink: 0;
  font-size: 10px;
  font-weight: 600;
  padding: 1px 6px;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border);
}

.option-tag.is-vision {
  background: var(--accent-soft);
  border-color: var(--accent-border);
  color: var(--accent);
}

.option-tag.is-text {
  background: var(--surface-subtle);
  color: var(--ink-secondary);
}
</style>
