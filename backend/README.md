# Backend — AI 邮件服务后端

基于 **FastAPI** 的邮件服务后端，负责 IMAP 邮件收取、AI 调用、SMTP 邮件发送。

## 文件结构

```
backend/
├── README.md                # 本文件
├── app.py                   # FastAPI 主程序（API 路由）
├── ai_service.py            # AI 服务模块（Deepseek 调用）
├── requirements.txt         # Python 依赖
├── start.bat                # Windows 启动脚本
├── cfg/
│   ├── example.yaml         # 配置模板（可提交 Git）
│   └── config.yaml          # 实际配置（不提交 Git，包含密钥）
└── cache/                   # 邮件缓存目录
    ├── emails_INBOX.json
    ├── emails_草稿箱.json
    ├── emails_已发送.json
    └── ...
```

## 依赖

```
fastapi          # Web 框架
uvicorn          # ASGI 服务器
pyyaml           # YAML 配置解析
python-multipart # 表单解析
httpx            # 异步 HTTP 客户端（调用 Deepseek API）
```

安装：`pip install -r requirements.txt`

## API 路由

### 邮件路由

| 方法 | 路径 | 说明 |
|------|------|------|
| `GET` | `/` | 健康检查，返回版本号 |
| `GET` | `/config` | 返回当前配置（含敏感信息，仅调试用） |
| `GET` | `/emails?folder=INBOX` | 读取指定文件夹的缓存邮件 |
| `GET` | `/folders` | 列出所有 IMAP 文件夹 |
| `POST` | `/emails/fetch?limit=50` | 从 IMAP 服务器拉取邮件并缓存 |
| `POST` | `/emails/send?to=&subject=&body=` | 通过 SMTP 发送邮件 |

### AI 路由

| 方法 | 路径 | 请求体 | 说明 |
|------|------|--------|------|
| `POST` | `/ai/summarize-and-polish` | `{raw_email, user_hint}` | 总结邮件 + 润色为 Skill 提示词 |
| `POST` | `/ai/generate-reply` | `{template_content, skill_prompt, additional_prompt}` | 根据模板和提示词生成回复 |

### AI 路由请求/响应示例

**POST /ai/summarize-and-polish**

请求：
```json
{
  "raw_email": "您好，我们注意到您的账户存在异常...",
  "user_hint": "这是一封钓鱼邮件，请拒绝"
}
```

响应：
```json
{
  "summary": "这是一封伪装成安全提醒的钓鱼邮件...",
  "polished_skill": "当收到可疑的安全提醒邮件时：1）明确指出这是钓鱼邮件；2）警告用户不要点击链接..."
}
```

**POST /ai/generate-reply**

请求：
```json
{
  "template_content": "您好：\n\n非常抱歉...\n{{summary}}\n{{prompt}}",
  "skill_prompt": "当收到投诉邮件时，应首先道歉，然后说明处理措施...",
  "additional_prompt": "加上公司名称'示例科技'，语气更礼貌"
}
```

响应：
```json
{
  "reply_content": "您好：\n\n非常抱歉给您带来了不好的体验..."
}
```

## ai_service.py 说明

### `_call_llm(system, user_message)`

底层 LLM 调用函数，使用 Anthropic Messages API 格式：

- **端点**: `POST {base_url}/v1/messages`
- **鉴权**: `x-api-key` 头
- **请求格式**:
  ```json
  {
    "model": "deepseek-v4-pro",
    "system": "系统提示词...",
    "messages": [{"role": "user", "content": "用户消息..."}],
    "temperature": 0.7,
    "max_tokens": 4096
  }
  ```
- **响应处理**: 兼容多种格式（content 为字符串、content 为数组含 thinking 块、OpenAI 格式兜底）

### `summarize_and_polish(raw_email, user_hint)`

总结邮件并润色为 Skill。向模型发送 JSON 格式要求，返回 `{summary, polished_skill}`。如果 JSON 解析失败，自动降级处理。

### `generate_reply(template_content, skill_prompt, additional_prompt)`

三层输入生成回复：
- **模板**（framework）：邮件的格式骨架
- **Skill 提示词**（principle）：处理此类邮件的策略
- **新提示词**（detail）：具体补充要求

## app.py 说明

### 邮件功能

- **IMAP 收取**：`fetch_emails_via_imap()` — 连接 163 IMAP (SSL:993)，遍历文件夹，解析 MIME 邮件，提取正文和元数据，保存到 JSON 缓存
- **IMAP UTF-7 解码**：`decode_imap_utf7()` — 处理中文文件夹名（如"草稿箱"）
- **SMTP 发送**：`send_email()` — SSL:465 连接，构造 MIME 邮件并发送
- **网易特殊处理**：`setup_163_imap()` — 发送 IMAP ID 命令避免 "Unsafe Login" 错误

### 缓存机制

邮件拉取后缓存为 JSON 文件 `cache/emails_{folder}.json`，避免频繁 IMAP 连接。前端点击 **Fetch** 时刷新缓存。

## 启动

```bash
# 安装依赖
pip install -r requirements.txt

# 复制并编辑配置
cp cfg/example.yaml cfg/config.yaml
# 编辑 cfg/config.yaml，填入 Deepseek API Key 和 163 邮箱授权码

# 启动
python app.py
# → Uvicorn running on http://0.0.0.0:8080
```
