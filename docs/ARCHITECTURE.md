# MerchFlow · 品效工坊 — 系统架构文档

MerchFlow 是一个面向电商运营与内容团队的 **Agentic Workflow 智能营销文案工作流平台**，围绕 **LangGraph 状态机编排、多模态商品识图（Vision）、并行平台创作、Evaluator-Optimizer 自检闭环、Human-in-the-Loop (HITL) 局部重跑、混合 RAG 溯源、通用 OpenAI 兼容运行时模型路由与全链路成本可观测性** 构建。

---

## 1. 总体架构与核心组件

```mermaid
flowchart LR
    U["运营人员 / Vue 3 Editorial Artifacts Studio"] -->|REST + SSE| API["FastAPI API & SSE Router (/api/v1)"]
    API --> EB["TaskEventBus (内存 Pub/Sub + task_events 增量回放)"]
    API --> UP["Upload Service (Magic-Byte 校验 + 32-hex 落盘)"]
    API --> SET["Settings Service (app_settings + /models 自动发现)"]
    API --> LG["LangGraph Compiled Workflow"]
    LG --> CP["Checkpointer (AsyncSqliteSaver / AsyncPostgresSaver)"]
    LG --> DB["SQLAlchemy Async (tasks / task_node_runs / node_cache / knowledge_docs / task_events / task_exports / app_settings)"]
    LG --> LLM["LLMRouter (Text/Fast/Vision 分级路由 -> Fallback -> Mock)"]
    LG --> RAG["Hybrid RAG Service (Vector Cosine + Char N-Gram, RRF k=60)"]
    LG --> SSRF["SSRF Guard (Multi-hop Redirect + IP Validation)"]
    LG --> EXP["Export Service (.xlsx 4-Sheet + .md)"]
```

---

## 2. 单一事实来源（Single Source of Truth）状态架构

系统刻意将 **工作流运行时图状态** 与 **业务元数据 / 审计观测日志** 解耦，杜绝双写不一致问题：

| 数据域 | 持久化载体 | 职责边界 |
| :--- | :--- | :--- |
| **工作流图状态 & 断点快照** | LangGraph Checkpointer (`AsyncSqliteSaver` / `AsyncPostgresSaver`) | 按 `thread_id` 存储图状态（商品档案、识图 `image_urls`、爆款风格 `viral_style`、RAG 引用、生成文案、审核分数、断点现场），唯一驱动 `interrupt()` 暂停与 `Command(resume=...)` 恢复。 |
| **任务生命周期 & 汇总指标** | `tasks` 表 | 记录 `status` (`PENDING` / `RUNNING` / `WAITING_REVIEW` / `COMPLETED` / `FAILED`)、`current_node`、`revision_round`、`total_prompt_tokens`、`total_completion_tokens`、`total_cost_cny`、`saved_tokens` 及最终快照 `final_state_json`。 |
| **节点执行流水（Append-Only）** | `task_node_runs` 表 | 只追加写入的节点可观测日志，记录 `run_seq`、`node_name`、`branch_key`（如 `xiaohongshu` / `taobao` / `wechat`）、`status`（含 `STALE`）、`provider`、`model`、`latency_ms`、token 消耗、成本及 `cache_hit`。 |
| **节点语义缓存** | `node_cache` 表 | 基于 SHA-256 内容哈希键（含输入、知识库版本 `kb_version`、`viral_style` 等）复用 `analyze` 与单平台 `copywrite` 结果。 |
| **SSE 事件流水** | `task_events` 表 | 单调递增 `id` 持久化所有实时事件，同时支撑实时 SSE 断线重连回放与已完成任务的 `/events` 全量历史回看。 |
| **导出交付物索引** | `task_exports` 表 | 记录每次审批导出生成的 `.xlsx`（4-Sheet）与 `.md` 文件路径及格式元数据。 |
| **运行时模型配置** | `app_settings` 表 | 持久化前端通用模型配置抽屉提交的接口 URL、API Key、主/快/视觉模型与运行参数，重启后自动热加载覆盖 `.env` 默认值。 |

---

## 3. Agentic Workflow 状态机与 Evaluator-Optimizer 自检闭环

### 3.1 图拓扑结构

```mermaid
stateDiagram-v2
    [*] --> ingest: url / text / sample / image(Vision)
    ingest --> rag_retrieve
    rag_retrieve --> analyze
    analyze --> copywrite: asyncio.gather 并行生成多平台文案 + 5种爆款风格
    copywrite --> audit
    audit --> copywrite: audit_passed == False 且 revision_round < max_audit_rounds
    audit --> human_review: audit_passed == True 或达到最大轮次
    human_review --> export: approve / edit_copy
    human_review --> copywrite: rerun_platform (仅重跑目标平台)
    human_review --> analyze: rerun_from_analyze (未编辑卖点时重跑分析)
    human_review --> copywrite: rerun_from_analyze_edited (已编辑卖点时直达文案生成)
    export --> [*]
```

### 3.2 多模态商品识图（`ingest` Vision）与并行创作（`copywrite`）
1. **商品识图（`source_type="image"`）**：
   - 前端通过 `POST /api/v1/uploads/images` 上传 1–3 张商品实拍图（单张 `<= 5 MB`，经 `detect_image_type` 魔数校验 JPG/PNG/WebP/GIF，保存为 32 位随机 hex 文件名至 `UPLOAD_DIR`）。
   - `ingest` 节点读取本地已上传图片并编码为 Base64 `data:<mime>;base64,...` URI，调用 `LLMRouter.invoke_vision_json` 提取商品名、价格、类目、视觉卖点、`visual_cues` 与 `ocr_text`，并支持结合用户补充备注生成完整商品档案。
2. **并行平台创作与 5 种爆款风格**：
   - `copywrite` 节点支持 5 种爆款风格策略：`balanced`（均衡种草）、`contrast_hook`（痛点反差爆款）、`authentic_review`（真实测评）、`emotional_story`（情绪故事共鸣）、`minimal_luxury`（极简高奢质感）。
   - 对 `target_platforms` 下的各目标平台通过 `asyncio.gather(..., return_exceptions=True)` 并发调用模型生成文案，再在单一异步数据库会话中顺序落盘 `TaskNodeRun` 与 `NodeCache`，兼顾并发吞吐与 SQLite 写锁安全。

### 3.3 `audit` Evaluator-Optimizer 自纠错循环
`audit` 节点采用 **规则硬拦截 + LLM 语义评分** 双重评估机制：
1. **确定性规则审计 (`audit_rules`)**：
   - 扫描《广告法》高危违禁词（如 `第一`、`顶级`、`国家级`、`100%有效`、`全网最低`、`根治`、`特效`、`绝对`、`唯一`、`史上最`、`最有效`），同时放行正常语义搭配（如 `第一次`、`唯一缺点`、`绝对值`）。
   - 校验各平台结构契约（如小红书字数区间与标签数量、淘宝卖点列表、公众号标题与正文完整性）及非空 RAG 引用溯源。
2. **LLM 质量评分**：结合品牌调性与可读性给出评分与修改建议（`audit_feedback`）。
3. **自动打回重写**：若未通过且 `revision_round < settings.max_audit_rounds`（默认 2 轮），状态机自动回边至 `copywrite`，将违规明细与修复建议注入上下文重新生成，直至合规或达到轮次上限后交由人工复核。

---

## 4. HITL `interrupt()` 断点恢复与 `STALE` 下游失效机制

工作流运行至 `human_review` 节点时调用 LangGraph `interrupt(...)` 挂起执行并保存检查点，将任务状态置为 `WAITING_REVIEW`。运营人员在前端审核面板可执行四类操作（通过 `POST /api/v1/tasks/{task_id}/review` 提交 `Command(resume=decision)`）：

1. **`approve` / `edit_copy`**：可选合并人工微调后的文案，流转至 `export` 节点生成 4 工作表 Excel（`.xlsx`，含公式注入转义防护）与 Markdown 报告（`.md`），任务标记为 `COMPLETED`。
2. **`rerun_platform`（单平台局部重跑）**：
   - 仅将 `target_platforms` 更新为运营选定的单个/部分平台（如仅 `xiaohongshu`），重置 `revision_round = 0` 并附带 `review_feedback`。
   - **未勾选平台的既有文案完整保留在图状态 `copies` 中**，同时上游 `analyze` 节点无需重复执行，大幅降低局部调整的 Token 成本与等待时延。
3. **`rerun_from_analyze`（下游失效与级联重跑）**：
   - 将数据库中历史 `copywrite` 与 `audit` 的 `TaskNodeRun` 记录状态标记为 **`STALE`**，并向前端实时发射 `node_stale` SSE 事件，在时间线上明确区分“已过期失效的旧生成轮次”与“新发起的重跑轮次”。
   - 若审核人直接修改了核心卖点（`edited_analysis`），则更新卖点后直接路由至 `copywrite` 对全平台重新生成；若仅给出分析方向反馈，则先重跑 `analyze` 再进入 `copywrite`。

---

## 5. 混合 RAG 检索与引用溯源（Citation Grounding）

- **知识库分类**：
  - `brand_guideline`：品牌调性与表达规范
  - `forbidden_rule`：行业与平台违禁词约束
  - `high_conv_example`：分平台高转化文案结构模板
- **混合打分检索**：
  - 优先调用外部 Embedding API（如 SiliconFlow `BAAI/bge-m3`）生成稠密向量；在无 Key 或本地离线环境下平滑降级为确定性 256 维本地哈希语义向量（`blake2b` 字符 n-gram + 词元投影）。
  - 切片向量统一存储于 `knowledge_chunks.embedding_json`（PostgreSQL 部署下 `init_db.py` 自动执行 `CREATE EXTENSION IF NOT EXISTS vector` 以支持可选 `vector` 扩展）；检索阶段在应用层将稠密向量余弦相似度与字符 1/2/3-gram 及标签词法得分两路独立排序，再通过 **RRF（Reciprocal Rank Fusion，`k=60`，按 `2/61` 归一化至 `[0, 1]`）** 融合重排，确保 PostgreSQL 与 SQLite 环境行为完全一致。
- **引用溯源**：`rag_retrieve` 产出的带分值引用列表（`rag_citations`）传入 `analyze`、`copywrite` 与 `audit`，确保每篇生成文案记录 `citations_used` 并在导出报告与前端抽屉中可溯源核查。

---

## 6. 通用 OpenAI 兼容模型路由与运行时配置（Tiered Routing + Settings）

`LLMRouter` 统一封装 OpenAI 兼容接口调用，配合 `/api/v1/settings/llm/*` 与 `app_settings` 表实现运行时动态配置：
1. **三角色分级路由（Strong / Fast / Vision）**：
   - `primary_llm_model`（默认 `deepseek-flash`）：多平台长文案创作。
   - `primary_fast_model`（默认 `deepseek-flash`）：卖点提炼与合规自检打分。
   - `primary_vision_model`（默认 `deepseek-flash`）：商品识图多模态解析；支持选配独立 `vision_llm_base_url` 与 `vision_llm_api_key`，留空时自动继承主接口与主 Key。
2. **故障自动切换（Primary -> Fallback -> Deterministic Mock）**：
   - 当主模型发生请求超时（`llm_timeout_seconds`）、连接异常、`429` 限流或 `5xx` 服务端错误时，自动无缝切换至备选模型，并在 `TaskNodeRun` 中记录实际执行的 `provider`、`model` 与 `fallback_used` 标记。
   - 当环境未配置 API Key 或开启 `force_mock_llm=True` 时，回落至确定性 Mock 引擎，保证演示、CI 测试与基准评测稳定可复现。
3. **动态模型发现与安全策略**：
   - `POST /api/v1/settings/llm/models` 支持向任意 OpenAI 兼容 `/models` 端点拉取可用模型，并按模型名启发式标注 `vision`（图文）或 `text`（文字）标签。
   - `GET /api/v1/settings/llm` 仅返回脱敏掩码（`xxxx••••xxxx`），不会向前端回传明文 Key；`/models` 与 `/test` 端点同样执行 SSRF 防护与跨主机密钥防泄露校验。

---

## 7. SSRF 防护（多跳重定向 + IP 校验）

针对商品链接抓取入口（`source_type="url"`）及运行时模型连通性/列表探测入口，`ssrf_guard` 在发起请求前与重定向过程中执行严格边界校验：
- **协议白名单**：仅允许 `http` / `https`，拒绝 `file://`、`gopher://`、`ftp://` 等危险协议。
- **DNS 解析与网段拦截**：解析目标主机全部 IP（支持 IPv4/IPv6 及 IPv4-mapped IPv6），拦截回环地址（`127.0.0.0/8`, `::1`）、私网地址（RFC1918 `10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`）、链路本地与云元数据地址（`169.254.169.254`）、组播及保留网段。
- **禁用自动重定向并逐跳校验**：设置 `follow_redirects=False` 与 `trust_env=False`，对每一跳 `3xx` `Location` 目标重复执行完整协议与 IP 校验（默认上限 5 跳），并流式截断响应体（上限 `1.5 MB`），彻底封堵“公网域名 302 跳转至内网”的绕过攻击。

---

## 8. SSE 实时推送与断线重连回放（EventBus + Replay）

- **写库先于广播**：`emit_task_event` 先将事件写入 `task_events` 表获取自增序列号 `id`，提交后再推送至 `TaskEventBus` 中对应 `task_id` 的 `asyncio.Queue` 订阅者队列。
- **精确断点续传与历史回看**：
  - 实时流端点 `GET /api/v1/tasks/{task_id}/stream` 支持 `Last-Event-ID` 请求头或 `after_id` 查询参数：服务端先按 `id > cursor` 从数据库顺序回放历史事件，再无缝衔接实时队列并定期发送心跳保活。
  - 已结束/归档任务可通过 `GET /api/v1/tasks/{task_id}/events` 直接按 `after_id` 拉取完整持久化事件序列，前端时间线与节点审计流在页面刷新后零丢失、不乱序。
