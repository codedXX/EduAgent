# EduAgent 源码阅读与断点练习

[打开 Studio 流程图与思维导图](eduagent_studio.html#intent_qa/1) · [调试入口](debug_eduagent.py) · [旧版页面](eduagent.html) · [旧版 OPML](eduagent.opml)

**先读统一入口，再读一个 Agent，最后追一个知识点。** 用同一句“Redis 是什么？”贯穿意图识别、问答图、混合检索和回答返回。初次只要在一个文件里设四个断点，就可以看清是谁决定了下一步。

在 PyCharm 里右键 `eduagent_studio.html`，选择 **Open In → Browser**。也可以直接用浏览器打开这个文件。先看实线，点节点查源码与 Watch，按 `V` 切换深度导图。页面底部可下载包含全部 33 条路线的 OPML。虚线箭头切换对照样例，切换后要在 PyCharm 同步修改 **Script parameters** 并重新 Debug。

导图支持按文件和行号搜索，例如 `unified_chat.py:439`。按回车定位下一处，Shift + 回车返回上一处。详情里出现 **复制条件** 时，把条件填入 PyCharm 断点的 **Condition**。暂停后再把 **复制表达式** 的内容放入 Watches。

## 第一次 Debug

1. 用 PyCharm 打开 EduAgent，解释器选 `EduAgentEnv/bin/python`，工作目录选项目根目录。
2. 在 [backend/api/v1/unified_chat.py](../../backend/api/v1/unified_chat.py#L317) 的 **317、318、327、340** 行左侧点出红点。先只打这四个。
3. 右键 [docs/learning/debug_eduagent.py](debug_eduagent.py) 选 **Debug**。脚本参数留空默认跑 `intent_qa`。如果以前配过 `rag`，请在 **Run → Edit Configurations → Script parameters** 改成 `intent_qa`。
4. 黄线所在行还没执行。用 **Step Over** 执行本行，用 **Resume Program** 到下一处断点。想追某个具体函数再用 **Step Into**，误入框架用 **Step Out**。把下面的表达式粘到 Watches。

| 断点 | Watch | 答案 |
|---|---|---|
| [317](../../backend/api/v1/unified_chat.py#L317) | `req.message` | Redis 是什么？ |
| [318](../../backend/api/v1/unified_chat.py#L318) | `pre_reply` | None，规则没有给出答案 |
| [327](../../backend/api/v1/unified_chat.py#L327) | `decision` | label 为 qa，模式为 single，展示值 0.85 |
| [340](../../backend/api/v1/unified_chat.py#L340) | `label` | qa，即将进入 _stream_qa_agent |

**第一组对照**　换成 `intent_rule` 重新 Debug。问候命中时只会停前两处。再换 `intent_resume`，观察最后一处变为 resume，继续到 347 看 `guidance['action_url']`。三个脚本参数走的是同一个统一入口。

```bash
EduAgentEnv/bin/python docs/learning/debug_eduagent.py
EduAgentEnv/bin/python docs/learning/debug_eduagent.py intent_rule
EduAgentEnv/bin/python docs/learning/debug_eduagent.py intent_resume
```

**运行边界**　`intent_*` 在进程内用 HTTPX 的 ASGI 传输向 FastAPI 发 POST，执行真实请求校验、规则、路由、SSE 序列化及对应业务分支。用户身份、模型、数据库、Milvus 与百炼返回由本地替身提供。模拟路由答案是固定示例，不能用来衡量模型准确率。模拟传输收齐正文后才在客户端按行解析，因此不能用控制台输出时间判断真实流式延迟。练习不启动 Vue、真实服务器、数据库迁移或登录流程。

## 跟完主线后，选一组对照实验

| 想弄清的问题 | 按顺序运行的参数 | 重点看什么 |
|---|---|---|
| 问 Redis 为什么只收到助手介绍？ | [intent_rule](eduagent_studio.html#intent_rule) → [intent_misfire](eduagent_studio.html#intent_misfire) → [intent_qa](eduagent_studio.html#intent_qa) | 规则匹配了哪一段文字，模型有没有执行 |
| 模型出错后为什么还能回答？ | [intent_error](eduagent_studio.html#intent_error) → [intent_invalid](eduagent_studio.html#intent_invalid) → [intent_timeout](eduagent_studio.html#intent_timeout) | 区分截断 JSON、未知标签和模拟超时，核对兜底理由 |
| 0.75 和 0.74 差在哪？ | [rag](eduagent_studio.html#rag) → [low](eduagent_studio.html#low) → [web](eduagent_studio.html#web) | 在 [qa/graph.py 第 44 行](../../backend/agents/qa/graph.py#L44) 预测 high、low_direct 和 low_web。两个低分路径都登记待补充问题 |
| 问候也能联网吗？ | [general](eduagent_studio.html#general) → [general_web](eduagent_studio.html#general_web) | 两者都跳过知识库检索。搜索后 [qa/graph.py 第 57 行](../../backend/agents/qa/graph.py#L57) 决定回到哪个生成节点 |
| 如何取回讲义？ | [hybrid](eduagent_studio.html#hybrid) → [hyde](eduagent_studio.html#hyde) → [multi_query](eduagent_studio.html#multi_query) | 对比原问题、假设文档和三个子查询，检查过滤条件与去重 |
| 没找到资料和精排失败有什么区别？ | [empty](eduagent_studio.html#empty) → [rerank_error](eduagent_studio.html#rerank_error) | 空召回会走低分直答。越界分数 1.2 触发预期的 HTTP 500，练习脚本捕获并核验 |
| 同一句追问能看到哪些历史？ | [short](eduagent_studio.html#short) → [memory_compare](eduagent_studio.html#memory_compare) → [memory](eduagent_studio.html#memory) | 同会话和新会话的模型输入分别有 4 条、2 条，另查顶层 confidence 是否残留 |
| 何时才会写摘要？ | [long](eduagent_studio.html#long) → [summary_update](eduagent_studio.html#summary_update) | 判断时有 19 或 39 条，合并后有 20 或 40 条。脚本手动重算后再检查模拟写库和隔离 |
| 简历或面试失败后还剩什么？ | [pipeline](eduagent_studio.html#pipeline) → [pipeline_failure](eduagent_studio.html#pipeline_failure) | 检查每步的 success，区分全部失败和部分成功 |

这里的联网、模型和数据库使用本地替身。真实服务的请求入口、断点与运行注意事项见 Studio 顶部的 **真实联调**。

## 01 · 意图识别

### 先分清两个入口

- 统一聊天页从 [UnifiedChatView.vue:241](../../frontend/src/views/UnifiedChatView.vue#L241) 发 `POST /api/v1/chat/stream`。它先判断目标功能，选择 QA 时才运行问答图。
- 专门的问答页从 [QAChatView.vue:233](../../frontend/src/views/qa/QAChatView.vue#L233) 发 `POST /api/v1/qa/chat/stream`。这条路径直接进 QA。专页和普通 `rag` 用例不会命中上述统一入口断点。

### 换一条输入，会走到哪里？

| 输入 | 脚本参数 | 分支 | 页面结果 | 路由后的关键断点 |
|---|---|---|---|---|
| Redis 是什么？ | [`intent_qa`](eduagent_studio.html#intent_qa) | qa | 执行 QA 图 | [408](../../backend/api/v1/unified_chat.py#L408) |
| 你好！ | [`intent_rule`](eduagent_studio.html#intent_rule) | 规则命中 | 直接回复模板 | [319](../../backend/api/v1/unified_chat.py#L319) |
| 介绍一下 Redis 等三句 | [`intent_misfire`](eduagent_studio.html#intent_misfire) | 正则误拦截 | 返回身份或功能模板 | [188](../../backend/api/v1/unified_chat.py#L188)、[192](../../backend/api/v1/unified_chat.py#L192) |
| 帮我看看简历 | [`intent_resume`](eduagent_studio.html#intent_resume) | resume | 引导上传 PDF | [347](../../backend/api/v1/unified_chat.py#L347) |
| 帮我批改试卷 | [`intent_exam`](eduagent_studio.html#intent_exam) | exam | 引导上传答卷 | [347](../../backend/api/v1/unified_chat.py#L347) |
| 我要模拟面试 | [`intent_interview`](eduagent_studio.html#intent_interview) | interview | 引导选择岗位 | [347](../../backend/api/v1/unified_chat.py#L347) |
| 先改简历，再练面试 | [`intent_plan`](eduagent_studio.html#intent_plan) | multi_agent | 展示两步计划 | [356](../../backend/api/v1/unified_chat.py#L356) |
| 帮我弄一下 | [`intent_clarify`](eduagent_studio.html#intent_clarify) | clarify | 追问具体需求 | [385](../../backend/api/v1/unified_chat.py#L385) |
| Redis 是什么？（模拟截断 JSON） | [`intent_error`](eduagent_studio.html#intent_error) | 解析失败 → qa | 降级到 QA | [273](../../backend/api/v1/unified_chat.py#L273) |
| Redis 是什么？（模拟未知标签） | [`intent_invalid`](eduagent_studio.html#intent_invalid) | 未知标签 → qa | 保留原路由理由 | [268](../../backend/api/v1/unified_chat.py#L268) |
| Redis 是什么？（模拟超时） | [`intent_timeout`](eduagent_studio.html#intent_timeout) | 调用异常 → qa | 降级到 QA | [273](../../backend/api/v1/unified_chat.py#L273) |

**两个容易误读的字段**

- `agent_type` 在 multi_agent 和 clarify 分支都用 qa 占位。看 [340 行](../../backend/api/v1/unified_chat.py#L340) 的 `label`，再看 `execution_mode` 和后续事件。计划与追问都不会真的跑 QA。
- `routing_decision.confidence` 在 [281 行](../../backend/api/v1/unified_chat.py#L281) 固定为 0.85。稍后的 `meta.confidence` 来自检索精排，本例为 0.92。只有后者参与 0.75 的检索分流。

### 从一条问题追到回答　`intent_qa`

从第 1 组开始，**一次只启用一组断点**。命中时先看 Watch，再看返回值。换组后从头 Debug，可以减少多次循环带来的干扰。

#### 1 · 接收与预判

| 断点 | 观察表达式 | 预期与原因 |
|---|---|---|
| [intent_lab.py:63](../../docs/learning/intent_lab.py#L63) | `payload` | **message = “Redis 是什么？” · session_id = intent_qa**　在第 63 行左侧打断点，右键 Debug 主脚本。练习向进程内的 FastAPI 发起 POST。真实统一聊天页由 UnifiedChatView.vue:241 发送同样的两个字段。 |
| [unified_chat.py:395](../../backend/api/v1/unified_chat.py#L395) | `req.message, req.session_id` | **('Redis 是什么？', 'intent_qa')**　FastAPI 已构造 UnifiedChatRequest，message 限 1–2000 个字符。此行返回 SSE 响应，服务器随后迭代 event_generator 才开始判断意图。 |
| [unified_chat.py:317](../../backend/api/v1/unified_chat.py#L317) | `req.message` | **Redis 是什么？**　这里才开始识别用户意图。用 Step Into 进 _pre_filter，也可以在第 176 行打断点后按 Resume。 |
| [unified_chat.py:176](../../backend/api/v1/unified_chat.py#L176) | `t, t_lower` | **('Redis 是什么？', 'redis 是什么')**　去掉首尾空白、转小写并去掉尾部标点。问候、感谢、告别用整句匹配，身份与功能询问用正则检查原文 t。 |
| [unified_chat.py:318](../../backend/api/v1/unified_chat.py#L318) | `pre_reply is None` | **True · 没有命中模板**　pre_reply 没有可直接返回的文本。接下来第 324 行将原始请求交给 _llm_route，和第 176 行的清洗值区分开。 |
| [unified_chat.py:324](../../backend/api/v1/unified_chat.py#L324) | `req.message, pre_reply` | **('Redis 是什么？', None)**　执行到这里说明规则没命中。Step Into 进入 _llm_route，或在 257 行下断点后按 Resume。此时 decision 还没赋值，要等异步调用返回后再看。 |

#### 2 · 识别意图

| 断点 | 观察表达式 | 预期与原因 |
|---|---|---|
| [unified_chat.py:257](../../backend/api/v1/unified_chat.py#L257) | `message` | **Redis 是什么？**　第 324 行调用 _llm_route。此处获取 intent 模型，temperature=0。练习只固定模型输出，提示词拼接、解析、分支判断都由项目执行。 |
| [unified_chat.py:258](../../backend/api/v1/unified_chat.py#L258) | `_ROUTE_PROMPT.format(message=message).splitlines()[-1]` | **用户输入：Redis 是什么？**　看第 198–211 行的六种标签。把完整表达式 _ROUTE_PROMPT.format(message=message) 放入 Watches，就能看见拼好的提示词和 JSON 格式要求。 |
| [unified_chat.py:262](../../backend/api/v1/unified_chat.py#L262) | `raw` | **{"label":"qa","reason":"技术知识问答"}**　在执行这行之前只有 raw 字符串。Step Over 后再看 parsed 字典。固定返回让每次调试的结果可复现。 |
| [unified_chat.py:266](../../backend/api/v1/unified_chat.py#L266) | `label, reason` | **qa · 技术知识问答**　标签已去掉空白并转成小写。合法标签集合是 _VALID_LABELS。缺少 label 默认 qa，未知字符串会在第 268 行被改成 qa。 |
| [unified_chat.py:277](../../backend/api/v1/unified_chat.py#L277) | `label, _LABEL_TO_AGENT[label].value, _LABEL_TO_MODE[label].value` | **('qa', 'qa', 'single')**　label 决定真实分支。single 说明请求只针对一个功能，是否进入业务图还要看后面的代码。 |
| [unified_chat.py:327](../../backend/api/v1/unified_chat.py#L327) | `decision.label, decision.confidence, decision.execution_mode.value` | **('qa', 0.85, 'single')**　routing_decision 事件供页面展示，0.85 是第 281 行写死的值。它既不会决定是否检索，也不会与检索阈值 0.75 比较。 |

#### 3 · 进入问答图

| 断点 | 观察表达式 | 预期与原因 |
|---|---|---|
| [unified_chat.py:340](../../backend/api/v1/unified_chat.py#L340) | `label` | **qa → 执行 QA 图**　本次会进入 _stream_qa_agent。它直接运行缓存的 QA 图，绕过普通问答接口 qa.py:70 和 Orchestrator.handle。 |
| [orchestrator.py:101](../../backend/core/orchestrator.py#L101) | `agent_type.value, len(self._agent_graphs)` | **新进程里为 ('qa', 0)**　从 unified_chat.py:408 进入编排器的 _get_agent_graph。首次在第 104 行编译 QA 图，以后命中缓存便复用。 |
| [qa/graph.py:130](../../backend/agents/qa/graph.py#L130) | `list(builder.nodes.keys())` | 首次编译图时能看到 10 个节点，随后绑定检查点。 |
| [unified_chat.py:427](../../backend/api/v1/unified_chat.py#L427) | `config['configurable']['thread_id'], initial_state['course_id']` | **('student_student1_session_intent_qa', None)**　检索范围为当前租户内的所有课程。可设条件 `'event' not in locals()` 跳过后续循环。 |
| [qa/nodes.py:265](../../backend/agents/qa/nodes.py#L265) | `thread_id, existing_summary, auto_web` | 首次没有摘要，自动联网标志为 False。 |
| [qa/nodes.py:280](../../backend/agents/qa/nodes.py#L280) | `original_query` | **Redis 是什么？**　这一步已在 QA 内部。问题没有命中闲聊或“课程、作业”等专业关键词，交给 _determine_rag_strategy 选择查询方式。 |
| [qa/nodes.py:191](../../backend/agents/qa/nodes.py#L191) | `label` | **PRECISE**　第二次取 intent 模型读取的是检索策略。GENERAL 表示通用回答，PRECISE 直接检索，VAGUE 先生成假设文档，BROAD 先拆成多个查询。 |
| [qa/graph.py:30](../../backend/agents/qa/graph.py#L30) | `qt` | **PRECISE → retrieve**　看同一文件第 85–94 行的映射。外层 label=qa 选择业务，内层 qt=PRECISE 决定业务内下一节点。 |

#### 4 · 检索与返回

| 断点 | 观察表达式 | 预期与原因 |
|---|---|---|
| [knowledge_base.py:222](../../backend/core/knowledge_base.py#L222) | `len(query_embedding), len(query_sparse), filters` | **1024 维、3 项关键词，仅过滤租户 lab**　两路是稠密语义和稀疏关键词。当前请求没有 course_id。项目把 0.7 和 0.3 交给 Milvus，练习直接提供模拟融合候选。 |
| [reranker.py:48](../../backend/core/reranker.py#L48) | `ranked[0].original_index, confidence` | **(1, 0.92)**　原来排第二的“缓存讲义”经过精排升到首位。真实排序代码使用模拟分数。工作线程到这里停住后继续即可回到图。 |
| [qa/graph.py:44](../../backend/agents/qa/graph.py#L44) | `state['is_high_confidence'], state['confidence']` | **(True, 0.92)**　QA 节点根据 0.92 ≥ 0.75 选择 generate_rag。用于决策的分数来自精排，路由卡展示的 0.85 不参与。 |
| [qa/nodes.py:505](../../backend/agents/qa/nodes.py#L505) | `len(messages), len(windowed), len(llm_messages), summary, sources` | 首轮依次为 1、0、2、None 和三条来源。展开 rag_prompt，核对讲义与问题。 |
| [unified_chat.py:439](../../backend/api/v1/unified_chat.py#L439) | `node, chunk.content` | **首次为 ('generate_rag', 'R')**　离线可设条件 `chunk.content == 'R'` 只看第一个字符。真实模型分块可能不同，联调时请去掉此条件。 |
| [qa/nodes.py:524](../../backend/agents/qa/nodes.py#L524) | `len(messages)` | 首次为 1。此处尚未合并 AI 回复。 |
| [qa/nodes.py:773](../../backend/agents/qa/nodes.py#L773) | `len(state['messages']), state.get('should_summarize')` | (2, False) · 回复已合并，标志沿用生成时的值。 |
| [unified_chat.py:458](../../backend/api/v1/unified_chat.py#L458) | `answer_mode, confidence, sources` | **rag · 0.92 · 缓存讲义、Redis 入门、数据库概论**　从生成节点结束事件收集元数据，发送 meta。回到第 393 行发送 done，客户端再读取完整事件流。 |
| [unified_chat.py:393](../../backend/api/v1/unified_chat.py#L393) | `label` | qa · 统一入口发出 done 结束事件。 |
| [intent_lab.py:72](../../docs/learning/intent_lab.py#L72) | `route_model.call_count, roles, milvus.hybrid_search.call_count` | **(1, ['intent', 'qa'], 1)**　分别是外层取模型次数、QA 内部取模型顺序、混合检索次数。控制台合并连续同类事件后应看到 routing_decision → progress → token → meta → done。 |

在 [统一路由提示词](../../backend/api/v1/unified_chat.py#L198) 里可选的是 qa、exam、resume、interview、multi_agent 和 clarify。进入 [QA 内部分类](../../backend/agents/qa/nodes.py#L191) 后，可选的变成 GENERAL、PRECISE、VAGUE 和 BROAD。这两次调用虽然都取 intent 模型，解决的问题不同。

### 为什么没走到我预期的地方？

| 对照实验 | 观察方法 |
|---|---|
| 未知标签、异常 JSON 与超时 | 跑 `intent_invalid`，在第 266 行看 `label`。程序会在 268 行把未知标签改为 qa，继续到 277 行看 `label, reason`。`intent_error` 在 262 行解析失败，`intent_timeout` 跳过 262 行。后两者都在 273 行看 `type(e).__name__`。 |
| 两种问候 | `intent_rule` 输入“你好！”，统一入口去掉尾部标点后直接推送 token、done。`general` 输入“你好”，在 QA 内部判为 GENERAL。问答专页的规则不去尾部标点。 |
| 有卡片却没有评分 | `intent_resume`、`intent_exam`、`intent_interview` 只给页面入口。后续分别换成 `resume_full`、`exam_full`、`interview_full` 练习真正的业务图。 |
| 计划和真正的执行 | `intent_plan` 返回两步计划。换成 `pipeline` 才会命中 [orchestrator.py:280](../../backend/core/orchestrator.py#L280) 的分数门槛。 |
| 为什么进度重复出现 | 在 [unified_chat.py:433](../../backend/api/v1/unified_chat.py#L433) 看 `event['name'], node`。节点与路由函数有时共享同一个节点名。 |

### 在真实页面上怎样跟到后端？

这里只列联调时的断点。前面的离线练习不用启动页面。联调时请使用测试账号和测试数据，真实请求可能写库和产生模型费用。

1. 在浏览器开发者工具 Sources 中打开 [UnifiedChatView.vue](../../frontend/src/views/UnifiedChatView.vue#L220)。第 222 行看 `text`。在 Network 检查请求体的 `message` 和 `session_id`。
2. URL 来自 [main.py:79](../../backend/main.py#L79)、[api/router.py:11](../../backend/api/router.py#L11) 和 [unified_chat.py:294](../../backend/api/v1/unified_chat.py#L294)。若 401，先查登录状态和 [get_current_user](../../backend/dependencies.py#L56)。不要把令牌贴进笔记。
3. 回到前端 [281 行](../../frontend/src/views/UnifiedChatView.vue#L281)，条件可填 `['routing_decision','guidance','pipeline_plan','meta','error','done'].includes(evt.type)`。第 290 行显示路由，第 298 行追加文本，第 317–319 行记录回答模式、分数和来源，第 331 行在连接结束后决定保存哪类消息。
4. 简历、考试和面试在 [引导按钮](../../frontend/src/views/UnifiedChatView.vue#L53) 触发页面跳转。计划卡在 [PipelinePlanCard.vue:43](../../frontend/src/components/chat/PipelinePlanCard.vue#L43) 分别跳转。澄清没有跳转按钮。

**收到 done 就算成功吗？** 统一聊天中，QA 执行异常会先发送 [error](../../backend/api/v1/unified_chat.py#L453)，外层仍会发送 [done](../../backend/api/v1/unified_chat.py#L393)。专页流式接口则会在 [error 后直接返回](../../backend/api/v1/qa.py#L169)。当前 [统一聊天](../../frontend/src/views/UnifiedChatView.vue#L322) 和 [问答专页](../../frontend/src/views/qa/QAChatView.vue#L285) 都会在解析事件的同一段代码中捕获错误。若页面没提示，打开 Network 检查完整事件流，尤其注意 HTTP 200 之后出现的 error。

**第二次提问为什么仍可能联网？** 在统一聊天的同一个会话里，先发“今天天气怎么样，可以联网搜索”，再发“讲个笑话”。确认两轮都进入 QA，再在 [qa/nodes.py:265](../../backend/agents/qa/nodes.py#L265) 对比 `auto_web` 与 `state.get('enable_web_search')`。若第二轮分别为 False 和 True，说明开关沿用了上一轮的值。[统一入口](../../backend/api/v1/unified_chat.py#L411) 没有像 [问答专页](../../backend/api/v1/qa.py#L103) 那样每轮重设联网开关和搜索结果。

| 页面 | 用户下一步 | 对应后端入口 |
|---|---|---|
| 简历 | [上传 PDF](../../frontend/src/views/resume/ResumeUploadView.vue#L105) | [后台开始审查](../../backend/api/v1/resume.py#L120) |
| 试卷 | [提交 Word](../../frontend/src/views/exam/ExamSubmitView.vue#L115) | [批改](../../backend/api/v1/exam.py#L191) → [教师恢复](../../backend/api/v1/exam.py#L476) |
| 面试 | [选择岗位与可选简历](../../frontend/src/views/interview/InterviewSetupView.vue#L96) | [开场](../../backend/api/v1/interview.py#L98) → [流式对话](../../backend/api/v1/interview.py#L288) |

拿到业务图后，先在 `graph.py` 看连边，再到 `state.py` 圈出字段。只看当前路径的 `nodes.py`，最后对照 `prompts.py`。以下路线单独练习一个业务图或知识点，需要切换脚本参数。它们会跳过统一入口。

## 02 · 四个 Agent

[智能问答](eduagent_studio.html#rag) → [简历审查](eduagent_studio.html#resume_full) → [试卷批改](eduagent_studio.html#exam_full) → [模拟面试](eduagent_studio.html#interview_full)

### [智能问答](eduagent_studio.html#rag)　`rag`

**“课程里的 Redis 是什么？”如何变成有来源的回答？**

从 chat 函数直接进 QA 图。先固定检索分数为 0.75，理解节点怎样交接。想进入真实检索函数，再切到知识点里的「混合检索」。

源码入口　backend/api/v1/qa.py:70 · POST /api/v1/qa/chat

| 关键步骤 | 断点 | Watches 表达式 | 预期 |
|---|---|---|---|
| 1 · 接收问题 | [api/v1/qa.py:70](../../backend/api/v1/qa.py#L70) | `initial_state['messages'][0].content` | 课程里的 Redis 是什么？ |
| 2 · 问题分类 | [qa/graph.py:30](../../backend/agents/qa/graph.py#L30) | `qt` | PRECISE |
| 3 · 检索资料 | [qa/nodes.py:450](../../backend/agents/qa/nodes.py#L450) | `confidence, is_high_confidence` | (0.75, True) |
| 4 · 选择分支 | [qa/graph.py:44](../../backend/agents/qa/graph.py#L44) | `state['is_high_confidence']` | True → high → generate_rag |
| 5 · 组织回答 | [qa/nodes.py:505](../../backend/agents/qa/nodes.py#L505) | `rag_prompt, sources` | 提示词含 Redis 资料，来源为 ['缓存讲义'] |
| 6 · 返回结果 | [api/v1/qa.py:78](../../backend/api/v1/qa.py#L78) | `result['answer_mode'], len(result['messages'])` | ('rag', 2) |

**对照实验**　换成 general 问“你好”，第 2 步会得到 GENERAL，随后就跳过检索。

### [简历审查](eduagent_studio.html#resume_full)　`resume_full`

**一页简历如何得到 83 分？**

从模拟 PDF 解析结果开始，运行全部 8 个节点。模型和数据库用替身，文件上传与下载在项目的本地模式下直接跳过。

源码入口　backend/api/v1/resume.py:120 · 后台任务

| 关键步骤 | 断点 | Watches 表达式 | 预期 |
|---|---|---|---|
| 1 · 读取简历 | [resume/nodes.py:100](../../backend/agents/resume/nodes.py#L100) | `page_count, raw_text[:30]` | 1 页，文本含简历内容 |
| 2 · 抽取字段 | [resume/nodes.py:184](../../backend/agents/resume/nodes.py#L184) | `raw_dict['name'], raw_dict['skills_list']` | 小林 · Redis、FastAPI |
| 3 · 六维评分 | [resume/nodes.py:245](../../backend/agents/resume/nodes.py#L245) | `[d['score'] for d in dimension_scores], round(weighted_score, 2)` | ([90, 80, 80, 80, 80, 80], 83.0) |
| 4 · 加权汇总 | [resume/nodes.py:247](../../backend/agents/resume/nodes.py#L247) | `round(weighted_score, 2)` | 83.0 |
| 5 · 生成建议 | [resume/nodes.py:352](../../backend/agents/resume/nodes.py#L352) | `weighted_score, high_issues_text` | 总分 83，示例没有高优先级问题 |
| 6 · 保存报告 | [resume/nodes.py:394](../../backend/agents/resume/nodes.py#L394) | `structured_output['review_id'], structured_output['weighted_score']` | ('r1', 83.0) |

**对照实验**　先算 90 × 0.30 + 80 × 0.70，再核对总分。开启第 243 行的断点可看见六个任务如何同时启动。

### [试卷批改](eduagent_studio.html#exam_full)　`exam_full`

**教师把简答题从 5 分改到 8 分，系统如何恢复并发布？**

用三道模拟题运行 9 个节点。文件、题库、模型和发布写库均模拟，暂停、恢复、改分逻辑由项目代码执行。

网页提交从 [exam.py 第 191 行](../../backend/api/v1/exam.py#L191) 启动图，在这里记录 `submission_id` 和 `config['configurable']['thread_id']`。教师确认走 `POST /api/v1/exam/submissions/{submission_id}/confirm`，在 [第 476 行](../../backend/api/v1/exam.py#L476) 核对同一个 `thread_id` 并恢复图。再次到 836 行后，继续到 [838 行](../../backend/agents/exam/nodes.py#L838) 才能看 `teacher_decision`。离线脚本在同一进程模拟确认。

| 关键步骤 | 断点 | Watches 表达式 | 预期 |
|---|---|---|---|
| 1 · 读取答卷 | [exam/nodes.py:193](../../backend/agents/exam/nodes.py#L193) | `len(parsed_questions)` | 3 |
| 2 · 三轨批改 | [exam/nodes.py:598](../../backend/agents/exam/nodes.py#L598) | `[len(track) for track in raw]` | [1, 1, 1] |
| 3 · 汇总预评 | [exam/nodes.py:653](../../backend/agents/exam/nodes.py#L653) | `summary['total_score'], summary['needs_review_count']` | (20, 1) |
| 4 · 暂停审核 | [exam/nodes.py:836](../../backend/agents/exam/nodes.py#L836) | `display_data['pre_review_summary']['total_score']` | 20 · 本行会命中两次 |
| 5 · 恢复改分 | [agents_lab.py:134](../../docs/learning/agents_lab.py#L134) | `decision['modifications'][0], config` | q2 → 8 分 · thread_id 为 lab-exam |
| 6 · 发布结果 | [exam/nodes.py:989](../../backend/agents/exam/nodes.py#L989) | `total_final, full_score` | (23, 25) |

**对照实验**　在第 4 步停下后按 Resume。图会回到调用方，执行 Command 后再停一次。继续到 [第 890 行](../../backend/agents/exam/nodes.py#L890)，`all_results[idx]['final_score']` 仍为 5，Step Over 后才变为 8。三轨批改的断点可能交错命中。

### [模拟面试](eduagent_studio.html#interview_full)　`interview_full`

**四轮输入里，面试官何时追问、何时出报告？**

固定输入为“开始”→“我用过 Redis。”→回答缓存的作用→“结束面试”。真实图跨轮运行。题目、模型、数据库与摘要服务均为替身。

离线从 [agents_lab.py 第 170 行](agents_lab.py#L170) 调图。网页在 [interview.py 第 98 行](../../backend/api/v1/interview.py#L98) 开场，后续由 [interview.ts 第 115 行](../../frontend/src/api/interview.ts#L115) 请求 `POST /api/v1/interview/sessions/{session_id}/chat/stream`。在 [后端流式入口](../../backend/api/v1/interview.py#L288) 第 294 行看 `evt, node`，第 297 行看非空的 `chunk.content`，第 327 行看 `done_payload`。回到 [interview.ts 第 101 行](../../frontend/src/api/interview.ts#L101) 查看 `payload`。若只在关闭连接时收到全部文字，核对 [分帧逻辑](../../frontend/src/api/interview.ts#L139) 要求的两个 LF 与服务端默认的两组 CRLF。

| 关键步骤 | 断点 | Watches 表达式 | 预期 |
|---|---|---|---|
| 1 · 开始对话 | [agents_lab.py:170](../../docs/learning/agents_lab.py#L170) | `answer, config['configurable']['thread_id']` | 第一轮为“开始”，四轮沿用同一个 ID |
| 2 · 判断阶段 | [interview/graph.py:24](../../backend/agents/interview/graph.py#L24) | `state['current_stage']` | warmup → tech_base → tech_base → finished |
| 3 · 回答追问 | [interview/nodes.py:627](../../backend/agents/interview/nodes.py#L627) | `quality, should_followup` | 第三轮为 ('excellent', True) |
| 4 · 主动结束 | [interview/nodes.py:306](../../backend/agents/interview/nodes.py#L306) | `latest_student_msg, is_forced_end` | 第四轮为 ('结束面试', True) |
| 5 · 生成报告 | [interview/nodes.py:855](../../backend/agents/interview/nodes.py#L855) | `overall_score, len(report_dict['dimensions'])` | (82, 5) |
| 6 · 核对历史 | [agents_lab.py:173](../../docs/learning/agents_lab.py#L173) | `len(result['messages']), result['followup_count']` | (8, 1) |

**对照实验**　这组输入在技术阶段主动结束。要对比正常进入项目阶段，另跑 interview，在 interview/nodes.py:327 观察 should_advance。

## 03 · 核心知识点

[混合检索](eduagent_studio.html#hybrid) · [短期记忆](eduagent_studio.html#short) · [长期记忆](eduagent_studio.html#long) · [知识入库](eduagent_studio.html#index) · [流式输出](eduagent_studio.html#stream) · [多步编排](eduagent_studio.html#pipeline)

**三种数据怎么区分**

| 数据 | 放在哪里 | 本次练习要验证什么 |
|---|---|---|
| 课程知识 | Milvus 的稠密与稀疏向量字段 | 过滤课程和租户后，候选如何被重新排序 |
| 逐条对话 | 进程内的 MemorySaver | 按 thread_id 隔离。模型只收到一个窗口，检查点可以保留更多消息 |
| 会话摘要 | PostgreSQL 的 qa_sessions.summary | 同一 thread_id 可回读摘要。实际自动触发存在时序问题，练习后半段为手动对照 |

### [混合检索](eduagent_studio.html#hybrid)　`hybrid`

**同一问题怎样找到讲义，又为什么会改变排序？**

运行 hybrid，输入与 QA 练习一致。真实代码组装两路请求并处理精排。先构造稠密向量，再计算稀疏向量，最后把两路请求交给 Milvus。稠密向量、融合候选和模型分数均为预设值，稀疏向量由本地代码计算。要验证权重对排名的影响，需要联调真实集合。

源码入口　backend/agents/qa/nodes.py:423 → backend/core/reranker.py:29

| 关键步骤 | 断点 | Watches 表达式 | 预期 |
|---|---|---|---|
| 1 · 接收查询 | [qa/nodes.py:423](../../backend/agents/qa/nodes.py#L423) | `query_text, recall_top_k` | ('课程里的 Redis 是什么？', 8) |
| 2 · 稠密向量 | [core/reranker.py:30](../../backend/core/reranker.py#L30) | `len(dense), dense[:3]` | (1024, [1.0, 0.0, 0.0]) |
| 3 · 稀疏向量 | [core/knowledge_base.py:35](../../backend/core/knowledge_base.py#L35) | `tokens` | ['课程', '程里', '里的', 'redis', '是什', '什么'] |
| 4 · 双路召回 | [core/knowledge_base.py:222](../../backend/core/knowledge_base.py#L222) | `dense_req.param['metric_type'], sparse_req.param['metric_type'], filters` | COSINE、IP，租户 lab，课程 redis |
| 5 · 融合候选 | [core/reranker.py:41](../../backend/core/reranker.py#L41) | `[(d['metadata']['source_name'], d['score']) for d in candidates]` | 数据库概论 0.88 排第一，缓存讲义 0.81 排第二 |
| 6 · 二次精排 | [core/dashscope.py:74](../../backend/core/dashscope.py#L74) | `scores, limit` | ({0: 0.12, 1: 0.92, 2: 0.68}, 3) |
| 7 · 选择回答 | [qa/nodes.py:450](../../backend/agents/qa/nodes.py#L450) | `confidence, is_high_confidence, ranked_chunks[0]['metadata']['source_name']` | (0.92, True, '缓存讲义') |

1. **接收查询**　PRECISE 直接查原问题。接下来同步检索在工作线程执行，提前在 reranker.py 打断点后按 Resume。普通 rag 练习会跳过它。
2. **稠密向量**　语义检索分支。第 29 行按 query 模式请求百炼，真实客户端校验维度。练习向量只用来观察形状，无法衡量真实语义相似度。
3. **稀疏向量**　关键词分支。英文转小写，中文取相邻双字。第 31–36 行按词频构造哈希索引并归一化，得到 6 个非零项。项目这里没有调用 BM25。
4. **双路召回**　稠密向量查 embedding，稀疏向量查 sparse_embedding。两路各取最多 8 条，使用相同过滤条件。第 225 行向 Milvus 传入权重 0.7 和 0.3。
5. **融合候选**　可先停在 hybrid_lab.py:17 看 ranker.dict()。服务端按两路请求融合，本练习直接模拟 4 条候选。这里的融合分数不会直接拿去跟 0.75 比。
6. **二次精排**　百炼精排接口单独评估问题与候选正文。键是原候选的下标，1 指原来的第二条。降序后第 1 号候选排到最前。
7. **选择回答**　先在 reranker.py:48 看 ranked[0].original_index 为 1。返回节点后用第一条精排分数与 0.75 比较，再到 graph.py:44 选择 RAG 回答。

**对照实验**　在 dashscope.py:74 首次停下时，在调试控制台执行 scores[1] = 0.74，再取消该断点继续。首分低于 0.75，结果会变成 llm_direct。

### [短期记忆](eduagent_studio.html#short)　`short`

**重建图后怎样记得上一句？模型能看见多少条？**

脚本向 A、A、B、C 四次发问。A 是连续两轮，B 是新会话，C 预放 11 轮历史。每次都重建 QA 图，检索与模型结果固定。

源码入口　backend/agents/qa/state.py:17 · backend/agents/qa/graph.py:130

| 关键步骤 | 断点 | Watches 表达式 | 预期 |
|---|---|---|---|
| 1 · 复用检查点 | [core/memory.py:33](../../backend/core/memory.py#L33) | `agent_type, id(_memory_savers[agent_type])` | qa · 同一进程内重复取到同一对象 |
| 2 · 定位会话 | [memory_lab.py:29](../../docs/learning/memory_lab.py#L29) | `config['configurable']['thread_id'], len(state['messages'])` | student_s1_session_A → A → B → C，每次输入 1 条 |
| 3 · 追加消息 | [qa/nodes.py:497](../../backend/agents/qa/nodes.py#L497) | `len(messages)` | 四次依次是 1、3、1、23 |
| 4 · 裁剪窗口 | [core/memory.py:101](../../backend/core/memory.py#L101) | `len(dialogue_messages), len(trimmed), trimmed[0].content` | (22, 20, '第2问') |
| 5 · 模型输入 | [qa/nodes.py:505](../../backend/agents/qa/nodes.py#L505) | `len(llm_messages), llm_messages[1].content, llm_messages[-2].content` | 会话 C 为 (22, '第2问', '第11答') |
| 6 · 核对状态 | [memory_lab.py:30](../../docs/learning/memory_lab.py#L30) | `len(result['messages'])` | 回复后依次是 2、4、2、24 |

1. **复用检查点**　每次 build_qa_graph 都会取回同一个 MemorySaver。它在进程内保存图状态，更换空的检查点实例后旧消息就取不到了。
2. **定位会话**　thread_id 由学生 ID 和会话 ID 拼接。A 的第二次调用能读到历史，切换 B 就取另一份状态。
3. **追加消息**　QAState.messages 上的 add_messages 把本轮新消息合入已有记录。第 2 次的 3 条是上轮一问一答加新问题。C 已经有 22 条历史。
4. **裁剪窗口**　此断点只在会话 C 命中。RAG 先通过 messages[:-1] 移除当前问题，再保留最近十轮历史。通用闲聊分支的取法不同。
5. **模型输入**　设置条件 len(messages) > 20。模型看到 1 条系统消息、20 条历史和 1 条包含本轮问题的 RAG 提示词。
6. **核对状态**　C 的模型输入只有 22 条，检查点里的问答仍有 24 条。窗口裁剪发生在组装模型输入时，完整消息列表没有被删短。

**对照实验**　先跟 A、A、B 看会话隔离，再将 nodes.py:497 的断点条件设为 len(messages) > 20。比较 C 的完整历史和送给模型的窗口。

### [长期记忆](eduagent_studio.html#long)　`long`

**第 10 轮为什么没有自动写摘要？重启后能读回什么？**

先跑当前代码，再手动重算做对照。这里的长期记忆指同一会话的持久化摘要。SQL 由内存字典模拟，全新 MemorySaver 模拟重启，不会访问真实 PostgreSQL。

源码入口　backend/agents/qa/nodes.py:524、773 · scripts/init_db.sql:205

| 关键步骤 | 断点 | Watches 表达式 | 预期 |
|---|---|---|---|
| 1 · 统计消息 | [core/memory.py:121](../../backend/core/memory.py#L121) | `dialogue_count, threshold` | 第 10 轮首次为 (19, 10) |
| 2 · 漏掉触发 | [qa/nodes.py:773](../../backend/agents/qa/nodes.py#L773) | `len(messages), state['should_summarize']` | 首次为 (20, False) |
| 3 · 手动重算 | [memory_lab.py:58](../../docs/learning/memory_lab.py#L58) | `len(result['messages']), after_reply` | 教学对照 · (20, True) |
| 4 · 压缩摘要 | [core/memory.py:169](../../backend/core/memory.py#L169) | `len(messages), existing_summary, prompt_text[:35]` | 20 条，首次没有旧摘要 |
| 5 · 模拟写库 | [qa/nodes.py:789](../../backend/agents/qa/nodes.py#L789) | `thread_id, summary` | student_s1_session_A · Redis 缓存失效摘要 |
| 6 · 回读摘要 | [qa/nodes.py:255](../../backend/agents/qa/nodes.py#L255) | `row, thread_id` | 条件 row is not None 时，会话 A 读回一条摘要 |
| 7 · 注入提示词 | [qa/nodes.py:80](../../backend/agents/qa/nodes.py#L80) | `summary, content[-80:]` | 设条件 `summary is not None`，确认系统消息末尾含摘要。 |

1. **统计消息**　在 QA nodes.py:524 生成回复时，9 轮历史加当前问题只有 19 条。条件要求消息数是 20 的整数倍，19 % 20 不等于 0。
2. **漏掉触发**　回复已经合入，但上一步的标志仍为 False，连同该 if 下的写库逻辑一起跳过。到 memory_lab.py:53 看 summaries 为 {}。
3. **手动重算**　练习在第 56 行把已合并的消息再交给同一判断函数，然后单独调用 save_memory_node。这个补做动作只存在于练习中。
4. **压缩摘要**　保存节点裁剪最近 10 轮。摘要提示词包含旧摘要与本轮待压缩的对话，假模型返回“学员想弄清 Redis 缓存失效条件。”
5. **模拟写库**　查看 INSERT INTO qa_sessions 和 ON CONFLICT (thread_id)。SQL 执行端由字典替代，回到 memory_lab.py:59 可见写入的键值。
6. **回读摘要**　在本行设条件 row is not None。练习在 memory_lab.py:63 更换内存检查点，再以原会话发起查询。读回的是摘要，旧的逐条消息没有恢复。
7. **注入提示词**　第 79 行把摘要放进系统消息。再看 memory_lab.py:66 的 SUMMARY in system 为 True，回复后只有 2 条新消息。第 69 行的 B 会话读到 None。

**对照实验**　第 1、2 步是当前 QA 行为。第 3 步起由教学脚本主动补做。换到 B 读不到 A 的摘要，当前设计没有跨会话自动共享画像。

### [知识入库](eduagent_studio.html#index)　`index`

**检索前，每个讲义片段的两种向量从哪里来？**

用一份内存里的 Markdown 讲义演示分块与待写入字段。稠密向量为固定数据，关键词向量由源码计算，最终 upsert 被替换。

断点顺序　scripts/build_knowledge_base.py:149 → backend/core/knowledge_base.py:137

| 关键步骤 | 断点 | Watches 表达式 | 预期 |
|---|---|---|---|
| 1 · 准备文档 | [debug_eduagent.py:24](../../docs/learning/debug_eduagent.py#L24) | `doc.metadata` | {'source': '数据库.md'} |
| 2 · 标题切分 | [scripts/build_knowledge_base.py:123](../../scripts/build_knowledge_base.py#L123) | `[x.metadata['source_name'] for x in final_chunks]` | 数据库 > 缓存、数据库 > 过期 |
| 3 · 文档编码 | [scripts/build_knowledge_base.py:149](../../scripts/build_knowledge_base.py#L149) | `len(texts)` | 2 |
| 4 · 构造词向量 | [core/knowledge_base.py:35](../../backend/core/knowledge_base.py#L35) | `tokens` | 第一节含 redis，第二节含 ttl |
| 5 · 组装入库 | [core/knowledge_base.py:137](../../backend/core/knowledge_base.py#L137) | `[(len(r['embedding']), len(r['sparse_embedding'])) for r in data]` | [(1024, 8), (1024, 7)] |

**对照实验**　把这里的 document 与混合检索里的 query 对照起来。两个离线案例各自独立，hybrid 不会查询本次准备的临时数据。

### [流式输出](eduagent_studio.html#stream)　`stream`

**从图事件到页面文字，每个字怎样发出去？**

直接消费 QA 流式接口的事件生成器。模拟模型逐字产生“离线回答”。本练习不发 HTTP，前端仅供对照阅读。

源码入口　backend/api/v1/qa.py:127 → frontend/src/views/qa/QAChatView.vue:278

| 关键步骤 | 断点 | Watches 表达式 | 预期 |
|---|---|---|---|
| 1 · 创建事件流 | [api/v1/qa.py:127](../../backend/api/v1/qa.py#L127) | `req.message` | 课程里的 Redis 是什么？ |
| 2 · 推送进度 | [api/v1/qa.py:135](../../backend/api/v1/qa.py#L135) | `node, evt` | classify_query 或 retrieve · on_chain_start |
| 3 · 推送文字 | [api/v1/qa.py:145](../../backend/api/v1/qa.py#L145) | `node, chunk.content` | generate_rag · 离、线、回、答 |
| 4 · 返回来源 | [api/v1/qa.py:178](../../backend/api/v1/qa.py#L178) | `answer_mode, confidence, sources` | ('rag', 0.75, ['缓存讲义']) |
| 5 · 发送结束 | [api/v1/qa.py:190](../../backend/api/v1/qa.py#L190) | `req.session_id` | stream |

**对照实验**　统一聊天页走 /api/v1/chat/stream，问答页走 /api/v1/qa/chat/stream。后者才会进入这组断点。

### [多步编排](eduagent_studio.html#pipeline)　`pipeline`

**简历多少分才会继续进入面试？**

调用真实的 Orchestrator.handle，分别让简历步骤返回 59 分和 60 分。替换单 Agent 的执行结果，只验证流程和数据传递。

源码入口　backend/core/orchestrator.py:148、253、280

| 关键步骤 | 断点 | Watches 表达式 | 预期 |
|---|---|---|---|
| 1 · 选择模式 | [core/orchestrator.py:148](../../backend/core/orchestrator.py#L148) | `request.pipeline_mode` | True |
| 2 · 选择顺序 | [core/orchestrator.py:229](../../backend/core/orchestrator.py#L229) | `[x.value for x in agent_sequence]` | ['resume', 'interview'] |
| 3 · 执行步骤 | [core/orchestrator.py:253](../../backend/core/orchestrator.py#L253) | `step_request.agent_type.value, step_request.context.get('resume_review_id')` | 第一次为 ('resume', None) |
| 4 · 分数判断 | [core/orchestrator.py:280](../../backend/core/orchestrator.py#L280) | `score, current_context['resume_review_id']` | 依次为 (59, 'r1') 和 (60, 'r1') |
| 5 · 合并返回 | [core/orchestrator.py:317](../../backend/core/orchestrator.py#L317) | `list(combined)` | 59 分只有 step_1，60 分多出 step_2 |

**对照实验**　统一聊天里的 multi_agent 分支只展示计划。观察实际的分数判断要用 pipeline 参数。

## 附录 · 单节点与其他对照练习

以下额外练习适合在跑完整图后，单独研究一个函数。比如 `resume_full` 运行一张完整简历图，加权分为 83。下面的 `resume` 只编译图并单独执行评分节点，六项都固定为 80。所有练习仍从 `debug_eduagent.py` 启动。

### 为什么第二次能看到上一轮消息？　`demo`

读 [ChatState 与 add_messages](../../review/demo5_langgraph.py#L95)、[MemorySaver 和两次调用](../../review/demo5_langgraph.py#L112)。文件前半段是注释示例。

- [104 行](../../review/demo5_langgraph.py#L104) 会停两次。`history_count` 先是 1，再是 3。第二次包含上轮问答和本轮问题。
- [121 行](../../review/demo5_langgraph.py#L121) 看 `len(result["messages"])`，第二条回复追加后为 4。
- **对照实验**　重新运行，在 [118 行](../../review/demo5_langgraph.py#L118) 停住，打开调试控制台执行 `config["configurable"]["thread_id"] = "user-2"`。继续到 104 行，第二次计数会变成 1。这个实验只改变当前进程里的会话标识。

### 为什么八个节点顺序执行，评分却能并行？　`resume`

先看 [resume/graph.py 的连边](../../backend/agents/resume/graph.py#L34)。在第 45 行看 `builder.nodes`，第 49 行看 `len(nodes)`，共有 8 个业务节点。编译完成后，练习脚本**单独调用评分节点**，没有上传或解析 PDF。

在 [resume/nodes.py 第 243 行](../../backend/agents/resume/nodes.py#L243) 看 `len(tasks)`，单步越过 `asyncio.gather`，再到 [247 行](../../backend/agents/resume/nodes.py#L247) 看 `dimension_scores` 和 `weighted_score`。6 个维度各模拟 80 分，加权后为 80。并发发生在一个节点内部。

### “你好”为什么跳过检索？　`general`

沿 [API 入口](../../backend/api/v1/qa.py#L70) → [分类节点](../../backend/agents/qa/nodes.py#L270) → [条件路由](../../backend/agents/qa/graph.py#L30) → [通用回答](../../backend/agents/qa/nodes.py#L686) → [接口返回](../../backend/api/v1/qa.py#L78) 依次打断点。

| 停靠点 | 观察表达式 | 本次结果 |
|---|---|---|
| `api/v1/qa.py:70` | `initial_state["query_type"]` | `PRECISE` 是初始占位值 |
| `agents/qa/nodes.py:270` | `original_query` | 你好 |
| `agents/qa/graph.py:30` | `qt` | `GENERAL`，由分类节点覆盖 |
| `agents/qa/nodes.py:686` | `prompt` | 送给模型的最终提示词 |
| `api/v1/qa.py:78` | `result["answer_mode"]` | `general` |

在第 70 行用 **Resume** 跳到业务断点。对照 [条件边映射](../../backend/agents/qa/graph.py#L85)，找出模糊问题与宽泛问题分别会走哪一条边。

### 哪个值决定是否引用讲义？　`rag` / `low` / `web`

三次都问“课程里的 Redis 是什么？”。先在 [nodes.py:450](../../backend/agents/qa/nodes.py#L450) 看 `ranked_chunks[0]["score"]` 和 `is_high_confidence`，再到 [graph.py:44](../../backend/agents/qa/graph.py#L44) 看 `state["enable_web_search"]`，最后到 [qa.py:78](../../backend/api/v1/qa.py#L78) 核对 `result["answer_mode"]`。

| 参数 | 模拟分数 | 联网开关 | 经历的节点 | 结果 |
|---|---:|:---:|---|---|
| `rag` | 0.75 | 关 | [generate_rag](../../backend/agents/qa/nodes.py#L505)，查看 `rag_prompt` 和 `sources` | `rag`，引用缓存讲义 |
| `low` | 0.74 | 关 | [generate_direct](../../backend/agents/qa/nodes.py#L616) → enqueue_pending | `llm_direct` |
| `web` | 0.74 | 开 | [web_search](../../backend/agents/qa/graph.py#L57) → generate_direct → enqueue_pending | `web_augmented`，模拟来源 |

阈值在 [nodes.py:448](../../backend/agents/qa/nodes.py#L448)，等于 0.75 也算高分。第二次调试可右键 450 行的红点，填条件 `confidence < 0.75`，看哪个参数会使它停下。

**想追分数从哪里来**　上面的练习替换了 `retrieve`。另建一个 pytest 调试配置，目标选 [test_ingestion_and_retrieval](../../tests/test_remote_models.py#L70)，在 [reranker.py:41 和 48](../../backend/core/reranker.py#L41) 看候选文本和排序结果。这里跑真实排序代码，外部响应仍是模拟数据，首条为“Redis 缓存”，置信度 0.92。

### 为什么同一句“你好”返回了两个分数？　`memory`

在 [qa.py:78](../../backend/api/v1/qa.py#L78) 加条件 `req.message == "你好"`。把下面三个表达式加入 Watches，按 `req.session_id` 区分两次问候。多行调用可能在同一请求内重复命中。

| 表达式 | 先问过课程的会话 | 新会话 |
|---|---|---|
| `len(result["messages"])` | 4 | 2 |
| `result.get("confidence")` | 0.75 | `None` |
| `result["structured_output"]["confidence"]` | 1.0 | 1.0 |

**定位原因**　[相同 thread_id 恢复状态](../../backend/core/memory.py#L17)，[初始状态](../../backend/api/v1/qa.py#L57) 没清空顶层分数，[通用回答节点](../../backend/agents/qa/nodes.py#L698) 只在嵌套字典写入 1.0。[普通接口](../../backend/api/v1/qa.py#L82) 读取顶层字段，缺失时才取 0.0。因此旧会话返回 0.75，新会话返回 0.0。这里复现了当前代码的行为，业务实现保持原样。

### 回答怎样逐字到达页面？　`stream`

在 [qa.py:145](../../backend/api/v1/qa.py#L145) 看 `evt`、`node`、`chunk.content`，前四次分别读到“离、线、回、答”。在 [178 行](../../backend/api/v1/qa.py#L178) 核对 `answer_mode` 和 `sources`。输出包含进度、文本片段、元数据和结束标记。脚本直接消费事件生成器，页面部分留作对照阅读。

- 课程问答页从 [QAChatView.vue:233](../../frontend/src/views/qa/QAChatView.vue#L233) 请求 `/api/v1/qa/chat/stream`，在 [278 行](../../frontend/src/views/qa/QAChatView.vue#L278) 追加文本。它不会走普通接口的第 70 行。
- 统一聊天页走 [另一条路由](../../backend/api/v1/unified_chat.py#L318) `/api/v1/chat/stream`。“你好”可能直接命中模板。需要 QA 时才到 [427 行](../../backend/api/v1/unified_chat.py#L427) 运行图。

### 为什么同一个审核断点会停两次？　`exam`

[exam/nodes.py:836](../../backend/agents/exam/nodes.py#L836) 看 `display_data` → [review_hitl.py:83](../../backend/agents/exam/review_hitl.py#L83) 看 `decision` 与 `config` → 再次到 836 → 第 84 行看 `final["teacher_decision"]`。

调试器的暂停由你按 Resume 解除。图里的 `interrupt()` 则把控制权交还调用者。调用者用同一个线程标识和 `Command(resume=decision)` 恢复时，节点会从头执行。此练习只跑审核节点，记录了将第二题从 5 分改为 8 分的决定。真正覆盖分数的代码在 [另一个节点](../../backend/agents/exam/nodes.py#L890)。

### 哪一轮进入项目面试？　`interview`

在 [interview/nodes.py:306](../../backend/agents/interview/nodes.py#L306) 观察 `is_forced_end`，在 [327 行](../../backend/agents/interview/nodes.py#L327) 观察 `stage_turns`、`should_advance`。回到 [测试脚本第 29 行](../../backend/agents/interview/manual_tests/itv_07_05_check_stage.py#L29) 看 `result`。

技术基础阶段的两个样例分别是 3 轮时返回 `{}`（保持原状态）和 6 轮且问满 8 题时进入 `project`。学生主动说“结束面试”会提前进入 `finished`，跳过 327 行。练习只执行阶段判断，完整图如何生成报告见 [interview/graph.py](../../backend/agents/interview/graph.py#L24)。

### 简历多少分才进入模拟面试？　`pipeline`

在 [orchestrator.py:148](../../backend/core/orchestrator.py#L148) 看 `request.pipeline_mode`。在 [280 行](../../backend/core/orchestrator.py#L280) 比较两次 `score`。整个练习会命中 [253 行](../../backend/core/orchestrator.py#L253) 三次，依次是 59 分样例的简历、60 分样例的简历、60 分样例的面试。观察 `step_request.context.get("resume_review_id")`，三次依次为 `None`、`None`、`"r1"`。练习模拟每个 Agent 的返回值，执行真实编排逻辑。

注意 [统一聊天的 multi_agent 分支](../../backend/api/v1/unified_chat.py#L355) 只返回计划。要观察上面的分数判断，请从 `pipeline` 练习进入。

## 断点没停时

先核对脚本参数和路径，再看前一个分支条件。灰色断点可移到下一条可执行语句。如果练习能停、页面却停不住，先在浏览器 Network 核对实际请求 URL。真机联调可在 PyCharm 用模块 `uvicorn`，参数 `backend.main:app --host 127.0.0.1 --port 8000`，调试时去掉 `--reload`，避免跟错子进程。真实服务依赖见 [项目说明](../../README.md)，启动会尝试迁移数据库，真实请求可能写库和产生模型费用。

更新源码或练习后，在项目根目录运行 `EduAgentEnv/bin/python -m pytest -q tests/test_learning_studio.py`，核对脚本参数、流程节点、步骤编号、源码片段及表达式语法。该检查不执行 Watch，修改分支后还应重跑对应练习。
