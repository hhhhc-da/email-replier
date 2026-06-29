"""AI 服务模块 — 通过 Deepseek Anthropic 兼容接口调用"""
import json
import httpx
import os
import yaml

CONFIG_PATH = os.path.join(os.path.dirname(__file__), 'cfg', 'config.yaml')

def load_config():
    with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)

async def _call_llm(system: str, user_message: str, temperature: float = 0.7, max_tokens: int = 4096) -> str:
    """调用 Deepseek Anthropic 兼容 API (Messages API)"""
    config = load_config()
    ai_config = config.get('ai', {})

    base_url = ai_config.get('base_url', 'https://api.deepseek.com/anthropic')
    api_key = ai_config.get('api_key', '')
    model = ai_config.get('model', 'deepseek-v4-pro')
    temperature = ai_config.get('temperature', temperature)
    max_tokens = ai_config.get('max_tokens', max_tokens)

    url = f"{base_url}/v1/messages"
    headers = {
        "Content-Type": "application/json",
        "x-api-key": api_key,
        "anthropic-version": "2023-06-01"
    }
    payload = {
        "model": model,
        "system": system,
        "messages": [
            {"role": "user", "content": user_message}
        ],
        "temperature": temperature,
        "max_tokens": max_tokens
    }

    async with httpx.AsyncClient(timeout=120.0) as client:
        response = await client.post(url, json=payload, headers=headers)
        response.raise_for_status()
        data = response.json()

        # Deepseek Anthropic 兼容格式: content 可能是字符串或数组
        content = data.get('content')
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            # 遍历找 text 类型的块（跳过 thinking 等）
            for item in content:
                if isinstance(item, dict) and item.get('type') == 'text' and 'text' in item:
                    return item['text']
            # 没有 text 块，尝试取第一个字符串或 text 字段
            if len(content) > 0:
                if isinstance(content[0], str):
                    return content[0]
                if isinstance(content[0], dict) and 'text' in content[0]:
                    return content[0]['text']

        # OpenAI 兼容格式兜底
        if 'choices' in data and len(data['choices']) > 0:
            return data['choices'][0]['message']['content']

        print(f"[AI Service] 未知响应格式: {json.dumps(data, ensure_ascii=False, indent=2)[:500]}")
        raise ValueError(f"无法解析 AI 响应，原始 keys: {list(data.keys())}")


async def summarize_and_polish(raw_email: str, user_hint: str = "") -> dict:
    """
    总结邮件并将原始内容 + 用户提示合并润色为 skill。
    返回 {summary, polished_skill}
    """
    system_prompt = """你是一个专业的邮件处理助手。请完成两个任务：

1. **总结邮件**：用简洁的中文总结以下邮件的核心内容（3-5句话）。
2. **润色为 Skill**：将邮件原始内容和用户的处理提示合并，润色为一个清晰、可复用的"技能提示词"（skill prompt）。这个 skill 将用于后续生成回复邮件时指导 AI 的行为。

请严格按照以下 JSON 格式返回（不要包含 markdown 代码块标记）：
{
  "summary": "邮件总结内容...",
  "polished_skill": "润色后的技能提示词..."
}"""

    user_message = f"原始邮件内容：\n{raw_email[:8000]}"
    if user_hint.strip():
        user_message += f"\n\n用户处理提示：\n{user_hint}"
    else:
        user_message += "\n\n请根据邮件内容自动生成合适的处理提示。"

    try:
        response_text = await _call_llm(system_prompt, user_message)
        # 尝试解析 JSON
        # 移除可能的 markdown 代码块标记
        cleaned = response_text.strip()
        if cleaned.startswith("```json"):
            cleaned = cleaned[7:]
        if cleaned.startswith("```"):
            cleaned = cleaned[3:]
        if cleaned.endswith("```"):
            cleaned = cleaned[:-3]
        cleaned = cleaned.strip()

        result = json.loads(cleaned)
        return {
            "summary": result.get("summary", "总结生成失败"),
            "polished_skill": result.get("polished_skill", cleaned)
        }
    except json.JSONDecodeError:
        # JSON 解析失败时，尝试从文本中提取
        return {
            "summary": raw_email[:200] + "...",
            "polished_skill": response_text.strip()
        }


async def generate_reply(template_content: str, skill_prompt: str, additional_prompt: str) -> str:
    """
    根据模板、skill 提示词和额外提示词生成完整邮件回复。
    返回 reply_content 字符串。
    """
    system_prompt = """你是一个专业的邮件回复撰写助手。请根据以下信息生成一封完整、专业的邮件回复：

- 邮件模板提供了回复的基本框架
- 技能提示词（skill prompt）提供了处理此类邮件的指导原则
- 用户的额外提示提供了具体的补充要求

请直接输出最终的邮件正文（纯文本），不需要添加任何前缀、后缀或解释。确保回复专业、礼貌、有针对性。"""

    user_message = f"""邮件模板：
{template_content}

技能提示词（Skill Prompt）：
{skill_prompt}

额外处理提示：
{additional_prompt}

请根据以上信息生成完整的邮件回复正文："""

    response_text = await _call_llm(system_prompt, user_message)
    return response_text.strip()
