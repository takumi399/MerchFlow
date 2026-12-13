# MerchFlow · 品效工坊

**面向电商运营与内容团队的 Agentic Workflow 智能营销文案工作流平台**

MerchFlow 基于 **FastAPI + LangGraph + Vue 3 + SQLite / PostgreSQL（可选 pgvector 扩展）** 构建，将**多模态商品识图**、商品抓取（含 SSRF 多跳防护）、混合 RAG 知识检索、卖点提炼、多平台并行文案生成（支持 5 种爆款风格）、广告法合规自检闭环（Evaluator-Optimizer）、人工断点审批与单平台局部重跑（HITL）、通用 OpenAI 兼容运行时模型配置、以及全链路 Token/成本可观测性整合于零侧栏 Editorial Artifacts Studio 工作台。

---

## 界面预览

### 创作工作台与人机协同闭环

| 创作台首页（多模态识图 / 5 种爆款风格） | 合规自纠错闭环 & HITL 人工断点审核 |
| --- | --- |
| ![创作台首页](docs/images/01-hero-composer.png) | ![合规自纠错与HITL审核](docs/images/02-workbench-hitl.png) |

| 审批归档与多格式交付导出（`.xlsx` / `.md`） | OpenAI 兼容运行时模型配置抽屉 |
| --- | --- |
| ![审批归档与多格式导出](docs/images/03-workbench-export.png) | ![运行时模型配置抽屉](docs/images/04-model-settings.png) |

### RAG 知识库与效能观测

| 混合 RAG 营销知识库（RRF 重排检索） | 全链路效能与缓存节省看板 |
| --- | --- |
| ![RAG营销知识库](docs/images/05-knowledge-base.png) | ![效能与缓存节省看板](docs/images/06-metrics-dashboard.png) |

### 端到端全流程演示视频

[![MerchFlow 端到端演示视频封面](docs/media/merchflow-demo-cover.png)](docs/media/merchflow-demo.mp4)

> [观看演示视频](docs/media/merchflow-demo.mp4)（约 40 秒，1280×720 H.264，涵盖商品工作流执行、Round 0→Round 1 合规自修正、单平台局部重跑、归档导出、模型配置、RAG 混合检索与效能看板）

---

## 核心特性

- **Agentic 状态机编排（LangGraph）**：`ingest -> rag_retrieve -> analyze -> copywrite -> audit -> human_review -> export`，基于 `AsyncSqliteSaver` / `AsyncPostgresSaver` 检查点与 `task_node_runs` 解耦实现单一事实来源（Single Source of Truth）。
- **多模态商品识图（Vision）与 5 种爆款风格**：
  - 支持在创作台通过点击、拖拽或 `Ctrl+V` 上传 1–3 张商品实拍图（单张 `<= 5 MB`，经 `/api/v1/uploads/images` 魔数校验并安全落盘），由 `primary_vision_model`（支持独立 Vision Endpoint）以 Base64 Data URL 解析商品包装、OCR 文字、材质与视觉卖点；小红书预览卡片同步展示实拍图封面轮播。
  - `copywrite` 节点支持 `asyncio.gather` 多平台并行生成，并提供 **5 种爆款风格策略**：`balanced`（均衡种草）、`contrast_hook`（痛点反差爆款）、`authentic_review`（真实测评）、`emotional_story`（情绪故事共鸣）、`minimal_luxury`（极简高奢质感）。
- **Evaluator-Optimizer 合规自纠错闭环**：`audit` 节点结合《广告法》违禁词规则引擎与 LLM 质量评分，违规时自动带修改建议打回 `copywrite` 重写（最多 `MAX_AUDIT_ROUNDS` 轮），无需人工介入即可自动消除绝对化用语。
- **Human-in-the-Loop (HITL) 断点与局部重跑**：
  - 支持在 `WAITING_REVIEW` 断点修改单平台文案、**仅重跑指定平台（`rerun_platform`）**（跳过上游 `analyze` 并完整保留未改动平台成果），或修改核心卖点触发下游 `TaskNodeRun` 标记 **`STALE`** 并级联重跑（`rerun_from_analyze`）。
- **混合 RAG 知识溯源（RRF 重排）**：将稠密向量余弦相似度（向量统一存储于 `knowledge_chunks.embedding_json`，支持外部 Embedding API 或本地 256 维 `blake2b` 降级向量，PostgreSQL 下可选启用 `vector` 扩展）与字符 1/2/3-gram 及标签词法打分两路独立排序，通过 **Reciprocal Rank Fusion（RRF，`k=60`，按 `2/61` 归一化至 `[0, 1]`）** 融合重排，生成文案全程附带品牌规范、违禁规则与高转化范例引用溯源。
- **通用 OpenAI 兼容运行时模型配置与容灾路由**：
  - 前端右上角抽屉（`/api/v1/settings/llm/*`）支持对接任意 OpenAI 兼容网关、自动拉取 `/models` 并识别 `vision` / `text` 能力标签、独立分配 `primary_llm_model`（默认 `deepseek-flash`）/ `primary_fast_model` / `primary_vision_model`（及可选独立视觉接口），配置持久化至 `app_settings` 表并支持重启热加载与脱敏回显。
  - `LLMRouter` 支持主模型超时/429/5xx 时自动故障转移至备选模型（如 Qwen），无 Key 或开启 `FORCE_MOCK_LLM` 时切换至确定性 Mock 引擎。
- **节点语义缓存（SHA-256）**：对 `analyze` 与单平台 `copywrite` 结果在 `node_cache` 表中进行知识库版本感知缓存，重复相同输入命中时实现 0 Token 消耗并统计 `saved_tokens`。
- **SSRF 多跳重定向防护 & 导出防注入**：商品 URL 抓取与模型探测强制 `http`/`https` 白名单、DNS 全量 IP 解析拦截内网/回环/元数据网段，禁用自动重定向逐跳校验；Excel 导出执行公式注入转义防护。
- **SSE 实时推送与断线增量回放**：数据库先落盘单调事件 ID（`task_events`），再经内存 `TaskEventBus` 推送；支持 `Last-Event-ID` / `after_id` 断线续传以及 `GET /api/v1/tasks/{task_id}/events` 归档任务事件回看。

---

## 系统架构图

```mermaid
flowchart TB
    FE["Vue 3 Editorial Artifacts Studio (Zero-Sidebar + tokens.css)<br/>商品识图 / 5种爆款风格 / 实时时间线 / HITL 审核 / 模型配置抽屉"]
    API["FastAPI (/api/v1)<br/>Tasks / Review / Uploads / Knowledge / Settings / SSE / Metrics"]
    BUS["TaskEventBus + task_events 表<br/>增量回放 (/stream & /events) + 实时推流"]

    subgraph WF["LangGraph Agentic Workflow"]
        direction LR
        IN["ingest<br/>(Vision识图 / SSRF Guard)"] --> RAG["rag_retrieve<br/>(Hybrid RAG)"]
        RAG --> AN["analyze<br/>(Cacheable)"]
        AN --> CW["copywrite<br/>(asyncio.gather 并行生成)"]
        CW --> AU["audit<br/>(Rules + LLM Score)"]
        AU -- "违规且未达上限" --> CW
        AU -- "通过或达上限" --> HR["human_review<br/>(interrupt断点)"]
        HR -- "rerun_platform" --> CW
        HR -- "rerun_from_analyze (STALE)" --> AN
        HR -- "approve / edit_copy" --> EX["export<br/>(.xlsx + .md)"]
    end

    CP["LangGraph Checkpointer<br/>(AsyncSqliteSaver / AsyncPostgresSaver)"]
    PG["SQLAlchemy Async<br/>(tasks / task_node_runs / node_cache / knowledge_docs / task_events / task_exports / app_settings)"]
    LLM["LLMRouter<br/>(OpenAI-Compat Primary/Vision -> Fallback -> Mock)"]

    FE <-->|REST + SSE| API
    API --> BUS
    API --> WF
    WF <--> CP
    WF <--> PG
    WF --> LLM
```

详细设计请阅读 [架构设计文档](docs/ARCHITECTURE.md)。

---

## 技术栈

| 层级 | 技术选型 |
| :--- | :--- |
| **后端框架** | Python 3.12+, FastAPI, Pydantic v2, Uvicorn, sse-starlette |
| **工作流引擎** | LangGraph (`StateGraph`, `interrupt`, `Command`), `AsyncSqliteSaver`, `AsyncPostgresSaver` |
| **数据与向量存储** | SQLAlchemy 2.0 (Async), Alembic, SQLite (`aiosqlite`) / PostgreSQL 16（`asyncpg`，可选启用 `vector` 扩展）；切片向量统一存储于 `embedding_json` |
| **LLM 与检索** | OpenAI-compatible HTTP (`httpx`), DeepSeek (`deepseek-flash` 默认) / Qwen / 任意兼容网关故障转移, SiliconFlow `BAAI/bge-m3` |
| **安全与导出** | 自研多跳 `ssrf_guard`, Magic-Byte 图片校验, BeautifulSoup4, `openpyxl` (4-Sheet `.xlsx` + 公式转义) & Markdown |
| **前端界面** | Vue 3, Vite, Pinia, Axios, EventSource (SSE), 自研极简 Editorial Artifacts Studio 原语 (`tokens.css` 零第三方 UI 库) |
| **工程与部署** | `uv`, `pytest` + `pytest-asyncio`, Docker Compose (`pgvector:pg16` + Nginx 20MB 上传代理) |

---

## 快速开始

### 方式一：零依赖本地开发（无需 Docker / Postgres，推荐）

```bash
# 1. 启动后端（自动初始化 SQLite 与默认 RAG 知识库，无 API Key 时自动启用 Mock 模式）
cd backend
cp .env.example .env
uv sync
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# 2. 启动前端（新终端）
cd frontend
npm install
npm run dev
```

访问 `http://localhost:5173` 即可使用工作台（默认无需配置 Key 即可完整体验；也可直接在页面右上角打开模型配置抽屉接入实时 API）。

### 方式二：Docker Compose（PostgreSQL 16 + pgvector + Nginx）

```bash
docker compose up -d --build
```

访问 `http://localhost:8080`（前端经 Nginx 代理 `/api` 至后端 `:8000`，已配置 `client_max_body_size 20m;` 支持商品多图上传与 SSE 无缓冲推流）。

完整环境变量说明与排查指南请参阅 [本地开发与部署指南](docs/local-setup.md)，常见架构与工程面试问答请参阅 [核心面试问答](docs/INTERVIEW_QA.md)。

---

## 10 商品端到端基准评测（`mock_llm` 可复现基线）

使用 [`scripts/eval_benchmark.py`](scripts/eval_benchmark.py) 在隔离临时数据库（`/tmp/merchflow_delivery_bench.db`）中运行全部 **10 个内置商品样本**（`BUILTIN_SAMPLES`）通过真实编译的 LangGraph 工作流（**`mock_llm` 可复现基线模式**，按 `deepseek-flash` 定价模型估算成本）：

- **Scenario A（Baseline：全量重跑 + 缓存关闭）**：首轮运行 `["xiaohongshu", "taobao", "wechat"]`，随后模拟人工审校微调小红书文案，以 `use_cache=False` 从头全量重跑整条工作流。
- **Scenario B（Optimized：`rerun_platform` 单平台局部重跑 + 节点缓存开启）**：首轮以 `use_cache=True` 运行，随后通过 HITL `rerun_platform` 仅重跑 `xiaohongshu`（附带 `review_feedback`）。**本轮优化收益（29.02% Token 节省、30.77% 成本下降）来源于 `rerun_platform` 跳过上游 `ingest`/`rag_retrieve`/`analyze` 节点并完整保留未修改平台（`taobao`、`wechat`）产物**；由于局部重跑注入了新的 `review_feedback` 改变了 `copywrite` 缓存键，`Cache Hits (Opt) = 0`（而跨任务相同输入场景仍可命中 `node_cache` 实现 0 Token 复用）。

```bash
cd backend && uv run python ../scripts/eval_benchmark.py --db /tmp/merchflow_delivery_bench.db --out ../docs/benchmark_results.json
```

### 聚合对比结果（10 款商品）

| 指标 | Scenario A（全量重跑 / 无缓存） | Scenario B（`rerun_platform` / 缓存开启） | 优化幅度 |
| :--- | :---: | :---: | :---: |
| **总 Prompt Tokens** | 127,754 | 92,188 | -27.84% |
| **总 Completion Tokens** | 32,375 | 21,474 | -33.67% |
| **总 Tokens 消耗** | 160,129 | 113,662 | **-29.02%** |
| **估算总成本（CNY）** | ¥0.1286 | ¥0.0890 | **-30.77%** |
| **累计耗时（ms）** | 748.36 ms（均值 74.84 ms） | 495.06 ms（均值 49.51 ms） | **-33.85%** |
| **合规自检触发 / 通过** | 触发 3 次自纠错 / 10/10 通过 | 触发 3 次自纠错 / 10/10 通过 | 100% 合规通过 |

### 分商品实测明细

| 样本 ID | 商品名称 | Baseline Tokens | Optimized Tokens | Token 节省 | Baseline 耗时 | Optimized 耗时 | 自检触发/通过 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `sample-01` | 透润修护玻尿酸精华液 30ml | 20,058 | 15,469 | 22.9% | 111.7 ms | 60.1 ms | 1 / 通过 |
| `sample-02` | 声境 S3 主动降噪头戴式无线耳机 | 14,108 | 9,464 | 32.9% | 68.2 ms | 45.2 ms | 0 / 通过 |
| `sample-03` | 云脊 Pro 自适应双背人体工学椅 | 20,583 | 15,914 | 22.7% | 78.4 ms | 56.6 ms | 1 / 通过 |
| `sample-04` | 宇治初摘零糖抹茶拿铁粉 200g | 14,093 | 9,450 | 33.0% | 68.8 ms | 45.8 ms | 0 / 通过 |
| `sample-05` | 鲜纯猎食 全价鸡肉磷虾冻干猫零食 300g | 20,324 | 15,697 | 22.8% | 80.8 ms | 57.1 ms | 1 / 通过 |
| `sample-06` | 旅咖 Mini 便携式无线意式浓缩咖啡机 | 14,273 | 9,596 | 32.8% | 68.6 ms | 46.3 ms | 0 / 通过 |
| `sample-07` | 萌鲸 316L医用级不锈钢儿童保温吸管杯 480ml | 14,104 | 9,467 | 32.9% | 67.8 ms | 45.9 ms | 0 / 通过 |
| `sample-08` | 山野钛纪 双层纯钛户外露营马克杯 400ml | 14,127 | 9,488 | 32.8% | 68.0 ms | 45.7 ms | 0 / 通过 |
| `sample-09` | 柔光微护 陶瓷负离子无线直发梳 | 14,106 | 9,462 | 32.9% | 68.2 ms | 46.6 ms | 0 / 通过 |
| `sample-10` | 键语 K75 Gasket三模客制化机械键盘 | 14,353 | 9,655 | 32.7% | 67.9 ms | 45.8 ms | 0 / 通过 |

> 完整 JSON 实测报告见 [`docs/benchmark_results.json`](docs/benchmark_results.json)。其中 `sample-01`、`sample-03`、`sample-05` 含现实电商常见的绝对化/功效诱导表述，在 Round 0 均成功触发 `copywrite -> audit -> copywrite` Evaluator-Optimizer 自检闭环并于 Round 1 修正通过。

---

## 项目结构

```text
MerchFlow-品效工坊/
├── backend/
│   ├── .dockerignore
│   ├── Dockerfile
│   ├── pyproject.toml
│   ├── alembic/
│   └── app/
│       ├── api/            # FastAPI 路由（tasks / uploads / settings / knowledge / metrics / samples）与 SSE 流
│       ├── data/           # 10 个内置商品样本 & 默认 RAG 种子知识
│       ├── db/             # Async SQLAlchemy 会话与初始化
│       ├── events/         # TaskEventBus 内存广播 + task_events DB 持久化回放
│       ├── graph/          # LangGraph State、Checkpointer、Nodes（Vision/并行创作/审计）、Workflow
│       ├── models/         # ORM 实体（tasks / task_node_runs / node_cache / knowledge_* / task_events / task_exports / app_settings）
│       ├── schemas/        # Pydantic v2 DTO
│       └── services/       # SSRF 防护、图片上传服务、LLM 路由、混合 RAG、缓存、审计规则、运行时设置、导出
├── frontend/
│   ├── .dockerignore
│   ├── Dockerfile          # Nginx 静态托管 + 20m 上传上限 + SSE 无缓冲反代
│   └── src/                # Vue 3 + Pinia Editorial Artifacts Studio（tokens.css 自研原语，零第三方 UI 库）
├── scripts/
│   └── eval_benchmark.py   # 10 商品全量 vs 单平台局部重跑真实工作流基准评测
├── docs/
│   ├── ARCHITECTURE.md     # 系统架构与核心机制详解
│   ├── INTERVIEW_QA.md     # 核心架构设计、安全与评测面试 Q&A
│   ├── local-setup.md      # 本地零依赖与 Docker Compose 部署指南
│   └── benchmark_results.json
├── .dockerignore
├── .gitignore
├── PRODUCT.md
├── DESIGN.md
├── docker-compose.yml
└── README.md
```
