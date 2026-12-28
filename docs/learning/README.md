# EduAgent 前后端联调与断点指南

[打开 Studio 的「你好」路线](eduagent_studio.html#intent_rule/1) · [技术问答路线](eduagent_studio.html#intent_qa/1) · [完整 OPML 导图](eduagent.opml)

第一次调试，建议在首页点 **AI 助手**，发送「你好」。这条请求经过登录鉴权、FastAPI 和流式响应，命中问候规则就返回，便于先看清浏览器和后端如何配合。

## 启动项目

以下命令从项目根目录执行。已有服务可以直接复用。首次使用请先按[项目启动说明](../../README.md#快速开始)创建 Python 3.11 环境、安装依赖并配置根目录下的 `.env.local`。

1. **准备数据库。** 登录需要 PostgreSQL 和可用账号。本地使用项目的 Docker Compose 配置时，可以先启动数据库。

   ```bash
   docker compose --env-file .env.local up -d postgres
   ```

   如果是全新的开发数据库，等建表完成后可执行 `EduAgentEnv/bin/python -m scripts.seed_data` 写入开发账号。已有账号直接登录即可。此命令只初始化用户，试卷和讲义需要另行准备。

2. **用 PyCharm 调试后端。** 项目解释器选 `EduAgentEnv/bin/python`，工作目录选项目根目录。在运行配置中选择 Python 模块 `uvicorn`，参数填 `backend.main:app --port 8000`，点击 **Debug**。如果已有「EduAgent 后端」配置，可以复制一份，去掉热重载选项，便于稳定命中断点。

   只想运行服务时，也可以在终端执行下面的命令。两种启动方式选一种即可。

   ```bash
   EduAgentEnv/bin/python -m uvicorn backend.main:app --port 8000
   ```

   打开 [健康检查](http://localhost:8000/health) 验证服务可访问。启动时会尝试迁移数据库，失败时仍可能返回健康状态，可在后端日志中检查 `app.migrations_failed`。

3. **另开终端启动 Vue。** 首次进入 `frontend` 目录后执行一次 `npm install` 安装依赖。

   ```bash
   cd frontend
   npm run dev
   ```

   打开 [登录页](http://localhost:3000/login)，以 Vite 终端实际显示的地址为准。登录后在首页找到「AI 助手」，点击「立即体验」进入 [/chat](http://localhost:3000/chat)。

准备调试技术问答时，再检查模型服务、百炼向量化与精排配置。知识库检索还需要 Milvus 及已导入的讲义，参考[项目启动说明](../../README.md#快速开始)。调用外部模型可能产生费用。

## 跟踪一条「你好」

打开浏览器开发者工具。**Network** 查看实际请求和响应，**Sources** 按文件名搜索 Vue 或 TypeScript 源码，点击行号设置断点。后端 Python 断点在 PyCharm 编辑器左侧设置。

**先看登录。** [LoginView.vue 第 73 行](../../frontend/src/views/LoginView.vue#L73) 调用登录接口，发送 `POST /api/v1/auth/login`。[auth.py 第 61 行](../../backend/api/v1/auth.py#L61) 查询账号，密码校验通过后签发 JWT。之后聊天请求携带 Bearer 凭证，[get_current_user](../../backend/dependencies.py#L38) 验证后给接口提供当前用户。检查登录状态即可，分享截图前请遮住凭证。

**再看发送。** 打开 [/chat](http://localhost:3000/chat)，先设好下面的断点，再输入「你好」并按回车。浏览器暂停在 `fetch` 时，先继续执行，让请求真正发出去。

**POST 到底在哪里匹配？** [工作台第 2 步](eduagent_studio.html#intent_rule/httpMatch-277)展示路径的组成。[应用前缀](../../backend/main.py#L79) `/api/v1`、[模块前缀](../../backend/api/router.py#L11) `/chat` 和[装饰器](../../backend/api/v1/unified_chat.py#L277) `@router.post("/stream")` 共同注册了 `POST /api/v1/chat/stream`。装饰器在加载模块时执行。每次请求到达后，框架匹配到这个接口，再按照[第 280 行的 Depends](../../backend/api/v1/unified_chat.py#L280) 准备 `current_user`。所以发送消息后，项目内的第一个后端断点可以停在鉴权函数里。

下面是「你好」路线中适合初次调试的断点。两个调试器各自暂停和恢复。浏览器拿到响应头就能继续运行，后续读流与后端生成事件可能交错。

| 在哪里停 | 在 Watch 中查看 | 这一刻发生了什么 |
| --- | --- | --- |
| 浏览器 [UnifiedChatView.vue:219](../../frontend/src/views/UnifiedChatView.vue#L219) | `[text, sessionId.value, Boolean(auth.token)]` | 核对消息、会话编号和凭证是否存在 |
| PyCharm [dependencies.py:54](../../backend/dependencies.py#L54) | `credentials.scheme, bool(credentials.credentials)` | HTTPBearer 已拆出凭证，准备校验 JWT |
| PyCharm [dependencies.py:59](../../backend/dependencies.py#L59) | `bool(payload.get("sub")), payload.get("role", "student")` | 解码成功，即将读取用户字段 |
| PyCharm [dependencies.py:69](../../backend/dependencies.py#L69) | `bool(user_id), role, bool(tenant_id)` | 鉴权通过，返回字典供接口参数使用 |
| PyCharm [unified_chat.py:298](../../backend/api/v1/unified_chat.py#L298) | `req.message, current_user["role"]` | 请求字段校验通过，进入接口，定义内部生成器函数 |
| PyCharm [unified_chat.py:379](../../backend/api/v1/unified_chat.py#L379) | `req.message, req.session_id` | FastAPI 已完成校验，接口准备返回 SSE 响应 |
| PyCharm [unified_chat.py:300](../../backend/api/v1/unified_chat.py#L300) | `req.message` | 开始生成响应内容，准备调用规则函数 |
| PyCharm [unified_chat.py:168](../../backend/api/v1/unified_chat.py#L168) | `t_lower in _HELLO_KEYWORDS` | 清理后的问候语命中规则，结果为 True |
| PyCharm [unified_chat.py:302](../../backend/api/v1/unified_chat.py#L302) | `pre_reply == _REPLY_HELLO` | 将整段问候语封装为一个 token 事件 |
| 浏览器 [UnifiedChatView.vue:257](../../frontend/src/views/UnifiedChatView.vue#L257) | `raw.slice(0, 72)` | 已把字节块解码并拆出完整的 `data:` 行，准备解析 JSON |
| 浏览器 [UnifiedChatView.vue:277](../../frontend/src/views/UnifiedChatView.vue#L277) | `evt.content` | 浏览器读到回复，即将追加到流式文本 |
| 浏览器 [UnifiedChatView.vue:245](../../frontend/src/views/UnifiedChatView.vue#L245) | `[done, buf.length]` | 设条件 `done === true`，仅在读流结束时停下。这个布尔值和响应内的 `done` 事件分开观察 |
| 浏览器 [UnifiedChatView.vue:326](../../frontend/src/views/UnifiedChatView.vue#L326) | `streamingText.value` | 连接已读完，准备将完整回复放进消息列表 |

**如何确认这就是一次 POST？** 在 Network 搜索 `stream`，选中路径为 `/api/v1/chat/stream` 的 POST，核对 Payload 中的 `message` 和 `session_id`。跨域时还可能出现 OPTIONS 预检请求。

请求和回复共用一次 HTTP 交互。POST 负责提交输入，服务端以 `text/event-stream` 返回 SSE。查看响应里的 `data:` 行，问候分支依次发送 `token` 和 `done`。Vue 读取到响应流结束后再保存消息。

**第 379 行为什么先于第 300 行？** 创建 `EventSourceResponse` 时先拿到异步生成器，等服务端开始迭代，才会执行生成器里的第 300 行。直接在两处下断点并按 Resume 就能看出先后顺序。

## 同一句话，两个入口

| 首页入口 | 浏览器发出的请求 | 输入「你好」后的路径 |
| --- | --- | --- |
| [AI 助手](http://localhost:3000/chat) | [POST /api/v1/chat/stream](../../frontend/src/views/UnifiedChatView.vue#L219) | [统一入口规则](../../backend/api/v1/unified_chat.py#L300) 返回问候模板，跳过模型和知识库 |
| [智能问答](http://localhost:3000/qa) | [POST /api/v1/qa/chat/stream](../../frontend/src/views/qa/QAChatView.vue#L233) | [问答接口](../../backend/api/v1/qa.py#L93) 启动 QA 图，[分类节点](../../backend/agents/qa/nodes.py#L270) 将输入判为 GENERAL。关闭联网时由模型直接生成回答 |

再在 AI 助手问「Redis 是什么？」。如果规则未命中，观察 [第 307 行](../../backend/api/v1/unified_chat.py#L307) 的模型路由调用，在 [第 324 行](../../backend/api/v1/unified_chat.py#L324) 查看 `label`。当它为 `qa` 时，统一入口直接[取用 QA 图](../../backend/api/v1/unified_chat.py#L392)，无需再发一次问答专页的 POST。

模型分类、检索得分和来源都取决于本次请求。进入检索分支后，在 [qa/graph.py:44](../../backend/agents/qa/graph.py#L44) 查看 `state.get("is_high_confidence")`，判断后续会走知识库回答、直接回答还是联网补充。

## 核对路由状态

先在 [发送路由事件](../../backend/api/v1/unified_chat.py#L310) 处查看 `decision.label`、`decision.execution_mode.value`、`decision.fallback_used` 和 `decision.reason`。再到 [浏览器接收事件](../../frontend/src/views/UnifiedChatView.vue#L260) 处核对 `evt`，最后在 [路由卡片](../../frontend/src/components/chat/RoutingDecisionCard.vue#L61) 查看状态。

| 卡片状态 | 触发条件 | 后续处理 |
| --- | --- | --- |
| 识别成功 | `fallback_used=false`，模式为 `single` | 执行问答或引导用户前往对应专页 |
| 需要澄清 | 模式为 `clarify` | 返回追问，等待用户补充 |
| 多 Agent 协同 | 模式为 `pipeline` | 返回求职计划，用户按步骤进入简历和面试页面 |
| 已降级处理 | `fallback_used=true` | 模型调用失败、返回内容无法解析或标签无效，转入智能问答 |

澄清和协同没有单一目标，`agent_type` 为 `null`。区分正常问答和降级问答时，两者的 `label` 都是 `qa`，查看 `fallback_used` 即可。路由事件不含评分。问答产生的 `meta.confidence` 仍用于 RAG 检索分数展示。

## 使用 Studio 定位源码

- Studio 提供路线导航。切换路线或点击节点只更新图与源码说明，实际请求由你在 Vue 页面提交。
- 右侧的阶段菜单可以跳到鉴权、模型路由、浏览器读流等环节。紫色「读源码」节点解释注册与参数声明，点「跳到断点」可直接定位到下一个可暂停的位置。点虚线分支会跳到对照路线的相应步骤。
- 想观察框架内部时，展开「跟进框架断点」。例如在本项目环境的 `starlette/routing.py:736` 观察 `scope["method"], scope["path"], scope["endpoint"].__name__`，再到 `fastapi/routing.py:298` 看依赖解析，最后到第 308 行看参数是否齐全。框架文件位于解释器的 `site-packages` 下，版本变化时按函数名定位。
- 按 `V` 切换流程图和深度导图，用左右方向键浏览步骤。在导图中搜索函数名或 `unified_chat.py:300`，按 Enter 到下一处，Shift + Enter 回到上一处。
- 用「复制位置」定位源码，「复制断点清单」保存当前路线。前端表达式放到浏览器 Watch，Python 表达式放到 PyCharm Watches。条件表达式可填入对应断点的 Condition。
- 暂停时高亮行通常尚未执行。用 Step Over 执行当前行，Step Into 进入函数，Resume 继续到下个断点。浏览器和 PyCharm 各自控制暂停和继续，切换窗口前先恢复当前窗口的执行。
- 可从页面下载完整 OPML，也可以打开[项目内的 OPML](eduagent.opml)。旧书签可通过[原流程图入口](eduagent.html)和[原思维导图入口](eduagent_debug_mindmap.html)继续访问。

## 调试专页前确认数据范围

聊天页给出引导卡片后，点击进入专页并提交表单才会触发对应业务。请使用开发环境和可用于调试的资料，文件中提取的内容可能发送给已配置的外部模型。

- **简历审查**上传 PDF 后创建数据库记录。HTTP 202 表示任务已受理，报告页继续轮询至 `done` 或 `failed`。
- **试卷批改**提交 .docx 和有效试卷 ID 后启动后台批改。教师确认会发布成绩，操作前先核对提交编号。等待教师确认时保留同一个后端进程，重启会丢失内存检查点。
- **模拟面试**创建会话后通过多轮对话推进阶段，结束时写入报告。保留同一个会话编号和后端进程，观察最后一次 SSE 与报告查询。

## 常见问题

| 现象 | 先检查什么 |
| --- | --- |
| 后端断点一直未命中 | 在 Network 核对完整路径和端口。确认正在调试接收请求的 Uvicorn 进程，浏览器也已从发送断点继续。 |
| POST 返回 404 或 405 | 核对服务端口、完整路径和 HTTP 方法。前端页面地址 `/chat` 和接口路径 `/api/v1/chat/stream` 不同。 |
| 聊天返回 403 或 401 | 本项目 FastAPI 0.117.1 中，缺少 Bearer 凭证或认证方式不符时，HTTPBearer 可直接返回 403。JWT 无效、过期或缺少用户 ID 时，`get_current_user` 返回 401。 |
| 鉴权已通过，业务断点没停，响应为 422 | 看响应 `detail` 中的 `loc` 和 `msg`，对照 Payload 检查字段和长度。若 JSON 本身无法解析，422 也可能发生在鉴权之前。 |
| HTTP 200 但页面没有完整答案 | 检查 SSE 中是否出现 `error`，以及后端对应请求的异常日志。流开始后仍可能发生模型或检索错误。 |
| 只看到问候语，模型断点没有停 | 「你好」在 AI 助手页面命中规则。改用技术问题，或切到智能问答页面观察不同分支。 |
| 前端地址能打开，聊天却跨域失败 | 对照 [Vite 配置](../../frontend/vite.config.ts) 与 [后端允许的来源](../../backend/main.py#L70)，确认 `VITE_API_BASE_URL` 指向预期后端。 |

## 调试路线索引

按页面选择路线。点击标题可查看断点、条件和相邻源码。模型分类、检索结果和后台任务状态以你发出的请求为准。

### AI 助手与意图识别

| 路线 | 页面 | 如何触发或观察 |
| --- | --- | --- |
| [智能问答 · qa](eduagent_studio.html#intent_qa/1) | `/chat` | 在首页打开 AI 助手，发送“Redis 是什么？”。 |
| [问候 · 规则命中](eduagent_studio.html#intent_rule/1) | `/chat` | 在首页打开 AI 助手，输入“你好”并按回车发送。 |
| [规则误拦截 · 正则匹配](eduagent_studio.html#intent_misfire/1) | `/chat` | 在首页打开 AI 助手，分两次发送“介绍一下 Redis”和“怎么用 Redis 做缓存？”。 |
| [简历审查 · resume](eduagent_studio.html#intent_resume/1) | `/chat` | 在首页打开 AI 助手，发送“帮我看看简历”。 |
| [试卷批改 · exam](eduagent_studio.html#intent_exam/1) | `/chat` | 在首页打开 AI 助手，发送“帮我批改试卷”。 |
| [模拟面试 · interview](eduagent_studio.html#intent_interview/1) | `/chat` | 在首页打开 AI 助手，发送“我要模拟面试”。 |
| [求职计划 · multi_agent](eduagent_studio.html#intent_plan/1) | `/chat` | 在首页打开 AI 助手，发送“先改简历，再练面试”。 |
| [追问澄清 · clarify](eduagent_studio.html#intent_clarify/1) | `/chat` | 在首页打开 AI 助手，发送“帮我弄一下”。 |
| [解析异常 · 路由降级](eduagent_studio.html#intent_error/1) | `/chat` | 在首页打开 AI 助手，发送“Redis 是什么？”。仅在模型输出无法解析为 JSON 时跟进此分支。 |
| [未知标签 · 路由降级](eduagent_studio.html#intent_invalid/1) | `/chat` | 在首页打开 AI 助手，发送“Redis 是什么？”。仅在模型返回的标签不在允许列表时跟进此分支。 |
| [模型超时 · 路由降级](eduagent_studio.html#intent_timeout/1) | `/chat` | 在首页打开 AI 助手，发送“Redis 是什么？”。仅在模型调用超时并抛出异常时跟进此分支。 |

### 四个 Agent 的业务页面

| 路线 | 页面 | 如何触发或观察 |
| --- | --- | --- |
| [智能问答 Agent](eduagent_studio.html#rag/1) | `/qa` | 打开智能问答，关闭联网，发送“课程里的 Redis 是什么？”，可替换为已入库的课程知识点。 |
| [简历审查 Agent](eduagent_studio.html#resume_full/1) | `/resume` | 在「简历审查」选择可提交的 PDF（不超过 10 MB），点击「开始审查」后留在报告页观察状态。 |
| [试卷批改 Agent](eduagent_studio.html#exam_full/1) | `/exam` | 在「提交试卷」填写有效试卷 ID，上传 .docx。待批改后用教师账号打开 /teacher/exam-review 审核，学员回到提交记录查看结果。 |
| [模拟面试 Agent](eduagent_studio.html#interview_full/1) | `/interview` | 在「模拟面试」填写目标岗位，开始面试。自我介绍并回答技术问题，点击「结束面试」后查看报告。 |

### 检索、记忆与跨页面操作

| 路线 | 页面 | 如何触发或观察 |
| --- | --- | --- |
| [混合检索全链路](eduagent_studio.html#hybrid/1) | `/qa` | 在智能问答中关闭联网，发送“课程里的 Redis 是什么？”。选择知识库中有资料的问题以便进入精排。 |
| [短期记忆 · 会话与窗口](eduagent_studio.html#short/1) | `/qa` | 打开智能问答，关闭联网。在同一会话先问“课程里的 Redis 是什么？”，等回答结束再追问“课程里的 Redis 怎么设置过期时间？”。 |
| [长期记忆 · 第 10 轮为何未写摘要](eduagent_studio.html#long/1) | `/qa` | 打开智能问答 并关闭联网。在同一新会话逐轮发送“你好”“谢谢”等简短问题，每轮等待完整回复，第 10 轮发送“你好”。 |
| [知识库 · 验证建库与查询](eduagent_studio.html#index/1) | `/qa` | 在智能问答关闭联网，发送一个包含“课程”和已入库知识点的问题。在检索结果里核对文档 ID。 |
| [HyDE 假设文档检索](eduagent_studio.html#hyde/1) | `/qa` | 在智能问答里关闭联网，先问一个课程问题，等回答结束后在同一会话发送“课程没懂”。 |
| [Multi-Query 拆问与去重](eduagent_studio.html#multi_query/1) | `/qa` | 在智能问答中关闭联网，发送“课程有哪些章节”。 |
| [低分直答](eduagent_studio.html#low/1) | `/qa` | 在智能问答中关闭联网，发送“课程里怎样设置未讲过的工具参数？”。以当前资料库首分低于 0.75 的问题为准。 |
| [低分联网](eduagent_studio.html#web/1) | `/qa` | 在智能问答中开启联网，发送“课程里怎样设置未讲过的工具参数？”。以当前资料库首分低于 0.75 的问题为准。 |
| [通用直答](eduagent_studio.html#general/1) | `/qa` | 在智能问答中关闭联网，发送“你好”。 |
| [通用联网](eduagent_studio.html#general_web/1) | `/qa` | 在智能问答中开启联网，发送“你好”。 |
| [空召回与待补充队列](eduagent_studio.html#empty/1) | `/qa` | 在智能问答关闭联网，发送“课程有哪些章节”。当本租户对应的检索结果都为空时，跟踪本分支。 |
| [精排异常与流式错误](eduagent_studio.html#rerank_error/1) | `/qa` | 在智能问答开启联网，发送已有资料的课程问题。发生百炼精排异常时，再跟踪异常和浏览器收到的 error。 |
| [同一句追问 · 新旧会话对照](eduagent_studio.html#memory_compare/1) | `/qa` | 打开智能问答 并关闭联网。在 A 先问“课程里的 Redis 缓存怎么设置？”，再问“课程里说的它何时失效？”。等回答完成，点会话列表旁的加号，在 B 只发追问。 |
| [问候分数 · 检查点与 SSE 对照](eduagent_studio.html#memory/1) | `/qa` | 打开智能问答，关闭联网。先问“课程里的 Redis 是什么？”，在同一会话说“你好”。等待完成，再点加号新建会话，只发“你好”。 |
| [增量摘要 · 第 20 轮为什么仍未更新](eduagent_studio.html#summary_update/1) | `/qa` | 打开智能问答，关闭联网。沿用第 10 轮检查摘要时的会话，逐轮完成 19 轮问答。第 20 轮发送“课程里的 Redis 缓存如何过期？”。 |
| [流式输出](eduagent_studio.html#stream/1) | `/qa` | 在智能问答中关闭联网，发送“你好”。打开浏览器 Network，查看 stream 请求的 Response。 |
| [求职准备 · 简历到面试](eduagent_studio.html#pipeline/1) | `/chat` | 在 AI 助手发送“先改简历，再练面试”。从计划卡进入简历页，审查完成后到面试页选择该报告并开始。 |
| [求职准备 · 审查失败](eduagent_studio.html#pipeline_failure/1) | `/resume` | 上传自己的测试 PDF，在报告页检查状态。只有审查失败时才会返回 failed。 |

## 从页面核对知识库来源

问答专页查询已入库的资料，不会触发建库。在 [knowledge_base.py 第 251 行](../../backend/core/knowledge_base.py#L251) 查看候选中的 `document_id`、`chunk_index` 和 `source_name`。在 [reranker.py 第 48 行](../../backend/core/reranker.py#L48) 对照精排后的次序，最后检查页面收到的 `evt.sources`。无候选时不会进入精排。

建库由独立工具 [scripts/build_knowledge_base.py](../../scripts/build_knowledge_base.py#L335) 执行。需要核查原始资料时，可沿下表追溯已有数据。重新建库会调用向量服务并写入目标集合，请先确认使用的环境、授权资料、课程与租户。

| 操作 | 单独运行建库工具时的观察点 |
| --- | --- |
| 读取文件 | [第 304 行](../../scripts/build_knowledge_base.py#L304) 核对传入的 Markdown 或 PDF 路径 |
| 分块 | [第 311 行](../../scripts/build_knowledge_base.py#L311) 查看 `len(chunks)` 和是否开启上下文增强 |
| 向量化 | [第 149 行](../../scripts/build_knowledge_base.py#L149) 检查文档模式，查询侧对应 [reranker.py 第 29 行](../../backend/core/reranker.py#L29) |
| 写入 | [knowledge_base.py 第 137 行](../../backend/core/knowledge_base.py#L137) 查看记录数和文档标识 |
