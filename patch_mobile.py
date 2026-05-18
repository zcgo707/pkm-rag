import re

# 移动端模板定义（会插入到 files = { 前面）
MOBILE_CSS = r"""
MOBILE_CSS = \'\'\'
<style>
*{box-sizing:border-box;margin:0;padding:0}
body{font-family:-apple-system,BlinkMacSystemFont,sans-serif;background:#f5f5f5;padding-bottom:70px;max-width:100%;margin:0 auto}
.page-title{font-size:18px;font-weight:600;padding:12px 16px 8px;color:#1a1a2e;background:#fff;border-bottom:1px solid #eee;position:sticky;top:0;z-index:10}
.card{background:#fff;margin:12px;padding:14px;border-radius:12px;box-shadow:0 1px 3px rgba(0,0,0,.08)}
textarea,input{width:100%;padding:14px;border:1px solid #ddd;border-radius:10px;font-size:16px}
textarea{min-height:120px;resize:vertical}
button{width:100%;padding:14px;border:none;border-radius:10px;color:#fff;font-size:16px;font-weight:500;margin-top:10px;cursor:pointer}
.btn-green{background:#4CAF50}
.btn-blue{background:#2196F3}
.btn-purple{background:#9C27B0}
.btn-orange{background:#FF9800}
.btn-red{background:#f44336}
.hint{color:#666;font-size:13px;margin:6px 0 12px;line-height:1.5}
.result{background:#f8f9fa;padding:14px;border-radius:10px;white-space:pre-wrap;line-height:1.7;font-size:15px;margin-top:10px}
.empty{text-align:center;color:#999;padding:40px 20px;font-size:14px}
.bottom-nav{position:fixed;bottom:0;left:0;right:0;display:flex;background:#1a1a2e;padding:6px 0;z-index:100;justify-content:space-around;border-top:1px solid #333}
.bottom-nav a{color:#aaa;text-decoration:none;font-size:11px;display:flex;flex-direction:column;align-items:center;gap:3px;padding:4px 8px}
.bottom-nav a.active{color:#e94560}
.bottom-nav a span{font-size:20px}
</style>
\'\'\'

MOBILE_NAV = \'\'\'
MOBILE_NAV = \'\'\'
<div class="bottom-nav">
    <a href="/mobile" class="{active_chat}"><span>💬</span>聊天</a>
    <a href="/mobile/record" class="{active_record}"><span>📝</span>记录</a>
    <a href="/mobile/history" class="{active_history}"><span>📚</span>知识</a>
    <a href="/mobile/review" class="{active_review}"><span>🧠</span>回顾</a>
    <a href="/mobile/more" class="{active_more}"><span>⚙️</span>更多</a>
</div>
\'\'\'
\'\'\'
"""

M_CHAT = r"""
m_chat_html = (
    MOBILE_CSS + MOBILE_NAV.replace('{active_chat}', 'active').replace('{active_record}', '').replace('{active_history}', '').replace('{active_review}', '').replace('{active_more}', '') + \'\'\'
<div class="page-title">💬 AI私人助理</div>
<div class="card" style="display:flex;flex-direction:column;height:calc(100vh - 160px);padding:0;margin:0;border-radius:0;box-shadow:none;background:transparent">
    <div id="chatBox" style="flex:1;overflow-y:auto;padding:12px;display:flex;flex-direction:column;gap:10px"></div>
    <div style="display:flex;gap:8px;padding:12px;background:#fff;border-top:1px solid #eee;position:sticky;bottom:70px">
        <textarea id="msgInput" placeholder="有什么可以帮你的？" style="flex:1;min-height:50px;max-height:100px;padding:12px;font-size:16px"></textarea>
        <button onclick="sendMsg()" style="width:auto;padding:12px 18px;background:#e94560;margin-top:0">发送</button>
    </div>
</div>
<script>
let messages=[];
function addMsg(text,role){
    const d=document.createElement('div');
    d.style.cssText=role==='user'?'align-self:flex-end;background:#4CAF50;color:#fff;padding:10px 14px;border-radius:16px;border-bottom-right-radius:4px;max-width:85%;font-size:15px;line-height:1.5;word-wrap:break-word':'align-self:flex-start;background:#f0f0f0;color:#333;padding:10px 14px;border-radius:16px;border-bottom-left-radius:4px;max-width:85%;font-size:15px;line-height:1.5;word-wrap:break-word';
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
    ld.id='ld';ld.style.cssText='align-self:flex-start;background:#f0f0f0;color:#999;padding:10px 14px;border-radius:16px;font-size:14px';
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
\'\'\'
)
"""

M_RECORD = r"""
m_record_html = (
    MOBILE_CSS + MOBILE_NAV.replace('{active_chat}', '').replace('{active_record}', 'active').replace('{active_history}', '').replace('{active_review}', '').replace('{active_more}', '') + \'\'\'
<div class="page-title">📝 记录新学习</div>
<div class="card">
    <div class="hint">粘贴 AI 对话内容，本地模型自动提炼保存</div>
    <textarea id="content" placeholder="把 Kimi / ChatGPT 回复粘贴到这里..."></textarea>
    <input type="text" id="tags" placeholder="标签（AI自动生成，可改）" style="margin-top:8px">
    <div class="hint" id="tagHint" style="color:#4CAF50">🤖 标签将由 AI 自动生成</div>
    <button class="btn-green" onclick="doSummarize()">✨ 生成总结</button>
    <button class="btn-orange" id="saveBtn" style="display:none" onclick="doSave()">💾 保存到知识库</button>
    <div class="result" id="result" style="display:none"></div>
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
\'\'\'
)
"""

M_HISTORY = r"""
m_history_html = (
    MOBILE_CSS + MOBILE_NAV.replace('{active_chat}', '').replace('{active_record}', '').replace('{active_history}', 'active').replace('{active_review}', '').replace('{active_more}', '') + \'\'\'
<div class="page-title">📚 知识库</div>
<form class="card" style="display:flex;gap:8px;padding:12px" action="/mobile/history" method="get">
    <input type="text" name="q" placeholder="搜索..." value="{{ q }}" style="flex:1;margin:0">
    <button type="submit" class="btn-blue" style="width:auto;margin:0;padding:10px 16px">🔍</button>
</form>
{% if records %}
    {% for r in records %}
    <div class="card">
        <div style="color:#999;font-size:12px;margin-bottom:4px">{{ r.created_at[:10] }} · {{ r.tags or '无标签' }}</div>
        <div style="font-size:14px;color:#333;line-height:1.5">{{ r.summary[:200] }}{% if r.summary|length > 200 %}...{% endif %}</div>
        <div style="display:flex;gap:12px;margin-top:10px">
            <a href="/edit/{{ r.id }}" style="color:#2196F3;font-size:13px;text-decoration:none">✏️ 编辑</a>
            <button onclick="del({{ r.id }})" style="width:auto;background:none;color:#f44336;font-size:13px;padding:0">🗑️ 删除</button>
        </div>
    </div>
    {% endfor %}
{% else %}
    <div class="empty">知识库为空</div>
{% endif %}
<script>
async function del(id){if(!confirm('确定删除？'))return;await fetch('/delete/'+id,{method:'POST'});location.reload();}
</script>
\'\'\'
)
"""

M_REVIEW = r"""
m_review_html = (
    MOBILE_CSS + MOBILE_NAV.replace('{active_chat}', '').replace('{active_record}', '').replace('{active_history}', '').replace('{active_review}', 'active').replace('{active_more}', '') + \'\'\'
<div class="page-title">🧠 今日回顾</div>
<div class="card">
    <button class="btn-blue" id="genBtn" onclick="genReview()">🎲 生成今日回顾</button>
    <div class="result" id="reviewBox" style="display:none;margin-top:12px"></div>
    <div id="sourceBox" style="display:none;margin-top:12px;color:#666;font-size:13px"></div>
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
        src.innerHTML='基于：'+d.records.map(x=>'['+x.created_at.substring(0,10)+'] '+(x.tags||'无标签')).join('、');
    }
}
</script>
\'\'\'
)
"""

M_ASK = r"""
m_ask_html = (
    MOBILE_CSS + MOBILE_NAV.replace('{active_chat}', '').replace('{active_record}', '').replace('{active_history}', '').replace('{active_review}', '').replace('{active_more}', '') + \'\'\'
<div class="page-title">🔍 RAG 问答</div>
<div class="card">
    <div class="hint">向你的知识库提问，模型基于历史笔记回答</div>
    <textarea id="question" placeholder="例如：我之前学的 Transformer 是什么？" style="min-height:80px"></textarea>
    <button class="btn-purple" onclick="doAsk()">🔍 检索并回答</button>
    <div class="result" id="answer" style="display:none"></div>
</div>
<script>
async function doAsk(){
    const q=document.getElementById('question').value.trim();
    if(!q){alert('请输入问题');return;}
    const a=document.getElementById('answer');
    a.style.display='block';a.textContent='正在检索知识库...';
    const r=await fetch('/ask',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:'question='+encodeURIComponent(q)});
    const d=await r.json();
    a.textContent=d.answer;
}
</script>
\'\'\'
)
"""

M_MEMORY = r"""
m_memory_html = (
    MOBILE_CSS + MOBILE_NAV.replace('{active_chat}', '').replace('{active_record}', '').replace('{active_history}', '').replace('{active_review}', '').replace('{active_more}', '') + \'\'\'
<div class="page-title">🧩 记忆库</div>
<div class="card">
    <div class="hint">MCP 工作记忆，与 AI 对话自动保存的摘要</div>
    <form onsubmit="return addM()" style="display:flex;gap:8px;margin-bottom:12px">
        <input type="text" id="newM" placeholder="手动添加记忆..." style="flex:1;margin:0">
        <button type="submit" class="btn-green" style="width:auto;margin:0;padding:10px 14px">➕</button>
    </form>
</div>
{% if memories %}
    {% for m in memories %}
    <div class="card" style="display:flex;justify-content:space-between;align-items:center;gap:10px">
        <div style="font-size:14px;line-height:1.5;word-break:break-all;flex:1">{{ m }}</div>
        <button onclick="delM({{ loop.index0 }})" class="btn-red" style="width:auto;padding:6px 12px;font-size:13px">删除</button>
    </div>
    {% endfor %}
{% else %}
    <div class="empty">记忆库为空</div>
{% endif %}
<script>
async function addM(){const v=document.getElementById('newM').value.trim();if(!v)return false;await fetch('/memory/add',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:'content='+encodeURIComponent(v)});location.reload();return false;}
async function delM(i){if(!confirm('删除？'))return;await fetch('/memory/delete/'+i,{method:'POST'});location.reload();}
</script>
\'\'\'
)
"""

M_PROFILE = r"""
m_profile_html = (
    MOBILE_CSS + MOBILE_NAV.replace('{active_chat}', '').replace('{active_record}', '').replace('{active_history}', '').replace('{active_review}', '').replace('{active_more}', '') + \'\'\'
<div class="page-title">⚙️ 个人背景</div>
<div class="card">
    <div class="hint">这些信息每次调用模型时自动注入，让 AI 记得你是谁</div>
    <label style="display:block;margin:10px 0 6px;color:#666;font-size:14px">🖥️ 硬件 / 环境</label>
    <textarea id="bg">{{ profile.background }}</textarea>
    <label style="display:block;margin:10px 0 6px;color:#666;font-size:14px">🎯 学习偏好</label>
    <textarea id="pref">{{ profile.preferences }}</textarea>
    <button class="btn-orange" onclick="saveP()">💾 保存</button>
</div>
<script>
async function saveP(){
    const b=document.getElementById('bg').value;
    const p=document.getElementById('pref').value;
    await fetch('/profile',{method:'POST',headers:{'Content-Type':'application/x-www-form-urlencoded'},body:'background='+encodeURIComponent(b)+'&preferences='+encodeURIComponent(p)});
    alert('已保存');
}
</script>
\'\'\'
)
"""

M_MORE = r"""
m_more_html = (
    MOBILE_CSS + MOBILE_NAV.replace('{active_chat}', '').replace('{active_record}', '').replace('{active_history}', '').replace('{active_review}', '').replace('{active_more}', 'active') + \'\'\'
<div class="page-title">更多功能</div>
<div class="card" style="display:flex;flex-direction:column;gap:12px">
    <a href="/mobile/ask" style="text-decoration:none;color:inherit;display:flex;align-items:center;gap:12px;padding:10px;background:#f8f9fa;border-radius:10px">
        <span style="font-size:24px">🔍</span><div><div style="font-weight:600">RAG 问答</div><div style="font-size:13px;color:#666">向知识库提问</div></div>
    </a>
    <a href="/mobile/memory" style="text-decoration:none;color:inherit;display:flex;align-items:center;gap:12px;padding:10px;background:#f8f9fa;border-radius:10px">
        <span style="font-size:24px">🧩</span><div><div style="font-weight:600">记忆库</div><div style="font-size:13px;color:#666">管理 MCP 工作记忆</div></div>
    </a>
    <a href="/mobile/profile" style="text-decoration:none;color:inherit;display:flex;align-items:center;gap:12px;padding:10px;background:#f8f9fa;border-radius:10px">
        <span style="font-size:24px">⚙️</span><div><div style="font-weight:600">个人背景</div><div style="font-size:13px;color:#666">修改硬件与偏好设置</div></div>
    </a>
    <a href="/" style="text-decoration:none;color:inherit;display:flex;align-items:center;gap:12px;padding:10px;background:#f8f9fa;border-radius:10px">
        <span style="font-size:24px">🖥️</span><div><div style="font-weight:600">桌面版网页</div><div style="font-size:13px;color:#666">切换到完整桌面界面</div></div>
    </a>
</div>
\'\'\'
)
"""


def patch():
    with open("web_server.py", "r", encoding="utf-8") as f:
        content = f.read()

    # 1. 检查是否已经打过补丁
    if "m_chat_html" in content:
        print("❌ 已经打过移动端补丁，无需重复运行")
        return

    # 2. 插入 MOBILE_CSS / MOBILE_NAV 和 8 个模板变量
    # 找到 "    files = {" 的位置，在它前面插入
    insert_marker = "    files = {"
    if insert_marker not in content:
        print('❌ 找不到插入位置，请确认 web_server.py 里有 "    files = {"')
        return

    mobile_block = (
        MOBILE_CSS
        + "\n"
        + M_CHAT
        + "\n"
        + M_RECORD
        + "\n"
        + M_HISTORY
        + "\n"
        + M_REVIEW
        + "\n"
        + M_ASK
        + "\n"
        + M_MEMORY
        + "\n"
        + M_PROFILE
        + "\n"
        + M_MORE
    )

    content = content.replace(insert_marker, mobile_block + "\n    files = {")

    # 3. 修改 files 字典，加入移动端条目
    old_profile_line = '        "profile.html": profile_html,'
    new_profile_line = """        "profile.html": profile_html,
        # 移动端模板
        "m_chat.html": m_chat_html,
        "m_record.html": m_record_html,
        "m_history.html": m_history_html,
        "m_review.html": m_review_html,
        "m_ask.html": m_ask_html,
        "m_memory.html": m_memory_html,
        "m_profile.html": m_profile_html,
        "m_more.html": m_more_html,"""

    if old_profile_line not in content:
        print('❌ 找不到 "profile.html": profile_html, 行，请手动检查')
        return

    content = content.replace(old_profile_line, new_profile_line)

    # 4. 写回文件
    with open("web_server.py", "w", encoding="utf-8") as f:
        f.write(content)

    print("✅ 移动端补丁已应用！")
    print("请检查 web_server.py 末尾的 files 字典是否包含 16 个条目。")
    print("然后重启 python web_server.py，访问 /mobile 测试。")


if __name__ == "__main__":
    patch()
