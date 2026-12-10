<template>
  <Teleport to="body">
    <div
      v-if="modelValue"
      class="drawer-backdrop"
      role="dialog"
      aria-modal="true"
      :aria-label="title"
      @mousedown.self="$emit('update:modelValue', false)"
    >
      <aside class="drawer-panel" :style="{ width: width }">
        <header class="drawer-header">
          <div>
            <h2 class="drawer-title">{{ title }}</h2>
            <p v-if="subtitle" class="drawer-sub">{{ subtitle }}</p>
          </div>
          <button
            type="button"
            class="btn btn-ghost btn-sm icon-btn"
            aria-label="关闭抽屉"
            @click="$emit('update:modelValue', false)"
          >
            <AppIcon name="x" :size="16" />
          </button>
        </header>

        <div class="drawer-body">
          <slot />
        </div>

        <footer v-if="$slots.footer" class="drawer-footer">
          <slot name="footer" />
        </footer>
      </aside>
    </div>
  </Teleport>
</template>

<script setup>
import { onMounted, onUnmounted, watch } from 'vue'
import AppIcon from './AppIcon.vue'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  title: { type: String, required: true },
  subtitle: { type: String, default: '' },
  width: { type: String, default: '500px' },
})

const emit = defineEmits(['update:modelValue'])

function onKeydown(e) {
  if (e.key === 'Escape' && props.modelValue) {
    emit('update:modelValue', false)
  }
}

watch(
  () => props.modelValue,
  (open) => {
    document.body.style.overflow = open ? 'hidden' : ''
  }
)

onMounted(() => window.addEventListener('keydown', onKeydown))
onUnmounted(() => {
  window.removeEventListener('keydown', onKeydown)
  document.body.style.overflow = ''
})
</script>

<style scoped>
.drawer-backdrop {
  position: fixed;
  inset: 0;
  z-index: 2000;
  background: var(--backdrop);
  display: flex;
  justify-content: flex-end;
}

.drawer-panel {
  max-width: 100vw;
  height: 100vh;
  background: var(--surface);
  border-left: 1px solid var(--border);
  box-shadow: var(--shadow-drawer);
  display: flex;
  flex-direction: column;
}

.drawer-header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
  padding: 18px 22px;
  border-bottom: 1px solid var(--border);
}

.drawer-title {
  margin: 0;
  font-size: var(--text-lg);
  font-weight: 650;
  color: var(--ink);
  letter-spacing: -0.015em;
}

.drawer-sub {
  margin: 4px 0 0;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.icon-btn {
  width: 30px;
  padding: 0;
}

.drawer-body {
  flex: 1;
  overflow-y: auto;
  padding: 20px 22px;
}

.drawer-footer {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
  padding: 14px 22px;
  border-top: 1px solid var(--border);
  background: var(--surface-subtle);
}
</style>
