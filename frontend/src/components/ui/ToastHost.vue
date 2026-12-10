<template>
  <Teleport to="body">
    <div class="toast-stack" role="status" aria-live="polite">
      <div
        v-for="t in toasts"
        :key="t.id"
        class="toast-item"
        :class="`is-${t.type}`"
      >
        <AppIcon :name="iconFor(t.type)" :size="15" class="toast-icon" />
        <span class="toast-msg">{{ t.message }}</span>
        <button
          type="button"
          class="toast-close"
          aria-label="关闭通知"
          @click="dismiss(t.id)"
        >
          <AppIcon name="x" :size="13" />
        </button>
      </div>
    </div>
  </Teleport>
</template>

<script setup>
import AppIcon from './AppIcon.vue'
import { useToast } from '../../composables/useToast'

const { toasts, dismiss } = useToast()

function iconFor(type) {
  if (type === 'success') return 'check-circle'
  if (type === 'warning' || type === 'error') return 'alert'
  return 'activity'
}
</script>

<style scoped>
.toast-stack {
  position: fixed;
  right: 20px;
  bottom: 20px;
  z-index: 2200;
  display: flex;
  flex-direction: column;
  gap: 8px;
  max-width: min(380px, calc(100vw - 32px));
}

.toast-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 12px;
  border-radius: var(--radius-md);
  background: var(--surface);
  border: 1px solid var(--border-strong);
  box-shadow: var(--shadow-card);
  color: var(--ink);
  font-size: var(--text-sm);
  line-height: 1.4;
}

.toast-item.is-success {
  border-color: var(--ok-border);
  background: var(--ok-bg);
  color: var(--ok);
}

.toast-item.is-warning {
  border-color: var(--warn-border);
  background: var(--warn-bg);
  color: var(--warn);
}

.toast-item.is-error {
  border-color: var(--danger-border);
  background: var(--danger-bg);
  color: var(--danger);
}

.toast-icon {
  flex-shrink: 0;
}

.toast-msg {
  flex: 1;
}

.toast-close {
  border: none;
  background: transparent;
  color: inherit;
  opacity: 0.7;
  cursor: pointer;
  padding: 2px;
  display: inline-flex;
  border-radius: var(--radius-sm);
}

.toast-close:hover {
  opacity: 1;
}
</style>
