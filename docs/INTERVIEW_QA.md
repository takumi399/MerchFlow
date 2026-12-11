# MerchFlow · 品效工坊 — 核心工程与架构面试 Q&A

本文档总结 MerchFlow 在 **Agentic 状态架构、合规闭环、混合检索、多模型路由、安全加固与量化评测** 六个维度的关键设计权衡与实测结论。

---

## Q1：LangGraph Checkpointer 与 `task_node_runs` 如何协同作为 Single Source of Truth，避免双写不一致？

- **职责正交拆分**：
  - **LangGraph Checkpointer（`AsyncSqliteSaver` / `AsyncPostgresSaver`）** 是**工作流执行态（Workflow State）**的唯一事实来源：按 `thread_id` 持久化 `WorkflowState` 快照，唯一驱动 `human_review` 的 `interrupt()` 挂起与 `Command(resume=...)` 断点恢复。
  - **业务数据库（`tasks` + `task_node_runs` + `task_events`）** 是**任务生命周期、可观测流水与审计指标**的唯一事实来源：`task_node_runs` 采用 **Append-Only** 写入模型（按 `run_seq` 递增），每次重跑追加新记录；上游卖点被人工编辑后触发级联重跑时，仅将受影响的旧下游记录标记为 `STALE` 并广播 `node_stale` SSE 事件，不篡改历史消费流水。
- **为什么不在业务表和 Checkpointer 之间互相覆盖？**
  - 读取任务详情（`GET /api/v1/tasks/{task_id}`）时，优先从 `workflow.aget_state(thread_id)` 合并最新图快照（如果存在）到 `final_state_json`，而 Token、成本、耗时、节点序列严格聚合自 `task_node_runs` 与 `tasks`，保证“断点现场”与“计费审计流水”各自权威、互不覆盖。
  - 同时通过 `POST /api/v1/tasks/{task_id}/review` 的原子状态流转校验（仅当 `status == 'WAITING_REVIEW'` 才允许切为 `RUNNING` 并提交 `Command(resume=...)`），防止并发重复提交恢复同一个检查点。

---

## Q2：Evaluator-Optimizer 合规自检闭环是如何实现的？如何避免规则误杀和无限死循环？

- **双层混合评估（Deterministic Rules + LLM Scoring）**：
  1. **`audit_rules` 确定性硬拦截**：扫描《广告法》高危绝对化/医疗诱导违禁词（如 `第一`、`顶级`、`国家级`、`100%有效`、`全网最低`、`根治`、`特效`、`绝对`、`唯一`、`史上最`、`最有效`），同时内置 `_SAFE_COLLOCATIONS` 白名单（如 `第一次`、`第一天`、`唯一缺点`、`绝对值`、`不加特效`），显著降低真实种草语境的误杀率。此外校验各平台结构契约（小红书标题长度与标签数、淘宝卖点列表、公众号正文与非空 RAG 引用溯源）。
  2. **LLM 语义质量打分**：对违禁边缘表述、品牌调性与信息完整度输出结构化评分与逐条整改建议（`audit_feedback`）。
- **防死循环收敛机制**：
  - `audit` 条件边 `_route_after_audit` 严格检查 `not audit_passed and revision_round < settings.max_audit_rounds`（默认 `2` 轮）。
  - 每次打回 `copywrite` 时将具体违规字段、违禁词命中列表与修复建议注入 Prompt 约束重写；若达到 `max_audit_rounds` 仍存在风险，则自动退让进入 `human_review` 断点交由人工最终裁决，保证图执行必定终止。

---

## Q3：混合 RAG 检索是如何兼顾 PostgreSQL `pgvector` 与本地零依赖 SQLite 的？

- **双环境无依赖架构**：
  - 在 Docker / 生产环境下使用 PostgreSQL 16（`init_db.py` 自动执行 `CREATE EXTENSION IF NOT EXISTS vector` 以支持可选 `vector` 扩展）；在本地开发环境下使用零依赖 SQLite（`aiosqlite`）。两种环境均将切片向量统一存放在 `knowledge_chunks.embedding_json`。
  - Embedding 生成优先请求外部向量接口（默认 SiliconFlow `BAAI/bge-m3`）；当未配置 `EMBEDDING_API_KEY` 或网络不可用时，平滑降级为确定性 **256 维本地哈希语义向量**（`_local_embed` 基于 `blake2b` 将字符 1/2/3-gram 与中英文词元做带符号投影并 L2 归一化）。
- **混合打分公式（Dense + Lexical RRF）**：
  - `search_knowledge` 对活跃文档切片分别按 **向量余弦相似度** 与 **字符 N-gram 及标签加权重叠分** 两路独立排序（`chunk.id` 升序打破平局），再采用 **Reciprocal Rank Fusion（RRF，`k=60`，`raw = 1/(60+rank_dense) + 1/(60+rank_kw)`，除以 `2/61` 归一化至 `[0, 1]`）** 融合重排。这样既能召回语义相近的品牌调性描述，又能精确匹配“316L”“玻尿酸”“全网最低”等专有名词与法规违禁词。
  - 所有检索片段携带 `doc_id`、`doc_title`、`category` 与分值注入 `analyze`/`copywrite`/`audit` 上下文，最终写入每条文案的 `citations_used` 与导出报告第 4 工作表，实现端到端可溯源（Citation Grounding）。

---

## Q4：多模型 Vision / Text 分级路由是如何设计的？有哪些生产级安全加固？

- **分级与多模态路由（`LLMRouter` + `settings_service`）**：
  - 按任务复杂度与模态拆分为三个独立配置角色：`primary_llm_model`（长文案生成）、`primary_fast_model`（卖点提取与合规打分）以及 `primary_vision_model`（商品识图多模态解析，支持选配独立的 `vision_llm_base_url` 与 `vision_llm_api_key`）。
  - 发生超时、`429` 或 `5xx` 时自动故障转移至 `fallback_llm_*`；无 API Key 或开启 `force_mock_llm` 时回落至确定性 Mock 引擎。前端抽屉支持向任意 OpenAI 兼容 `/models` 端点动态发现模型并持久化至 `app_settings` 表。
- **四项关键安全加固**：
  1. **SSRF 多跳防护（`ssrf_guard`）**：商品 URL 抓取与运行时 `/settings/llm/test`、`/settings/llm/models` 探测均强制 `http`/`https` 白名单、屏蔽 `localhost`/`169.254.169.254`/`*.local`/`*.internal`、解析全部 IPv4/IPv6（含 IPv4-mapped IPv6）拦截内网/回环/保留网段；禁用自动重定向（`follow_redirects=False`）与代理环境变量（`trust_env=False`）并逐跳校验 `Location`（上限 5 跳），响应流式读取截断于 `1.5 MB`。
  2. **跨主机密钥防泄露与脱敏（Secret Non-Exfiltration）**：`GET /api/v1/settings/llm` 仅返回 `xxxx••••xxxx` 掩码，从不回传明文 Key；触发 `/test` 或 `/models` 时，仅当用户未清除 Key 且请求的 `base_url` 与服务端已保存的对应端点一致时才复用服务端保存的 Key，防止攻击者输入恶意第三方 URL 诱导后端将已保存密钥作为 `Authorization: Bearer` 发出。
  3. **上传安全（`uploads`）**：单次限 1–3 张、流式校验每张 `<= 5 MB`，通过二进制魔数（`detect_image_type`）验证真实 JPG/PNG/WebP/GIF 格式并重命名为 32 位随机 hex，失败批次自动清理临时文件杜绝孤儿文件；Docker Nginx 层显式配置 `client_max_body_size 20m;`。
  4. **Excel 公式注入防护（`export_service`）**：导出 `.xlsx` 时对以 `=`、`+`、`−`/`-`、`@`、`\t`、`\r` 开头的字符串单元格进行转义，防止商品爬取文本携带恶意公式在本地打开时执行。

---

## Q5：10 商品端到端基准评测的真实结论是什么？性能与成本优化到底来自哪里？

使用 [`scripts/eval_benchmark.py`](../scripts/eval_benchmark.py) 对全部 10 款内置商品（含 3 款内置广告法违禁词高风险样本）运行真实编译的 LangGraph 工作流，对比 **Scenario A（人工审校后从头全量重跑，缓存关闭）** 与 **Scenario B（HITL `rerun_platform` 仅重跑小红书，缓存开启）**，实测结果如下：

| 指标 | Scenario A（全量重跑） | Scenario B（`rerun_platform`） | 实测变化 |
| :--- | :---: | :---: | :---: |
| **总 Tokens** | 160,129（Prompt 127,754 + Comp 32,375） | 113,662（Prompt 92,188 + Comp 21,474） | **-29.02%** |
| **估算总成本（`deepseek-flash`）** | ¥0.1286 | ¥0.0890 | **-30.77%** |
| **10 商品累计耗时** | 748.36 ms（均值 74.84 ms） | 495.06 ms（均值 49.51 ms） | **-33.85%** |
| **合规自检闭环** | 触发 3 次自纠错 / 10/10 通过 | 触发 3 次自纠错 / 10/10 通过 | 100% 通过 |

- **关键工程洞察**：
  - 在一次完整的“初稿 -> 人工局部反馈修改单平台”生命周期中，**29.02% 的 Token 节省与 30.77% 的成本降幅完全来自 LangGraph 的图级局部恢复能力（`rerun_platform` 跳过 `ingest`/`rag_retrieve`/`analyze` 并复用未更改平台 `taobao` 与 `wechat` 的既有状态）**，此时 `Cache Hits (Opt) = 0`，因为人工传入了新的 `review_feedback` 改变了 `copywrite` 的 SHA-256 缓存键。
  - 此外，正式生成阶段 `copywrite` 使用 `asyncio.gather` 对多平台并发请求大模型，大幅压缩了真实网络 I/O 场景下的端到端等待时间；而当多任务提交相同商品与参数时，`node_cache` 表可进一步实现 0 Token 语义缓存命中。
