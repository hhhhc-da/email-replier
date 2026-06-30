# AI 智能邮件回复系统

基于 **Vue 3 + FastAPI + Deepseek** 的智能邮件自动回复系统。通过 IMAP 接收邮件，利用 AI 大模型总结邮件内容并生成专业回复，再通过 SMTP 发送。

## 系统架构

```
┌─────────────────────────────────────────────────────────┐
│                    前端 (Vue 3 + Vite)                    │
│                                                         │
│  ┌──────────┐   ┌──────────┐   ┌──────────┐   ┌──────┐ │
│  │ Receiver │ → │ Summary  │ → │ Replacer │ → │Sender│ │
│  │  接收器   │   │  总结器   │   │  回复器   │   │发送器 │ │
│  └────┬─────┘   └────┬─────┘   └────┬─────┘   └──┬───┘ │
│       │              │              │             │      │
│       │        AI 总结+润色    AI 生成回复     SMTP 发送  │
│       │        为 Skill       模板+提示词                │
└───────┼──────────────┼──────────────┼─────────────┼──────┘
        │              │              │             │
        ▼              ▼              ▼             ▼
┌─────────────────────────────────────────────────────────┐
│                  后端 (FastAPI)                          │
│                                                         │
│  /emails/fetch    /ai/summarize    /ai/generate         │
│  (IMAP 收取)      -and-polish      -reply    /emails/send│
│                   (AI 总结润色)    (AI 生成)  (SMTP 发送) │
└─────────────────────────────────────────────────────────┘
        │                             │
        ▼                             ▼
┌──────────────┐          ┌──────────────────────┐
│  163 邮箱     │          │  Deepseek API        │
│  (IMAP/SMTP) │          │  (Anthropic 兼容)     │
└──────────────┘          └──────────────────────┘
```

### 四个核心模块

| 模块 | 功能 | AI 参与 |
|------|------|---------|
| **Receiver** (接收器) | 通过 IMAP 收取邮件，展示邮件列表和详情 | 无 |
| **Summary** (总结器) | 分析邮件内容，生成摘要 + 将原始内容与用户提示词合并润色为 Skill 提示词 | ✅ Deepseek |
| **Replacer** (回复器) | 选择回复模板，将模板 + Skill 提示词 + 新提示词发给 AI 生成完整回复 | ✅ Deepseek |
| **Sender** (发送器) | 预览邮件，通过 SMTP 真实发送 | 无 |

### AI 提示词工作流

```
1. Summary 阶段：
   原始邮件内容 + 用户提示词
         │
         ▼
   Deepseek 总结 + 润色
         │
         ├─→ 邮件摘要（summary）
         └─→ 润色后的 Skill 提示词（polished_skill）→ 存入内存

2. Replacer 阶段：
   模板 + Skill 提示词(来自内存) + 新提示词(用户输入)
         │
         ▼
   Deepseek 生成完整回复
         │
         └─→ 邮件草稿（可直接编辑）
```

---

## 从零部署指南

### 前置条件

- **Python 3.10+** 和 **Node.js 18+**
- **Deepseek API Key**（需注册申请）
- **163 邮箱账号**（需开启 IMAP/SMTP 服务）

### 第一步：创建前端项目

```bash
# 使用 Vite 创建 Vue 3 项目
npm create vite@latest email-replier -- --template vue
cd email-replier
npm install
```

### 第二步：搭建后端

```bash
# 在项目根目录创建后端目录
mkdir backend
cd backend

# 安装 Python 依赖
pip install fastapi uvicorn pyyaml python-multipart httpx

# 创建必要的子目录
mkdir cache cfg
```

### 第三步：配置 Deepseek API

#### 3.1 申请 API Key

1. 访问 [Deepseek 开放平台](https://platform.deepseek.com/)
2. 注册账号并登录
3. 进入 "API Keys" 页面
4. 点击 "创建 API Key"，复制保存

#### 3.2 配置项目

```bash
# 复制示例配置文件
cp backend/cfg/example.yaml backend/cfg/config.yaml
```

编辑 `backend/cfg/config.yaml`，填入你的 API Key：

```yaml
ai:
  base_url: https://api.deepseek.com/anthropic
  api_key: sk-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx  # ← 替换为真实 Key
  model: deepseek-v4-pro
  temperature: 0.7
  max_tokens: 4096
```

> **说明**：本项目使用 Deepseek 的 Anthropic 兼容接口（Messages API），`deepseek-v4-pro` 支持思考链（thinking），AI 会在生成回复前先进行推理。

### 第四步：配置 163 邮箱 IMAP/SMTP

#### 4.1 开启服务

1. 登录 [163 邮箱](https://mail.163.com/)
2. 点击顶部 "设置" → "POP3/SMTP/IMAP"
3. 开启 **IMAP/SMTP 服务**（两个都要开）
4. 系统会提示设置**授权码**（不是邮箱密码！）
5. 保存生成的授权码

> ⚠️ **重要**：163 邮箱的 IMAP/SMTP 使用专门的授权码，不是登录密码。如果使用登录密码会报错。

#### 4.2 配置项目

编辑 `backend/cfg/config.yaml`，填入邮箱和授权码：

```yaml
email:
  protocol: imap
  imap:
    host: imap.163.com
    port: 993
    username: your_email@163.com        # ← 你的 163 邮箱
    password: your_imap_auth_code       # ← IMAP/SMTP 授权码
    ssl: true
  smtp:
    host: smtp.163.com
    port: 465
    username: your_email@163.com        # ← 同上
    password: your_imap_auth_code       # ← 同上
    ssl: true
```

### 第五步：启动运行

```bash
# 终端 1 — 启动后端
cd backend
python app.py
# 输出: Uvicorn running on http://0.0.0.0:8080

# 终端 2 — 启动前端
cd frontend
npm run dev
# 输出: Local: http://localhost:5173
```

浏览器打开 `http://localhost:5173` 即可使用。

---

## 使用教程

### 完整操作流程

#### 1. 收取邮件（Receiver）

- 左侧边栏选择邮箱文件夹（INBOX、草稿箱等）
- 点击 **Fetch** 按钮从 IMAP 服务器拉取最新邮件
- 点击邮件查看详情（支持 Pretty/HTML 和 Raw 两种视图）
- 点击 **Send to Replier** 进入 AI 处理流程

#### 2. AI 总结（Summary）

**输入**：
- 左侧：原始邮件内容（自动填充）
- 右侧：AI 提示词，例如 `"这是一封骚扰邮件，请拒绝他"`

**操作**：点击 **"智能总结并生成提示词"**

**AI 返回**：
- **总结结果**（summary）：邮件核心内容的 3-5 句中文总结
- **生成的提示词**（polished_skill）：将原始内容 + 你的提示词合并润色后的 Skill 提示词，存入内存供后续使用

**示例**：

> 输入邮件：*"您好，我们注意到您的账户存在异常登录行为，请点击以下链接验证身份：http://fake-link.com"*
>
> 用户提示词：*"判断这是一封钓鱼邮件，拒绝点击任何链接，提醒用户注意安全"*
>
> AI 生成 Summarize 结果：
> *"这是一封伪装成安全提醒的钓鱼邮件，试图诱导用户点击恶意链接以窃取账户信息。"*
>
> AI 生成 Skill 提示词：
> *"当收到可疑的安全提醒邮件时：1）明确指出这是钓鱼邮件；2）警告用户不要点击邮件中的任何链接；3）建议用户通过官方渠道登录账户检查；4）提醒用户启用双因素认证等安全措施。"*

#### 3. 生成回复（Replacer）

**输入**：
- 模板：选择回复模板（客户咨询回复 / 投诉处理 / 感谢信）
- 合并新提示词：你的额外要求，例如 `"用更礼貌的语气，加上公司名称'示例科技有限公司'"`

**操作**：点击 **"生成"**

**AI 生成过程**：
1. 系统将模板先填充 Summary 阶段的摘要和 Skill 提示词
2. 将"填充后的模板 + Skill 提示词 + 你的新提示词"一起发给 Deepseek
3. Deepseek 生成完整的专业回复

**示例输出**（使用"投诉处理"模板）：

```
您好：

非常抱歉给您带来了不好的体验。

我们已收到您的反馈：
这是一封伪装成安全提醒的钓鱼邮件，试图诱导用户点击恶意链接以窃取账户信息。

我们会：
当收到可疑的安全提醒邮件时：1）明确指出这是钓鱼邮件；2）警告用户不要点击邮件中的任何链接；3）建议用户通过官方渠道登录账户检查；4）提醒用户启用双因素认证等安全措施。

示例科技有限公司已注意到此类安全问题，我们将加强安全提醒。

感谢您的理解与支持！
```

#### 4. 发送回复（Sender）

- 点击 **"准备回复"** 跳转到 Sender
- 确认收件人（自动从原邮件提取）、主题、正文
- 支持 Pretty/Raw 视图切换和全屏预览
- 点击 **"发送"** 通过 SMTP 真实发送

---

## 提示词工程说明

本系统利用 Deepseek 的提示词工程能力，设计了两阶段的 AI 调用：

### 第一阶段：总结 + 润色为 Skill

**System Prompt 设计思路**：
- 要求模型同时输出结构化 JSON（summary + polished_skill）
- polished_skill 是一个"元提示词"，将用户的处理意图和邮件特点封装为可复用的行为指令
- 这种设计让后续的回复生成有了上下文记忆

### 第二阶段：模板 + Skill + 新提示词 → 回复

**System Prompt 设计思路**：
- 三层输入：框架（模板）+ 原则（Skill）+ 细节（新提示词）
- 模板提供邮件格式骨架，Skill 提供处理策略，新提示词补充具体要求
- 三层分离实现了"关注点分离"，用户可以独立调整每个层级

---

## 项目结构

```
email-replier/
├── README.md                     # 本文件 — 项目总览和部署指南
├── backend/
│   ├── README.md                 # 后端文档
│   ├── app.py                    # FastAPI 主程序
│   ├── ai_service.py             # AI 服务（Deepseek 调用）
│   ├── requirements.txt          # Python 依赖
│   ├── start.bat                 # Windows 启动脚本
│   ├── cfg/
│   │   ├── example.yaml          # 配置文件模板
│   │   └── config.yaml           # 实际配置（不提交到 Git）
│   └── cache/                    # 邮件缓存（JSON 文件）
└── frontend/
    ├── README.md                 # 前端文档
    ├── package.json
    ├── vite.config.js
    ├── index.html
    └── src/
        ├── main.js               # Vue 入口
        ├── style.css             # 全局样式
        ├── api.js                # API 服务层
        ├── App.vue               # 主组件（Receiver）
        └── Replier.vue           # 回复组件（Summary + Replacer + Sender）
```

## 技术栈

| 层 | 技术 |
|----|------|
| 前端框架 | Vue 3 (Composition API) |
| 构建工具 | Vite 8 |
| 后端框架 | FastAPI (Python) |
| AI 模型 | Deepseek V4 Pro (Anthropic 兼容接口) |
| HTTP 客户端 | httpx (异步) |
| 邮件协议 | IMAP (收取) / SMTP (发送) |
| 邮件服务商 | 163 邮箱 |

## 常见问题

**Q: 163 邮箱登录失败？**
A: 确认使用的是**授权码**而非登录密码。在 163 邮箱设置中开启 IMAP/SMTP 后生成的 16 位授权码。

**Q: AI 返回错误 "无法解析 AI 响应"？**
A: 检查 `config.yaml` 中的 `api_key` 是否正确，`base_url` 是否可访问。Deepseek API 地址为 `https://api.deepseek.com/anthropic`。

**Q: 前端报 `API_BASE is not defined`？**
A: 这是 Vite 热更新的缓存问题，重启前端 `npm run dev` 即可。

**Q: 邮件发送失败？**
A: 检查 SMTP 配置中的授权码是否正确，163 邮箱的 SMTP 服务器是 `smtp.163.com:465`（SSL）。
