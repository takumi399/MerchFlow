import axios from 'axios'

export const apiClient = axios.create({
  baseURL: '/api/v1',
  timeout: 30000,
})

export const PLATFORM_OPTIONS = [
  { key: 'xiaohongshu', label: '小红书', desc: '种草笔记 · 标签与情绪共鸣' },
  { key: 'taobao', label: '淘宝详情', desc: '卖点结构化 · 转化导向' },
  { key: 'wechat', label: '公众号', desc: '深度图文 · 品牌故事与信任' },
]

export const PLATFORM_LABEL_MAP = {
  xiaohongshu: '小红书',
  taobao: '淘宝详情',
  wechat: '公众号',
}

export const KNOWLEDGE_CATEGORY_MAP = {
  brand_guideline: '品牌规范',
  forbidden_rule: '违禁词规则',
  high_conv_example: '高转化案例',
}

export const VIRAL_STYLE_OPTIONS = [
  { key: 'balanced', label: '均衡种草', desc: '痛点+参数+温和推荐' },
  { key: 'contrast_hook', label: '痛点反差爆款', desc: '强共鸣钩子+快节奏' },
  { key: 'authentic_review', label: '真实测评', desc: '周期实测+客观优缺点' },
  { key: 'emotional_story', label: '情绪故事', desc: '生活瞬间+松弛感共鸣' },
  { key: 'minimal_luxury', label: '极简高奢', desc: '短句留白+材质美学' },
]

export const VIRAL_STYLE_LABEL_MAP = {
  balanced: '均衡种草',
  contrast_hook: '痛点反差爆款',
  authentic_review: '真实测评',
  emotional_story: '情绪故事',
  minimal_luxury: '极简高奢',
}

export async function getHealth() {
  const { data } = await apiClient.get('/health')
  return data
}

export async function getSamples() {
  const { data } = await apiClient.get('/samples')
  return data
}

export async function createTask(payload) {
  const { data } = await apiClient.post('/tasks', payload)
  return data
}

export async function listTasks() {
  const { data } = await apiClient.get('/tasks')
  return data
}

export async function getTaskDetail(taskId) {
  const { data } = await apiClient.get(`/tasks/${taskId}`)
  return data
}

export async function getTaskEvents(taskId, afterId = 0) {
  const { data } = await apiClient.get(`/tasks/${taskId}/events`, {
    params: { after_id: afterId },
  })
  return data
}

export async function uploadProductImages(files) {
  const formData = new FormData()
  for (const f of files) {
    formData.append('files', f)
  }
  const { data } = await apiClient.post('/uploads/images', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
  })
  return data
}

export async function submitReview(taskId, payload) {
  const { data } = await apiClient.post(`/tasks/${taskId}/review`, payload)
  return data
}

export function getExportUrl(taskId, format = 'xlsx') {
  return `/api/v1/tasks/${taskId}/export?format=${encodeURIComponent(format)}`
}

export async function listKnowledge(category) {
  const params = category ? { category } : {}
  const { data } = await apiClient.get('/knowledge', { params })
  return data
}

export async function createKnowledge(payload) {
  const { data } = await apiClient.post('/knowledge', payload)
  return data
}

export async function deleteKnowledge(docId) {
  const { data } = await apiClient.delete(`/knowledge/${docId}`)
  return data
}

export async function searchKnowledge(payload) {
  const { data } = await apiClient.post('/knowledge/search', payload)
  return data
}

export async function getMetricsSummary() {
  const { data } = await apiClient.get('/metrics/summary')
  return data
}

export async function getLLMSettings() {
  const { data } = await apiClient.get('/settings/llm')
  return data
}

export async function updateLLMSettings(payload) {
  const { data } = await apiClient.put('/settings/llm', payload)
  return data
}

export async function resetLLMSettings() {
  const { data } = await apiClient.post('/settings/llm/reset')
  return data
}

export async function testLLMConnection(payload) {
  const { data } = await apiClient.post('/settings/llm/test', payload)
  return data
}

export async function fetchAvailableModels(payload) {
  const { data } = await apiClient.post('/settings/llm/models', payload)
  return data
}

export function createTaskEventSource(taskId, afterId = 0) {
  const query = afterId > 0 ? `?after_id=${afterId}` : ''
  return new EventSource(`/api/v1/tasks/${taskId}/stream${query}`)
}

export function formatApiError(err, fallback = '操作失败') {
  const detail = err?.response?.data?.detail
  if (typeof detail === 'string' && detail.trim()) {
    return detail.trim()
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const parts = detail
      .map((d) => {
        if (typeof d === 'string') return d.trim()
        if (d && typeof d === 'object') {
          const rawMsg = d.msg || d.message || ''
          const cleanMsg = String(rawMsg).replace(/^Value error,\s*/i, '').trim()
          const locParts = Array.isArray(d.loc)
            ? d.loc.filter((seg) => seg !== 'body' && seg !== 'query' && seg !== 'path')
            : []
          const loc = locParts.join('.')
          if (cleanMsg && loc && !cleanMsg.includes(loc)) {
            return `${loc}: ${cleanMsg}`
          }
          if (cleanMsg) return cleanMsg
          try {
            return JSON.stringify(d)
          } catch {
            return ''
          }
        }
        return String(d || '').trim()
      })
      .filter(Boolean)
    if (parts.length > 0) return parts.join('；')
  }
  if (detail && typeof detail === 'object') {
    const msg = detail.msg || detail.message
    if (typeof msg === 'string' && msg.trim()) return msg.trim()
  }
  if (typeof err?.response?.data?.message === 'string' && err.response.data.message.trim()) {
    return err.response.data.message.trim()
  }
  if (typeof err?.message === 'string' && err.message.trim() && !err.response) {
    return err.message.trim()
  }
  return fallback
}
