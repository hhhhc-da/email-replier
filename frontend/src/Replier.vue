<script setup>
import { ref, computed, watch, onMounted, onUnmounted, nextTick } from 'vue'
import { summarizeAndPolish, generateReply, sendEmail } from './api.js'

// 完整的全局状态
const state = ref({
  summary: {
    summaryText: '',
    promptText: ''
  },
  mailBody: ''
})

// 组件的输入：原始邮件
const props = defineProps({
  rawEmail: {
    type: Object,
    default: null
  },
  initialModule: {
    type: String,
    default: 'summary'
  }
})

// 事件定义
const emit = defineEmits(['clear', 'update:initialModule'])

// 当前激活的模块：'summary' | 'replacer' | 'sender'
const activeModule = computed({
  get: () => props.initialModule,
  set: (value) => emit('update:initial-module', value)
})

// ==================== Summary 模块状态 ====================
const summaryRawInput = ref('')
const summaryResult = ref('')
const summaryPrompt = ref('')
const autoGeneratePrompt = ref(true)
const summaryLoading = ref(false)
const summaryReady = ref(false)
const llmHint = ref('') // 大模型提示词
const summaryError = ref('')
const polishedSkill = ref('') // 润色后的 skill 提示词，存入内存

// ==================== Replacer 模块状态 ====================
const templates = [
  { id: 'customer', name: '客户咨询回复', content: '您好：\n\n非常感谢您的咨询。\n\n{{prompt}}\n\n{{summary}}\n\n此致\n敬礼' },
  { id: 'complaint', name: '投诉处理', content: '您好：\n\n非常抱歉给您带来了不好的体验。\n\n我们已收到您的反馈：\n{{summary}}\n\n我们会：\n{{prompt}}\n\n感谢您的理解与支持！' },
  { id: 'thankyou', name: '感谢信', content: '您好：\n\n非常感谢您的来信！\n\n{{prompt}}\n\n{{summary}}\n\n再次感谢！' }
]
const selectedTemplate = ref('customer')
const mailDraft = ref('')
const replacerPrompt = ref('') // Replacer 的 AI 提示词（需要合并的新提示词）
const replacerLoading = ref(false)
const replacerError = ref('')

// ==================== Sender 模块状态 ====================
const recipient = ref('')
const subject = ref('')
const senderViewMode = ref('pretty') // 'pretty' | 'raw'
const isFullscreen = ref(false)
const isFallbackFullscreen = ref(false)
const senderSending = ref(false)
const previewContainer = ref(null)

// ==================== 清空功能 ====================
const clearReplier = () => {
  summaryRawInput.value = ''
  summaryResult.value = ''
  summaryPrompt.value = ''
  polishedSkill.value = ''
  summaryError.value = ''
  llmHint.value = ''
  summaryReady.value = false
  mailDraft.value = ''
  replacerPrompt.value = ''
  replacerError.value = ''
  recipient.value = ''
  subject.value = ''
  state.value.summary.summaryText = ''
  state.value.summary.promptText = ''
  state.value.mailBody = ''
  activeModule.value = 'summary'
  emit('clear')
}

// ==================== Summary 模块逻辑 ====================
const doSummary = async () => {
  if (!summaryRawInput.value.trim()) return

  summaryLoading.value = true
  summaryReady.value = false
  summaryError.value = ''

  try {
    const data = await summarizeAndPolish(summaryRawInput.value, llmHint.value)

    summaryResult.value = data.summary || '总结生成失败'

    // 润色后的 skill 提示词：存入内存 + 显示
    polishedSkill.value = data.polished_skill || data.summary || ''
    summaryPrompt.value = polishedSkill.value

    // 更新全局状态
    state.value.summary.summaryText = summaryResult.value
    state.value.summary.promptText = polishedSkill.value

    summaryReady.value = true
  } catch (error) {
    summaryError.value = 'AI 处理失败: ' + error.message
    summaryReady.value = false
  } finally {
    summaryLoading.value = false
  }
}

const passToReplacer = () => {
  if (!summaryReady.value) return
  activeModule.value = 'replacer'
  nextTick(() => {
    fillTemplate()
  })
}

// 当 rawEmail prop 变化时，自动填充到 Summary
watch(() => props.rawEmail, (newEmail) => {
  if (newEmail) {
    summaryRawInput.value = newEmail.body_plain || newEmail.body_html || ''
    subject.value = `Re: ${newEmail.subject}`
    // 提取收件人
    const fromMatch = newEmail.from?.match(/<([^>]+)>/) || newEmail.from?.match(/([a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,})/)
    recipient.value = fromMatch ? fromMatch[1] : newEmail.from || ''
  }
}, { immediate: true })

// ==================== Replacer 模块逻辑 ====================
const fillTemplate = () => {
  const template = templates.find(t => t.id === selectedTemplate.value)
  if (!template) return
  
  let content = template.content
  
  // 替换占位符
  const summary = state.value.summary.summaryText || ''
  const prompt = state.value.summary.promptText || ''
  
  content = content.replace(/\{\{summary\}\}/g, summary)
  content = content.replace(/\{\{prompt\}\}/g, prompt)
  
  mailDraft.value = content
  updateMailBody()
}

// AI 生成回复：模板 + skill 提示词 + 新提示词 → Deepseek → 草稿
const generateReplacerContent = async () => {
  if (!replacerPrompt.value.trim()) return

  replacerLoading.value = true
  replacerError.value = ''

  // 获取当前模板内容（已填充占位符）
  const template = templates.find(t => t.id === selectedTemplate.value)
  if (!template) {
    replacerError.value = '请先选择模板'
    replacerLoading.value = false
    return
  }

  // 先填充模板
  let filledTemplate = template.content
  const summary = state.value.summary.summaryText || ''
  const prompt = state.value.summary.promptText || ''
  filledTemplate = filledTemplate.replace(/\{\{summary\}\}/g, summary)
  filledTemplate = filledTemplate.replace(/\{\{prompt\}\}/g, prompt)

  try {
    const data = await generateReply(
      filledTemplate,
      state.value.summary.promptText || polishedSkill.value || '',
      replacerPrompt.value
    )

    // AI 返回的完整邮件直接覆盖草稿
    mailDraft.value = data.reply_content || ''
    updateMailBody()
  } catch (error) {
    replacerError.value = 'AI 生成失败: ' + error.message
  } finally {
    replacerLoading.value = false
  }
}

// 当模板变化时自动填充
watch(selectedTemplate, fillTemplate)

const updateMailBody = () => {
  state.value.mailBody = mailDraft.value
}

// 准备回复：跳转到 Sender 模块
const prepareReply = () => {
  if (!mailDraft.value.trim()) return
  updateMailBody()
  activeModule.value = 'sender'
}

// ==================== Sender 模块逻辑 ====================
const doSend = async () => {
  if (!recipient.value.trim()) {
    alert('请填写收件人')
    return
  }
  if (!subject.value.trim()) {
    alert('请填写主题')
    return
  }
  if (!state.value.mailBody.trim()) {
    alert('邮件正文为空')
    return
  }

  senderSending.value = true
  try {
    await sendEmail(recipient.value, subject.value, state.value.mailBody)
    alert('邮件发送成功！')
  } catch (error) {
    alert('发送失败: ' + error.message)
  } finally {
    senderSending.value = false
  }
}

// ==================== 全屏逻辑 ====================
const toggleFullscreen = async () => {
  const element = previewContainer.value
  if (!element) return
  
  if (document.fullscreenElement) {
    await document.exitFullscreen()
    isFullscreen.value = false
    return
  }
  
  // 尝试使用 Fullscreen API
  if (element.requestFullscreen) {
    await element.requestFullscreen()
  } else if (element.webkitRequestFullscreen) {
    await element.webkitRequestFullscreen()
  } else if (element.mozRequestFullScreen) {
    await element.mozRequestFullScreen()
  } else if (element.msRequestFullscreen) {
    await element.msRequestFullscreen()
  } else {
    // 降级方案
    isFallbackFullscreen.value = true
  }
}

const exitFallbackFullscreen = () => {
  isFallbackFullscreen.value = false
}

const handleFullscreenChange = () => {
  isFullscreen.value = !!document.fullscreenElement
}

onMounted(() => {
  document.addEventListener('fullscreenchange', handleFullscreenChange)
  document.addEventListener('webkitfullscreenchange', handleFullscreenChange)
})

onUnmounted(() => {
  document.removeEventListener('fullscreenchange', handleFullscreenChange)
  document.removeEventListener('webkitfullscreenchange', handleFullscreenChange)
})

// ESC 键关闭全屏
const handleEscKey = (e) => {
  if (e.key === 'Escape' && isFallbackFullscreen.value) {
    exitFallbackFullscreen()
  }
}

onMounted(() => {
  document.addEventListener('keydown', handleEscKey)
})

onUnmounted(() => {
  document.removeEventListener('keydown', handleEscKey)
})
</script>

<template>
  <div class="replier-container">
    <!-- 模块卡片，支持内部滚动 -->
    <div class="replier-content">
      <!-- Summary 模块 -->
      <div v-if="activeModule === 'summary'" class="module-card">
        <div class="module-card-header">
          <h3 class="module-title">内容总结器</h3>
        </div>
        
        <!-- 水平布局：左边是输入，右边是提示词 -->
        <div class="summary-input-row">
          <div class="input-col">
            <label class="field-label">原始邮件内容</label>
            <textarea
              v-model="summaryRawInput"
              class="text-input"
              rows="6"
              placeholder="请粘贴原始邮件内容或对话记录..."
            ></textarea>
          </div>
          <div class="input-col">
            <label class="field-label">AI 提示词</label>
            <textarea
              v-model="llmHint"
              class="text-input"
              rows="6"
              placeholder="例如：请用中文回复，语气要友好..."
            ></textarea>
          </div>
        </div>
        
        <div class="checkbox-row">
          <label>
            <input type="checkbox" v-model="autoGeneratePrompt">
            基于总结自动生成提示词
          </label>
        </div>
        
        <button
          class="btn btn-primary"
          @click="doSummary"
          :disabled="summaryLoading || !summaryRawInput.trim()"
        >
          {{ summaryLoading ? 'AI 处理中...' : '智能总结并生成提示词' }}
        </button>

        <div v-if="summaryError" class="error-message">{{ summaryError }}</div>
        
        <!-- 横向排布的结果区域 -->
        <div class="results-row">
          <div class="result-col">
            <div class="section-label">总结结果</div>
            <textarea v-model="summaryResult" class="text-input textarea-readonly" rows="5" readonly></textarea>
          </div>
          <div class="result-col">
            <div class="section-label">生成的提示词</div>
            <textarea v-model="summaryPrompt" class="text-input textarea-readonly" rows="5" readonly></textarea>
          </div>
        </div>
        
        <button
          class="btn btn-secondary"
          @click="passToReplacer"
          :disabled="!summaryReady"
        >
          将数据传入 Replacer
        </button>
      </div>
      
      <!-- Replacer 模块 -->
      <div v-if="activeModule === 'replacer'" class="module-card">
        <div class="module-card-header">
          <h3 class="module-title">模板填充器</h3>
        </div>
        
        <!-- 横向布局：左侧是控制面板，右侧是邮件编辑框 -->
        <div class="replacer-layout">
          <div class="replacer-left">
            <label class="field-label">模板</label>
            <select v-model="selectedTemplate" class="select-input">
              <option v-for="t in templates" :key="t.id" :value="t.id">
                {{ t.name }}
              </option>
            </select>
            
            <label class="field-label">合并新提示词（将与 Skill 提示词合并生成回复）</label>
            <div class="prompt-row">
              <textarea
                v-model="replacerPrompt"
                class="text-input"
                rows="3"
                placeholder="输入提示词，让 AI 生成补充内容..."
              ></textarea>
            </div>
            
            <div class="button-group">
              <button class="btn btn-primary" @click="generateReplacerContent" :disabled="replacerLoading || !replacerPrompt.trim()">
                {{ replacerLoading ? 'AI 生成中...' : '生成' }}
              </button>
              <button class="btn btn-secondary" @click="prepareReply" :disabled="!mailDraft.trim()">
                准备回复
              </button>
            </div>

            <div v-if="replacerError" class="error-message">{{ replacerError }}</div>
          </div>
          
          <div class="replacer-right">
            <label class="field-label">邮件草稿</label>
            <textarea
              v-model="mailDraft"
              class="text-input textarea-editable"
              rows="12"
              placeholder="邮件内容将在此显示..."
              @input="updateMailBody"
            ></textarea>
          </div>
        </div>
      </div>
      
      <!-- Sender 模块 -->
      <div v-if="activeModule === 'sender'" class="module-card">
        <div class="module-card-header">
          <h3 class="module-title">邮件发送器</h3>
        </div>
        
        <div class="sender-layout">
          <div class="sender-left">
            <div class="field-group">
              <label class="field-label">收件人</label>
              <input
                v-model="recipient"
                type="email"
                class="text-input"
                placeholder="example@company.com"
              >
            </div>
            
            <div class="field-group">
              <label class="field-label">主题</label>
              <input
                v-model="subject"
                type="text"
                class="text-input"
                placeholder="邮件主题"
              >
            </div>
            
            <button class="btn btn-send" @click="doSend" :disabled="senderSending">
              {{ senderSending ? '发送中...' : '发送' }}
            </button>
          </div>
          
          <div class="sender-right">
            <div class="preview-header">
              <span class="section-label">邮件正文</span>
              <div class="view-toggle">
                <button
                  :class="['toggle-btn', { active: senderViewMode === 'pretty' }]"
                  @click="senderViewMode = 'pretty'"
                >
                  Pretty
                </button>
                <button
                  :class="['toggle-btn', { active: senderViewMode === 'raw' }]"
                  @click="senderViewMode = 'raw'"
                >
                  Raw
                </button>
                <button class="fullscreen-btn" @click="toggleFullscreen" title="全屏预览">
                  ⛶
                </button>
              </div>
            </div>
            
            <div ref="previewContainer" class="preview-container">
              <div v-if="senderViewMode === 'pretty'" class="preview-pretty">
                <pre class="preview-pre">{{ state.mailBody || '暂无邮件内容' }}</pre>
              </div>
              <pre v-else class="preview-raw">{{ state.mailBody || '暂无邮件内容' }}</pre>
            </div>
          </div>
        </div>
      </div>
    </div>
    
    <!-- 降级方案全屏遮罩 -->
    <div v-if="isFallbackFullscreen" class="fallback-overlay" @click="exitFallbackFullscreen">
      <div class="fallback-content" @click.stop>
        <button class="fallback-close" @click="exitFallbackFullscreen">✕</button>
        <div v-if="senderViewMode === 'pretty'" class="preview-pretty-full">
          <pre class="preview-pre">{{ state.mailBody || '暂无邮件内容' }}</pre>
        </div>
        <pre v-else class="preview-raw-full">{{ state.mailBody || '暂无邮件内容' }}</pre>
      </div>
    </div>
  </div>
</template>

<style scoped>
.replier-container {
  display: flex;
  flex-direction: column;
  gap: 12px;
  height: 100%;
  overflow: hidden;
  flex: 1;
}

.replier-content {
  flex: 1;
  width: 100%;
  overflow-y: auto;
  padding-right: 4px;
  display: flex;
  flex-direction: column;
}

/* 模块卡片 */
.module-card {
  background: #ffffff;
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  padding: 14px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.04);
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.module-card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
}

.module-title {
  font-size: 14px;
  font-weight: 600;
  color: #1f2937;
  margin: 0;
}

/* Summary 输入行 - 水平布局 */
.summary-input-row {
  display: flex;
  gap: 12px;
  margin-bottom: 10px;
  flex-shrink: 0;
}

.input-col {
  flex: 1;
  display: flex;
  flex-direction: column;
}

.input-col .text-input {
  flex: 1;
  min-height: 100px;
}

.field-label {
  font-size: 12px;
  font-weight: 600;
  color: #374151;
  margin-bottom: 6px;
  flex-shrink: 0;
}

.checkbox-row {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 10px;
  font-size: 13px;
  color: #4b5563;
  flex-shrink: 0;
}

.results-row {
  display: flex;
  gap: 12px;
  margin: 10px 0;
  flex: 1;
  min-height: 0;
}

.result-col {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.result-col .text-input {
  flex: 1;
  min-height: 80px;
}

/* Replacer 横向布局 */
.replacer-layout {
  display: flex;
  gap: 14px;
  flex: 1;
  min-height: 0;
}

.replacer-left {
  flex: 0 0 240px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  flex-shrink: 0;
}

.replacer-right {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.textarea-editable {
  resize: vertical;
  min-height: 200px;
  flex: 1;
}

/* 按钮组 */
.button-group {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.button-group .btn {
  margin-top: 0;
}

/* Replacer 提示词行 */
.prompt-row {
  display: flex;
  gap: 8px;
  align-items: flex-start;
}

.prompt-row .text-input {
  flex: 1;
  margin-bottom: 0;
}

/* 结果区域 - 横向排布 */
.results-row {
  display: flex;
  gap: 12px;
  margin: 10px 0;
}

.result-col {
  flex: 1;
}

/* Sender 模块布局 */
.sender-layout {
  display: flex;
  gap: 14px;
  flex: 1;
  min-height: 0;
}

.sender-left {
  flex: 0 0 280px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  flex-shrink: 0;
}

.sender-right {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.preview-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 8px;
  flex-shrink: 0;
}

/* 视图切换按钮 */
.view-toggle {
  display: flex;
  border: 1px solid #d1d5db;
  border-radius: 6px;
  overflow: hidden;
  gap: 0;
}

/* 预览容器 */
.preview-container {
  flex: 1;
  border: 1px solid #e5e7eb;
  border-radius: 6px;
  overflow-y: auto;
  min-height: 0;
}

.preview-pretty,
.preview-raw {
  flex: 1;
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.preview-pretty .preview-pre,
.preview-raw .preview-pre {
  flex: 1;
  min-height: 0;
}

.toggle-btn {
  padding: 6px 12px;
  border: none;
  background: #ffffff;
  color: #374151;
  font-size: 12px;
  cursor: pointer;
  border-right: 1px solid #d1d5db;
  transition: all 0.15s;
}

.toggle-btn:last-of-type {
  border-right: none;
}

.toggle-btn.active {
  background: #3b82f6;
  color: white;
}

.toggle-btn:hover:not(.active) {
  background: #f3f4f6;
}

/* 全屏按钮 */
.fullscreen-btn {
  background: rgba(0, 0, 0, 0.6);
  color: white;
  border: none;
  border-radius: 6px;
  padding: 6px 10px;
  font-size: 14px;
  cursor: pointer;
  margin-left: 8px;
  transition: all 0.2s;
}

.fullscreen-btn:hover {
  background: rgba(0, 0, 0, 0.8);
}

/* 预览容器 */
.preview-container {
  flex: 1;
  border: 1px solid #e5e7eb;
  border-radius: 6px;
  overflow-y: auto;
  min-height: 300px;
}

.preview-pretty {
  padding: 14px;
  background: #ffffff;
}

.preview-raw {
  padding: 14px;
  background: #f9fafb;
  white-space: pre;
  font-family: 'Consolas', 'Monaco', monospace;
  font-size: 13px;
  color: #4b5563;
}

/* 输入组件 */
.text-input {
  width: 100%;
  padding: 8px 10px;
  border: 1px solid #d1d5db;
  border-radius: 6px;
  font-size: 13px;
  font-family: inherit;
  resize: vertical;
  margin-bottom: 10px;
}

.text-input:focus {
  outline: none;
  border-color: #3b82f6;
  box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.1);
}

.textarea-readonly {
  background: #f9fafb;
  color: #4b5563;
}

.select-input {
  width: 100%;
  padding: 8px 10px;
  border: 1px solid #d1d5db;
  border-radius: 6px;
  font-size: 13px;
  margin-bottom: 10px;
  background: #ffffff;
  cursor: pointer;
}

.select-input:focus {
  outline: none;
  border-color: #3b82f6;
}

.field-group {
  margin-bottom: 0;
}

.field-group label {
  display: block;
  font-size: 12px;
  font-weight: 500;
  color: #374151;
  margin-bottom: 4px;
}

.checkbox-row {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 10px;
  font-size: 13px;
  color: #4b5563;
}

.checkbox-row input {
  cursor: pointer;
}

.section-label {
  font-size: 12px;
  font-weight: 600;
  color: #6b7280;
  margin: 0;
}

/* 按钮 */
.btn {
  padding: 8px 14px;
  border: none;
  border-radius: 6px;
  font-size: 13px;
  font-weight: 500;
  cursor: pointer;
  transition: all 0.2s;
  width: 100%;
  margin-top: 6px;
  flex-shrink: 0;
}

/* 模块卡片头部 */
.module-card-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 10px;
  flex-shrink: 0;
}

.btn:disabled {
  opacity: 0.6;
  cursor: not-allowed;
}

.btn-primary {
  background: #3b82f6;
  color: #ffffff;
}

.btn-primary:hover:not(:disabled) {
  background: #2563eb;
}

.btn-secondary {
  background: #ffffff;
  color: #374151;
  border: 1px solid #d1d5db;
}

.btn-secondary:hover:not(:disabled) {
  background: #f9fafb;
}

.btn-send {
  background: #10b981;
  color: #ffffff;
  font-size: 14px;
  padding: 10px;
}

.btn-send:hover:not(:disabled) {
  background: #059669;
}

/* 预览 */
.preview-pre {
  margin: 0;
  white-space: pre-wrap;
  word-wrap: break-word;
  line-height: 1.7;
  color: #1f2937;
  font-size: 14px;
  font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
}

/* 降级全屏 */
.fallback-overlay {
  position: fixed;
  top: 0;
  left: 0;
  right: 0;
  bottom: 0;
  background: rgba(0, 0, 0, 0.8);
  display: flex;
  align-items: center;
  justify-content: center;
  z-index: 9999;
  padding: 40px;
}

.fallback-content {
  position: relative;
  background: #ffffff;
  width: 100%;
  max-width: 900px;
  height: 100%;
  max-height: 700px;
  border-radius: 12px;
  padding: 40px;
  overflow-y: auto;
}

.fallback-close {
  position: absolute;
  top: 16px;
  right: 16px;
  background: #ef4444;
  color: #ffffff;
  border: none;
  border-radius: 8px;
  width: 36px;
  height: 36px;
  font-size: 18px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
}

.fallback-close:hover {
  background: #dc2626;
}

.preview-pretty-full,
.preview-raw-full {
  padding: 0;
  background: transparent;
}

/* 错误提示 */
.error-message {
  color: #ef4444;
  font-size: 12px;
  margin-top: 6px;
  padding: 6px 10px;
  background: #fef2f2;
  border: 1px solid #fecaca;
  border-radius: 6px;
}
</style>
