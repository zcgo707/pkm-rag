# 🧠 PKM-RAG：个人本地知识管理与回顾系统

> **本地优先 | 隐私安全 | 跨端可用 | 个人 RAG**

一个完全运行在本地、基于你自己的学习记录构建的 **个人知识管理（PKM）+ 检索增强生成（RAG）** 系统。

你通过 AI 学习的内容会被自动提炼、结构化保存，并在你需要时主动回顾，或基于你的历史笔记回答新问题。所有数据存储在本地 SQLite，模型推理通过本地 llama.cpp 完成，**数据不出机器，隐私零泄露**。

---

## ✨ 核心功能

| 功能 | 说明 |
|------|------|
| **📝 智能记录** | 粘贴 AI 对话内容，本地 7B 模型自动提炼核心概念、类比、行动建议 |
| **🏷️ 自动标签** | AI 自动提取 2-3 个分类标签，可手动修正 |
| **📚 知识库** | 结构化存储所有学习记录，支持关键词搜索、编辑、删除 |
| **🧠 主动回顾** | 随机抽取近期内容，生成回忆问题、知识关联、延伸思考 |
| **💬 RAG 问答** | 向自己的知识库提问，模型基于你的历史笔记作答 |
| **⚙️ 个人背景** | 记录硬件环境、学习偏好，每次推理自动注入，让 AI 更懂你 |
| **📱 手机访问** | 配合 Tailscale，手机远程安全访问完整功能 |

---

## 🏗️ 技术架构

```text
┌─────────────┐     ┌─────────────┐     ┌─────────────────┐
│   桌面端     │     │  手机浏览器  │     │   WSL (Linux)   │
│  main.py    │     │  Tailscale  │────▶│  web_server.py  │
│  (PyQt6)    │     │  :8081      │     │  (FastAPI)      │
└──────┬──────┘     └─────────────┘     └────────┬────────┘
       │                                          │
       └──────────────┬───────────────────────────┘
                      │
              ┌───────▼────────┐
              │  learning_data │
              │  ├── knowledge.db   (SQLite)
              │  └── profile.json   (个人背景)
              └────────────────┘
                      │
              ┌───────▼────────┐
              │  llama.cpp     │
              │  Qwen2.5-7B-Q4 │
              │  localhost:8080│
              └────────────────┘


推理层：llama.cpp (llama_cpp.server) 本地运行 Qwen2.5 7B Q4 量化模型

桌面端：PyQt6 原生 GUI，适合电脑前快速记录

服务端：FastAPI + Uvicorn，提供网页版，支持手机远程访问

数据层：SQLite3 单文件数据库 + JSON 个人背景配置

组网：Tailscale 虚拟内网（可选），无需公网 IP 实现手机访问
🚀 快速开始
1. 环境准备
WSL (Ubuntu) 侧：
bash
# 安装 Python 依赖
pip install llama-cpp-python sse-starlette starlette-context fastapi uvicorn jinja2 requests

# 准备模型（假设已下载 Qwen2.5-7B-Instruct-GGUF）
# 模型路径示例：~/models/Qwen2.5-7B-Instruct-GGUF/qwen2.5-7b-instruct-q4_k_m.gguf

Windows 侧（桌面端）：
powershell
pip install PyQt6 requests

2. 启动服务
终端 1 —— 启动模型推理（常驻）：
bash
python -m llama_cpp.server \
  --model ~/models/Qwen2.5-7B-Instruct-GGUF/qwen2.5-7b-instruct-q4_k_m.gguf \
  --n_ctx 4096 \
  --n_gpu_layers 999 \
  --host 0.0.0.0 \
  --port 8080

终端 2 —— 启动网页服务（常驻）：
bash
cd /mnt/d/pkm-rag
python web_server.py
# 默认监听 0.0.0.0:8081

Windows —— 启动桌面端（按需）：
powershell
cd D:\pkm-rag
python main.py

3. 手机远程访问（可选）
1.
WSL 内安装并登录 Tailscale： sudo tailscale up
2.
手机安装 Tailscale App，同账号登录
3.
查看 WSL 的 Tailscale IP： tailscale ip -4
4.
手机浏览器访问： http://100.x.x.x:8081
📖 使用工作流
日常学习
1.
与 Kimi / ChatGPT 对话学习
2.
复制 AI 回复，粘贴到「记录新学习」
3.
点击「生成总结」→ 本地模型提炼核心要点 + 自动标签
4.
确认/修改标签 → 保存到知识库
防遗忘回顾
1.
每天打开「今日回顾」
2.
系统随机抽取近期 5 条记录
3.
模型生成回忆问题 + 知识关联 + 延伸思考
4.
主动回忆，强化长期记忆
知识库问答（RAG）
1.
打开「RAG 问答」页面
2.
提问："我之前学的 Transformer 注意力机制是什么？"
3.
系统在知识库中检索相关内容
4.
模型基于你自己的笔记回答，并标注来源日期
📁 项目结构
text
pkm-rag/
├── main.py              # 桌面端（PyQt6）
├── web_server.py        # 网页服务端（FastAPI）
├── requirements.txt     # Python 依赖清单
├── .gitignore           # 隐私保护配置
├── start_server.sh      # WSL 一键启动脚本
├── start_desktop.bat    # Windows 一键启动脚本
├── learning_data/       # 数据目录（隐私，不上传）
│   ├── knowledge.db     # SQLite 学习记录
│   └── profile.json     # 个人背景配置
└── templates/           # 网页模板（运行时自动生成）
    ├── index.html
    ├── history.html
    ├── review.html
    ├── edit.html
    └── ask.html

🔒 信息安全与隐私说明
本项目设计哲学：本地优先，数据主权归你。
表格
措施
说明
数据不出机器
所有学习记录保存在本地 SQLite，不上传任何云端
模型本地推理
通过 llama.cpp 本地运行 Qwen2.5，无需调用外部 API
个人背景隔离
 profile.json  包含硬件信息、学习偏好，已加入  .gitignore ，不会随代码上传 GitHub
知识库隔离
 learning_data/  目录已加入  .gitignore ，你的学习记录不会泄露
Tailscale 内网
手机访问通过 Tailscale 虚拟内网，不暴露公网端口
无追踪无遥测
代码不含任何数据上报、 使用统计、远程日志
⚠️ Push 到 GitHub 前请确认： .gitignore  已正确配置，且仓库中不包含  learning_data/  和  templates/  目录。
⚙️ 配置说明
修改模型地址
编辑  main.py  和  web_server.py  顶部的  API_BASE ：
python
API_BASE = "http://localhost:8080"  # llama.cpp 服务地址

修改个人背景
在桌面端或网页端的「个人背景」页面编辑，内容会保存到  learning_data/profile.json ，包括：

硬件环境（如 RTX 4060 8GB）

学习偏好（如喜欢类比、不喜欢数学公式）
这些信息每次调用模型时自动注入 System Prompt。
🛠️ 技术栈

推理引擎：llama.cpp (llama_cpp.server)

桌面 GUI：PyQt6

Web 后端：FastAPI + Uvicorn

Web 前端：原生 HTML5 + CSS3 + JavaScript

数据库：SQLite3

组网：Tailscale (可选)
📜 开源协议
MIT License
提示： learning_data/  和  templates/  已加入  .gitignore ，首次运行  web_server.py  时会自动创建  templates/  目录和 HTML 文件。如需重置数据，直接删除  learning_data/  即可。 