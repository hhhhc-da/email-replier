# Frontend — AI 邮件回复前端

基于 **Vue 3 + Vite** 的单页应用，实现邮件查看和 AI 辅助回复的完整 UI。

## 文件结构

```
frontend/
├── README.md              # 本文件
├── package.json           # 依赖 (Vue 3, Vite 8)
├── vite.config.js         # Vite 配置（Vue 插件）
├── index.html             # 入口 HTML
└── src/
    ├── main.js            # Vue 应用入口
    ├── style.css          # 全局样式重置
    ├── api.js             # API 服务层
    ├── App.vue            # 主组件 — Receiver 接收器
    └── Replier.vue        # 回复组件 — Summary + Replacer + Sender
```

## 依赖

```json
{
  "vue": "^3.5.34",
  "@vitejs/plugin-vue": "^6.0.6",
  "vite": "^8.0.12"
}
```

安装：`npm install`

## 组件架构

```
App.vue (Receiver 接收器)
├── 左侧边栏：邮箱文件夹列表
├── 中间面板：邮件列表 / 邮件详情
│   ├── Pretty/Raw 视图切换
│   └── "Send to Replier" 按钮
├── 可拖动分隔线
└── 右侧面板：Replier.vue
    ├── Summary 模块 (总结器)
    ├── Replacer 模块 (回复器)
    └── Sender 模块 (发送器)
```

## App.vue — Receiver（接收器）

### 职责
- 显示邮箱文件夹树（IMAP 文件夹列表）
- 邮件列表展示（主题、发件人、日期）
- 邮件详情查看（Pretty HTML 视图 / Raw 文本视图）
- 将选中邮件传递给 Replier 组件

### 核心状态
| 变量 | 类型 | 说明 |
|------|------|------|
| `folders` | `ref([])` | 邮箱文件夹列表 |
| `selectedFolder` | `ref('INBOX')` | 当前选中的文件夹 |
| `emails` | `ref([])` | 当前文件夹的邮件列表 |
| `selectedEmail` | `ref(null)` | 当前查看的邮件 |
| `aiEmail` | `ref(null)` | 传递给 Replier 的邮件数据 |
| `leftWidth` | `ref(70)` | 左侧面板宽度百分比 |
| `replierModule` | `ref('summary')` | Replier 当前激活的子模块 |

### 面板比例
- 无 Replier 内容时：邮件 70% / 空 30%
- 有 Replier 内容时：邮件 30% / Replier 70%（自动过渡动画 0.4s）

### API 调用（通过 api.js）
- `fetchFolders()` — 获取文件夹列表
- `fetchEmails(folder)` — 加载邮件缓存
- `fetchNewEmails(limit)` — 从 IMAP 拉取新邮件

---

## Replier.vue — 三大子模块

### 全局状态（跨模块共享）

```javascript
state = {
  summary: { summaryText, promptText },  // Summary 输出
  mailBody: ''                            // 最终邮件正文
}
```

三个子模块通过 `v-if="activeModule === '...'"` 切换显示。

---

### 1. Summary 模块（总结器）

**功能**：将原始邮件 + 用户提示词发给 AI，得到摘要和润色后的 Skill 提示词。

**输入**：
| 字段 | 变量 | 说明 |
|------|------|------|
| 原始邮件内容 | `summaryRawInput` | 自动从 `rawEmail` prop 填充 |
| AI 提示词 | `llmHint` | 用户自定义处理指令 |

**处理流程**：
1. 点击 "智能总结并生成提示词"
2. 调用 `summarizeAndPolish(rawEmail, llmHint)` → `POST /ai/summarize-and-polish`
3. AI 返回 `{summary, polished_skill}`
4. `polished_skill` 存入 `state.summary.promptText` → 进入"内存"

**输出**：
| 字段 | 显示位置 | 说明 |
|------|----------|------|
| 总结结果 | 左侧只读框 | 邮件摘要 |
| 生成的提示词 | 右侧只读框 | 润色后的 Skill 提示词 |

**状态**：
- `summaryLoading` — AI 处理中
- `summaryReady` — 处理完成，可传入 Replacer
- `summaryError` — 错误信息

---

### 2. Replacer 模块（回复器）

**功能**：选择模板，将模板 + Skill 提示词 + 新提示词发给 AI，生成完整回复填入草稿。

**模板**（3 个硬编码）：
| ID | 名称 | 占位符 |
|----|------|--------|
| `customer` | 客户咨询回复 | `{{summary}}` `{{prompt}}` |
| `complaint` | 投诉处理 | `{{summary}}` `{{prompt}}` |
| `thankyou` | 感谢信 | `{{summary}}` `{{prompt}}` |

**处理流程**：
1. `fillTemplate()` — 用 Summary 输出的 `summaryText` 和 `promptText` 替换模板占位符
2. 用户输入 "合并新提示词" → `replacerPrompt`
3. 点击 "生成" → 调用 `generateReply(填充后的模板, skill提示词, 新提示词)` → `POST /ai/generate-reply`
4. AI 返回 `reply_content` → 直接覆盖 `mailDraft`（右侧草稿 textarea）

**按钮**：
- **生成** — AI 生成回复
- **准备回复** — 跳转到 Sender 模块

**状态**：
- `replacerLoading` — AI 生成中
- `replacerError` — 错误信息

---

### 3. Sender 模块（发送器）

**功能**：预览邮件、发送邮件。

**输入**：
| 字段 | 变量 | 自动填充来源 |
|------|------|-------------|
| 收件人 | `recipient` | 从原邮件 `from` 字段提取 |
| 主题 | `subject` | `Re: {原邮件主题}` |
| 正文 | `state.mailBody` | Replacer 草稿内容 |

**功能**：
- Pretty / Raw 视图切换
- 全屏预览（Fullscreen API，降级 CSS 遮罩）
- 真实 SMTP 发送（调用 `sendEmail()` → `POST /emails/send`）

**状态**：
- `senderSending` — 发送中

---

## api.js — API 服务层

统一封装所有后端请求，提供错误处理和 JSON 解析。

```javascript
// 邮件相关
fetchFolders()              // GET /folders
fetchEmails(folder)         // GET /emails?folder=
fetchNewEmails(limit)       // POST /emails/fetch?limit=
sendEmail(to, subject, body)// POST /emails/send

// AI 相关
summarizeAndPolish(rawEmail, userHint)
                            // POST /ai/summarize-and-polish
generateReply(template, skillPrompt, additionalPrompt)
                            // POST /ai/generate-reply
```

### 错误处理

所有请求通过统一的 `request()` 函数，非 2xx 响应自动抛出 `Error`，前端捕获后显示在 `.error-message` 区域。

---

## 状态管理

本项目不使用 Vuex/Pinia，而是采用 **props + emit + 本地 ref** 模式：

```
App.vue                          Replier.vue
  │                                 │
  │ selectEmail ──:raw-email────→  rawEmail prop
  │                                 │
  │ replierModule ←──:update:───  activeModule (v-model 双向绑定)
  │                                 │
  │ clear() ←────────:clear──────  clearReplier()
```

跨模块数据通过 `state` ref 在 Replier 内部共享（Summary → Replacer → Sender）。

## 启动

```bash
npm install
npm run dev
# → http://localhost:5173
```

> 确保后端已在 `http://localhost:8080` 运行。
