import { defineStore } from 'pinia'
import {
  createTask,
  createTaskEventSource,
  formatApiError,
  getHealth,
  getSamples,
  getTaskDetail,
  getTaskEvents,
  listTasks,
  submitReview,
} from '../api/client'

export const useWorkbenchStore = defineStore('workbench', {
  state: () => ({
    health: {
      status: 'unknown',
      db: '',
      mock_llm: true,
      primary_provider: 'deepseek',
      primary_model: 'deepseek-flash',
      primary_fast_model: 'deepseek-flash',
      primary_vision_model: 'deepseek-flash',
    },
    samples: [],
    samplesError: '',
    tasks: [],
    activeTaskId: null,
    activeTask: null,
    liveEvents: [],
    lastEventId: 0,
    sseState: 'idle',
    sseRetryCount: 0,
    eventSource: null,
    loadingTasks: false,
    loadingDetail: false,
    selectSeq: 0,
    submittingTask: false,
    submittingReview: false,
    errorMessage: '',
    refreshTimer: null,
    composerOpen: false,
  }),

  getters: {
    activeState(state) {
      if (!state.activeTask) return {}
      return state.activeTask.state || state.activeTask.final_state_json || {}
    },
    nodeRuns(state) {
      if (!state.activeTask) return []
      return state.activeTask.node_runs || []
    },
    taskStatus(state) {
      return state.activeTask?.status || ''
    },
  },

  actions: {
    async fetchHealth() {
      try {
        this.health = await getHealth()
      } catch {
        this.health = { status: 'offline', db: '', mock_llm: false }
      }
    },

    async fetchSamples() {
      this.samplesError = ''
      try {
        const res = await getSamples()
        this.samples = Array.isArray(res) ? res : res.items || []
      } catch (err) {
        this.samplesError = formatApiError(err, '加载内置商品示例失败')
      }
    },

    async fetchTasks(options = {}) {
      const { autoSelect = true } = options
      this.loadingTasks = true
      try {
        const res = await listTasks()
        this.tasks = Array.isArray(res) ? res : res.items || []
        if (autoSelect && !this.activeTaskId && this.tasks.length > 0) {
          const firstId = this.tasks[0].id || this.tasks[0].task_id
          if (firstId) {
            await this.selectTask(firstId)
          }
        }
      } catch (err) {
        this.errorMessage = formatApiError(err, '加载任务列表失败')
      } finally {
        this.loadingTasks = false
      }
    },

    async refreshActiveTask(targetId = this.activeTaskId) {
      const taskId = targetId || this.activeTaskId
      if (!taskId) return null
      try {
        const detail = await getTaskDetail(taskId)
        if (this.activeTaskId !== taskId) return null
        this.activeTask = detail
        this.syncTaskSummaryInList(detail)
        return detail
      } catch (err) {
        if (this.activeTaskId !== taskId) return null
        this.errorMessage = formatApiError(err, '刷新任务详情失败')
        return null
      }
    },

    syncTaskSummaryInList(detail) {
      const id = detail.id || detail.task_id
      const idx = this.tasks.findIndex((t) => (t.id || t.task_id) === id)
      if (idx !== -1) {
        this.tasks[idx] = {
          ...this.tasks[idx],
          status: detail.status,
          current_node: detail.current_node,
          revision_round: detail.revision_round,
          total_prompt_tokens: detail.total_prompt_tokens,
          total_completion_tokens: detail.total_completion_tokens,
          total_cost_cny: detail.total_cost_cny,
          saved_tokens: detail.saved_tokens,
          title: detail.title || this.tasks[idx].title,
          updated_at: detail.updated_at || this.tasks[idx].updated_at,
        }
      }
    },

    async selectTask(taskId) {
      if (!taskId) return
      const seq = ++this.selectSeq
      this.errorMessage = ''
      this.loadingDetail = true
      try {
        const detail = await getTaskDetail(taskId)
        if (seq !== this.selectSeq) return
        this.closeStream()
        this.activeTaskId = taskId
        this.activeTask = detail
        this.liveEvents = []
        this.lastEventId = 0
        this.syncTaskSummaryInList(detail)
        if (['PENDING', 'RUNNING', 'WAITING_REVIEW'].includes(detail.status)) {
          this.openStream(taskId, 0)
        } else {
          try {
            const history = await getTaskEvents(taskId, 0)
            if (seq !== this.selectSeq || this.activeTaskId !== taskId) return
            if (Array.isArray(history)) {
              this.liveEvents = history
              if (history.length > 0) {
                this.lastEventId = Number(history[history.length - 1].id || 0)
              }
            }
          } catch {
            if (seq !== this.selectSeq || this.activeTaskId !== taskId) return
            // Keep graceful empty history if events endpoint unavailable
          }
          this.sseState = 'closed'
        }
      } catch (err) {
        if (seq !== this.selectSeq) return
        this.errorMessage = formatApiError(err, '获取任务详情失败')
        throw err
      } finally {
        if (seq === this.selectSeq) {
          this.loadingDetail = false
        }
      }
    },

    async createAndRunTask(payload) {
      this.submittingTask = true
      this.errorMessage = ''
      try {
        const res = await createTask(payload)
        const taskId = res.task_id || res.id
        await this.fetchTasks({ autoSelect: false })
        if (taskId) {
          await this.selectTask(taskId)
        }
        return res
      } catch (err) {
        this.errorMessage = formatApiError(err, '创建任务失败，请检查输入参数')
        throw err
      } finally {
        this.submittingTask = false
      }
    },

    async submitTaskReview(payload) {
      if (!this.activeTaskId) return
      this.submittingReview = true
      this.errorMessage = ''
      try {
        const res = await submitReview(this.activeTaskId, payload)
        if (this.activeTask) {
          this.activeTask = {
            ...this.activeTask,
            status: res.status || 'RUNNING',
          }
        }
        this.openStream(this.activeTaskId, this.lastEventId)
        this.scheduleRefresh()
        return res
      } catch (err) {
        this.errorMessage = formatApiError(err, '提交审核操作失败')
        throw err
      } finally {
        this.submittingReview = false
      }
    },

    openStream(taskId, afterId = 0) {
      this.closeStream()
      this.sseRetryCount = 0
      this.sseState = 'connecting'
      const es = createTaskEventSource(taskId, afterId)
      this.eventSource = es

      es.onopen = () => {
        if (this.activeTaskId !== taskId || this.eventSource !== es) return
        this.sseRetryCount = 0
        this.sseState = 'connected'
      }

      const handleEvent = (rawEvent) => {
        if (this.activeTaskId !== taskId || this.eventSource !== es) return
        let parsed = null
        try {
          parsed = JSON.parse(rawEvent.data)
        } catch {
          return
        }
        const evtId = Number(parsed.id || rawEvent.lastEventId || 0)
        const evtType = parsed.event_type || rawEvent.type || 'message'
        if (evtId > 0 && this.liveEvents.some((e) => e.id === evtId)) {
          return
        }
        if (evtId > this.lastEventId) {
          this.lastEventId = evtId
        }
        this.liveEvents.push({
          id: evtId || Date.now() + Math.random(),
          event_type: evtType,
          payload: parsed.payload || parsed,
          created_at: parsed.created_at || new Date().toISOString(),
        })

        if (evtType === 'node_started' && this.activeTask) {
          this.activeTask.current_node = parsed.payload?.node_name || this.activeTask.current_node
          this.activeTask.status = 'RUNNING'
        }

        if (evtType === 'waiting_review') {
          this.refreshActiveTask(taskId)
        } else if (evtType === 'task_completed' || evtType === 'task_failed') {
          this.refreshActiveTask(taskId)
          this.fetchTasks({ autoSelect: false })
          this.closeStream()
          this.sseState = 'closed'
        } else {
          this.scheduleRefresh()
        }
      }

      const eventNames = [
        'task_started',
        'node_started',
        'node_completed',
        'node_cached',
        'audit_failed',
        'audit_passed',
        'waiting_review',
        'review_resumed',
        'node_stale',
        'task_completed',
        'task_failed',
      ]
      for (const name of eventNames) {
        es.addEventListener(name, handleEvent)
      }
      es.onmessage = handleEvent

      es.onerror = async () => {
        if (this.activeTaskId !== taskId || this.eventSource !== es) return
        this.sseRetryCount += 1
        const retryCount = this.sseRetryCount
        const [detail] = await Promise.all([
          this.refreshActiveTask(taskId),
          this.fetchHealth(),
        ])
        if (this.activeTaskId !== taskId || this.eventSource !== es) return
        const currentStatus = detail?.status || this.activeTask?.status
        if (['COMPLETED', 'FAILED'].includes(currentStatus)) {
          this.fetchTasks({ autoSelect: false })
          this.closeStream()
          this.sseState = 'closed'
          return
        }
        if (this.health?.status === 'offline' || retryCount >= 2) {
          this.closeStream()
          this.sseState = 'error'
          return
        }
        this.sseState = 'connecting'
      }
    },

    async reconnectStream() {
      const taskId = this.activeTaskId
      if (!taskId) return
      const [detail] = await Promise.all([
        this.refreshActiveTask(taskId),
        this.fetchHealth(),
      ])
      if (this.activeTaskId !== taskId) return
      const status = detail?.status || this.activeTask?.status
      if (['PENDING', 'RUNNING', 'WAITING_REVIEW'].includes(status)) {
        this.openStream(taskId, this.lastEventId)
      } else if (status) {
        this.closeStream()
        this.sseState = 'closed'
      }
    },

    scheduleRefresh() {
      if (this.refreshTimer) return
      this.refreshTimer = setTimeout(async () => {
        this.refreshTimer = null
        await this.refreshActiveTask()
      }, 280)
    },

    closeStream() {
      if (this.refreshTimer) {
        clearTimeout(this.refreshTimer)
        this.refreshTimer = null
      }
      if (this.eventSource) {
        this.eventSource.close()
        this.eventSource = null
      }
      this.sseRetryCount = 0
      if (this.sseState !== 'closed') {
        this.sseState = 'idle'
      }
    },

    resetToComposer() {
      this.selectSeq += 1
      this.closeStream()
      this.activeTaskId = null
      this.activeTask = null
      this.liveEvents = []
      this.lastEventId = 0
      this.loadingDetail = false
      this.errorMessage = ''
    },
  },
})
