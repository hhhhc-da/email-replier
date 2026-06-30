/** API 服务层 — 统一管理所有后端请求 */
// 开发环境使用 Vite 代理（无跨域），生产构建使用相对路径或本地后端
const API_BASE = import.meta.env.DEV ? '' : 'http://localhost:8080'

async function request(url, options = {}) {
  const response = await fetch(`${API_BASE}${url}`, {
    headers: { 'Content-Type': 'application/json', ...options.headers },
    ...options
  })
  if (!response.ok) {
    const error = await response.json().catch(() => ({ detail: response.statusText }))
    throw new Error(error.detail || `HTTP ${response.status}`)
  }
  return response.json()
}

// ==================== 邮件相关 ====================

export async function fetchFolders() {
  const data = await request('/folders')
  return data
}

export async function fetchEmails(folder = 'INBOX') {
  const data = await request(`/emails?folder=${encodeURIComponent(folder)}`)
  return data
}

export async function fetchNewEmails(limit = 50) {
  const data = await request(`/emails/fetch?limit=${limit}`, { method: 'POST' })
  return data
}

export async function sendEmail(to, subject, body) {
  const data = await request(
    `/emails/send?to=${encodeURIComponent(to)}&subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(body)}`,
    { method: 'POST' }
  )
  return data
}

// ==================== AI 相关 ====================

export async function summarizeAndPolish(rawEmail, userHint = '') {
  const data = await request('/ai/summarize-and-polish', {
    method: 'POST',
    body: JSON.stringify({ raw_email: rawEmail, user_hint: userHint })
  })
  return data
}

export async function generateReply(templateContent, skillPrompt, additionalPrompt) {
  const data = await request('/ai/generate-reply', {
    method: 'POST',
    body: JSON.stringify({
      template_content: templateContent,
      skill_prompt: skillPrompt,
      additional_prompt: additionalPrompt
    })
  })
  return data
}
