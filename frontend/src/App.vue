<script setup>
import { ref, onMounted, computed, watch } from 'vue'
import Replier from './Replier.vue'

const API_BASE = 'http://localhost:8080'

const folders = ref([])
const folderMap = ref({})
const selectedFolder = ref('INBOX')
const emails = ref([])
const selectedEmail = ref(null)
const aiEmail = ref(null)
const leftWidth = ref(70) // 默认 7:3
const isDragging = ref(false)
const loadingEmails = ref(false)
const fetchingEmails = ref(false)
const viewMode = ref('pretty')

// Replier 模块状态
const replierModule = ref('summary') // 'summary' | 'replacer' | 'sender'

// 计算是否有内容
const hasReplierContent = computed(() => {
  return !!aiEmail.value
})

// 监听内容变化，自动调整分栏比例
watch(hasReplierContent, (hasContent) => {
  if (hasContent) {
    leftWidth.value = 30 // 有内容时 3:7
  } else {
    leftWidth.value = 70 // 无内容时 7:3
  }
}, { immediate: true })

const fetchFolders = async () => {
  try {
    const response = await fetch(`${API_BASE}/folders`)
    const data = await response.json()
    folders.value = data.folders
    folderMap.value = data.folder_map
  } catch (error) {
    console.error('Failed to fetch folders:', error)
  }
}

const loadEmails = async (folder = 'INBOX') => {
  loadingEmails.value = true
  try {
    const response = await fetch(`${API_BASE}/emails?folder=${encodeURIComponent(folder)}`)
    const data = await response.json()
    emails.value = data.emails || []
  } catch (error) {
    console.error('Failed to load emails:', error)
    emails.value = []
  } finally {
    loadingEmails.value = false
  }
}

const fetchEmails = async (limit = 50) => {
  fetchingEmails.value = true
  try {
    const response = await fetch(`${API_BASE}/emails/fetch?limit=${limit}`, {
      method: 'POST'
    })
    await response.json()
    await loadEmails(selectedFolder.value)
  } catch (error) {
    console.error('Failed to fetch emails:', error)
  } finally {
    fetchingEmails.value = false
  }
}

const sendToReplier = () => {
  if (selectedEmail.value) {
    aiEmail.value = { ...selectedEmail.value }
  }
}

const clearReplier = () => {
  aiEmail.value = null
  leftWidth.value = 70
  replierModule.value = 'summary'
}

const startDrag = (e) => {
  isDragging.value = true
  document.addEventListener('mousemove', drag)
  document.addEventListener('mouseup', stopDrag)
}

const drag = (e) => {
  if (!isDragging.value) return
  const containerWidth = document.querySelector('.main-content').offsetWidth
  const newWidth = (e.clientX / containerWidth) * 100
  if (newWidth > 20 && newWidth < 80) {
    leftWidth.value = newWidth
  }
}

const stopDrag = () => {
  isDragging.value = false
  document.removeEventListener('mousemove', drag)
  document.removeEventListener('mouseup', stopDrag)
}

const selectFolder = (folder) => {
  selectedFolder.value = folder
  selectedEmail.value = null
  loadEmails(folder)
}

const displayContent = computed(() => {
  if (!selectedEmail.value) return ''
  if (viewMode.value === 'raw') {
    return selectedEmail.value.body_raw || selectedEmail.value.body_plain || ''
  } else {
    return selectedEmail.value.body_html || selectedEmail.value.body_plain || ''
  }
})

onMounted(() => {
  fetchFolders()
  loadEmails(selectedFolder.value)
})
</script>

<template>
  <div class="app">
    <header class="header">
      <h1>AI 智能邮件回复系统</h1>
    </header>
    <div class="container">
      <div class="sidebar">
        <div class="sidebar-header">文件夹</div>
        <ul class="folder-list">
          <li
            v-for="folder in folders"
            :key="folder"
            :class="{ active: selectedFolder === folder }"
            @click="selectFolder(folder)"
          >
            {{ folder }}
          </li>
        </ul>
      </div>
      <div class="main-content">
        <div class="left-panel" :style="{ width: `${leftWidth}%` }">
          <div class="panel-header">
            <h2>Email List - {{ selectedFolder }}</h2>
            <div class="header-actions">
              <button class="btn" @click="fetchEmails()" :disabled="fetchingEmails">
                {{ fetchingEmails ? 'Fetching...' : 'Fetch' }}
              </button>
              <button class="btn btn-secondary" @click="loadEmails(selectedFolder)" :disabled="loadingEmails">
                Refresh
              </button>
            </div>
          </div>
          <div v-if="!selectedEmail" class="email-list">
            <div
              v-for="email in emails"
              :key="email.id"
              class="email-item"
              @click="selectedEmail = email"
            >
              <div class="email-subject">{{ email.subject }}</div>
              <div class="email-meta">
                <span class="email-from">{{ email.from }}</span>
                <span class="email-date">{{ email.date }}</span>
              </div>
            </div>
          </div>
          <div v-if="selectedEmail" class="email-detail">
            <div class="email-detail-header">
              <h3>{{ selectedEmail.subject }}</h3>
              <div class="detail-actions">
                <div class="view-toggle">
                  <button
                    :class="['toggle-btn', { active: viewMode === 'pretty' }]"
                    @click="viewMode = 'pretty'"
                  >
                    Pretty
                  </button>
                  <button
                    :class="['toggle-btn', { active: viewMode === 'raw' }]"
                    @click="viewMode = 'raw'"
                  >
                    Raw
                  </button>
                </div>
                <button class="btn btn-secondary" @click="sendToReplier">Send to Replier</button>
                <button class="btn btn-secondary" @click="selectedEmail = null">Back</button>
              </div>
            </div>
            <div class="email-info">
              <p><span>发件人：</span>{{ selectedEmail.from }}</p>
              <p><span>收件人：</span>{{ selectedEmail.to }}</p>
              <p><span>日期：</span>{{ selectedEmail.date }}</p>
            </div>
            <div v-if="viewMode === 'pretty'" class="email-body" v-html="displayContent"></div>
            <pre v-else class="email-body-raw">{{ displayContent }}</pre>
          </div>
        </div>
        <div class="divider" @mousedown="startDrag"></div>
        <div class="right-panel" :style="{ width: `${100 - leftWidth}%` }">
          <div class="panel-header">
            <h2>邮件回复</h2>
            <div class="header-actions">
              <!-- Replier 模块切换按钮 - 像 Pretty/Raw 那样 -->
              <div class="view-toggle" v-if="hasReplierContent">
                <button
                  :class="['toggle-btn', { active: replierModule === 'summary' }]"
                  @click="replierModule = 'summary'"
                >
                  Summary
                </button>
                <button
                  :class="['toggle-btn', { active: replierModule === 'replacer' }]"
                  @click="replierModule = 'replacer'"
                >
                  Replacer
                </button>
                <button
                  :class="['toggle-btn', { active: replierModule === 'sender' }]"
                  @click="replierModule = 'sender'"
                >
                  Sender
                </button>
              </div>
              <button class="btn btn-secondary" @click="clearReplier" v-if="hasReplierContent">
                Back to Receiver
              </button>
            </div>
          </div>
          <Replier 
            :raw-email="aiEmail" 
            :initial-module="replierModule"
            @update:initial-module="replierModule = $event"
            @clear="clearReplier"
          />
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

.app {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
  overflow: hidden;
}

.header {
  background: #ffffff;
  border-bottom: 1px solid #e5e7eb;
  padding: 12px 24px;
  flex-shrink: 0;
}

.header h1 {
  font-size: 18px;
  font-weight: 600;
  color: #1f2937;
}

.container {
  display: flex;
  flex: 1;
  overflow: hidden;
}

.sidebar {
  width: 160px;
  background: #f9fafb;
  border-right: 1px solid #e5e7eb;
  display: flex;
  flex-direction: column;
  flex-shrink: 0;
}

.sidebar-header {
  padding: 12px 16px;
  border-bottom: 1px solid #e5e7eb;
  font-size: 13px;
  font-weight: 600;
  color: #374151;
}

.folder-list {
  list-style: none;
  flex: 1;
  overflow-y: auto;
}

.folder-list li {
  padding: 10px 16px;
  font-size: 14px;
  color: #374151;
  cursor: pointer;
  border-left: 3px solid transparent;
}

.folder-list li:hover {
  background: #f3f4f6;
}

.folder-list li.active {
  background: #ffffff;
  border-left-color: #3b82f6;
  color: #1f2937;
  font-weight: 500;
}

.main-content {
  flex: 1;
  display: flex;
  overflow: hidden;
  min-width: 0;
}

.left-panel,
.right-panel {
  height: 100%;
  overflow: hidden;
  padding: 16px;
  display: flex;
  flex-direction: column;
  min-width: 0;
  transition: width 0.4s ease-in-out; /* 平滑动画 */
}

.left-panel {
  background: #ffffff;
}

/* 邮件列表容器 - 支持滑动 */
.email-list {
  flex: 1;
  overflow-y: auto;
}

.email-detail {
  flex: 1;
  display: flex;
  flex-direction: column;
  overflow: hidden;
}

.right-panel {
  background: #ffffff;
  border-left: 1px solid #e5e7eb;
}

.panel-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 16px;
  padding-bottom: 12px;
  border-bottom: 1px solid #e5e7eb;
  flex-shrink: 0;
}

.panel-header h2 {
  font-size: 15px;
  font-weight: 600;
  color: #1f2937;
}

.header-actions {
  display: flex;
  gap: 8px;
  align-items: center;
}

.btn {
  padding: 8px 16px;
  border: 1px solid #3b82f6;
  background: #3b82f6;
  color: white;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  border-radius: 6px;
  white-space: nowrap;
}

.btn:hover:not(:disabled) {
  background: #2563eb;
  border-color: #2563eb;
}

.btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.btn-secondary {
  background: #ffffff;
  color: #374151;
  border: 1px solid #d1d5db;
}

.btn-secondary:hover:not(:disabled) {
  background: #f9fafb;
  border-color: #9ca3af;
}

.view-toggle {
  display: flex;
  border: 1px solid #d1d5db;
  border-radius: 6px;
  overflow: hidden;
}

.toggle-btn {
  padding: 7px 12px;
  border: none;
  background: #ffffff;
  color: #374151;
  font-size: 12px;
  cursor: pointer;
  border-right: 1px solid #d1d5db;
}

.toggle-btn:last-child {
  border-right: none;
}

.toggle-btn.active {
  background: #3b82f6;
  color: white;
}

.toggle-btn:hover:not(.active) {
  background: #f3f4f6;
}

.email-item {
  border: 1px solid #e5e7eb;
  padding: 12px;
  margin-bottom: 8px;
  cursor: pointer;
  background: #ffffff;
}

.email-item:hover {
  border-color: #9ca3af;
}

.email-subject {
  font-size: 14px;
  font-weight: 500;
  color: #1f2937;
  margin-bottom: 4px;
}

.email-meta {
  display: flex;
  justify-content: space-between;
  font-size: 12px;
  color: #6b7280;
}

.email-detail-header {
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  margin-bottom: 16px;
  padding-bottom: 12px;
  border-bottom: 1px solid #e5e7eb;
  flex-shrink: 0;
}

.email-detail-header h3 {
  font-size: 16px;
  font-weight: 600;
  color: #1f2937;
  flex: 1;
  margin-right: 16px;
}

.detail-actions {
  display: flex;
  gap: 8px;
  align-items: center;
  flex-shrink: 0;
}

.email-info {
  margin-bottom: 16px;
  flex-shrink: 0;
}

.email-info p {
  margin-bottom: 6px;
  font-size: 13px;
  color: #374151;
}

.email-info span {
  color: #6b7280;
}

.email-body {
  flex: 1;
  overflow-y: auto;
  white-space: pre-wrap;
  line-height: 1.7;
  color: #1f2937;
  font-size: 14px;
  border: 1px solid #e5e7eb;
  padding: 12px;
}

.email-body-raw {
  flex: 1;
  overflow-y: auto;
  white-space: pre;
  line-height: 1.7;
  color: #1f2937;
  font-size: 12px;
  font-family: 'Consolas', 'Monaco', monospace;
  border: 1px solid #e5e7eb;
  padding: 12px;
  background: #f9fafb;
}

.divider {
  width: 4px;
  background: #e5e7eb;
  cursor: col-resize;
  flex-shrink: 0;
}

.divider:hover {
  background: #9ca3af;
}
</style>
