# EduAgent — 教育场景的 AI 多智能体辅助平台

> 面向 IT 教育培训机构的 AI 原生教学辅助系统。  
> 基于 **LangChain 1.2.10 + LangGraph 1.0.9 + FastAPI** 构建，通过 OpenAI 兼容中转站调用 **claude-sonnet-5**，检索使用阿里云百炼。

---

## 项目背景

IT 教培机构每天面对四类重复性高、耗费师资的业务：

| 场景 | 痛点 |
|------|------|
| 学员答疑 | 同类问题反复出现，老师精力有限 |
| 试卷批改 | 量大、主观题评分容易不一致 |
| 简历审查 | 老师无暇逐份精读打分 |
| 技术面试 | 缺少随时可陪练并给出专业反馈的「面试官」 |

EduAgent 将这四类业务分别封装为独立的 AI Agent，每个 Agent 融合了企业私有知识、内置了完整业务流程、并配备了工程化容错机制。

---

## 四大核心 Agent

| Agent | 业务能力 | 核心技术范式 |
|-------|---------|------------|
| **智能问答（QA）** | 基于课程知识库实时答疑 | Milvus 混合检索 + 百炼向量化与精排 + SSE 流式 |
| **试卷批改（Exam）** | 自动批改选择题 / 简答题 / 编程题 | 三轨并行批改 + HitL 教师确认环 |
| **简历审查（Resume）** | 六维度评分并给出改进建议 | PDF 解析 + 结构化抽取 + 多维度并行评分 |
| **模拟面试（Interview）** | 五阶段全程技术面试陪练 | 状态机对话 + Think Tool 双轨质量评估 |

**AI 助手**通过 `POST /api/v1/chat/stream` 接收消息。问候等规则命中后直接回复，其余消息交给模型识别意图。路由卡片根据 `routing_decision` 事件的 `execution_mode` 和 `fallback_used` 显示识别成功、需要澄清、多 Agent 协同或已降级处理。模型调用失败或意图标签无效时，系统转入智能问答。

在 [Debugger 中核对路由状态](docs/learning/README.md#核对路由状态)。RAG 标签显示问答检索分数，来自单独的 `meta` 事件。

---

## 技术栈

| 层面 | 选型 |
|------|------|
| 开发语言 | Python 3.11（严格锁定） |
| Web 框架 | FastAPI + SSE-Starlette |
| Agent 框架 | LangChain 1.2.10 + LangGraph 1.0.9 |
| 对话、批改、摘要与意图识别 | claude-sonnet-5（OpenAI 兼容中转站） |
| 向量数据库 | Milvus |
| 关系数据库 | PostgreSQL + SQLAlchemy（全异步）|
| 缓存 | Redis |
| 对象存储 | MinIO |
| 嵌入模型 | qwen3.7-text-embedding-flash（阿里云百炼） |
| 精排模型 | qwen3.7-text-rerank（阿里云百炼） |
| 前端 | Vue3 + TypeScript + Element Plus |

> 后端按需调用远程接口，启动时无需下载、加载或预热模型权重。

---

## 系统架构

```
┌─────────────────────────────────────────────────┐
│              前端层   Vue3 SPA (:3000)            │
└────────────────────┬────────────────────────────┘
                     │ HTTP / SSE
┌────────────────────▼────────────────────────────┐
│            API 层   FastAPI (:8000)              │
│          JWT 鉴权 / SSE 流式 / 文件上传            │
└────────────────────┬────────────────────────────┘
                     │
┌────────────────────▼────────────────────────────┐
│          编排层   Orchestrator                   │
│    规则和中转模型识别意图 → 单 Agent 路由 / Pipeline     │
└──────┬───────────┬───────────┬───────────┬──────┘
       │           │           │           │
  ┌────▼───┐  ┌───▼────┐  ┌───▼────┐  ┌───▼──────┐
  │  QA    │  │  Exam  │  │Resume  │  │Interview │  ← LangGraph StateGraph × 4
  │ Agent  │  │ Agent  │  │ Agent  │  │  Agent   │
  └────────┘  └────────┘  └────────┘  └──────────┘
                       公共层
       ├── LLM Factory（OpenAI 兼容中转站）
       ├── 百炼 Embedding / Rerank / MemorySaver
       └── MCP Server（知识库检索 + Web 搜索）
                     │
┌────────────────────▼────────────────────────────┐
│   数据层   PostgreSQL · Redis · Milvus · MinIO   │
└─────────────────────────────────────────────────┘
```

---

## 环境要求

- Python **3.11**（严格锁定，不兼容其他版本）
- uv（管理 Python 环境）
- Docker & Docker Compose
- 中转站 API Key 和阿里云百炼 API Key

---

## 快速开始

### 1. 克隆项目 & 创建环境

```bash
git clone <repo-url>
cd EduAgent

uv venv --python 3.11 EduAgentEnv  # 已有环境可跳过
source EduAgentEnv/bin/activate
uv pip install -r requirments.txt
```

### 2. 配置环境变量

```bash
cp -n .env.example .env.local
```

打开 `.env.local`，填写必填项：

```ini
DB_USER=your_db_user
DB_PASSWORD=your_db_password
OPENAI_BASE_URL=http://8.134.19.201:20089/v1
# 使用的模型名称
OPENAI_MODEL=claude-sonnet-5
# 你自己的 API 密钥
OPENAI_API_KEY=

# 阿里云百炼（北京地域），向量化和重排共用此密钥
DASHSCOPE_BASE_URL=https://dashscope.aliyuncs.com/api/v1
DASHSCOPE_EMBEDDING_MODEL=qwen3.7-text-embedding-flash
DASHSCOPE_RERANK_MODEL=qwen3.7-text-rerank
DASHSCOPE_API_KEY=
JWT_SECRET_KEY=any-random-secret-string
```

`OPENAI_API_KEY` 只供中转站使用，`DASHSCOPE_API_KEY` 供百炼的向量化和重排共用。默认使用[百炼北京地域](https://help.aliyun.com/zh/model-studio/base-url)，如使用其他地域或业务空间专属域名，请将 `DASHSCOPE_BASE_URL` 改为对应的原生 API 地址，保留路径 `/api/v1`。更新配置后重启后端。

中转站需要支持 `/chat/completions`、SSE 流式输出和工具调用。当前中转地址使用明文 HTTP，建议使用服务商提供的 HTTPS 地址再传输真实密钥和学员资料。不要把密钥写进前端或提交到 Git。

### 3. 启动基础设施

```bash
docker compose --env-file .env.local up -d postgres minio etcd milvus
```

### 4. 初始化数据（首次运行）

```bash
python scripts/init_milvus.py       # 创建 Milvus Collection
python scripts/seed_data.py         # 写入测试用户与试卷数据
```

### 5. 验证环境

```bash
python check_env.py
```

### 6. 启动后端

```bash
# 在项目根目录（EduAgent/）下执行
uvicorn backend.main:app --host 0.0.0.0 --port 8000
```

### 7. 启动前端

```bash
cd frontend
npm install
npm run dev
```

---

## 服务端口

| 服务 | 端口 | 说明 |
|------|------|------|
| FastAPI 后端 | **8000** | REST + SSE 接口，`/docs` 查看 Swagger |
| Vue3 前端 | **3000** | 学员 / 教师 / 管理员界面 |
| PostgreSQL | **5433** | 宿主机 5432 已占用，隔离到 5433 |
| Redis | **6380** | 宿主机 6379 已占用 |
| MinIO API | **9002** | 宿主机 9000 已占用 |
| MinIO 控制台 | **9003** | 对象存储管理 |
| Milvus | **19531** | 宿主机 19530 已占用 |
| Langfuse | **3001** | LLM 调用追踪与可观测性 |

> 所有连接配置统一从 `.env.local` 读取，**禁止硬编码端口号**。

---

## 访问地址 & 测试账号

| 地址 | 说明 |
|------|------|
| http://localhost:3000 | 前端应用 |
| http://localhost:8000/docs | FastAPI 接口文档（Swagger） |
| http://localhost:3001 | Langfuse 可观测性平台 |
| http://localhost:9003 | MinIO 控制台 |

| 角色 | 密码 |
|------|------|
| student | Student@123456 |
| teacher | Teacher@123456 |
| admin | Admin@123456 |

---

## 目录结构

```
EduAgent/
├── backend/
│   ├── main.py                  # FastAPI 入口 & lifespan（MCP 服务 + DB 迁移）
│   ├── config.py                # pydantic-settings 配置（从 .env.local 读取）
│   ├── dependencies.py          # JWT 鉴权依赖注入
│   ├── api/v1/                  # 路由：unified_chat / qa / exam / resume / interview / auth
│   ├── agents/                  # 四大 Agent
│   │   ├── qa/                  # graph.py / nodes.py / state.py / prompts.py
│   │   ├── exam/
│   │   ├── resume/
│   │   └── interview/
│   ├── core/
│   │   ├── llm_factory.py       # LLM 统一工厂（OpenAI 兼容中转站）
│   │   ├── orchestrator.py      # 编排器（意图路由 + Pipeline）
│   │   ├── knowledge_base.py    # Milvus 混合检索
│   │   ├── reranker.py          # 召回与百炼精排
│   │   ├── dashscope.py         # 百炼向量化与重排 HTTP 接口
│   │   ├── memory.py            # MemorySaver 对话记忆管理
│   │   └── retry.py             # 三层兜底重试
│   ├── db/migrations.py         # 启动时自动执行的幂等 DDL 补丁
│   └── mcp/                     # MCP Server（知识库检索 + Web 搜索）
├── frontend/src/
│   ├── views/                   # 页面（qa / exam / resume / interview / login）
│   ├── api/                     # HTTP 客户端封装
│   └── stores/                  # Pinia 状态管理
├── scripts/
│   ├── init_milvus.py           # 初始化向量集合
│   ├── seed_data.py             # 填充测试数据
│   ├── seed_interview_questions.py  # 导入面试题
│   ├── seed_standard_exam.py    # 导入标准试卷
│   ├── manual_tests/            # 独立的手动联调脚本
│   └── build_knowledge_base.py  # 导入知识库文档
├── learning/
│   ├── review/                  # Python 和框架练习
│   ├── understant_sse/          # SSE 示例
│   └── mcp/                     # MCP 加法服务与客户端
├── docs/learning/               # 调试工作台、断点指南与思维导图
├── tests/                       # pytest 自动化测试
│   └── self_checks/             # 从业务模块移出的独立自测
├── check_env.py                 # 环境自检
├── requirments.txt
├── docker-compose.yml
└── .env.example
```

---

## 测试与学习示例

在项目根目录运行 `python -m pytest -q tests` 执行自动化测试。以下自测和示例需要单独启动。

| 命令 | 用途 |
|------|------|
| `python -m tests.self_checks.qa_nodes` | 验证问候词规则和问答记忆节点 |
| `python -m tests.self_checks.resume_nodes` | 默认只编译简历图并核对节点。另传 `--state` 和 `--student-id` 会调用模型并写入测试库 |
| `python -m tests.self_checks.database` | 只读检查数据库连接和表数量 |
| `python -m tests.self_checks.auth` | 在本机 8000 端口单独启动认证路由，需先停止占用该端口的服务 |
| `python -m tests.self_checks.orchestrator --help` | 查看问答与摘要自测参数。两项都会调用模型，问答还可能写入数据库 |
| `python -m tests.self_checks.exam_publish` | 在测试库写入临时提交，验证成绩发布，随后清理本次记录 |

运行 MCP 加法示例时，在一个终端运行 `python -m learning.mcp.hello_mcp`，再在另一终端运行 `python -m learning.mcp.check_hello`。示例使用本机 8009 端口。

需要初始化面试题库时，在开发库上运行一次 `python -m scripts.seed_interview_questions`。每次执行都会新增 10 道题。

---

## 知识库导入

原有 `knowledge_domain` 集合保留。新模型生成的向量与旧向量不能混用，请从原始 PDF 或 Markdown 重新导入到 `knowledge_domain_qwen37_flash`。首次使用时，在 Milvus 启动后执行以下命令，替换文件路径及课程 ID。

```bash
python scripts/init_milvus.py
python scripts/build_knowledge_base.py --file "课程讲义.md" --course_id "课程UUID"
```

初始化脚本遇到已有集合会跳过。导入默认通过中转站生成上下文，加上 `--no-context` 可跳过这一步，导入时只需百炼密钥。文档分块与用户查询都会发送给百炼，候选片段会提交给重排接口。

[百炼向量接口](https://help.aliyun.com/zh/model-studio/text-embedding-synchronous-api/)每批最多处理 20 条，建库与查询都使用 1024 维稠密向量。关键词分支对中文双字和英文单词进行哈希和词频归一化，无需加载模型。Milvus 混合召回后由[百炼重排接口](https://help.aliyun.com/zh/model-studio/text-rerank-api)评分。更换模型后建议用课程样本复核原有的 0.75 置信度阈值。

---

## 容错机制

系统内置三层兜底，任何情况下用户都能拿到响应：

| 层级 | 触发条件 | 处理方式 |
|------|---------|---------|
| 第一层：自动重试 | 网络抖动 / LLM 超时 | 间隔 1s / 3s 重试，最多 2 次 |
| 第二层：Agent 降级 | 重试后仍失败 | 问答直答 / 批改跳过 Judge0 / 简历给格式提示 / 面试给基础反馈 |
| 第三层：系统兜底 | 所有降级均失败 | 友好提示 + 已完成结果持久化 + 错误记录 |

---

## 常见问题

**Q: 后端启动报 `extra inputs are not permitted`**

`.env.local` 中保留旧字段没有问题，`config.py` 已设置 `extra = "ignore"` 自动忽略。

**Q: Milvus 连接超时**

确认 etcd 和 milvus-standalone 容器均已 healthy：

```bash
docker-compose ps | grep -E "milvus|etcd"
```

**Q: 前端 SSE 无流式效果**

QA 和面试的 SSE 接口直连 `http://localhost:8000`，不经过 Vite proxy，属于正常设计。

**Q: 模拟面试如何快速结束？**

点击输入框右侧的**"结束面试"**按钮，AI 将跳过剩余阶段直接生成报告（约 10-30 秒）。

**Q: 试卷批改一直显示"AI 批改中"**

批改为后台异步任务，刷新页面可获取最新状态。若超过 15 分钟未完成，记录将自动标记为 `failed`，可重新提交。

---

## 配套课件

完整学习课件位于 `EduAgent课件/` 目录，共 10 章：

| 章节 | 内容 |
|------|------|
| 第一章 | 项目简介与 Agent 核心概念 |
| 第二章 | 工具介绍（async / Pydantic / LangChain / LangGraph / FastAPI）|
| 第三章 | 环境搭建与工程地基 |
| 第四章 | 简历审查 Agent |
| 第五章 | RAG 智能问答系统 |
| 第六章 | 试卷批改 Agent（含 HitL）|
| 第七章 | 模拟面试 Agent |
| 第八章 | 系统集成与编排 |
| 第九章 | 前端集成扩展 |
| 第十章 | 收尾、能力迁移与面试题集 |

生成 HTML 讲义：

```bash
# 在 docs/ 目录下执行
mkdocs serve   # 本地预览（:8080）
mkdocs build   # 输出静态 HTML 到 site/
```

---

## License

本项目仅供教学使用，未经授权不得用于商业目的。  
© 黑马程序员
