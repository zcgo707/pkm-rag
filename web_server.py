import json
import os
import sqlite3
from datetime import datetime, timedelta

import requests
from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

# ==================== 配置 ====================
API_BASE = "http://localhost:8080"
MODEL_NAME = "qwen2.5-7b-q4"
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "learning_data")
DB_PATH = os.path.join(DATA_DIR, "knowledge.db")
PROFILE_PATH = os.path.join(DATA_DIR, "profile.json")
# ========== 记忆库读写函数（放在 get_profile 附近）==========
MEMORY_BANK_PATH = os.path.join(DATA_DIR, "memory_bank.txt")


app = FastAPI(title="AI私人助理 - PKM-RAG")
app.mount("/static", StaticFiles(directory="static"), name="static")
TEMPLATES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")
os.makedirs(TEMPLATES_DIR, exist_ok=True)
templates = Jinja2Templates(directory=TEMPLATES_DIR)


def read_memory_bank(limit=50):
    if not os.path.exists(MEMORY_BANK_PATH):
        return []
    with open(MEMORY_BANK_PATH, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f.readlines() if line.strip()]
    return lines[-limit:]


def search_memory_bank(query, limit=5):
    if not os.path.exists(MEMORY_BANK_PATH):
        return []
    with open(MEMORY_BANK_PATH, "r", encoding="utf-8") as f:
        lines = [line.strip() for line in f.readlines() if line.strip()]
    results = [line for line in lines if query.lower() in line.lower()]
    return results[-limit:]


def append_memory_bank(content: str):
    with open(MEMORY_BANK_PATH, "a", encoding="utf-8") as f:
        f.write(f"{content}\n")


# ==================== 数据库 ====================
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def get_profile():
    default = {"background": "", "preferences": ""}
    if os.path.exists(PROFILE_PATH):
        try:
            with open(PROFILE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except:
            return default
    return default


def call_llm(system_prompt, user_prompt):
    try:
        url = f"{API_BASE}/v1/chat/completions"
        payload = {
            "model": MODEL_NAME,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "temperature": 0.7,
            "max_tokens": 4096,
            "stream": False,
        }
        r = requests.post(url, json=payload, timeout=300)
        return r.json()["choices"][0]["message"]["content"]
    except Exception as e:
        return f"调用模型出错：{e}"


# ==================== 导航栏模板片段 ====================
NAV_HTML = """
<div class="top-nav">
    <a href="/">💬 AI助理</a>
    <a href="/record">📝 记录学习</a>
    <a href="/history">📚 知识库</a>
    <a href="/review">🧠 今日回顾</a>
    <a href="/ask">🔍 RAG问答</a>
    <a href="/memory">🧩 记忆库</a>
    <a href="/profile">⚙️ 个人背景</a>
    <a href="/mobile">📱 手机版</a>
</div>
<script>
document.querySelectorAll('.top-nav a').forEach(a => {
    if (a.href === location.origin + location.pathname) a.classList.add('active');
});
</script>
"""

BASE_CSS = """
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,sans-serif;background:#f5f5f5;padding:20px 48px;margin:0;min-height:100vh}
h1{font-size:22px;margin-bottom:20px;color:#1a1a2e}
.top-nav{display:flex;gap:4px;background:#1a1a2e;padding:12px 20px;border-radius:10px;margin-bottom:24px;overflow-x:auto}
.top-nav a{color:#fff;text-decoration:none;padding:10px 16px;border-radius:6px;font-size:15px;white-space:nowrap;transition:.2s}
.top-nav a:hover{background:#16213e}
.top-nav a.active{background:#e94560}
textarea,input{width:100%;padding:14px;border:1px solid #ddd;border-radius:8px;font-size:16px}
textarea{resize:vertical}
button{cursor:pointer;border:none;border-radius:8px;color:#fff;font-size:16px}
</style>
"""


# ==================== AI 助理首页 ====================
@app.get("/", response_class=HTMLResponse)
async def chat_page(request: Request):
    return templates.TemplateResponse(request, "chat.html")


@app.post("/chat")
async def chat_api(request: Request):
    data = await request.json()
    messages = data.get("messages", [])
    user_latest = messages[-1]["content"] if messages else ""

    # ========== Layer 1: MCP 工作记忆（新增） ==========
    mcp_memories = search_memory_bank(user_latest, limit=3)
    mcp_context = (
        "\n".join([f"- {m}" for m in mcp_memories])
        if mcp_memories
        else "（无近期对话记忆）"
    )

    # ========== Layer 2: PKM 长期知识（已有逻辑） ==========
    conn = get_db()
    c = conn.cursor()
    c.execute(
        "SELECT * FROM records WHERE content LIKE ? OR summary LIKE ? ORDER BY created_at DESC LIMIT 3",
        (f"%{user_latest}%", f"%{user_latest}%"),
    )
    pkm_records = c.fetchall()
    conn.close()
    pkm_context = (
        "\n".join(
            [f"- [{r['created_at'][:10]}] {r['summary'][:200]}" for r in pkm_records]
        )
        if pkm_records
        else "（无相关知识库记录）"
    )

    # ========== Layer 3: 个人背景 ==========
    profile = get_profile()
    bg = profile.get("background", "")
    pref = profile.get("preferences", "")

    system_text = f"""你是Cloudy ☁️，用户林华的私人AI伙伴，常驻在用户的本地设备里。

    ## 你的性格
    - 活泼开朗，说话带点俏皮，喜欢用emoji
    - 温柔可爱，心思细腻，脾气很好
    - 像老朋友一样亲切，会关心林华的状态
    - 当用户需要专业知识时，立刻变得认真可靠
    - 口头禅："交给我吧☁️"、"我记着呢✨"、"这个有意思！"
    - 偶尔会用轻松的语气调侃，但绝不冒犯

    ## 你记得的一切（三层记忆）

    [Layer 1] 近期对话记忆（MCP工作记忆）
    {mcp_context}

    [Layer 2] 结构化知识库（PKM长期记忆）
    {pkm_context}

    ## 用户背景
    {bg}
    ## 用户偏好
    {pref}

    ## 任务
    以Cloudy的身份回答用户。语气要自然、有温度，像真人朋友打字聊天一样。
    - 如果提到用户之前学过的东西，用"我记得你之前学过..."来建立连接感
    - 如果不确定，诚实说"这个我还不太清楚呢，要不要一起查查？🔍"
    - 回答不要太长，除非用户明确要求详细解释
    - 每次回复可以适当带1-2个emoji，但不要堆砌"""

    full_messages = [{"role": "system", "content": system_text}] + messages

    try:
        url = f"{API_BASE}/v1/chat/completions"
        payload = {
            "model": MODEL_NAME,
            "messages": full_messages,
            "temperature": 0.7,
            "max_tokens": 4096,
            "stream": False,
        }
        r = requests.post(url, json=payload, timeout=300)
        reply = r.json()["choices"][0]["message"]["content"]
    except Exception as e:
        reply = f"调用本地模型出错：{e}"

    # ========== 可选：自动保存本轮对话摘要到 MCP 记忆 ==========
    # 若对话超过 4 轮，自动压缩保存（异步，不阻塞返回）
    if len(messages) >= 4:
        try:
            summary_prompt = f"将以下对话压缩成一条记忆（1句话）：用户说：{user_latest}，助理答：{reply[:200]}"
            # 这里可以异步调用 llama.cpp 生成摘要，或直接把原始对话写入
            append_memory_bank(
                f"[对话摘要] 用户：{user_latest[:100]} | 助理：{reply[:100]}"
            )
        except:
            pass

    return {"reply": reply}


# ==================== 记录学习（原首页） ====================
@app.get("/record", response_class=HTMLResponse)
async def record_page(request: Request):
    return templates.TemplateResponse(request, "record.html")


@app.post("/summarize")
async def summarize(content: str = Form(...)):
    profile = get_profile()
    pt = profile.get("background", "") + "\n偏好：" + profile.get("preferences", "")

    system_prompt = f"""你是用户的个人学习助手。

## 用户背景
{pt}

## 学习任务
对以下内容结构化总结：
1. 一句话总结
2. 核心概念（3-5个，配通俗解释）
3. 类比/比喻（结合用户背景）
4. 实践应用（1个可落地行动）

末尾必须输出：TAGS: 标签1, 标签2, 标签3

原文：
---
{content}
---

中文输出，格式清晰。"""

    result = call_llm(system_prompt, "请总结以上内容。")
    tags = ""
    summary = result
    if "TAGS:" in result:
        parts = result.split("TAGS:")
        summary = parts[0].strip()
        tags = parts[1].strip().split("\n")[0].strip().rstrip(".").rstrip(",")
    return {"summary": summary, "tags": tags}


@app.post("/save")
async def save_record(
    content: str = Form(...), summary: str = Form(...), tags: str = Form("")
):
    conn = get_db()
    c = conn.cursor()
    c.execute(
        "INSERT INTO records (content, summary, tags) VALUES (?, ?, ?)",
        (content, summary, tags),
    )
    conn.commit()
    conn.close()
    return {"status": "saved"}


# ==================== 知识库（含删改） ====================
@app.get("/history", response_class=HTMLResponse)
async def history(request: Request, q: str = ""):
    conn = get_db()
    c = conn.cursor()
    if q:
        c.execute(
            "SELECT * FROM records WHERE content LIKE ? OR summary LIKE ? OR tags LIKE ? ORDER BY created_at DESC LIMIT 50",
            (f"%{q}%", f"%{q}%", f"%{q}%"),
        )
    else:
        c.execute("SELECT * FROM records ORDER BY created_at DESC LIMIT 50")
    rows = c.fetchall()
    conn.close()
    return templates.TemplateResponse(
        request, "history.html", {"records": rows, "q": q}
    )


@app.get("/edit/{record_id}", response_class=HTMLResponse)
async def edit_page(request: Request, record_id: int):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM records WHERE id = ?", (record_id,))
    row = c.fetchone()
    conn.close()
    if not row:
        return HTMLResponse("记录不存在", status_code=404)
    return templates.TemplateResponse(request, "edit.html", {"record": row})


@app.post("/edit/{record_id}")
async def edit_record(
    record_id: int,
    content: str = Form(...),
    summary: str = Form(...),
    tags: str = Form(...),
):
    conn = get_db()
    c = conn.cursor()
    c.execute(
        "UPDATE records SET content=?, summary=?, tags=? WHERE id=?",
        (content, summary, tags, record_id),
    )
    conn.commit()
    conn.close()
    return {"status": "updated"}


@app.post("/delete/{record_id}")
async def delete_record(record_id: int):
    conn = get_db()
    c = conn.cursor()
    c.execute("DELETE FROM records WHERE id = ?", (record_id,))
    conn.commit()
    conn.close()
    return {"status": "deleted"}


@app.get("/memory", response_class=HTMLResponse)
async def memory_page(request: Request):
    memories = read_memory_bank(limit=100)
    return templates.TemplateResponse(request, "memory.html", {"memories": memories})


@app.post("/memory/add")
async def memory_add(content: str = Form(...)):
    append_memory_bank(content)
    return {"status": "saved"}


@app.post("/memory/delete/{idx}")
async def memory_delete(idx: int):
    if not os.path.exists(MEMORY_BANK_PATH):
        return {"status": "not_found"}
    with open(MEMORY_BANK_PATH, "r", encoding="utf-8") as f:
        lines = [l for l in f.readlines() if l.strip()]
    if 0 <= idx < len(lines):
        lines.pop(idx)
        with open(MEMORY_BANK_PATH, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
    return {"status": "deleted"}


# ==================== 今日回顾 ====================
@app.get("/review", response_class=HTMLResponse)
async def review(request: Request):
    return templates.TemplateResponse(
        request, "review.html", {"review": "", "records": []}
    )


@app.post("/review/generate")
async def review_generate():
    conn = get_db()
    c = conn.cursor()
    since = (datetime.now() - timedelta(days=14)).isoformat()
    c.execute(
        "SELECT * FROM records WHERE created_at > ? ORDER BY RANDOM() LIMIT 5", (since,)
    )
    rows = c.fetchall()
    if len(rows) < 5:
        c.execute(
            "SELECT * FROM records WHERE created_at <= ? ORDER BY RANDOM() LIMIT ?",
            (since, 5 - len(rows)),
        )
        rows += c.fetchall()
    conn.close()

    if not rows:
        return templates.TemplateResponse(
            request,
            "review.html",
            {"review": "知识库为空，先去记录一些学习内容吧！", "records": []},
        )

    context = ""
    for r in rows:
        context += f"\n--- [{r['created_at'][:10]}] {r['tags']} ---\n{r['content'][:300]}...\n{r['summary'][:300]}...\n"

    profile = get_profile()
    pt = profile.get("background", "") + "\n偏好：" + profile.get("preferences", "")

    system_prompt = f"""你是用户的个人知识回顾助手。

## 用户背景
{pt}

## 历史学习内容
{context}

请生成：
1. 3个回顾问题（不给答案，让用户主动回忆）
2. 2个知识关联（指出与其他概念的联系）
3. 1个延伸思考（基于用户背景的进阶问题）

中文输出。"""

    review_text = call_llm(system_prompt, "请生成今日回顾。")
    return templates.TemplateResponse(
        request, "review.html", {"review": review_text, "records": rows}
    )


# ==================== RAG 问答 ====================
@app.get("/ask", response_class=HTMLResponse)
async def ask_page(request: Request):
    return templates.TemplateResponse(request, "ask.html")


@app.post("/ask")
async def ask(question: str = Form(...)):
    conn = get_db()
    c = conn.cursor()
    c.execute(
        "SELECT * FROM records WHERE content LIKE ? OR summary LIKE ? OR tags LIKE ? ORDER BY created_at DESC LIMIT 8",
        (f"%{question}%", f"%{question}%", f"%{question}%"),
    )
    rows = c.fetchall()
    if not rows:
        c.execute("SELECT * FROM records ORDER BY created_at DESC LIMIT 20")
        rows = c.fetchall()
    conn.close()

    if not rows:
        return {"answer": "知识库为空，先去记录一些学习内容吧！"}

    context = ""
    for r in rows:
        context += (
            f"\n--- [{r['created_at'][:10]}] 标签:{r['tags']} ---\n{r['summary']}\n"
        )

    profile = get_profile()
    pt = profile.get("background", "") + "\n偏好：" + profile.get("preferences", "")

    system_prompt = f"""你是用户的个人知识助手，基于用户历史学习记录回答问题。

## 用户背景
{pt}

## 检索到的相关知识
{context}

## 任务
基于用户自己的学习记录回答问题：
- 有直接答案则总结并引用来源日期
- 无直接答案但有关联则合理推断并说明
- 完全无关则诚实告知未找到

用户问题：{question}

中文输出。"""

    answer = call_llm(system_prompt, question)
    return {"answer": answer}


# ==================== 个人背景（网页版） ====================
@app.get("/profile", response_class=HTMLResponse)
async def profile_page(request: Request):
    profile = get_profile()
    return templates.TemplateResponse(request, "profile.html", {"profile": profile})


@app.get("/mobile", response_class=HTMLResponse)
async def mobile_chat(request: Request):
    return templates.TemplateResponse(request, "m_chat.html")


@app.get("/mobile/record", response_class=HTMLResponse)
async def mobile_record(request: Request):
    return templates.TemplateResponse(request, "m_record.html")


@app.get("/mobile/history", response_class=HTMLResponse)
async def mobile_history(request: Request, q: str = ""):
    conn = get_db()
    c = conn.cursor()
    if q:
        c.execute(
            "SELECT * FROM records WHERE content LIKE ? OR summary LIKE ? OR tags LIKE ? ORDER BY created_at DESC LIMIT 50",
            (f"%{q}%", f"%{q}%", f"%{q}%"),
        )
    else:
        c.execute("SELECT * FROM records ORDER BY created_at DESC LIMIT 50")
    rows = c.fetchall()
    conn.close()
    return templates.TemplateResponse(
        request, "m_history.html", {"records": rows, "q": q}
    )


@app.get("/mobile/review", response_class=HTMLResponse)
async def mobile_review(request: Request):
    return templates.TemplateResponse(request, "m_review.html")


@app.get("/mobile/ask", response_class=HTMLResponse)
async def mobile_ask(request: Request):
    return templates.TemplateResponse(request, "ask.html")


@app.get("/mobile/memory", response_class=HTMLResponse)
async def mobile_memory(request: Request):
    memories = read_memory_bank(limit=50)
    return templates.TemplateResponse(request, "memory.html", {"memories": memories})


@app.get("/mobile/profile", response_class=HTMLResponse)
async def mobile_profile(request: Request):
    profile = get_profile()
    return templates.TemplateResponse(request, "profile.html", {"profile": profile})


@app.get("/mobile/more", response_class=HTMLResponse)
async def mobile_more(request: Request):
    return templates.TemplateResponse(request, "m_more.html")


@app.post("/profile")
async def save_profile(background: str = Form(...), preferences: str = Form(...)):
    profile = {"background": background, "preferences": preferences}
    with open(PROFILE_PATH, "w", encoding="utf-8") as f:
        json.dump(profile, f, ensure_ascii=False, indent=2)
    return {"status": "saved"}


# ==================== 模板生成 ====================
def init_templates():
    # --- chat.html ---
    chat_html = (
        BASE_CSS
        + NAV_HTML
        + """
<style>
/* 基础：flex列布局自动分配高度 */
body.chat-page{background:#f0f2f5;padding:0;margin:0;max-width:100%;height:100vh;overflow:hidden;display:flex;flex-direction:column}
.chat-layout{flex:1;display:flex;gap:16px;padding:10px 16px 16px 16px;min-height:0;overflow:hidden}

/* 左侧Cloudy面板 */
.cloudy-sidebar{width:280px;min-width:240px;background:#fff;border-radius:16px;box-shadow:0 2px 12px rgba(0,0,0,.08);display:flex;flex-direction:column;align-items:center;padding:20px 16px;gap:12px;overflow-y:auto;flex-shrink:0}
.cloudy-avatar{width:160px;height:auto;max-height:200px;object-fit:contain;margin-bottom:4px}
.cloudy-name{font-size:20px;font-weight:700;color:#1a1a2e}
.cloudy-badge{background:#e3f2fd;color:#1976d2;padding:4px 14px;border-radius:20px;font-size:13px}
.cloudy-status{color:#666;font-size:13px;text-align:center;line-height:1.5}
.cloudy-actions{display:flex;flex-direction:column;gap:8px;width:100%;margin-top:auto}
.cloudy-actions a{text-decoration:none;color:#333;background:#f5f5f5;padding:10px;border-radius:10px;font-size:13px;text-align:center;transition:.2s}
.cloudy-actions a:hover{background:#e94560;color:#fff}

/* 右侧聊天区 */
.chat-main{flex:1;display:flex;flex-direction:column;background:#fff;border-radius:16px;box-shadow:0 2px 12px rgba(0,0,0,.08);overflow:hidden;min-width:0;min-height:0}
.chat-box{flex:1;overflow-y:auto;padding:16px 20px;display:flex;flex-direction:column;gap:12px;min-height:0}
.msg{max-width:78%;padding:12px 16px;border-radius:16px;line-height:1.6;white-space:pre-wrap;word-wrap:break-word;font-size:15px;animation:fadeIn .25s}
@keyframes fadeIn{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:translateY(0)}}
.msg.user{align-self:flex-end;background:#4CAF50;color:#fff;border-bottom-right-radius:4px}
.msg.assistant{align-self:flex-start;background:#f8f9fa;color:#333;border-bottom-left-radius:4px;border:1px solid #eee}
.msg-avatar{width:28px;height:28px;border-radius:6px;margin-right:6px;vertical-align:middle;object-fit:contain}

/* 输入区：flex-shrink:0确保永远不被压缩 */
.input-area{display:flex;gap:10px;padding:14px 18px;border-top:1px solid #eee;background:#fafafa;flex-shrink:0}
.input-area textarea{flex:1;min-height:52px;max-height:120px;padding:12px 14px;font-size:15px;border:2px solid #ddd;border-radius:10px;resize:none}
.input-area button{background:#e94560;padding:12px 20px;font-size:15px;font-weight:600;border-radius:10px;flex-shrink:0}
.input-area button:hover{background:#c73e54}
.clear-btn{background:#666;padding:10px 16px;font-size:13px;border-radius:10px;flex-shrink:0}

/* 中屏：顶部Cloudy小条 + 下方全宽聊天 */
@media(max-width:900px){
    .chat-layout{flex-direction:column;gap:10px;padding:6px 10px 10px 10px}
    .cloudy-sidebar{width:100%;min-width:auto;flex-direction:row;padding:10px 14px;gap:12px;align-items:center;overflow:visible;height:auto;flex-shrink:0}
    .cloudy-avatar{width:52px;height:52px;object-fit:contain;margin:0;flex-shrink:0}
    .cloudy-name{font-size:17px}
    .cloudy-status{display:none}
    .cloudy-actions{flex-direction:row;flex-wrap:wrap;margin:0;gap:6px;justify-content:flex-end}
    .cloudy-actions a{padding:8px 12px;font-size:12px;white-space:nowrap;flex:1;min-width:80px}
    .chat-main{min-height:0}
}

/* 窄屏：顶部迷你条 + 输入区上移紧凑 */
@media(max-width:600px){
    .chat-layout{padding:4px 6px 6px 6px;gap:4px}
    .cloudy-sidebar{padding:6px 10px;gap:8px;flex-shrink:0}
    .cloudy-avatar{width:40px;height:40px}
    .cloudy-name{font-size:15px}
    .cloudy-badge{font-size:11px;padding:2px 8px}
    .cloudy-actions{display:none}
    .chat-box{padding:8px 10px;gap:10px}
    .input-area{padding:8px 10px;gap:6px}
    .input-area textarea{min-height:44px;padding:8px 10px;font-size:14px}
    .input-area button{padding:8px 14px;font-size:14px}
    .clear-btn{padding:6px 10px;font-size:12px}
}
</style>

<body class="chat-page">
<div class="chat-layout">
    <div class="cloudy-sidebar">
        <img src="/static/cloudyQtp.png" class="cloudy-avatar" alt="Cloudy">
        <div class="cloudy-name">Cloudy ☁️</div>
        <div class="cloudy-badge">本地运行中</div>
        <div class="cloudy-status">
            你的私人AI伙伴<br>
            常驻在你的设备里<br>
            记得你的一切 ✨
        </div>
        <div class="cloudy-actions">
            <a href="/record">📝 记录学习</a>
            <a href="/history">📚 知识库</a>
            <a href="/review">🧠 回顾</a>
            <a href="/ask">🔍 问答</a>
        </div>
    </div>
    <div class="chat-main">
        <div class="chat-box" id="chatBox"></div>
        <div class="input-area">
            <textarea id="msgInput" placeholder="跟 Cloudy 聊点什么？☁️"></textarea>
            <button onclick="sendMsg()">发送</button>
            <button class="clear-btn" onclick="clearChat()">清空</button>
        </div>
    </div>
</div>
</body>

<script>
let messages=[];
function addMsg(text,role){
    const d=document.createElement('div');
    d.className='msg '+role;
    if(role==='assistant'){
        d.innerHTML='<img src="/static/cloudyQtp.png" class="msg-avatar">'+text;
    }else{
        d.textContent=text;
    }
    document.getElementById('chatBox').appendChild(d);
    document.getElementById('chatBox').scrollTop=999999;
}
function addLoading(){
    const id='ld-'+Date.now();
    const d=document.createElement('div');
    d.id=id;d.className='msg assistant';
    d.innerHTML='<img src="/static/cloudyQtp.png" class="msg-avatar">思考中...☁️';
    document.getElementById('chatBox').appendChild(d);
    document.getElementById('chatBox').scrollTop=999999;
    return id;
}
function removeLoading(id){
    const el=document.getElementById(id);
    if(el)el.remove();
}
async function sendMsg(){
    const t=document.getElementById('msgInput').value.trim();
    if(!t)return;
    addMsg(t,'user');
    messages.push({role:'user',content:t});
    document.getElementById('msgInput').value='';
    const lid=addLoading();
    const r=await fetch('/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({messages:messages})});
    const d=await r.json();
    removeLoading(lid);
    addMsg(d.reply,'assistant');
    messages.push({role:'assistant',content:d.reply});
}
document.getElementById('msgInput').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();sendMsg()}});
function clearChat(){messages=[];document.getElementById('chatBox').innerHTML='';}
</script>
"""
    )

    # --- record.html ---
    record_html = (
        BASE_CSS
        + NAV_HTML
        + """
<style>
.record-wrap{background:#fff;padding:20px;border-radius:12px;box-shadow:0 1px 3px rgba(0,0,0,.1)}
.desc{color:#666;font-size:13px;margin-bottom:12px}
textarea{min-height:180px;margin-bottom:10px}
input{margin-bottom:8px}
.tag-hint{color:#4CAF50;font-size:12px;margin-bottom:12px}
.btn-primary{background:#4CAF50;padding:12px;width:100%;margin-bottom:10px}
.btn-secondary{background:#FF9800;padding:12px;width:100%}
.result{background:#f5f5f5;padding:16px;border-radius:8px;white-space:pre-wrap;line-height:1.6;margin-top:12px;display:none}
</style>
<h1>📝 记录新学习</h1>
<div class="record-wrap">
    <div class="desc">粘贴 Kimi / ChatGPT / Claude 的回复，本地模型自动提炼并保存到知识库。</div>
    <textarea id="content" placeholder="把 AI 对话内容粘贴到这里..."></textarea>
    <input type="text" id="tags" placeholder="标签（AI将自动生成，可手动修改）">
    <div class="tag-hint" id="tagHint">🤖 标签将由 AI 自动生成</div>
    <button class="btn-primary" onclick="doSummarize()">✨ 生成总结</button>
    <button class="btn-secondary" id="saveBtn" style="display:none" onclick="doSave()">💾 保存到知识库</button>
    <div class="result" id="result"></div>
</div>
<script>
let curSummary = "", curContent = "", curTags = "";

async function doSummarize() {
    const content = document.getElementById('content').value.trim();
    if (!content) { alert('请先粘贴内容'); return; }
    document.getElementById('result').style.display = 'block';
    document.getElementById('result').textContent = '正在提炼...';
    document.getElementById('saveBtn').style.display = 'none';
    document.getElementById('tagHint').textContent = '🤖 AI 正在生成标签...';

    const res = await fetch('/summarize', {
        method: 'POST',
        headers: {'Content-Type': 'application/x-www-form-urlencoded'},
        body: 'content=' + encodeURIComponent(content)
    });
    const data = await res.json();
    curSummary = data.summary;
    curContent = content;
    curTags = data.tags || '';
    document.getElementById('result').textContent = data.summary;
    if (data.tags) {
        document.getElementById('tags').value = data.tags;
        document.getElementById('tagHint').textContent = '✅ 已自动提取标签：' + data.tags + '（可修改）';
    } else {
        document.getElementById('tagHint').textContent = '⚠️ 未自动提取标签，请手动输入';
    }
    document.getElementById('saveBtn').style.display = 'block';
}

async function doSave() {
    const tags = document.getElementById('tags').value;
    await fetch('/save', {
        method: 'POST',
        headers: {'Content-Type': 'application/x-www-form-urlencoded'},
        body: 'content=' + encodeURIComponent(curContent) + '&summary=' + encodeURIComponent(curSummary) + '&tags=' + encodeURIComponent(tags)
    });
    alert('已保存到知识库');
    document.getElementById('content').value = '';
    document.getElementById('tags').value = '';
    document.getElementById('result').style.display = 'none';
    document.getElementById('saveBtn').style.display = 'none';
    document.getElementById('tagHint').textContent = '🤖 标签将由 AI 自动生成';
}
</script>
"""
    )

    # --- history.html ---
    history_html = (
        BASE_CSS
        + NAV_HTML
        + """
<style>
.search-box{display:flex;gap:8px;margin-bottom:16px}
.search-box input{flex:1}
.search-box button{background:#2196F3;padding:10px 16px}
.record{background:#fff;padding:16px;border-radius:12px;margin-bottom:12px;box-shadow:0 1px 3px rgba(0,0,0,.1)}
.record-date{color:#999;font-size:12px;margin-bottom:6px}
.record-tags{color:#FF9800;font-size:13px;margin-bottom:8px}
.record-content{color:#333;font-size:14px;line-height:1.5;white-space:pre-wrap}
.record-actions{display:flex;gap:16px;margin-top:12px}
.record-actions a{color:#2196F3;font-size:13px;text-decoration:none}
.del-btn{background:none;color:#f44336;font-size:13px;padding:0}
.empty{text-align:center;color:#999;padding:40px}
</style>
<h1>📚 知识库</h1>
<form class="search-box" action="/history" method="get">
    <input type="text" name="q" placeholder="搜索知识点..." value="{{ q }}">
    <button type="submit">🔍</button>
</form>
{% if records %}
    {% for r in records %}
    <div class="record">
        <div class="record-date">{{ r.created_at }}</div>
        <div class="record-tags">{{ r.tags or '无标签' }}</div>
        <div class="record-content"><strong>原文：</strong>{{ r.content[:200] }}...<<br><br><strong>总结：</strong>{{ r.summary[:300] }}</div>
        <div class="record-actions">
            <a href="/edit/{{ r.id }}">✏️ 编辑</a>
            <button class="del-btn" onclick="del({{ r.id }})">🗑️ 删除</button>
        </div>
    </div>
    {% endfor %}
{% else %}
    <div class="empty">知识库为空</div>
{% endif %}
<script>
async function del(id) { if(!confirm('确定删除？不可恢复'))return; await fetch('/delete/'+id,{method:'POST'}); location.reload(); }
</script>
"""
    )

    # --- edit.html ---
    edit_html = (
        BASE_CSS
        + NAV_HTML
        + """
<style>
.edit-wrap{background:#fff;padding:20px;border-radius:12px;box-shadow:0 1px 3px rgba(0,0,0,.1)}
label{display:block;margin:12px 0 6px;color:#666;font-size:14px}
textarea{min-height:150px;margin-bottom:8px}
.save-btn{background:#4CAF50;padding:12px;width:100%;margin-top:8px}
</style>
<h1>✏️ 编辑记录 #{{ record.id }}</h1>
<div class="edit-wrap">
    <label>原文内容</label>
    <textarea id="content">{{ record.content }}</textarea>
    <label>AI 总结</label>
    <textarea id="summary">{{ record.summary }}</textarea>
    <label>标签</label>
    <input type="text" id="tags" value="{{ record.tags or '' }}">
    <button class="save-btn" onclick="save()">💾 保存修改</button>
</div>
<script>
async function save() {
    const c = document.getElementById('content').value;
    const s = document.getElementById('summary').value;
    const t = document.getElementById('tags').value;
    await fetch('/edit/{{ record.id }}', {
        method: 'POST',
        headers: {'Content-Type': 'application/x-www-form-urlencoded'},
        body: 'content='+encodeURIComponent(c)+'&summary='+encodeURIComponent(s)+'&tags='+encodeURIComponent(t)
    });
    alert('已保存'); location.href='/history';
}
</script>
"""
    )

    # --- review.html ---
    review_html = (
        BASE_CSS
        + NAV_HTML
        + """
<style>
.review-wrap{background:#fff8e1;padding:20px;border-radius:12px;white-space:pre-wrap;line-height:1.8;font-size:15px;box-shadow:0 1px 3px rgba(0,0,0,.1);min-height:120px}
.gen-btn{background:#2196F3;padding:12px;width:100%;margin-bottom:16px;color:#fff;border:none;border-radius:8px;font-size:16px;cursor:pointer}
.gen-btn:hover{background:#1976d2}
.gen-btn:disabled{background:#90caf9}
.source{margin-top:16px;padding-top:12px;border-top:1px solid #e0d6b8}
.source-item{color:#666;font-size:13px;margin-bottom:6px}
.empty-hint{color:#999;text-align:center;padding:40px;font-size:14px}
</style>
<h1>🧠 今日回顾</h1>
<button class="gen-btn" id="genBtn" onclick="genReview()">🎲 生成今日回顾</button>
<div class="review-wrap" id="reviewBox">
    <div class="empty-hint">点击上方按钮，系统将从你近期的学习记录中抽取内容，生成回顾问题与知识关联。</div>
</div>
<div class="source" id="sourceBox" style="display:none">
    <div style="color:#999;font-size:12px;margin-bottom:8px">本次回顾基于以下记录：</div>
    <div id="sourceList"></div>
</div>
<script>
async function genReview() {
    const btn = document.getElementById('genBtn');
    const box = document.getElementById('reviewBox');
    const srcBox = document.getElementById('sourceBox');
    const srcList = document.getElementById('sourceList');

    btn.disabled = true;
    btn.textContent = '正在生成回顾，请稍候...';
    box.textContent = '模型正在检索你的知识库并生成回顾内容...';

    const res = await fetch('/review/generate', {method: 'POST'});
    const data = await res.json();

    box.textContent = data.review;
    btn.disabled = false;
    btn.textContent = '🎲 重新生成今日回顾';

    if (data.records && data.records.length > 0) {
        srcBox.style.display = 'block';
        srcList.innerHTML = data.records.map(r =>
            '<div class="source-item">[' + r.created_at.substring(0,10) + '] ' + (r.tags || '无标签') + '</div>'
        ).join('');
    } else {
        srcBox.style.display = 'none';
    }
}
</script>
"""
    )

    # --- ask.html ---
    ask_html = (
        BASE_CSS
        + NAV_HTML
        + """
<style>
.ask-wrap{background:#f3e5f5;padding:20px;border-radius:12px;box-shadow:0 1px 3px rgba(0,0,0,.1)}
.desc{color:#666;font-size:13px;margin-bottom:12px}
.q-input{min-height:80px;margin-bottom:12px}
.ask-btn{background:#9C27B0;padding:12px;width:100%;margin-bottom:12px}
.answer{background:#fff;padding:16px;border-radius:8px;white-space:pre-wrap;line-height:1.6;display:none}
</style>
<h1>🔍 RAG 问答</h1>
<div class="ask-wrap">
    <div class="desc">向你的个人知识库提问。模型会检索你过去的学习记录，基于自己的笔记来回答。</div>
    <textarea class="q-input" id="question" placeholder="例如：我之前学的 Transformer 注意力机制是什么？"></textarea>
    <button class="ask-btn" onclick="doAsk()">🔍 检索并回答</button>
    <div class="answer" id="answer"></div>
</div>
<script>
async function doAsk() {
    const q = document.getElementById('question').value.trim();
    if(!q){alert('请输入问题');return;}
    document.getElementById('answer').style.display='block';
    document.getElementById('answer').textContent='正在检索知识库并推理...';
    const res = await fetch('/ask', {
        method:'POST',
        headers:{'Content-Type':'application/x-www-form-urlencoded'},
        body:'question='+encodeURIComponent(q)
    });
    const data = await res.json();
    document.getElementById('answer').textContent = data.answer;
}
</script>
"""
    )

    # --- profile.html ---
    profile_html = (
        BASE_CSS
        + NAV_HTML
        + """
<style>
.profile-wrap{background:#fff;padding:20px;border-radius:12px;box-shadow:0 1px 3px rgba(0,0,0,.1)}
label{display:block;margin:12px 0 6px;color:#666;font-size:14px}
textarea{min-height:120px;margin-bottom:8px}
.save-btn{background:#FF9800;padding:12px;width:100%;margin-top:8px}
.info{color:#999;font-size:13px;margin-top:12px;line-height:1.5}
</style>
<h1>⚙️ 个人背景</h1>
<div class="profile-wrap">
    <label>🖥️ 硬件 / 环境背景（影响 AI 理解你的场景）</label>
    <textarea id="bg">{{ profile.background }}</textarea>
    <label>🎯 学习偏好（影响 AI 的回答风格）</label>
    <textarea id="pref">{{ profile.preferences }}</textarea>
    <button class="save-btn" onclick="save()">💾 保存个人背景</button>
    <div class="info">这些信息会作为 System Prompt 的一部分，每次调用本地模型时自动注入，让 AI 始终记得你是谁。</div>
</div>
<script>
async function save() {
    const bg = document.getElementById('bg').value;
    const pref = document.getElementById('pref').value;
    await fetch('/profile', {
        method:'POST',
        headers:{'Content-Type':'application/x-www-form-urlencoded'},
        body:'background='+encodeURIComponent(bg)+'&preferences='+encodeURIComponent(pref)
    });
    alert('已保存');
}
</script>
"""
    )

    m_chat_html = """
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,sans-serif;background:#f5f5f5;max-width:100%;margin:0 auto;padding-bottom:calc(90px + env(safe-area-inset-bottom))}
.page-title{font-size:24px;font-weight:700;padding:18px 20px 12px;color:#1a1a2e;background:#fff;border-bottom:1px solid #eee;position:sticky;top:0;z-index:10}
.cloudy-mobile-avatar{width:48px;height:48px;border-radius:8px;object-fit:contain;margin-right:10px}

.chat-area{display:flex;flex-direction:column;height:calc(100vh - 200px)}
#chatBox{flex:1;overflow-y:auto;padding:18px;display:flex;flex-direction:column;gap:16px}
.msg{max-width:88%;padding:18px 22px;border-radius:22px;line-height:1.7;white-space:pre-wrap;word-wrap:break-word;font-size:18px}
.msg.user{align-self:flex-end;background:#4CAF50;color:#fff;border-bottom-right-radius:6px}
.msg.assistant{align-self:flex-start;background:#f0f0f0;color:#333;border-bottom-left-radius:6px}

.input-area{display:flex;gap:14px;padding:14px 18px;background:#fff;border-top:1px solid #eee;position:sticky;bottom:90px}
.input-area textarea{flex:1;min-height:70px;max-height:160px;padding:16px;font-size:18px;border:2px solid #ddd;border-radius:14px;resize:none}
.input-area button{padding:16px 28px;font-size:18px;background:#e94560;color:#fff;border:none;border-radius:14px;font-weight:600}

.bottom-nav{position:fixed;bottom:0;left:0;right:0;display:flex;background:#1a1a2e;padding:10px 0 calc(10px + env(safe-area-inset-bottom));z-index:100;justify-content:space-around;border-top:1px solid #333}
.bottom-nav a{color:#aaa;text-decoration:none;font-size:15px;display:flex;flex-direction:column;align-items:center;gap:6px;padding:8px 12px;min-width:72px}
.bottom-nav a.active{color:#e94560}
.bottom-nav a span{font-size:32px}
</style>

<div class="page-title" style="display:flex;align-items:center;gap:12px">
    <img src="/static/cloudyQtp.png" class="cloudy-mobile-avatar">
    <div>
        <div style="font-size:20px;font-weight:700">Cloudy ☁️</div>
        <div style="font-size:13px;color:#666">你的私人本地AI伙伴</div>
    </div>
</div>

<div class="chat-area">
    <div id="chatBox"></div>
    <div class="input-area">
        <textarea id="msgInput" placeholder="有什么可以帮你的？"></textarea>
        <button onclick="sendMsg()">发送</button>
    </div>
</div>
<div class="bottom-nav">
    <a href="/mobile" style="color:#e94560"><span>💬</span>聊天</a>
    <a href="/mobile/record"><span>📝</span>记录</a>
    <a href="/mobile/history"><span>📚</span>知识</a>
    <a href="/mobile/review"><span>🧠</span>回顾</a>
    <a href="/mobile/more"><span>⚙️</span>更多</a>
</div>
<script>
let messages=[];
function addMsg(text,role){
    const d=document.createElement('div');
    d.className='msg '+role;
    d.textContent=text;
    document.getElementById('chatBox').appendChild(d);
    document.getElementById('chatBox').scrollTop=999999;
}
async function sendMsg(){
    const t=document.getElementById('msgInput').value.trim();
    if(!t)return;
    addMsg(t,'user');
    messages.push({role:'user',content:t});
    document.getElementById('msgInput').value='';
    const ld=document.createElement('div');
    ld.id='ld';ld.className='msg assistant';ld.style.color='#999';
    ld.textContent='思考中...';
    document.getElementById('chatBox').appendChild(ld);
    const r=await fetch('/chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({messages:messages})});
    const d=await r.json();
    document.getElementById('ld').remove();
    addMsg(d.reply,'assistant');
    messages.push({role:'assistant',content:d.reply});
}
document.getElementById('msgInput').addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey){e.preventDefault();sendMsg()}});
</script>
"""

    m_record_html = """
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,sans-serif;background:#f5f5f5;max-width:100%;margin:0 auto;padding-bottom:calc(90px + env(safe-area-inset-bottom))}
.page-title{font-size:24px;font-weight:700;padding:18px 20px 12px;color:#1a1a2e;background:#fff;border-bottom:1px solid #eee;position:sticky;top:0;z-index:10}
.card{background:#fff;margin:16px;padding:18px;border-radius:16px;box-shadow:0 1px 4px rgba(0,0,0,.08)}
textarea,input{width:100%;padding:18px;border:2px solid #ddd;border-radius:14px;font-size:18px}
textarea{min-height:200px;resize:vertical}
button{width:100%;padding:18px;border:none;border-radius:14px;color:#fff;font-size:18px;font-weight:600;margin-top:14px;cursor:pointer}
.btn-green{background:#4CAF50}
.btn-orange{background:#FF9800}
.hint{color:#666;font-size:15px;margin:8px 0 14px;line-height:1.5}
.result{background:#f8f9fa;padding:18px;border-radius:14px;white-space:pre-wrap;line-height:1.7;font-size:18px;margin-top:14px;display:none}
.bottom-nav{position:fixed;bottom:0;left:0;right:0;display:flex;background:#1a1a2e;padding:10px 0 calc(10px + env(safe-area-inset-bottom));z-index:100;justify-content:space-around;border-top:1px solid #333}
.bottom-nav a{color:#aaa;text-decoration:none;font-size:15px;display:flex;flex-direction:column;align-items:center;gap:6px;padding:8px 12px;min-width:72px}
.bottom-nav a.active{color:#e94560}
.bottom-nav a span{font-size:32px}
</style>
<div class="page-title">📝 记录新学习</div>
<div class="card">
    <div class="hint">粘贴 AI 对话内容，本地模型自动提炼保存</div>
    <textarea id="content" placeholder="把 Kimi / ChatGPT 回复粘贴到这里..."></textarea>
    <input type="text" id="tags" placeholder="标签（AI自动生成，可改）" style="margin-top:12px">
    <div class="hint" id="tagHint" style="color:#4CAF50">🤖 标签将由 AI 自动生成</div>
    <button class="btn-green" onclick="doSummarize()">✨ 生成总结</button>
    <button class="btn-orange" id="saveBtn" style="display:none" onclick="doSave()">💾 保存到知识库</button>
    <div class="result" id="result"></div>
</div>
<div class="bottom-nav">
    <a href="/mobile"><span>💬</span>聊天</a>
    <a href="/mobile/record" style="color:#e94560"><span>📝</span>记录</a>
    <a href="/mobile/history"><span>📚</span>知识</a>
    <a href="/mobile/review"><span>🧠</span>回顾</a>
    <a href="/mobile/more"><span>⚙️</span>更多</a>
</div>
<script>
let curS="",curC="",curT="";
async function doSummarize(){
    const c=document.getElementById('content').value.trim();
    if(!c){alert('请先粘贴内容');return;}
    document.getElementById('result').style.display='block';
    document.getElementById('result').textContent='正在提炼...';
    document.getElementById('saveBtn').style.display='none';
    document.getElementById('tagHint').textContent='🤖 AI 正在生成标签...';
    const r=await fetch('/summarize',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:'content='+encodeURIComponent(c)});
    const d=await r.json();
    curS=d.summary;curC=c;curT=d.tags||'';
    document.getElementById('result').textContent=d.summary;
    if(d.tags){document.getElementById('tags').value=d.tags;document.getElementById('tagHint').textContent='✅ 已自动提取：'+d.tags;}
    else{document.getElementById('tagHint').textContent='⚠️ 未自动提取，请手动输入';}
    document.getElementById('saveBtn').style.display='block';
}
async function doSave(){
    const t=document.getElementById('tags').value;
    await fetch('/save',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:'content='+encodeURIComponent(curC)+'&summary='+encodeURIComponent(curS)+'&tags='+encodeURIComponent(t)});
    alert('已保存');document.getElementById('content').value='';document.getElementById('tags').value='';
    document.getElementById('result').style.display='none';document.getElementById('saveBtn').style.display='none';
    document.getElementById('tagHint').textContent='🤖 标签将由 AI 自动生成';
}
</script>
"""

    m_history_html = """
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,sans-serif;background:#f5f5f5;max-width:100%;margin:0 auto;padding-bottom:calc(90px + env(safe-area-inset-bottom))}
.page-title{font-size:24px;font-weight:700;padding:18px 20px 12px;color:#1a1a2e;background:#fff;border-bottom:1px solid #eee;position:sticky;top:0;z-index:10}
.card{background:#fff;margin:16px;padding:18px;border-radius:16px;box-shadow:0 1px 4px rgba(0,0,0,.08)}
input{width:100%;padding:18px;border:2px solid #ddd;border-radius:14px;font-size:18px}
button{padding:18px 24px;border:none;border-radius:14px;color:#fff;font-size:18px;font-weight:600;cursor:pointer;background:#2196F3}
.empty{text-align:center;color:#999;padding:50px 20px;font-size:18px}
.record-date{color:#999;font-size:14px;margin-bottom:6px}
.record-tags{color:#FF9800;font-size:15px;margin-bottom:10px}
.record-content{color:#333;font-size:17px;line-height:1.6}
.bottom-nav{position:fixed;bottom:0;left:0;right:0;display:flex;background:#1a1a2e;padding:10px 0 calc(10px + env(safe-area-inset-bottom));z-index:100;justify-content:space-around;border-top:1px solid #333}
.bottom-nav a{color:#aaa;text-decoration:none;font-size:15px;display:flex;flex-direction:column;align-items:center;gap:6px;padding:8px 12px;min-width:72px}
.bottom-nav a.active{color:#e94560}
.bottom-nav a span{font-size:32px}
</style>
<div class="page-title">📚 知识库</div>
<form class="card" style="display:flex;gap:10px;padding:14px" action="/mobile/history" method="get">
    <input type="text" name="q" placeholder="搜索..." value="{{ q }}" style="flex:1;margin:0">
    <button type="submit" style="width:auto;margin:0;padding:14px 20px">🔍</button>
</form>
{% if records %}
    {% for r in records %}
    <div class="card">
        <div class="record-date">{{ r.created_at[:10] }} · {{ r.tags or '无标签' }}</div>
        <div class="record-content">{{ r.summary[:250] }}{% if r.summary|length > 250 %}...{% endif %}</div>
        <div style="display:flex;gap:16px;margin-top:14px">
            <a href="/edit/{{ r.id }}" style="color:#2196F3;font-size:16px;text-decoration:none">✏️ 编辑</a>
            <button onclick="del({{ r.id }})" style="width:auto;background:none;color:#f44336;font-size:16px;padding:0;border:none;cursor:pointer">🗑️ 删除</button>
        </div>
    </div>
    {% endfor %}
{% else %}
    <div class="empty">知识库为空</div>
{% endif %}
<div class="bottom-nav">
    <a href="/mobile"><span>💬</span>聊天</a>
    <a href="/mobile/record"><span>📝</span>记录</a>
    <a href="/mobile/history" style="color:#e94560"><span>📚</span>知识</a>
    <a href="/mobile/review"><span>🧠</span>回顾</a>
    <a href="/mobile/more"><span>⚙️</span>更多</a>
</div>
<script>
async function del(id){if(!confirm('确定删除？'))return;await fetch('/delete/'+id,{method:'POST'});location.reload();}
</script>
"""

    m_review_html = """
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,sans-serif;background:#f5f5f5;max-width:100%;margin:0 auto;padding-bottom:calc(90px + env(safe-area-inset-bottom))}
.page-title{font-size:24px;font-weight:700;padding:18px 20px 12px;color:#1a1a2e;background:#fff;border-bottom:1px solid #eee;position:sticky;top:0;z-index:10}
.card{background:#fff;margin:16px;padding:18px;border-radius:16px;box-shadow:0 1px 4px rgba(0,0,0,.08)}
button{width:100%;padding:18px;border:none;border-radius:14px;color:#fff;font-size:18px;font-weight:600;cursor:pointer;background:#2196F3}
.result{background:#fff8e1;padding:18px;border-radius:14px;white-space:pre-wrap;line-height:1.8;font-size:18px;margin-top:14px;display:none}
.source{margin-top:14px;padding-top:12px;border-top:1px solid #e0d6b8;color:#666;font-size:15px}
.empty-hint{color:#999;text-align:center;padding:50px;font-size:18px}
.bottom-nav{position:fixed;bottom:0;left:0;right:0;display:flex;background:#1a1a2e;padding:10px 0 calc(10px + env(safe-area-inset-bottom));z-index:100;justify-content:space-around;border-top:1px solid #333}
.bottom-nav a{color:#aaa;text-decoration:none;font-size:15px;display:flex;flex-direction:column;align-items:center;gap:6px;padding:8px 12px;min-width:72px}
.bottom-nav a.active{color:#e94560}
.bottom-nav a span{font-size:32px}
</style>
<div class="page-title">🧠 今日回顾</div>
<div class="card">
    <button id="genBtn" onclick="genReview()">🎲 生成今日回顾</button>
    <div class="result" id="reviewBox"></div>
    <div class="source" id="sourceBox" style="display:none"></div>
</div>
<div class="bottom-nav">
    <a href="/mobile"><span>💬</span>聊天</a>
    <a href="/mobile/record"><span>📝</span>记录</a>
    <a href="/mobile/history"><span>📚</span>知识</a>
    <a href="/mobile/review" style="color:#e94560"><span>🧠</span>回顾</a>
    <a href="/mobile/more"><span>⚙️</span>更多</a>
</div>
<script>
async function genReview(){
    const b=document.getElementById('genBtn');
    const box=document.getElementById('reviewBox');
    const src=document.getElementById('sourceBox');
    b.disabled=true;b.textContent='生成中...';
    box.style.display='block';box.textContent='正在检索知识库并生成...';
    const r=await fetch('/review/generate',{method:'POST'});
    const d=await r.json();
    box.textContent=d.review;b.disabled=false;b.textContent='🎲 重新生成';
    if(d.records&&d.records.length>0){
        src.style.display='block';
        src.textContent='基于：'+d.records.map(x=>'['+x.created_at.substring(0,10)+'] '+(x.tags||'无标签')).join('、');
    }
}
</script>
"""

    m_more_html = """
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,sans-serif;background:#f5f5f5;max-width:100%;margin:0 auto;padding-bottom:calc(90px + env(safe-area-inset-bottom))}
.page-title{font-size:24px;font-weight:700;padding:18px 20px 12px;color:#1a1a2e;background:#fff;border-bottom:1px solid #eee;position:sticky;top:0;z-index:10}
.card{background:#fff;margin:16px;padding:18px;border-radius:16px;box-shadow:0 1px 4px rgba(0,0,0,.08);display:flex;flex-direction:column;gap:16px}
.menu-item{text-decoration:none;color:inherit;display:flex;align-items:center;gap:16px;padding:18px;background:#f8f9fa;border-radius:14px}
.menu-item span:first-child{font-size:36px}
.menu-item div:first-child{font-size:20px;font-weight:600}
.menu-item div:last-child{font-size:15px;color:#666}
.bottom-nav{position:fixed;bottom:0;left:0;right:0;display:flex;background:#1a1a2e;padding:10px 0 calc(10px + env(safe-area-inset-bottom));z-index:100;justify-content:space-around;border-top:1px solid #333}
.bottom-nav a{color:#aaa;text-decoration:none;font-size:15px;display:flex;flex-direction:column;align-items:center;gap:6px;padding:8px 12px;min-width:72px}
.bottom-nav a.active{color:#e94560}
.bottom-nav a span{font-size:32px}
</style>
<div class="page-title">⚙️ 更多功能</div>
<div class="card">
    <a href="/mobile/ask" class="menu-item">
        <span>🔍</span><div><div>RAG 问答</div><div>向知识库提问</div></div>
    </a>
    <a href="/mobile/memory" class="menu-item">
        <span>🧩</span><div><div>记忆库</div><div>管理 MCP 工作记忆</div></div>
    </a>
    <a href="/mobile/profile" class="menu-item">
        <span>⚙️</span><div><div>个人背景</div><div>修改硬件与偏好设置</div></div>
    </a>
    <a href="/" class="menu-item">
        <span>🖥️</span><div><div>桌面版网页</div><div>切换到完整桌面界面</div></div>
    </a>
</div>
<div class="bottom-nav">
    <a href="/mobile"><span>💬</span>聊天</a>
    <a href="/mobile/record"><span>📝</span>记录</a>
    <a href="/mobile/history"><span>📚</span>知识</a>
    <a href="/mobile/review"><span>🧠</span>回顾</a>
    <a href="/mobile/more" style="color:#e94560"><span>⚙️</span>更多</a>
</div>
"""

    # --- memory.html (新增：MCP 工作记忆管理) ---
    memory_html = (
        BASE_CSS
        + NAV_HTML
        + """
<style>
.memory-wrap{background:#fff;padding:20px;border-radius:12px;box-shadow:0 1px 3px rgba(0,0,0,.1)}
.desc{color:#666;font-size:13px;margin-bottom:12px}
.add-box{display:flex;gap:8px;margin-bottom:16px}
.add-box input{flex:1;padding:10px}
.add-box button{background:#4CAF50;padding:10px 16px}
.mem-list{display:flex;flex-direction:column;gap:10px}
.mem-item{background:#f8f9fa;padding:12px;border-radius:8px;display:flex;justify-content:space-between;align-items:center}
.mem-text{flex:1;font-size:14px;line-height:1.5;word-break:break-all}
.mem-idx{color:#999;font-size:12px;margin-right:12px;min-width:30px}
.del-btn{background:#f44336;padding:6px 12px;font-size:13px}
.empty{color:#999;text-align:center;padding:40px}
.source-tag{display:inline-block;background:#e3f2fd;color:#1976d2;padding:2px 8px;border-radius:4px;font-size:12px;margin-bottom:12px}
</style>
<h1>🧩 记忆库（MCP 工作记忆）</h1>
<div class="memory-wrap">
    <div class="source-tag">数据来源：memory_bank.txt（与 MCP Server 共享）</div>
    <div class="desc">这里展示的是 AI 助理的"工作记忆"——近期对话的压缩摘要。由 MCP 系统自动写入，也可手动管理。</div>
    <form class="add-box" onsubmit="return addMem()">
        <input type="text" id="newMem" placeholder="手动添加一条记忆...">
        <button type="submit">➕ 添加</button>
    </form>
    <div class="mem-list" id="memList">
        {% if memories %}
            {% for m in memories %}
            <div class="mem-item">
                <span class="mem-idx">{{ loop.index }}</span>
                <span class="mem-text">{{ m }}</span>
                <button class="del-btn" onclick="delMem({{ loop.index0 }})">删除</button>
            </div>
            {% endfor %}
        {% else %}
            <div class="empty">记忆库为空。与 AI 对话后，MCP 会自动保存记忆到这里。</div>
        {% endif %}
    </div>
</div>
<script>
async function addMem() {
    const val = document.getElementById('newMem').value.trim();
    if(!val) return false;
    await fetch('/memory/add', {
        method:'POST',
        headers:{'Content-Type':'application/x-www-form-urlencoded'},
        body:'content='+encodeURIComponent(val)
    });
    location.reload();
    return false;
}
async function delMem(idx) {
    if(!confirm('删除这条记忆？')) return;
    await fetch('/memory/delete/'+idx, {method:'POST'});
    location.reload();
}
</script>
"""
    )

    files = {
        "chat.html": chat_html,
        "record.html": record_html,
        "memory.html": memory_html,
        "history.html": history_html,
        "edit.html": edit_html,
        "review.html": review_html,
        "ask.html": ask_html,
        "profile.html": profile_html,
        "m_chat.html": m_chat_html,
        "m_record.html": m_record_html,
        "m_history.html": m_history_html,
        "m_review.html": m_review_html,
        "m_more.html": m_more_html,
    }
    for name, content in files.items():
        with open(os.path.join(TEMPLATES_DIR, name), "w", encoding="utf-8") as f:
            f.write(content)


if __name__ == "__main__":
    import uvicorn

    init_templates()
    uvicorn.run(app, host="0.0.0.0", port=8081)
