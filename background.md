=== PROJECT SPEC: PKM-RAG ===
TYPE: Local-first Personal Knowledge Management + RAG
PHILOSOPHY: Data never leaves machine. Zero telemetry.

--- HARDWARE & RUNTIME ---
Host: Windows + WSL2 (Ubuntu)
GPU: RTX 4060 8GB
LLM Backend: llama.cpp via llama_cpp.server
Model: Qwen2.5-7B-Instruct-Q4_K_M
Launch: python -m llama_cpp.server --model ~/models/... --n_ctx 4096 --n_gpu_layers 999 --host 0.0.0.0 --port 8080
API Format: OpenAI-compatible (/v1/chat/completions)
Local API Base: http://localhost:8080

--- DATA LAYER ---
Shared Dir: D:\pkm-rag\learning_data\ (mounted to /mnt/d/pkm-rag/learning_data in WSL)
DB: SQLite3 | knowledge.db | table: records(id, content, summary, tags, created_at)
Profile: profile.json | keys: background (hw/env), preferences (learning style)
Profile Injection: Auto-appended to every System Prompt sent to local LLM

--- DESKTOP CLIENT ---
File: main.py
Stack: PyQt6, runs on Windows natively
Pages: 
  1. Record: Paste AI chat → LLM summarizes + auto-tags → Save to DB
  2. Library: List/search records; Edit/Delete enabled
  3. Review: Random sample 5 records from last 14 days → LLM generates recall questions + connections + advanced thought
  4. RAG Ask: User question → DB text search (LIKE on content/summary/tags) → top records injected into context → LLM answers based on personal notes
  5. Profile: Edit background & preferences (writes profile.json)

--- WEB SERVER ---
File: web_server.py
Stack: FastAPI + Uvicorn + Jinja2, runs in WSL
Listen: 0.0.0.0:8081
Remote Access: Tailscale (WSL IP 100.x.x.x:8081)
Auto-generates: templates/ (index, history, review, edit, ask .html)
Routes: / /history /review /ask /edit/{id} | POST /summarize /save /edit/{id} /delete/{id} /ask
Data: Shares identical knowledge.db and profile.json with desktop client

--- PROMPT ENGINEERING PROTOCOL ---
Summary Prompt:
  - Injects profile.json text as "User Background"
  - Requires output: 1-sentence summary, 3-5 core concepts w/ plain explanations, analogy tied to user background, 1 actionable next step
  - Mandatory trailer: "TAGS: tag1, tag2, tag3"
  - Backend parses "TAGS:" to auto-fill tag field (editable before save)

Review Prompt:
  - Injects profile + 5 sampled records
  - Output: 3 recall questions (no answers), 2 cross-topic connections, 1 advanced extension question

RAG Prompt:
  - Injects profile + top-N retrieved records from DB text search
  - Instruction: answer from user's notes; cite dates if possible; admit if unrelated

--- FEATURE MATRIX (Desktop vs Web) ---
Feature               | Desktop | Web
----------------------|---------|----
Record + Summarize    |    ✅   |  ✅
Auto-tags             |    ✅   |  ✅
Library (CRUD)        |    ✅   |  ✅
Spaced Review         |    ✅   |  ✅
RAG Q&A               |    ✅   |  ✅
Profile Edit          |    ✅   |  ✅
Mobile Access         |    ❌   |  ✅ (Tailscale)

--- SECURITY & GIT ---
.gitignore blocks: learning_data/, templates/, *.gguf, models/
Push Target: https://github.com/zcgo707/pkm-rag
No secrets, no DB, no model files in repo

--- CURRENT GAPS / NEXT ITERATION TARGETS ---
1. No semantic search (only SQLite LIKE). Future: add bge-small-zh embeddings + faiss-cpu.
2. No spaced repetition algorithm (SM-2/FSRS). Current review is random sample.
3. No async LLM calls in desktop (blocks UI during generation).
4. No API auth on web_server (Tailscale-only security).
5. No dark mode in PyQt.
6. No system tray / background service.
