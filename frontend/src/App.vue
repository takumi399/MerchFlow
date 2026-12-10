<template>
  <div class="studio-root">
    <!-- Single Translucent Floating Top Bar (Zero Sidebars) -->
    <header class="floating-topbar">
      <div class="topbar-left">
        <button
          type="button"
          class="brand-btn"
          title="回到创作首页"
          @click="goHome"
        >
          <span class="brand-mark" aria-hidden="true">
            <svg width="16" height="16" viewBox="0 0 24 24" fill="none">
              <path
                d="M4 18V6L12 13L20 6V18"
                stroke="currentColor"
                stroke-width="2.5"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
          </span>
          <span class="brand-name">MerchFlow</span>
          <span class="brand-cn">品效工坊</span>
        </button>

        <!-- Compact History Popover Trigger -->
        <div class="history-wrap" ref="historyRef">
          <button
            type="button"
            class="history-pill"
            :aria-expanded="historyOpen"
            @click="historyOpen = !historyOpen"
          >
            <AppIcon name="history" :size="13" />
            <span class="tabular-nums">历史 {{ workbench.tasks.length }}</span>
            <AppIcon name="chevron-down" :size="12" />
          </button>

          <div v-if="historyOpen" class="history-popover" role="menu">
            <div class="popover-head">
              <span>近期创作记录</span>
              <button
                type="button"
                class="btn btn-ghost btn-sm"
                @click="workbench.fetchTasks()"
              >
                <AppIcon name="refresh" :size="12" :class="{ spin: workbench.loadingTasks }" />
              </button>
            </div>
            <div v-if="!workbench.tasks.length" class="popover-empty">
              暂无历史任务
            </div>
            <div v-else class="popover-list">
              <button
                v-for="t in workbench.tasks"
                :key="t.id"
                type="button"
                role="menuitem"
                class="popover-item"
                :class="{ 'is-selected': workbench.activeTaskId === t.id && activeTab === 'workbench' }"
                @click="openTask(t.id)"
              >
                <span class="pop-dot" :class="`is-${(t.status || '').toLowerCase()}`"></span>
                <span class="pop-title">{{ t.title || '未命名任务' }}</span>
                <span class="pop-meta mono tabular-nums">
                  {{ shortStatus(t.status) }}
                </span>
              </button>
            </div>
          </div>
        </div>
      </div>

      <!-- Centered Minimal View Switcher -->
      <nav class="topbar-nav" aria-label="主视图切换">
        <button
          v-for="tab in navTabs"
          :key="tab.key"
          type="button"
          class="nav-pill"
          :class="{ 'is-active': activeTab === tab.key }"
          @click="activeTab = tab.key"
        >
          {{ tab.label }}
        </button>
      </nav>

      <!-- Right Status + New Creation -->
      <div class="topbar-right">
        <button
          type="button"
          class="api-chip is-interactive"
          :aria-label="
            workbench.health.status === 'unknown'
              ? '正在检测后端服务状态 · 点击配置模型'
              : workbench.health.status === 'offline'
                ? '后端服务离线 · 点击配置模型'
                : workbench.health.mock_llm
                  ? '后端在线 · Mock LLM · 点击修改模型配置'
                  : `后端在线 · ${workbench.health.primary_model || 'Live LLM'} · 点击修改模型配置`
          "
          title="点击随时修改模型配置"
          @click="settingsOpen = true"
        >
          <span
            class="api-dot"
            :class="
              workbench.health.status === 'unknown'
                ? 'is-connecting'
                : workbench.health.status === 'offline'
                  ? 'is-off'
                  : workbench.health.mock_llm
                    ? 'is-mock'
                    : 'is-on'
            "
          ></span>
          <span class="api-label mono">
            {{
              workbench.health.status === 'unknown'
                ? '连接中…'
                : workbench.health.status === 'offline'
                  ? '离线'
                  : workbench.health.mock_llm
                    ? 'Mock LLM'
                    : workbench.health.primary_model || 'Live LLM'
            }}
          </span>
          <AppIcon name="sliders" :size="12" class="api-gear" />
        </button>

        <button
          type="button"
          class="btn btn-primary btn-sm"
          @click="goHome"
        >
          <AppIcon name="plus" :size="13" />
          <span>新创作</span>
        </button>
      </div>
    </header>

    <!-- Main Full-Width Canvas -->
    <main class="studio-stage">
      <template v-if="activeTab === 'workbench'">
        <HeroComposer v-if="!workbench.activeTask" />
        <WorkbenchView v-else />
      </template>
      <KnowledgeBaseView v-else-if="activeTab === 'knowledge'" />
      <MetricsView v-else-if="activeTab === 'metrics'" />
    </main>

    <ModelSettingsDrawer v-model="settingsOpen" />
    <ToastHost />
  </div>
</template>

<script setup>
import { onMounted, onUnmounted, ref } from 'vue'
import { formatApiError } from './api/client'
import { useWorkbenchStore } from './stores/workbench'
import { useToast } from './composables/useToast'
import HeroComposer from './components/HeroComposer.vue'
import WorkbenchView from './components/WorkbenchView.vue'
import KnowledgeBaseView from './components/KnowledgeBaseView.vue'
import MetricsView from './components/MetricsView.vue'
import ModelSettingsDrawer from './components/ModelSettingsDrawer.vue'
import ToastHost from './components/ui/ToastHost.vue'
import AppIcon from './components/ui/AppIcon.vue'

const workbench = useWorkbenchStore()
const toast = useToast()
const activeTab = ref('workbench')
const historyOpen = ref(false)
const historyRef = ref(null)
const settingsOpen = ref(false)

const navTabs = [
  { key: 'workbench', label: '创作台' },
  { key: 'knowledge', label: '知识库' },
  { key: 'metrics', label: '效能' },
]

function shortStatus(status) {
  const map = {
    PENDING: '排队',
    RUNNING: '运行',
    WAITING_REVIEW: '待审',
    COMPLETED: '完成',
    FAILED: '失败',
  }
  return map[status] || status
}

function goHome() {
  activeTab.value = 'workbench'
  historyOpen.value = false
  workbench.resetToComposer()
}

async function openTask(id) {
  historyOpen.value = false
  try {
    await workbench.selectTask(id)
    activeTab.value = 'workbench'
  } catch (err) {
    toast.error(formatApiError(err, '加载任务详情失败'))
  }
}

function onDocClick(e) {
  if (historyOpen.value && historyRef.value && !historyRef.value.contains(e.target)) {
    historyOpen.value = false
  }
}

function onDocKeydown(e) {
  if (e.key === 'Escape' && historyOpen.value) {
    historyOpen.value = false
  }
}

onMounted(async () => {
  document.addEventListener('mousedown', onDocClick)
  document.addEventListener('keydown', onDocKeydown)
  await Promise.all([
    workbench.fetchHealth(),
    workbench.fetchSamples(),
    workbench.fetchTasks(),
  ])
})

onUnmounted(() => {
  document.removeEventListener('mousedown', onDocClick)
  document.removeEventListener('keydown', onDocKeydown)
  workbench.closeStream()
})
</script>

<style scoped>
.studio-root {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  background: var(--bg);
}

.floating-topbar {
  position: sticky;
  top: 0;
  z-index: 60;
  height: 56px;
  padding: 0 24px;
  background: var(--bg-glass);
  backdrop-filter: blur(12px);
  border-bottom: 1px solid var(--border);
  display: grid;
  grid-template-columns: 1fr auto 1fr;
  align-items: center;
  gap: 12px;
}

.topbar-left {
  display: flex;
  align-items: center;
  gap: 12px;
}

.brand-btn {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  border: none;
  background: transparent;
  padding: 4px 6px 4px 2px;
  border-radius: var(--radius-md);
  color: var(--ink);
  cursor: pointer;
}

.brand-btn:hover {
  background: var(--surface-subtle);
}

.brand-mark {
  width: 26px;
  height: 26px;
  border-radius: 7px;
  background: var(--btn-ink);
  color: var(--on-ink);
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.brand-name {
  font-size: var(--text-base);
  font-weight: 700;
  letter-spacing: -0.02em;
}

.brand-cn {
  font-size: var(--text-xs);
  color: var(--ink-muted);
  font-weight: 500;
}

.history-wrap {
  position: relative;
}

.history-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  height: 28px;
  padding: 0 10px;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border);
  background: var(--surface);
  color: var(--ink-secondary);
  font-size: var(--text-xs);
  font-weight: 550;
  cursor: pointer;
  transition: background-color var(--dur-fast) var(--ease-out);
}

.history-pill:hover {
  background: var(--surface-subtle);
  color: var(--ink);
}

.history-popover {
  position: absolute;
  top: calc(100% + 8px);
  left: 0;
  width: 310px;
  max-height: 360px;
  background: var(--surface);
  border: 1px solid var(--border-strong);
  border-radius: var(--radius-lg);
  box-shadow: var(--shadow-float);
  display: flex;
  flex-direction: column;
  overflow: hidden;
  z-index: 80;
}

.popover-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 14px;
  border-bottom: 1px solid var(--border);
  font-size: var(--text-xs);
  font-weight: 650;
  color: var(--ink-secondary);
}

.popover-empty {
  padding: 24px 14px;
  text-align: center;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.popover-list {
  overflow-y: auto;
  padding: 6px;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.popover-item {
  width: 100%;
  border: none;
  background: transparent;
  border-radius: var(--radius-md);
  padding: 8px 10px;
  display: flex;
  align-items: center;
  gap: 8px;
  text-align: left;
  cursor: pointer;
  color: var(--ink);
}

.popover-item:hover {
  background: var(--surface-subtle);
}

.popover-item.is-selected {
  background: var(--accent-soft);
}

.pop-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--ink-muted);
  flex-shrink: 0;
}

.pop-dot.is-waiting_review {
  background: var(--warn);
}

.pop-dot.is-completed {
  background: var(--ok);
}

.pop-dot.is-running,
.pop-dot.is-pending {
  background: var(--info);
}

.pop-dot.is-failed {
  background: var(--danger);
}

.pop-title {
  flex: 1;
  font-size: var(--text-xs);
  font-weight: 550;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.pop-meta {
  font-size: 11px;
  color: var(--ink-muted);
}

.topbar-nav {
  display: inline-flex;
  align-items: center;
  padding: 3px;
  border-radius: var(--radius-pill);
  background: var(--surface-subtle);
  border: 1px solid var(--border);
}

.nav-pill {
  border: none;
  background: transparent;
  color: var(--ink-muted);
  font-size: var(--text-xs);
  font-weight: 600;
  padding: 5px 14px;
  border-radius: var(--radius-pill);
  cursor: pointer;
  transition: all var(--dur-fast) var(--ease-out);
}

.nav-pill:hover {
  color: var(--ink);
}

.nav-pill.is-active {
  background: var(--surface);
  color: var(--ink);
  box-shadow: var(--shadow-sm);
}

.topbar-right {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 10px;
}

.api-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-xs);
  color: var(--ink-secondary);
  padding: 5px 10px;
  border-radius: var(--radius-pill);
  border: 1px solid var(--border);
  background: var(--surface);
  cursor: pointer;
  transition: all var(--dur-fast) var(--ease-out);
}

.api-chip:hover {
  border-color: var(--border-strong);
  background: var(--surface-subtle);
  color: var(--ink);
}

.api-gear {
  color: var(--ink-muted);
}

.api-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
}

.api-dot.is-connecting {
  background: var(--ink-muted);
}

.api-dot.is-on {
  background: var(--ok);
}

.api-dot.is-mock {
  background: var(--warn);
}

.api-dot.is-off {
  background: var(--danger);
}

.studio-stage {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

@media (max-width: 720px) {
  .floating-topbar {
    position: static;
    height: auto;
    padding: 8px 12px;
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: 8px;
  }
  .topbar-left {
    gap: 8px;
    min-width: 0;
  }
  .topbar-nav {
    order: 3;
    width: 100%;
    justify-content: center;
  }
  .brand-cn,
  .api-label {
    display: none;
  }
  .nav-pill {
    flex: 1;
    padding: 5px 10px;
    white-space: nowrap;
    text-align: center;
  }
  .history-popover {
    position: fixed;
    left: 12px;
    right: 12px;
    top: 56px;
    width: auto;
  }
}
</style>
