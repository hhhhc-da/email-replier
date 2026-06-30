import yaml
import json
import os
import asyncio
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Dict, List, Any, Optional
from datetime import datetime, timedelta
import imaplib
import email
from email.header import decode_header
import smtplib
import re
import base64
from ai_service import summarize_and_polish, generate_reply

@asynccontextmanager
async def lifespan(app: FastAPI):
    """应用启动时预热文件夹缓存"""
    try:
        config = load_config()
        folders = await asyncio.to_thread(list_imap_folders, config)
        set_cached_folders(folders)
        print(f"[Startup] 已缓存 {len(folders)} 个文件夹")
    except Exception as e:
        print(f"[Startup] 预热文件夹缓存失败（将在首次请求时重试）: {e}")
    yield


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

CONFIG_PATH = os.path.join(os.path.dirname(__file__), 'cfg', 'config.yaml')
CACHE_DIR = os.path.join(os.path.dirname(__file__), 'cache')

if not os.path.exists(CACHE_DIR):
    os.makedirs(CACHE_DIR)

# ==================== 文件夹缓存 ====================
_folder_cache: Optional[Dict[str, str]] = None
_folder_cache_time: Optional[datetime] = None
FOLDER_CACHE_TTL = timedelta(minutes=5)


def get_cached_folders() -> Optional[Dict[str, str]]:
    """获取缓存的文件夹列表，过期返回 None"""
    global _folder_cache, _folder_cache_time
    if _folder_cache is not None and _folder_cache_time is not None:
        if datetime.now() - _folder_cache_time < FOLDER_CACHE_TTL:
            return _folder_cache
    return None


def set_cached_folders(folders: Dict[str, str]):
    global _folder_cache, _folder_cache_time
    _folder_cache = folders
    _folder_cache_time = datetime.now()

def load_config() -> Dict[str, Any]:
    with open(CONFIG_PATH, 'r', encoding='utf-8') as f:
        return yaml.safe_load(f)

def get_cache_filename(folder: str) -> str:
    """获取文件夹对应的缓存文件名"""
    safe_name = re.sub(r'[<>:"/\\|?*]', '_', folder)
    return os.path.join(CACHE_DIR, f'emails_{safe_name}.json')

def save_emails(emails_data: List[Dict[str, Any]], folder: str = 'INBOX'):
    cache_file = get_cache_filename(folder)
    with open(cache_file, 'w', encoding='utf-8') as f:
        json.dump(emails_data, f, ensure_ascii=False, indent=2)

def load_emails(folder: str = 'INBOX') -> List[Dict[str, Any]]:
    cache_file = get_cache_filename(folder)
    if not os.path.exists(cache_file):
        return []
    with open(cache_file, 'r', encoding='utf-8') as f:
        return json.load(f)

def decode_str(s):
    """解码邮件头中的字符串"""
    if not s:
        return ''
    value, charset = decode_header(s)[0]
    if charset:
        value = value.decode(charset, errors='ignore')
    return value

def decode_imap_utf7(s: str) -> str:
    if not s or s == 'INBOX':
        return s
    
    result = []
    i = 0
    n = len(s)
    
    while i < n:
        if s[i] == '&':
            i += 1
            start = i
            while i < n and s[i] != '-':
                i += 1
            encoded = s[start:i]
            i += 1
            
            if not encoded:
                result.append('&')
                continue
            
            encoded = encoded.replace(',', '/')
            padding = 4 - (len(encoded) % 4)
            if padding != 4:
                encoded += '=' * padding
            
            try:
                decoded_bytes = base64.b64decode(encoded)
                result.append(decoded_bytes.decode('utf-16be'))
            except:
                result.append('&' + encoded + '-')
        else:
            result.append(s[i])
            i += 1
    
    return ''.join(result)

def get_email_body(msg):
    plain_body = ''
    html_body = ''
    for part in msg.walk():
        content_type = part.get_content_type()
        charset = part.get_content_charset() or 'utf-8'
        if content_type == 'text/plain':
            try:
                plain_body = part.get_payload(decode=True).decode(charset, errors='ignore')
            except:
                pass
        elif content_type == 'text/html':
            try:
                html_body = part.get_payload(decode=True).decode(charset, errors='ignore')
            except:
                pass
    return plain_body, html_body

def setup_163_imap(mail, username):
    """设置网易邮箱ID命令，解决Unsafe Login问题"""
    imaplib.Commands["ID"] = ('AUTH',)
    args = ("name", username, "contact", username, "version", "1.0.0", "vendor", "myclient")
    mail._simple_command("ID", str(args).replace(",", "").replace("'", "\""))

def list_imap_folders(config: Dict[str, Any]) -> Dict[str, str]:
    imap_config = config['email']['imap']
    try:
        if imap_config['ssl']:
            mail = imaplib.IMAP4_SSL(imap_config['host'], imap_config['port'])
        else:
            mail = imaplib.IMAP4(imap_config['host'], imap_config['port'])
        
        mail.login(imap_config['username'], imap_config['password'])
        setup_163_imap(mail, imap_config['username'])
        
        status, data = mail.list()
        if status != 'OK':
            raise Exception('Failed to list folders')
        
        folders = {}
        for folder in data:
            if isinstance(folder, bytes):
                folder = folder.decode('utf-8', errors='ignore')
            parts = folder.split('"')
            if len(parts) >= 3:
                encoded_name = parts[-2]
                decoded_name = decode_imap_utf7(encoded_name)
                folders[decoded_name] = encoded_name
        
        mail.logout()
        return folders
    except Exception as e:
        raise HTTPException(status_code=500, detail=f'IMAP error: {str(e)}')

def fetch_emails_via_imap(config: Dict[str, Any], folder: str = 'INBOX', limit: int = 50) -> List[Dict[str, Any]]:
    imap_config = config['email']['imap']
    try:
        if imap_config['ssl']:
            mail = imaplib.IMAP4_SSL(imap_config['host'], imap_config['port'])
        else:
            mail = imaplib.IMAP4(imap_config['host'], imap_config['port'])
        
        mail.login(imap_config['username'], imap_config['password'])
        setup_163_imap(mail, imap_config['username'])
        
        status, data = mail.list()
        if status != 'OK':
            raise Exception('Failed to list folders')
        
        folders = {}
        for f in data:
            if isinstance(f, bytes):
                f = f.decode('utf-8', errors='ignore')
            parts = f.split('"')
            if len(parts) >= 3:
                encoded_name = parts[-2]
                decoded_name = decode_imap_utf7(encoded_name)
                folders[decoded_name] = encoded_name
        
        target_folder = folder
        if folder in folders:
            target_folder = folders[folder]
        elif folder not in folders.values() and folder != 'INBOX':
            raise Exception(f'Folder not found: {folder}. Available folders: {list(folders.keys())}')
        
        status, _ = mail.select(target_folder)
        if status != 'OK':
            raise Exception(f'Failed to select folder: {folder}. Available folders: {list(folders.keys())}')
        
        status, messages = mail.search(None, 'ALL')
        if status != 'OK':
            raise Exception('Search failed')
        
        email_ids = messages[0].split()
        
        if limit and len(email_ids) > limit:
            email_ids = email_ids[-limit:]
        
        emails = []
        for email_id in email_ids:
            status, msg_data = mail.fetch(email_id, '(RFC822)')
            if status != 'OK':
                continue
            
            for response_part in msg_data:
                if isinstance(response_part, tuple):
                    raw_email = response_part[1]
                    msg = email.message_from_bytes(raw_email)
                    
                    mail_subject, encoding = decode_header(msg["subject"])[0]
                    if isinstance(mail_subject, bytes):
                        mail_subject = mail_subject.decode(encoding if encoding is not None else 'utf-8')
                    
                    mail_from, encoding = decode_header(msg["from"])[-1]
                    if isinstance(mail_from, bytes):
                        mail_from = mail_from.decode(encoding if encoding is not None else 'utf-8')
                    
                    mail_to = ''
                    if msg.get('to'):
                        mail_to, encoding = decode_header(msg["to"])[-1]
                        if isinstance(mail_to, bytes):
                            mail_to = mail_to.decode(encoding if encoding is not None else 'utf-8')
                    
                    plain_body, html_body = get_email_body(msg)
                    
                    raw_text = raw_email.decode('utf-8', errors='ignore')
                    # 限制 raw 长度避免缓存文件过大（2封邮件172KB → 截断到30KB）
                    if len(raw_text) > 30000:
                        raw_text = raw_text[:30000] + '\n\n... [已截断，完整内容请从IMAP重新获取]'

                    email_info = {
                        'id': email_id.decode(),
                        'subject': mail_subject,
                        'from': mail_from,
                        'to': mail_to,
                        'date': msg['date'],
                        'body_plain': plain_body,
                        'body_html': html_body,
                        'body_raw': raw_text,
                        'fetched_at': datetime.now().isoformat()
                    }
                    emails.append(email_info)
        
        mail.close()
        mail.logout()
        return emails
    except Exception as e:
        raise HTTPException(status_code=500, detail=f'IMAP error: {str(e)}')

@app.get('/')
async def root():
    return {'message': 'Email Service API', 'version': '1.0'}

@app.get('/config')
async def get_config():
    return load_config()

@app.get('/emails')
async def get_emails(folder: str = 'INBOX'):
    return {'emails': load_emails(folder)}

@app.get('/folders')
async def get_folders():
    # 优先使用缓存
    cached = get_cached_folders()
    if cached is not None:
        return {
            'folders': list(cached.keys()),
            'folder_map': cached
        }

    # 缓存过期或不存在，异步获取（不阻塞事件循环）
    config = load_config()
    folders = await asyncio.to_thread(list_imap_folders, config)
    set_cached_folders(folders)
    return {
        'folders': list(folders.keys()),
        'folder_map': folders
    }

@app.post('/emails/fetch')
async def fetch_emails(folder: str = None, limit: int = 50):
    config = load_config()
    protocol = config['email']['protocol']

    if protocol == 'imap':
        # 异步获取文件夹（使用缓存或 IMAP）
        cached = get_cached_folders()
        if cached is not None:
            folders = cached
        else:
            folders = await asyncio.to_thread(list_imap_folders, config)
            set_cached_folders(folders)

        results = []
        # 遍历所有文件夹收取邮件（使用线程池避免阻塞事件循环）
        for folder_name in folders.keys():
            if folder and folder_name != folder:
                continue
            try:
                emails = await asyncio.to_thread(
                    fetch_emails_via_imap, config, folder_name, limit
                )
                save_emails(emails, folder_name)
                results.append({
                    'folder': folder_name,
                    'count': len(emails)
                })
            except Exception as e:
                print(f'Failed to fetch {folder_name}: {e}')

        return {
            'message': f'Successfully fetched {len(results)} folders',
            'results': results
        }
    else:
        raise HTTPException(status_code=400, detail=f'Unsupported protocol: {protocol}')

@app.post('/emails/send')
async def send_email_endpoint(to: str, subject: str, body: str):
    config = load_config()
    smtp_config = config['email']['smtp']

    def _send_sync():
        if smtp_config['ssl']:
            server = smtplib.SMTP_SSL(smtp_config['host'], smtp_config['port'])
        else:
            server = smtplib.SMTP(smtp_config['host'], smtp_config['port'])
            server.starttls()

        server.login(smtp_config['username'], smtp_config['password'])

        msg = email.message.EmailMessage()
        msg['From'] = smtp_config['username']
        msg['To'] = to
        msg['Subject'] = subject
        msg.set_content(body)

        server.send_message(msg)
        server.quit()

    try:
        await asyncio.to_thread(_send_sync)
        return {'message': 'Email sent successfully'}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f'SMTP error: {str(e)}')

# ==================== AI 路由 ====================

class SummarizeRequest(BaseModel):
    raw_email: str
    user_hint: str = ""

class GenerateReplyRequest(BaseModel):
    template_content: str
    skill_prompt: str
    additional_prompt: str

@app.post('/ai/summarize-and-polish')
async def ai_summarize_and_polish(req: SummarizeRequest):
    """总结邮件并润色为 skill 提示词"""
    try:
        result = await summarize_and_polish(req.raw_email, req.user_hint)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=f'AI error: {str(e)}')

@app.post('/ai/generate-reply')
async def ai_generate_reply(req: GenerateReplyRequest):
    """根据模板和提示词生成邮件回复"""
    try:
        reply_content = await generate_reply(req.template_content, req.skill_prompt, req.additional_prompt)
        return {"reply_content": reply_content}
    except Exception as e:
        raise HTTPException(status_code=500, detail=f'AI error: {str(e)}')

if __name__ == '__main__':
    import uvicorn
    config = load_config()
    uvicorn.run(app, host=config['api']['host'], port=config['api']['port'])
