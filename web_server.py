from fastapi import FastAPI, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
import sqlite3
import json
import requests
import os
from datetime import datetime, timedelta

# ==================== 配置 ====================
API_BASE = "http://localhost:8080"
MODEL_NAME = "qwen2.5-7b-q4"
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "learning_data")
DB_PATH = os.path.join(DATA_DIR, "knowledge.db")
PROFILE_PATH = os.path.join(DATA_DIR, "profile.json")

app = FastAPI(title="个人学习回顾助手 - RAG版")

TEMPLATES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")
os.makedirs(TEMPLATES_DIR, exist_ok=True)
templates = Jinja2Templates(directory=TEMPLATES_DIR)

# ==================== 数据库 ====================
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def get_profile():
    if os.path.exists(PROFILE_PATH):
        with open(PROFILE_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    return {"background": "", "preferences": ""}

def call_llm(system_prompt: str, user_prompt: str) -> str:
    try:
        url = f"{API_BASE}/v1/chat/completions"
        payload = {
            "model": MODEL_NAME,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": 0.7,
            "max_tokens": 4096,
            "stream": False
        }
        r = requests.post(url, json=payload, timeout=300)
        data = r.json()
        return data["choices"][0]["message"]["content"]
    except Exception as e:
        return f"调用模型出错：{e}"

# ==================== 页面路由 ====================
@app.get("/", response_class=HTMLResponse)
async def index(request: Request):
    return templates.TemplateResponse(request, "index.html")

@app.post("/summarize")
async def summarize(content: str = Form(...)):
    profile = get_profile()
    profile_text = profile.get("background", "") + "\n偏好：" + profile.get("preferences", "")

    system_prompt = f"""你是用户的个人学习助手。用户会粘贴他与AI对话的学习内容，请你深度提炼。

## 用户背景
{profile_text}

## 学习任务
请对以下内容进行结构化总结：
1. **一句话总结**：核心主旨
2. **核心概念**（3-5个）：每个配 1 句通俗解释
3. **类比/比喻**：用用户背景相关的场景做类比
4. **实践应用**：1个可落地的下一步行动

请在回答末尾单独一行输出：
TAGS: 标签1, 标签2, 标签3

原文内容：
---
{content}
---

请用中文输出，格式清晰。"""

    result = call_llm(system_prompt, "请总结以上内容。")

    # 自动解析标签
    tags = ""
    if "TAGS:" in result:
        parts = result.split("TAGS:")
        summary_text = parts[0].strip()
        tags = parts[1].strip().split("\n")[0].strip().rstrip('.')
    else:
        summary_text = result

    return {"summary": summary_text, "tags": tags}

@app.post("/save")
async def save_record(content: str = Form(...), summary: str = Form(...), tags: str = Form("")):
    conn = get_db()
    c = conn.cursor()
    c.execute("INSERT INTO records (content, summary, tags) VALUES (?, ?, ?)",
              (content, summary, tags))
    conn.commit()
    conn.close()
    return {"status": "saved"}

# ==================== 知识库（含删改） ====================
@app.get("/history", response_class=HTMLResponse)
async def history(request: Request, q: str = ""):
    conn = get_db()
    c = conn.cursor()
    if q:
        c.execute("SELECT * FROM records WHERE content LIKE ? OR summary LIKE ? OR tags LIKE ? ORDER BY created_at DESC LIMIT 50",
                  (f"%{q}%", f"%{q}%", f"%{q}%"))
    else:
        c.execute("SELECT * FROM records ORDER BY created_at DESC LIMIT 50")
    rows = c.fetchall()
    conn.close()
    return templates.TemplateResponse(request, "history.html", {"records": rows, "q": q})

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
async def edit_record(record_id: int, content: str = Form(...), summary: str = Form(...), tags: str = Form(...)):
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE records SET content = ?, summary = ?, tags = ? WHERE id = ?",
              (content, summary, tags, record_id))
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

# ==================== 今日回顾 ====================
@app.get("/review", response_class=HTMLResponse)
async def review(request: Request):
    conn = get_db()
    c = conn.cursor()
    since = (datetime.now() - timedelta(days=14)).isoformat()
    c.execute("SELECT * FROM records WHERE created_at > ? ORDER BY RANDOM() LIMIT 5", (since,))
    rows = c.fetchall()
    if len(rows) < 5:
        c.execute("SELECT * FROM records WHERE created_at <= ? ORDER BY RANDOM() LIMIT ?", (since, 5 - len(rows)))
        rows += c.fetchall()
    conn.close()

    if not rows:
        return templates.TemplateResponse(request, "review.html", {"review": "知识库为空，先去记录一些学习内容吧！", "records": []})

    context = ""
    for r in rows:
        context += f"\n--- [{r['created_at'][:10]}] {r['tags']} ---\n{r['content'][:300]}...\n{r['summary'][:300]}...\n"

    profile = get_profile()
    profile_text = profile.get("background", "") + "\n偏好：" + profile.get("preferences", "")

    system_prompt = f"""你是用户的个人知识回顾助手。

## 用户背景
{profile_text}

## 历史学习内容
{context}

请生成：
1. **3个回顾问题**：帮助用户主动回忆，不要直接给答案
2. **2个知识关联**：指出这些内容与其他概念的潜在联系
3. **1个延伸思考**：基于用户背景提出的进阶问题

用中文输出。"""

    review_text = call_llm(system_prompt, "请生成今日回顾。")
    return templates.TemplateResponse(request, "review.html", {"review": review_text, "records": rows})

# ==================== RAG 问答（向知识库提问） ====================
@app.get("/ask", response_class=HTMLResponse)
async def ask_page(request: Request):
    return templates.TemplateResponse(request, "ask.html")

@app.post("/ask")
async def ask(question: str = Form(...)):
    # 1. 检索：在知识库中匹配相关内容（文本检索版RAG）
    conn = get_db()
    c = conn.cursor()
    # 先尝试精确匹配标签或内容
    c.execute("SELECT * FROM records WHERE content LIKE ? OR summary LIKE ? OR tags LIKE ? ORDER BY created_at DESC LIMIT 8",
              (f"%{question}%", f"%{question}%", f"%{question}%"))
    rows = c.fetchall()

    # 如果没结果，放宽到最近20条作为通用背景
    if not rows:
        c.execute("SELECT * FROM records ORDER BY created_at DESC LIMIT 20")
        rows = c.fetchall()
    conn.close()

    if not rows:
        return {"answer": "你的知识库还是空的，先记录一些学习内容吧！"}

    context = ""
    for r in rows:
        context += f"\n--- [{r['created_at'][:10]}] 标签:{r['tags']} ---\n{r['summary']}\n"

    profile = get_profile()
    profile_text = profile.get("background", "") + "\n偏好：" + profile.get("preferences", "")

    system_prompt = f"""你是用户的个人知识助手，基于用户的历史学习记录回答问题。

## 用户背景
{profile_text}

## 检索到的相关知识
{context}

## 任务
请基于上述用户自己的学习记录，回答他的问题。
- 如果记录中有直接答案，请总结并引用来源日期
- 如果没有直接答案，但有关联知识，请做合理推断并说明
- 如果完全无关，请诚实告知知识库中未找到相关内容

用中文输出。"""

    answer = call_llm(system_prompt, question)
    return {"answer": answer}

# ==================== 模板初始化 ====================
def init_templates():
    index_html = """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>学习回顾助手</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { font-family: -apple-system, BlinkMacSystemFont, sans-serif; background: #f5f5f5; padding: 16px; max-width: 600px; margin: 0 auto; }
        h1 { font-size: 20px; margin-bottom: 16px; color: #333; }
        .nav { display: flex; gap: 12px; margin-bottom: 20px; flex-wrap: wrap; }
        .nav a { color: #2196F3; text-decoration: none; font-size: 14px; }
        textarea { width: 100%; min-height: 200px; padding: 12px; border: 1px solid #ddd; border-radius: 8px; font-size: 15px; margin-bottom: 12px; resize: vertical; }
        input[type="text"] { width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 8px; margin-bottom: 12px; font-size: 14px; }
        button { width: 100%; padding: 14px; border: none; border-radius: 8px; font-size: 16px; color: white; cursor: pointer; margin-bottom: 12px; }
        .btn-primary { background: #4CAF50; }
        .btn-secondary { background: #FF9800; }
        .btn-rag { background: #9C27B0; }
        .result { background: #f5f5f5; padding: 16px; border-radius: 8px; white-space: pre-wrap; line-height: 1.6; font-size: 15px; margin-top: 12px; }
        .hidden { display: none; }
        .tag-auto { color: #4CAF50; font-size: 12px; margin-top: 4px; }
    </style>
</head>
<body>
    <h1>📝 记录新学习</h1>
    <div class="nav">
        <a href="/history">📚 知识库</a>
        <a href="/review">🧠 今日回顾</a>
        <a href="/ask">💬 知识库问答</a>
    </div>

    <textarea id="content" placeholder="把 Kimi、ChatGPT 或其他AI的回复粘贴到这里..."></textarea>
    <input type="text" id="tags" placeholder="标签：如 Transformer, Python（可选）">
    <div class="tag-auto hidden" id="tagHint">🤖 AI已自动生成标签，可手动修改</div>
    <button class="btn-primary" onclick="summarize()">✨ 生成总结</button>
    <button class="btn-secondary hidden" id="saveBtn" onclick="save()">💾 保存到知识库</button>

    <div id="result" class="result hidden"></div>

    <script>
        let currentSummary = "";
        let currentContent = "";

        async function summarize() {
            const content = document.getElementById('content').value.trim();
            if (!content) { alert('请先粘贴学习内容'); return; }

            document.getElementById('result').classList.remove('hidden');
            document.getElementById('result').textContent = '正在提炼，请稍候...（模型推理中）';
            document.getElementById('saveBtn').classList.add('hidden');
            document.getElementById('tagHint').classList.add('hidden');

            const res = await fetch('/summarize', {
                method: 'POST',
                headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                body: 'content=' + encodeURIComponent(content)
            });
            const data = await res.json();
            currentSummary = data.summary;
            currentContent = content;
            document.getElementById('result').textContent = data.summary;

            if (data.tags) {
                document.getElementById('tags').value = data.tags;
                document.getElementById('tagHint').classList.remove('hidden');
            }
            document.getElementById('saveBtn').classList.remove('hidden');
        }

        async function save() {
            const tags = document.getElementById('tags').value;
            await fetch('/save', {
                method: 'POST',
                headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                body: 'content=' + encodeURIComponent(currentContent) + '&summary=' + encodeURIComponent(currentSummary) + '&tags=' + encodeURIComponent(tags)
            });
            alert('已保存到知识库');
            document.getElementById('content').value = '';
            document.getElementById('tags').value = '';
            document.getElementById('result').classList.add('hidden');
            document.getElementById('saveBtn').classList.add('hidden');
            document.getElementById('tagHint').classList.add('hidden');
        }
    </script>
</body>
</html>"""

    history_html = """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>知识库</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { font-family: -apple-system, sans-serif; background: #f5f5f5; padding: 16px; max-width: 600px; margin: 0 auto; }
        h1 { font-size: 20px; margin-bottom: 16px; }
        .nav { display: flex; gap: 12px; margin-bottom: 20px; }
        .nav a { color: #2196F3; text-decoration: none; font-size: 14px; }
        .search-box { display: flex; gap: 8px; margin-bottom: 16px; }
        input[type="text"] { flex: 1; padding: 10px; border: 1px solid #ddd; border-radius: 8px; }
        button { padding: 10px 16px; border: none; background: #2196F3; color: white; border-radius: 8px; cursor: pointer; }
        .record { background: white; padding: 16px; border-radius: 12px; margin-bottom: 12px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }
        .record-date { color: #999; font-size: 12px; margin-bottom: 6px; }
        .record-tags { color: #FF9800; font-size: 13px; margin-bottom: 8px; }
        .record-content { color: #333; font-size: 14px; line-height: 1.5; white-space: pre-wrap; }
        .record-actions { display: flex; gap: 16px; margin-top: 12px; }
        .record-actions a { color: #2196F3; font-size: 13px; text-decoration: none; }
        .record-actions button { background: none; color: #f44336; font-size: 13px; padding: 0; }
        .empty { text-align: center; color: #999; padding: 40px; }
    </style>
</head>
<body>
    <h1>📚 知识库</h1>
    <div class="nav">
        <a href="/">📝 记录新学习</a>
        <a href="/review">🧠 今日回顾</a>
        <a href="/ask">💬 问答</a>
    </div>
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
                <button onclick="deleteRecord({{ r.id }})">🗑️ 删除</button>
            </div>
        </div>
        {% endfor %}
    {% else %}
        <div class="empty">知识库为空</div>
    {% endif %}

    <script>
        async function deleteRecord(id) {
            if (!confirm('确定删除这条记录吗？不可恢复。')) return;
            await fetch('/delete/' + id, {method: 'POST'});
            location.reload();
        }
    </script>
</body>
</html>"""

    review_html = """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>今日回顾</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { font-family: -apple-system, sans-serif; background: #fff8e1; padding: 16px; max-width: 600px; margin: 0 auto; }
        h1 { font-size: 20px; margin-bottom: 16px; }
        .nav { display: flex; gap: 12px; margin-bottom: 20px; }
        .nav a { color: #2196F3; text-decoration: none; font-size: 14px; }
        .review-box { background: white; padding: 20px; border-radius: 12px; white-space: pre-wrap; line-height: 1.8; font-size: 15px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }
        .source { margin-top: 20px; padding-top: 16px; border-top: 1px solid #eee; }
        .source-item { color: #666; font-size: 13px; margin-bottom: 8px; }
    </style>
</head>
<body>
    <h1>🧠 今日回顾</h1>
    <div class="nav">
        <a href="/">📝 记录新学习</a>
        <a href="/history">📚 知识库</a>
        <a href="/ask">💬 问答</a>
    </div>
    <div class="review-box">{{ review }}</div>
    {% if records %}
    <div class="source">
        <div style="color: #999; font-size: 12px; margin-bottom: 8px;">本次回顾基于以下记录：</div>
        {% for r in records %}
        <div class="source-item">[{{ r.created_at[:10] }}] {{ r.tags or '无标签' }}</div>
        {% endfor %}
    </div>
    {% endif %}
</body>
</html>"""

    edit_html = """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>编辑记录</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { font-family: -apple-system, sans-serif; background: #f5f5f5; padding: 16px; max-width: 600px; margin: 0 auto; }
        h1 { font-size: 20px; margin-bottom: 16px; }
        .nav { margin-bottom: 20px; }
        .nav a { color: #2196F3; text-decoration: none; font-size: 14px; }
        label { display: block; margin: 12px 0 6px; font-size: 14px; color: #666; }
        textarea, input { width: 100%; padding: 12px; border: 1px solid #ddd; border-radius: 8px; font-size: 15px; }
        textarea { min-height: 150px; resize: vertical; }
        button { width: 100%; padding: 14px; border: none; border-radius: 8px; font-size: 16px; color: white; background: #4CAF50; cursor: pointer; margin-top: 16px; }
    </style>
</head>
<body>
    <h1>✏️ 编辑记录</h1>
    <div class="nav">
        <a href="/history">← 返回知识库</a>
    </div>
    <form id="editForm">
        <label>原文内容</label>
        <textarea id="content">{{ record.content }}</textarea>
        <label>AI总结</label>
        <textarea id="summary">{{ record.summary }}</textarea>
        <label>标签</label>
        <input type="text" id="tags" value="{{ record.tags or '' }}">
        <button type="button" onclick="save()">💾 保存修改</button>
    </form>
    <script>
        async function save() {
            const content = document.getElementById('content').value;
            const summary = document.getElementById('summary').value;
            const tags = document.getElementById('tags').value;
            await fetch('/edit/{{ record.id }}', {
                method: 'POST',
                headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                body: 'content=' + encodeURIComponent(content) + '&summary=' + encodeURIComponent(summary) + '&tags=' + encodeURIComponent(tags)
            });
            alert('已保存');
            location.href = '/history';
        }
    </script>
</body>
</html>"""

    ask_html = """<!DOCTYPE html>
<html>
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>知识库问答</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { font-family: -apple-system, sans-serif; background: #f3e5f5; padding: 16px; max-width: 600px; margin: 0 auto; }
        h1 { font-size: 20px; margin-bottom: 16px; color: #4a148c; }
        .nav { display: flex; gap: 12px; margin-bottom: 20px; }
        .nav a { color: #2196F3; text-decoration: none; font-size: 14px; }
        .desc { color: #666; font-size: 13px; margin-bottom: 16px; line-height: 1.5; }
        textarea { width: 100%; min-height: 80px; padding: 12px; border: 1px solid #ddd; border-radius: 8px; font-size: 15px; margin-bottom: 12px; resize: vertical; }
        button { width: 100%; padding: 14px; border: none; border-radius: 8px; font-size: 16px; color: white; background: #9C27B0; cursor: pointer; }
        .result { background: white; padding: 16px; border-radius: 8px; white-space: pre-wrap; line-height: 1.6; font-size: 15px; margin-top: 12px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); }
        .hidden { display: none; }
    </style>
</head>
<body>
    <h1>💬 向知识库提问</h1>
    <div class="nav">
        <a href="/">📝 记录新学习</a>
        <a href="/history">📚 知识库</a>
    </div>
    <div class="desc">这里是一个 RAG 问答系统。模型会检索你过去保存的学习记录，基于你的个人知识库来回答问题。</div>
    <textarea id="question" placeholder="例如：我之前学的 Transformer 和 RNN 有什么区别？"></textarea>
    <button onclick="ask()">🔍 检索并回答</button>
    <div id="result" class="result hidden"></div>

    <script>
        async function ask() {
            const q = document.getElementById('question').value.trim();
            if (!q) { alert('请输入问题'); return; }

            document.getElementById('result').classList.remove('hidden');
            document.getElementById('result').textContent = '正在检索知识库并推理...';

            const res = await fetch('/ask', {
                method: 'POST',
                headers: {'Content-Type': 'application/x-www-form-urlencoded'},
                body: 'question=' + encodeURIComponent(q)
            });
            const data = await res.json();
            document.getElementById('result').textContent = data.answer;
        }
    </script>
</body>
</html>"""

    with open(os.path.join(TEMPLATES_DIR, "index.html"), "w", encoding="utf-8") as f:
        f.write(index_html)
    with open(os.path.join(TEMPLATES_DIR, "history.html"), "w", encoding="utf-8") as f:
        f.write(history_html)
    with open(os.path.join(TEMPLATES_DIR, "review.html"), "w", encoding="utf-8") as f:
        f.write(review_html)
    with open(os.path.join(TEMPLATES_DIR, "edit.html"), "w", encoding="utf-8") as f:
        f.write(edit_html)
    with open(os.path.join(TEMPLATES_DIR, "ask.html"), "w", encoding="utf-8") as f:
        f.write(ask_html)

if __name__ == "__main__":
    import uvicorn
    init_templates()
    uvicorn.run(app, host="0.0.0.0", port=8081)
