import { ref } from 'vue'

const toasts = ref([])
let seq = 1

export function useToast() {
  function push(message, type = 'info', duration = 3200) {
    const id = seq++
    toasts.value.push({ id, message, type })
    if (duration > 0) {
      setTimeout(() => dismiss(id), duration)
    }
    return id
  }

  function dismiss(id) {
    toasts.value = toasts.value.filter((t) => t.id !== id)
  }

  return {
    toasts,
    dismiss,
    success: (msg, ms) => push(msg, 'success', ms),
    warning: (msg, ms) => push(msg, 'warning', ms),
    error: (msg, ms) => push(msg, 'error', ms ?? 4200),
    info: (msg, ms) => push(msg, 'info', ms),
  }
}
