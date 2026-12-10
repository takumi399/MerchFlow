import { defineStore } from 'pinia'
import { formatApiError, getMetricsSummary } from '../api/client'

export const useMetricsStore = defineStore('metrics', {
  state: () => ({
    summary: null,
    loading: false,
    errorMessage: '',
  }),

  actions: {
    async fetchSummary() {
      this.loading = true
      this.errorMessage = ''
      try {
        this.summary = await getMetricsSummary()
      } catch (err) {
        this.errorMessage = formatApiError(err, '加载全局指标失败')
      } finally {
        this.loading = false
      }
    },
  },
})
