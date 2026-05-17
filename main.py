import sys
import os
import json
import sqlite3
import requests
from datetime import datetime, timedelta
from PyQt6.QtWidgets import *
from PyQt6.QtCore import Qt, QThread, pyqtSignal

# ==================== 配置区（llama.cpp） ====================
API_BASE = "http://localhost:8080"
MODEL_NAME = "qwen2.5-7b-q4"
DATA_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "learning_data")
DB_PATH = os.path.join(DATA_DIR, "knowledge.db")
PROFILE_PATH = os.path.join(DATA_DIR, "profile.json")

os.makedirs(DATA_DIR, exist_ok=True)

# ==================== 数据库 ====================
def init_db():
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS records (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            content TEXT NOT NULL,
            summary TEXT,
            tags TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()

def add_record(content, summary, tags):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("INSERT INTO records (content, summary, tags) VALUES (?, ?, ?)",
              (content, summary, tags))
    conn.commit()
    conn.close()

def update_record(record_id, content, summary, tags):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("UPDATE records SET content = ?, summary = ?, tags = ? WHERE id = ?",
              (content, summary, tags, record_id))
    conn.commit()
    conn.close()

def delete_record(record_id):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("DELETE FROM records WHERE id = ?", (record_id,))
    conn.commit()
    conn.close()

def get_all_records(keyword="", limit=50):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    if keyword:
        c.execute("SELECT * FROM records WHERE content LIKE ? OR summary LIKE ? OR tags LIKE ? ORDER BY created_at DESC LIMIT ?",
                  (f"%{keyword}%", f"%{keyword}%", f"%{keyword}%", limit))
    else:
        c.execute("SELECT * FROM records ORDER BY created_at DESC LIMIT ?", (limit,))
    rows = c.fetchall()
    conn.close()
    return rows

def search_records_for_rag(query, limit=8):
    """RAG检索：先匹配关键词，无结果则返回最近记录"""
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    c.execute("SELECT * FROM records WHERE content LIKE ? OR summary LIKE ? OR tags LIKE ? ORDER BY created_at DESC LIMIT ?",
              (f"%{query}%", f"%{query}%", f"%{query}%", limit))
    rows = c.fetchall()
    if not rows:
        c.execute("SELECT * FROM records ORDER BY created_at DESC LIMIT ?", (limit,))
        rows = c.fetchall()
    conn.close()
    return rows

def get_records_for_review(days=7, count=5):
    conn = sqlite3.connect(DB_PATH)
    c = conn.cursor()
    since = (datetime.now() - timedelta(days=days)).isoformat()
    c.execute("SELECT * FROM records WHERE created_at > ? ORDER BY RANDOM() LIMIT ?", (since, count))
    rows = c.fetchall()
    if len(rows) < count:
        c.execute("SELECT * FROM records WHERE created_at <= ? ORDER BY RANDOM() LIMIT ?", (since, count - len(rows)))
        rows += c.fetchall()
    conn.close()
    return rows

# ==================== LLM 客户端 ====================
class LLMWorker(QThread):
    result_ready = pyqtSignal(str)
    
    def __init__(self, system_prompt, user_prompt):
        super().__init__()
        self.system_prompt = system_prompt
        self.user_prompt = user_prompt
    
    def run(self):
        try:
            url = f"{API_BASE}/v1/chat/completions"
            headers = {"Content-Type": "application/json"}
            payload = {
                "model": MODEL_NAME,
                "messages": [
                    {"role": "system", "content": self.system_prompt},
                    {"role": "user", "content": self.user_prompt}
                ],
                "temperature": 0.7,
                "max_tokens": 4096,
                "stream": False
            }
            r = requests.post(url, json=payload, headers=headers, timeout=300)
            data = r.json()
            
            if "choices" in data and len(data["choices"]) > 0:
                res = data["choices"][0]["message"]["content"]
            elif "error" in data:
                res = f"模型返回错误：{data['error']}"
            else:
                res = f"未知响应格式：{json.dumps(data, ensure_ascii=False)[:500]}"
            
            self.result_ready.emit(res)
        except Exception as e:
            self.result_ready.emit(
                f"调用 llama.cpp 出错：{e}\n\n"
                f"请确认 llama-server 已启动并监听 {API_BASE}\n"
                f"启动示例：llama-server -m qwen2.5-7b-q4.gguf -c 4096 --port 8080"
            )

# ==================== 提示词工程 ====================
class Prompts:
    @staticmethod
    def summary(profile_text, content):
        return f"""你是用户的个人学习助手。用户会粘贴他与AI对话的学习内容，请你深度提炼。

## 用户背景（影响你的理解角度）
{profile_text}

## 学习任务
请对以下内容进行结构化总结：
1. **一句话总结**：核心主旨
2. **核心概念**（3-5个）：每个配 1 句通俗解释
3. **类比/比喻**：用用户背景相关的场景做类比（如显卡/编程等）
4. **实践应用**：1个可落地的下一步行动

请在回答末尾单独一行输出：
TAGS: 标签1, 标签2, 标签3

原文内容：
---
{content}
---

请用中文输出，格式清晰。"""

    @staticmethod
    def review(profile_text, records_text):
        return f"""你是用户的个人知识回顾助手。

## 用户背景
{profile_text}

## 历史学习内容
{records_text}

请生成：
1. **3个回顾问题**：帮助用户主动回忆，不要直接给答案
2. **2个知识关联**：指出这些内容与其他概念的潜在联系
3. **1个延伸思考**：基于用户背景提出的进阶问题

用中文输出。"""

    @staticmethod
    def rag_answer(profile_text, context, question):
        return f"""你是用户的个人知识助手，基于用户的历史学习记录回答问题。

## 用户背景
{profile_text}

## 检索到的相关知识
{context}

## 任务
请基于上述用户自己的学习记录，回答他的问题。
- 如果记录中有直接答案，请总结并引用来源日期
- 如果没有直接答案，但有关联知识，请做合理推断并说明
- 如果完全无关，请诚实告知知识库中未找到相关内容

用户问题：{question}

请用中文输出。"""

# ==================== 主界面 ====================
class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("个人学习回顾助手 (llama.cpp版 - 全功能)")
        self.setGeometry(100, 100, 1400, 900)
        init_db()
        self.profile = self.load_profile()
        self.worker = None
        self.current_record = None
        self.init_ui()
    
    def load_profile(self):
        default = {
            "background": "我使用 NVIDIA RTX 4060 8GB 显卡运行本地大模型，通过 llama.cpp 部署 Qwen2.5 7B 4bit 量化模型。我是技术爱好者，偏好高效、轻量级的解决方案。",
            "preferences": "喜欢类比和图解式解释，不喜欢冗长理论。"
        }
        if os.path.exists(PROFILE_PATH):
            try:
                with open(PROFILE_PATH, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except:
                return default
        return default
    
    def save_profile(self):
        self.profile["background"] = self.profile_edit.toPlainText()
        self.profile["preferences"] = self.pref_edit.toPlainText()
        with open(PROFILE_PATH, 'w', encoding='utf-8') as f:
            json.dump(self.profile, f, ensure_ascii=False, indent=2)
        QMessageBox.information(self, "保存成功", "个人背景已更新，后续所有总结都会自动引用。")
    
    def init_ui(self):
        central = QWidget()
        self.setCentralWidget(central)
        layout = QHBoxLayout(central)
        
        nav = QVBoxLayout()
        nav.setSpacing(10)
        
        self.btn_learn = QPushButton("📝 记录新学习")
        self.btn_learn.setCheckable(True)
        self.btn_learn.setChecked(True)
        self.btn_learn.clicked.connect(lambda: self.switch_page(0))
        
        self.btn_history = QPushButton("📚 知识库")
        self.btn_history.setCheckable(True)
        self.btn_history.clicked.connect(lambda: self.switch_page(1))
        
        self.btn_review = QPushButton("🧠 今日回顾")
        self.btn_review.setCheckable(True)
        self.btn_review.clicked.connect(lambda: self.switch_page(2))
        
        self.btn_rag = QPushButton("💬 RAG问答")
        self.btn_rag.setCheckable(True)
        self.btn_rag.clicked.connect(lambda: self.switch_page(3))
        
        self.btn_profile = QPushButton("⚙️ 个人背景")
        self.btn_profile.setCheckable(True)
        self.btn_profile.clicked.connect(lambda: self.switch_page(4))
        
        nav.addWidget(self.btn_learn)
        nav.addWidget(self.btn_history)
        nav.addWidget(self.btn_review)
        nav.addWidget(self.btn_rag)
        nav.addWidget(self.btn_profile)
        nav.addStretch()
        
        self.status_label = QLabel(f"就绪 | 后端: llama.cpp @ {API_BASE}")
        self.status_label.setStyleSheet("color: gray; font-size: 12px;")
        nav.addWidget(self.status_label)
        
        nav_widget = QWidget()
        nav_widget.setLayout(nav)
        nav_widget.setMaximumWidth(160)
        layout.addWidget(nav_widget)
        
        self.stack = QStackedWidget()
        layout.addWidget(self.stack, stretch=1)
        
        self.init_learn_page()
        self.init_history_page()
        self.init_review_page()
        self.init_rag_page()
        self.init_profile_page()
    
    def switch_page(self, idx):
        btns = [self.btn_learn, self.btn_history, self.btn_review, self.btn_rag, self.btn_profile]
        for btn in btns:
            btn.setChecked(False)
        btns[idx].setChecked(True)
        self.stack.setCurrentIndex(idx)
        if idx == 1:
            self.refresh_history()
    
    # ==================== 页面1：记录新学习（已增加自动标签） ====================
    def init_learn_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        
        layout.addWidget(QLabel("📋 粘贴你与AI的对话/学习内容："))
        self.input_text = QTextEdit()
        self.input_text.setPlaceholderText("把 Kimi、ChatGPT 或其他AI的回复粘贴到这里...")
        self.input_text.setMinimumHeight(200)
        layout.addWidget(self.input_text)
        
        h = QHBoxLayout()
        h.addWidget(QLabel("标签："))
        self.tags_input = QLineEdit()
        self.tags_input.setPlaceholderText("AI将自动生成，也可手动修改")
        h.addWidget(self.tags_input)
        layout.addLayout(h)
        
        self.tag_hint = QLabel("🤖 标签将由 AI 自动生成")
        self.tag_hint.setStyleSheet("color: #4CAF50; font-size: 12px;")
        layout.addWidget(self.tag_hint)
        
        btn_layout = QHBoxLayout()
        self.btn_summarize = QPushButton("✨ 生成总结（调用本地 llama.cpp）")
        self.btn_summarize.setStyleSheet("background-color: #4CAF50; color: white; padding: 8px;")
        self.btn_summarize.clicked.connect(self.do_summarize)
        btn_layout.addWidget(self.btn_summarize)
        
        self.btn_save = QPushButton("💾 保存到知识库")
        self.btn_save.setEnabled(False)
        self.btn_save.clicked.connect(self.do_save)
        btn_layout.addWidget(self.btn_save)
        layout.addLayout(btn_layout)
        
        layout.addWidget(QLabel("🎯 AI 提炼结果："))
        self.summary_text = QTextEdit()
        self.summary_text.setReadOnly(True)
        self.summary_text.setStyleSheet("background-color: #f5f5f5;")
        layout.addWidget(self.summary_text)
        
        self.stack.addWidget(page)
    
    def do_summarize(self):
        content = self.input_text.toPlainText().strip()
        if not content:
            QMessageBox.warning(self, "提示", "请先粘贴学习内容")
            return
        
        self.btn_summarize.setEnabled(False)
        self.btn_summarize.setText("正在提炼...")
        self.status_label.setText("状态：调用 llama.cpp 中...")
        self.tag_hint.setText("🤖 AI 正在生成标签...")
        
        profile_text = self.profile.get("background", "") + "\n偏好：" + self.profile.get("preferences", "")
        system_prompt = Prompts.summary(profile_text, content)
        
        self.worker = LLMWorker(system_prompt, "请总结以上内容。")
        self.worker.result_ready.connect(self.on_summary_done)
        self.worker.start()
    
    def on_summary_done(self, text):
        # 解析自动标签
        tags = ""
        summary_text = text
        
        if "TAGS:" in text:
            parts = text.split("TAGS:")
            summary_text = parts[0].strip()
            tags = parts[1].strip().split("\n")[0].strip().rstrip('.').rstrip(',')
        elif "标签：" in text:
            lines = text.split("\n")
            for line in reversed(lines):
                if line.strip().startswith("标签："):
                    tags = line.replace("标签：", "").strip().rstrip('.').rstrip(',')
                    break
        
        self.summary_text.setPlainText(summary_text)
        if tags:
            self.tags_input.setText(tags)
            self.tag_hint.setText(f"✅ 已自动提取标签：{tags}（可手动修改）")
        else:
            self.tag_hint.setText("⚠️ 未检测到自动标签，请手动输入")
        
        self.btn_summarize.setEnabled(True)
        self.btn_summarize.setText("✨ 重新生成总结")
        self.btn_save.setEnabled(True)
        self.status_label.setText("总结完成")
    
    def do_save(self):
        content = self.input_text.toPlainText().strip()
        summary = self.summary_text.toPlainText().strip()
        tags = self.tags_input.text().strip()
        
        add_record(content, summary, tags)
        QMessageBox.information(self, "保存成功", "已存入本地知识库")
        
        self.input_text.clear()
        self.summary_text.clear()
        self.tags_input.clear()
        self.tag_hint.setText("🤖 标签将由 AI 自动生成")
        self.btn_save.setEnabled(False)
        self.btn_summarize.setText("✨ 生成总结（调用本地 llama.cpp）")
    
    # ==================== 页面2：知识库（含删改） ====================
    def init_history_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        
        h = QHBoxLayout()
        self.search_box = QLineEdit()
        self.search_box.setPlaceholderText("搜索知识点...")
        self.search_box.returnPressed.connect(self.refresh_history)
        h.addWidget(self.search_box)
        
        btn_search = QPushButton("🔍 搜索")
        btn_search.clicked.connect(self.refresh_history)
        h.addWidget(btn_search)
        layout.addLayout(h)
        
        self.history_list = QListWidget()
        self.history_list.itemClicked.connect(self.show_history_detail)
        layout.addWidget(self.history_list)
        
        self.detail_text = QTextEdit()
        self.detail_text.setReadOnly(True)
        self.detail_text.setMaximumHeight(200)
        layout.addWidget(self.detail_text)
        
        action_layout = QHBoxLayout()
        self.btn_edit = QPushButton("✏️ 编辑此记录")
        self.btn_edit.setEnabled(False)
        self.btn_edit.setStyleSheet("background-color: #FF9800; color: white; padding: 6px;")
        self.btn_edit.clicked.connect(self.open_edit_dialog)
        
        self.btn_delete = QPushButton("🗑️ 删除此记录")
        self.btn_delete.setEnabled(False)
        self.btn_delete.setStyleSheet("background-color: #f44336; color: white; padding: 6px;")
        self.btn_delete.clicked.connect(self.delete_current_record)
        
        action_layout.addWidget(self.btn_edit)
        action_layout.addWidget(self.btn_delete)
        layout.addLayout(action_layout)
        
        self.stack.addWidget(page)
    
    def refresh_history(self):
        self.history_list.clear()
        self.current_record = None
        self.detail_text.clear()
        self.btn_edit.setEnabled(False)
        self.btn_delete.setEnabled(False)
        
        keyword = self.search_box.text().strip()
        rows = get_all_records(keyword)
        
        for row in rows:
            item_id, content, summary, tags, created = row
            title = f"[{created[:10]}] {tags or '无标签'} | {content[:40]}..."
            item = QListWidgetItem(title)
            item.setData(Qt.ItemDataRole.UserRole, row)
            self.history_list.addItem(item)
    
    def show_history_detail(self, item):
        row = item.data(Qt.ItemDataRole.UserRole)
        self.current_record = row
        _, content, summary, tags, created = row
        text = f"时间：{created}\n标签：{tags}\n\n--- 原文 ---\n{content}\n\n--- AI总结 ---\n{summary}"
        self.detail_text.setPlainText(text)
        self.btn_edit.setEnabled(True)
        self.btn_delete.setEnabled(True)
    
    def open_edit_dialog(self):
        if not self.current_record:
            return
        
        record_id, content, summary, tags, created = self.current_record
        
        dialog = QDialog(self)
        dialog.setWindowTitle(f"编辑记录 #{record_id}")
        dialog.setMinimumSize(800, 600)
        
        layout = QVBoxLayout(dialog)
        
        layout.addWidget(QLabel("📋 原文内容："))
        edit_content = QTextEdit()
        edit_content.setPlainText(content)
        edit_content.setMinimumHeight(180)
        layout.addWidget(edit_content)
        
        layout.addWidget(QLabel("🎯 AI总结："))
        edit_summary = QTextEdit()
        edit_summary.setPlainText(summary)
        edit_summary.setMinimumHeight(180)
        layout.addWidget(edit_summary)
        
        layout.addWidget(QLabel("🏷️ 标签："))
        edit_tags = QLineEdit()
        edit_tags.setText(tags or "")
        layout.addWidget(edit_tags)
        
        btn_save = QPushButton("💾 保存修改")
        btn_save.setStyleSheet("background-color: #4CAF50; color: white; padding: 10px; font-size: 15px;")
        btn_save.clicked.connect(lambda: self.save_edit(dialog, record_id, edit_content, edit_summary, edit_tags))
        layout.addWidget(btn_save)
        
        dialog.exec()
    
    def save_edit(self, dialog, record_id, content_edit, summary_edit, tags_edit):
        new_content = content_edit.toPlainText().strip()
        new_summary = summary_edit.toPlainText().strip()
        new_tags = tags_edit.text().strip()
        
        update_record(record_id, new_content, new_summary, new_tags)
        dialog.accept()
        self.refresh_history()
        QMessageBox.information(self, "保存成功", "记录已更新")
    
    def delete_current_record(self):
        if not self.current_record:
            return
        
        record_id = self.current_record[0]
        reply = QMessageBox.question(
            self, "确认删除",
            f"确定要删除记录 #{record_id} 吗？\n此操作不可恢复。",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            delete_record(record_id)
            self.refresh_history()
            QMessageBox.information(self, "已删除", "记录已永久删除")
    
    # ==================== 页面3：今日回顾 ====================
    def init_review_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        
        self.btn_gen_review = QPushButton("🎲 生成今日回顾（抽取近期学习内容）")
        self.btn_gen_review.setStyleSheet("background-color: #2196F3; color: white; padding: 10px;")
        self.btn_gen_review.clicked.connect(self.do_review)
        layout.addWidget(self.btn_gen_review)
        
        self.review_text = QTextEdit()
        self.review_text.setReadOnly(True)
        self.review_text.setStyleSheet("background-color: #fff8e1; font-size: 14px;")
        layout.addWidget(self.review_text)
        
        self.stack.addWidget(page)
    
    def do_review(self):
        records = get_records_for_review(days=14, count=5)
        if not records:
            self.review_text.setPlainText("知识库为空，先去记录一些学习内容吧！")
            return
        
        context = ""
        for r in records:
            _, content, summary, tags, created = r
            context += f"\n--- [{created[:10]}] {tags} ---\n原文摘要：{content[:300]}...\nAI总结：{summary[:300]}...\n"
        
        self.btn_gen_review.setEnabled(False)
        self.btn_gen_review.setText("生成中...")
        
        profile_text = self.profile.get("background", "") + "\n偏好：" + self.profile.get("preferences", "")
        system_prompt = Prompts.review(profile_text, context)
        
        self.worker = LLMWorker(system_prompt, "请生成今日回顾。")
        self.worker.result_ready.connect(self.on_review_done)
        self.worker.start()
    
    def on_review_done(self, text):
        self.review_text.setPlainText(text)
        self.btn_gen_review.setEnabled(True)
        self.btn_gen_review.setText("🎲 重新生成今日回顾")
    
    # ==================== 页面4：RAG问答（新增） ====================
    def init_rag_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        
        layout.addWidget(QLabel("💬 向知识库提问（RAG）"))
        desc = QLabel("模型会检索你过去保存的学习记录，基于你的个人知识库来回答问题。")
        desc.setWordWrap(True)
        desc.setStyleSheet("color: gray; font-size: 13px;")
        layout.addWidget(desc)
        
        self.rag_question = QTextEdit()
        self.rag_question.setPlaceholderText("例如：我之前学的 Transformer 和 RNN 有什么区别？")
        self.rag_question.setMaximumHeight(100)
        layout.addWidget(self.rag_question)
        
        self.btn_ask = QPushButton("🔍 检索并回答")
        self.btn_ask.setStyleSheet("background-color: #9C27B0; color: white; padding: 10px;")
        self.btn_ask.clicked.connect(self.do_rag_ask)
        layout.addWidget(self.btn_ask)
        
        layout.addWidget(QLabel("📝 回答："))
        self.rag_answer_text = QTextEdit()
        self.rag_answer_text.setReadOnly(True)
        self.rag_answer_text.setStyleSheet("background-color: #f3e5f5; font-size: 14px;")
        layout.addWidget(self.rag_answer_text)
        
        layout.addWidget(QLabel("📚 检索来源："))
        self.rag_sources = QTextEdit()
        self.rag_sources.setReadOnly(True)
        self.rag_sources.setMaximumHeight(120)
        self.rag_sources.setStyleSheet("color: #666; font-size: 12px;")
        layout.addWidget(self.rag_sources)
        
        self.stack.addWidget(page)
    
    def do_rag_ask(self):
        question = self.rag_question.toPlainText().strip()
        if not question:
            QMessageBox.warning(self, "提示", "请输入问题")
            return
        
        self.btn_ask.setEnabled(False)
        self.btn_ask.setText("检索知识库并推理中...")
        self.status_label.setText("状态：RAG检索中...")
        
        rows = search_records_for_rag(question)
        
        if not rows:
            self.rag_answer_text.setPlainText("你的知识库还是空的，先记录一些学习内容吧！")
            self.rag_sources.setPlainText("无检索来源")
            self.btn_ask.setEnabled(True)
            self.btn_ask.setText("🔍 检索并回答")
            self.status_label.setText("知识库为空")
            return
        
        context = ""
        sources = []
        for r in rows:
            _, content, summary, tags, created = r
            context += f"\n--- [{created[:10]}] 标签:{tags} ---\n{summary}\n"
            sources.append(f"[{created[:10]}] {tags or '无标签'}")
        
        self.rag_sources.setPlainText("\n".join(sources))
        
        profile_text = self.profile.get("background", "") + "\n偏好：" + self.profile.get("preferences", "")
        system_prompt = Prompts.rag_answer(profile_text, context, question)
        
        self.worker = LLMWorker(system_prompt, question)
        self.worker.result_ready.connect(self.on_rag_done)
        self.worker.start()
    
    def on_rag_done(self, text):
        self.rag_answer_text.setPlainText(text)
        self.btn_ask.setEnabled(True)
        self.btn_ask.setText("🔍 重新提问")
        self.status_label.setText("RAG回答完成")
    
    # ==================== 页面5：个人背景 ====================
    def init_profile_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        
        layout.addWidget(QLabel("🖥️ 硬件/环境背景（影响AI理解你的场景）："))
        self.profile_edit = QTextEdit()
        self.profile_edit.setPlainText(self.profile.get("background", ""))
        self.profile_edit.setPlaceholderText("例如：我使用 RTX 4060 8GB 显卡，通过 llama.cpp 部署 Qwen2.5 7B Q4 模型...")
        layout.addWidget(self.profile_edit)
        
        layout.addWidget(QLabel("🎯 学习偏好："))
        self.pref_edit = QTextEdit()
        self.pref_edit.setPlainText(self.profile.get("preferences", ""))
        self.pref_edit.setPlaceholderText("例如：我喜欢类比解释，不喜欢数学公式...")
        layout.addWidget(self.pref_edit)
        
        btn_save = QPushButton("💾 保存个人背景")
        btn_save.setStyleSheet("background-color: #FF9800; color: white; padding: 8px;")
        btn_save.clicked.connect(self.save_profile)
        layout.addWidget(btn_save)
        
        info = QLabel("提示：这些信息会作为 System Prompt 的一部分，每次调用 llama.cpp 时自动注入，让AI始终记得你是谁、你的环境是什么。")
        info.setWordWrap(True)
        info.setStyleSheet("color: gray;")
        layout.addWidget(info)
        layout.addStretch()
        
        self.stack.addWidget(page)

# ==================== 启动 ====================
if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())
