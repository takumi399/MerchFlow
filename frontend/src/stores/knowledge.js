import { defineStore } from 'pinia'
import {
  createKnowledge,
  deleteKnowledge,
  formatApiError,
  listKnowledge,
  searchKnowledge,
} from '../api/client'

export const useKnowledgeStore = defineStore('knowledge', {
  state: () => ({
    docs: [],
    categoryFilter: '',
    loadingDocs: false,
    fetchSeq: 0,
    creatingDoc: false,
    searchResults: [],
    searching: false,
    errorMessage: '',
  }),

  actions: {
    async fetchDocs(category = this.categoryFilter) {
      const seq = ++this.fetchSeq
      this.loadingDocs = true
      this.errorMessage = ''
      try {
        const res = await listKnowledge(category || undefined)
        if (seq !== this.fetchSeq) return
        this.docs = Array.isArray(res) ? res : res.items || []
      } catch (err) {
        if (seq !== this.fetchSeq) return
        this.errorMessage = formatApiError(err, '加载知识库文档失败')
      } finally {
        if (seq === this.fetchSeq) {
          this.loadingDocs = false
        }
      }
    },

    async setCategoryFilter(category) {
      this.categoryFilter = category
      await this.fetchDocs(category)
    },

    async addDoc(payload) {
      this.creatingDoc = true
      this.errorMessage = ''
      try {
        const created = await createKnowledge(payload)
        await this.fetchDocs()
        return created
      } catch (err) {
        this.errorMessage = formatApiError(err, '新增知识文档失败')
        throw err
      } finally {
        this.creatingDoc = false
      }
    },

    async removeDoc(docId) {
      this.errorMessage = ''
      try {
        await deleteKnowledge(docId)
        this.docs = this.docs.filter((d) => d.id !== docId)
      } catch (err) {
        this.errorMessage = formatApiError(err, '删除知识文档失败')
        throw err
      }
    },

    async runSearch(payload) {
      this.searching = true
      this.errorMessage = ''
      try {
        const res = await searchKnowledge(payload)
        this.searchResults = Array.isArray(res) ? res : res.matches || res.results || []
        return this.searchResults
      } catch (err) {
        this.errorMessage = formatApiError(err, '知识检索测试失败')
        throw err
      } finally {
        this.searching = false
      }
    },
  },
})
