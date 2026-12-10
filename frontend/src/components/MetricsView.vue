<template>
  <div class="metrics-canvas">
    <header class="metrics-head">
      <div>
        <h1 class="metrics-title">效能与缓存节省</h1>
        <p class="metrics-sub">
          全平台工作流 Token 消耗、节点缓存命中率与合规自修正统计。
        </p>
      </div>
      <button type="button" class="btn btn-sm" :disabled="store.loading" @click="store.fetchSummary()">
        <AppIcon name="refresh" :size="13" :class="{ spin: store.loading }" />
        <span>刷新</span>
      </button>
    </header>

    <div v-if="store.loading && !s" class="skeleton-line" style="height: 120px"></div>

    <div v-else-if="store.errorMessage || !s" class="metrics-error">
      <AppIcon name="alert" :size="16" />
      <span>{{ store.errorMessage || '暂未获取到效能汇总数据' }}</span>
      <button type="button" class="btn btn-sm" @click="store.fetchSummary()">重新加载</button>
    </div>

    <template v-else>
      <!-- Typography-Driven Hairline Stat Ledger -->
      <section class="stat-ledger" aria-label="核心运行数据">
        <div class="stat-cell">
          <span class="stat-label">累计任务</span>
          <strong class="stat-val mono tabular-nums">{{ s.total_tasks ?? 0 }}</strong>
          <span class="stat-note tabular-nums">
            完成 {{ s.completed_tasks ?? 0 }} · 待审 {{ s.waiting_review_tasks ?? 0 }}
          </span>
        </div>

        <div class="stat-cell">
          <span class="stat-label">缓存命中率</span>
          <strong class="stat-val mono tabular-nums is-accent">{{ formatPercent(s.cache_hit_rate) }}</strong>
          <span class="stat-note tabular-nums">
            命中 {{ s.cache_hit_count ?? 0 }} / {{ s.cache_eligible_runs ?? 0 }} 次
          </span>
        </div>

        <div class="stat-cell">
          <span class="stat-label">缓存节省 Token</span>
          <strong class="stat-val mono tabular-nums is-ok">
            {{ (s.total_saved_tokens ?? 0).toLocaleString() }}
          </strong>
          <span class="stat-note tabular-nums">占总算力 {{ savedRatio }}</span>
        </div>

        <div class="stat-cell">
          <span class="stat-label">累计模型费用</span>
          <strong class="stat-val mono tabular-nums">
            ¥{{ Number(s.total_cost_cny || 0).toFixed(4) }}
          </strong>
          <span class="stat-note tabular-nums">
            平均自修正 {{ Number(s.avg_audit_rounds || 0).toFixed(2) }} 轮
          </span>
        </div>
      </section>

      <!-- Token Split Sheet -->
      <section class="token-sheet">
        <div class="sheet-top">
          <h2 class="sheet-title">Token 消耗结构</h2>
          <span class="mono tabular-nums sheet-total">
            合计 {{ (s.total_tokens ?? 0).toLocaleString() }} tok
          </span>
        </div>

        <div class="split-bar">
          <div class="split-prompt" :style="{ width: `${promptShare}%` }"></div>
          <div class="split-completion" :style="{ width: `${100 - promptShare}%` }"></div>
        </div>

        <div class="split-legend">
          <span>
            Prompt 输入 <strong class="mono tabular-nums">{{ (s.total_prompt_tokens ?? 0).toLocaleString() }}</strong> ({{ promptShare }}%)
          </span>
          <span>
            Completion 输出 <strong class="mono tabular-nums">{{ (s.total_completion_tokens ?? 0).toLocaleString() }}</strong> ({{ 100 - promptShare }}%)
          </span>
        </div>
      </section>
    </template>
  </div>
</template>

<script setup>
import { computed, onMounted } from 'vue'
import { useMetricsStore } from '../stores/metrics'
import AppIcon from './ui/AppIcon.vue'

const store = useMetricsStore()
const s = computed(() => store.summary)

function formatPercent(val) {
  const num = Number(val || 0)
  const pct = num <= 1 ? num * 100 : num
  return `${pct.toFixed(1)}%`
}

const promptShare = computed(() => {
  const total = s.value?.total_tokens || 0
  if (!total) return 75
  return Math.round(((s.value?.total_prompt_tokens || 0) / total) * 100)
})

const savedRatio = computed(() => {
  const total = s.value?.total_tokens || 0
  const saved = s.value?.total_saved_tokens || 0
  if (total + saved === 0) return '0.0%'
  return `${((saved / (total + saved)) * 100).toFixed(1)}%`
})

onMounted(() => {
  store.fetchSummary()
})
</script>

<style scoped>
.metrics-canvas {
  width: 100%;
  max-width: 960px;
  margin: 0 auto;
  padding: 28px 24px 56px;
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.metrics-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 16px;
}

.metrics-title {
  margin: 0;
  font-size: var(--text-xl);
  font-weight: 700;
  letter-spacing: -0.02em;
}

.metrics-sub {
  margin: 4px 0 0;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.metrics-error {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 16px 18px;
  border-radius: var(--radius-lg);
  background: var(--danger-bg);
  border: 1px solid var(--danger-border);
  color: var(--danger);
  font-size: var(--text-sm);
}

.stat-ledger {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  display: grid;
  grid-template-columns: repeat(4, 1fr);
}

.stat-cell {
  padding: 22px 22px;
  border-right: 1px solid var(--border);
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.stat-cell:last-child {
  border-right: none;
}

.stat-label {
  font-size: var(--text-xs);
  color: var(--ink-muted);
  font-weight: 600;
}

.stat-val {
  font-size: var(--text-2xl);
  font-weight: 700;
  letter-spacing: -0.025em;
  color: var(--ink);
}

.stat-val.is-accent {
  color: var(--accent);
}

.stat-val.is-ok {
  color: var(--ok);
}

.stat-note {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.token-sheet {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: var(--radius-lg);
  padding: 20px 22px;
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.sheet-top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
}

.sheet-title {
  margin: 0;
  font-size: var(--text-md);
  font-weight: 650;
}

.sheet-total {
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}

.split-bar {
  height: 10px;
  border-radius: var(--radius-pill);
  overflow: hidden;
  display: flex;
  background: var(--surface-subtle);
}

.split-prompt {
  background: var(--btn-ink);
}

.split-completion {
  background: var(--accent);
}

.split-legend {
  display: flex;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 10px;
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

@media (max-width: 820px) {
  .stat-ledger {
    grid-template-columns: repeat(2, 1fr);
  }
  .stat-cell:nth-child(2) {
    border-right: none;
  }
  .stat-cell:nth-child(1),
  .stat-cell:nth-child(2) {
    border-bottom: 1px solid var(--border);
  }
}

@media (max-width: 500px) {
  .stat-ledger {
    grid-template-columns: 1fr;
  }
  .stat-cell {
    border-right: none;
    border-bottom: 1px solid var(--border);
  }
  .stat-cell:last-child {
    border-bottom: none;
  }
}
</style>
