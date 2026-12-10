<template>
  <div class="workbench-wrap">
    <!-- Mobile Pane Switcher (visible <= 980px so Narrative & Artifact never collide or get clipped) -->
    <div class="mobile-pane-bar" role="tablist" aria-label="工作区视图切换">
      <button
        type="button"
        role="tab"
        :aria-selected="mobilePane === 'narrative'"
        class="mp-btn"
        :class="{ 'is-active': mobilePane === 'narrative' }"
        @click="mobilePane = 'narrative'"
      >
        推理与质检过程
      </button>
      <button
        type="button"
        role="tab"
        :aria-selected="mobilePane === 'artifact'"
        class="mp-btn"
        :class="{ 'is-active': mobilePane === 'artifact' }"
        @click="mobilePane = 'artifact'"
      >
        成品画布预览
      </button>
    </div>

    <div class="artifacts-split" :class="`is-mobile-${mobilePane}`">
      <AgentNarrativePane
        :key="store.activeTask.id"
        class="pane-narrative"
        :task="store.activeTask"
        :state="store.activeState"
        :node-runs="store.nodeRuns"
        :events="store.liveEvents"
        :active-platform="activePlatform"
        :submitting="store.submittingReview"
        :error-message="store.errorMessage"
        @submit-review="onSubmitReview"
      />

      <ArtifactPreviewPane
        :key="store.activeTask.id"
        v-model:active-platform="activePlatform"
        class="pane-artifact"
        :task="store.activeTask"
        :task-id="store.activeTask.id"
        :task-status="store.taskStatus"
        :task-error="store.activeTask.error_message || ''"
        :state="store.activeState"
        :submitting="store.submittingReview"
        @submit-review="onSubmitReview"
        @new-task="store.resetToComposer()"
      />
    </div>
  </div>
</template>

<script setup>
import { ref } from 'vue'
import { formatApiError } from '../api/client'
import { useWorkbenchStore } from '../stores/workbench'
import { useToast } from '../composables/useToast'
import AgentNarrativePane from './AgentNarrativePane.vue'
import ArtifactPreviewPane from './ArtifactPreviewPane.vue'

const store = useWorkbenchStore()
const toast = useToast()
const activePlatform = ref('xiaohongshu')
const mobilePane = ref('narrative')

async function onSubmitReview(payload, onSuccess) {
  try {
    await store.submitTaskReview(payload)
    if (typeof onSuccess === 'function') onSuccess()
    const msgMap = {
      approve: '审核已通过，正在生成交付文件…',
      edit_copy: '已保存修改并生成交付文件…',
      rerun_platform: '正在单平台重跑并复检…',
      rerun_from_analyze: '已标记历史版本（STALE），正在重新生成下游文案…',
    }
    toast.success(msgMap[payload.action] || '审核指令已提交')
  } catch (err) {
    toast.error(formatApiError(err, store.errorMessage || '提交审核失败'))
  }
}
</script>

<style scoped>
.workbench-wrap {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.mobile-pane-bar {
  display: none;
}

.artifacts-split {
  flex: 1;
  min-height: 0;
  height: calc(100vh - 56px);
  display: grid;
  grid-template-columns: minmax(380px, 43%) minmax(0, 57%);
}

@media (max-width: 980px) {
  .mobile-pane-bar {
    display: flex;
    gap: 6px;
    padding: 8px 12px;
    background: var(--bg);
    border-bottom: 1px solid var(--border);
  }

  .mp-btn {
    flex: 1;
    height: 32px;
    border: 1px solid var(--border);
    border-radius: var(--radius-pill);
    background: var(--surface);
    color: var(--ink-secondary);
    font-size: var(--text-xs);
    font-weight: 600;
    cursor: pointer;
  }

  .mp-btn.is-active {
    background: var(--btn-ink);
    border-color: var(--btn-ink);
    color: var(--on-ink);
  }

  .artifacts-split {
    height: auto;
    grid-template-columns: 1fr;
  }

  .artifacts-split.is-mobile-narrative .pane-artifact {
    display: none;
  }

  .artifacts-split.is-mobile-artifact .pane-narrative {
    display: none;
  }
}
</style>
