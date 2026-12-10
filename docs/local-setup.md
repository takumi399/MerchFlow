# MerchFlow · 品效工坊 — 本地开发与部署指南

本文档提供两种运行方式：
1. **零依赖本地开发模式（SQLite + 内存事件总线）**：无需安装 Docker、PostgreSQL 或 Redis，开箱即用（适合 macOS / Linux 本地开发与调试）。
2. **Docker Compose 生产/完整模式（PostgreSQL 16 + pgvector + Nginx）**：包含 `pgvector/pgvector:pg16`、`FastAPI` 后端与 `Nginx` 托管的 Vue 3 前端。

---

## 一、零依赖本地开发模式（macOS / Linux 推荐）

### 1. 环境要求
- **Python**: `>= 3.12`
- **uv**: Python 包管理工具（[安装指南](https://docs.astral.sh/uv/)）
- **Node.js**: `>= 20`（含 `npm`）

### 2. 配置环境变量（可选）
进入 `backend` 目录，复制环境变量模板：

```bash
cd backend
cp .env.example .env
```

> **无 API Key 也能完整运行（也可通过前端「模型配置」抽屉动态填写）**：当 `PRIMARY_LLM_API_KEY` 未配置（或显式设置 `FORCE_MOCK_LLM=true`）时，系统自动启用确定性 Mock LLM 与本地 256 维向量检索回退，完整跑通商品识图、RAG 检索、多轮合规自检打回、HITL 审核断点、局部重跑与 `.xlsx` / `.md` 导出。运行后也可直接点击右上角模型状态按钮在页面内配置任意 OpenAI 兼容接口并持久化到 `app_settings` 表。

如需通过 `.env` 预配置默认大模型与向量模型，请按需在 `backend/.env` 中填写：

```ini
# 主模型（OpenAI 兼容，默认 DeepSeek）
PRIMARY_LLM_PROVIDER=deepseek
PRIMARY_LLM_BASE_URL=https://api.deepseek.com
PRIMARY_LLM_API_KEY=sk-your-deepseek-key
PRIMARY_LLM_MODEL=deepseek-flash
PRIMARY_FAST_MODEL=deepseek-flash
PRIMARY_VISION_MODEL=deepseek-flash
# 可选：为「商品识图」指定独立的 OpenAI 兼容视觉接口与 Key
# VISION_LLM_BASE_URL=
# VISION_LLM_API_KEY=

# 备选降级模型（通义千问 Qwen 或智谱 Zhipu，OpenAI 兼容接口）
FALLBACK_LLM_PROVIDER=qwen
FALLBACK_LLM_BASE_URL=https://dashscope.aliyuncs.com/compatible-mode/v1
FALLBACK_LLM_API_KEY=sk-your-qwen-key
FALLBACK_LLM_MODEL=qwen-plus

# 向量 Embedding（SiliconFlow bge-m3；留空则使用本地 256 维确定性回退）
EMBEDDING_BASE_URL=https://api.siliconflow.cn/v1
EMBEDDING_API_KEY=sk-your-siliconflow-key
EMBEDDING_MODEL=BAAI/bge-m3

# 本地 SQLite 与文件存储（默认，无需修改）
DATABASE_URL=sqlite+aiosqlite:///./data/merchflow.db
CHECKPOINTER_DB_PATH=./data/checkpoints.db
EXPORT_DIR=./data/exports
UPLOAD_DIR=./data/uploads
```

### 3. 启动后端（FastAPI + LangGraph）

```bash
cd backend
uv sync
uv run uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

启动时后端会自动完成：
- 创建 `backend/data/`（含 `exports/` 与 `uploads/`）目录与 SQLite 数据库表结构（`tasks`、`task_node_runs`、`node_cache`、`knowledge_docs`、`knowledge_chunks`、`task_events`、`task_exports`、`app_settings`）。
- 幂等初始化默认知识库（品牌规范、广告法违禁词规则、各平台高转化文案范例）。
- 从 `app_settings` 表热加载运行时覆盖的模型配置。
- 初始化 LangGraph `AsyncSqliteSaver` 检查点持久化器。

健康检查验证：
```bash
curl http://127.0.0.1:8000/api/v1/health
```

### 4. 启动前端（Vue 3 + Vite）
新开一个终端窗口：

```bash
cd frontend
npm install
npm run dev
```

打开浏览器访问 `http://localhost:5173`，Vite 会自动将 `/api/*` 请求代理至 `http://127.0.0.1:8000`。

### 5. 运行测试与 10 商品基准评测

```bash
# 运行后端自动化测试套件
cd backend
uv run pytest -q

# 运行 10 商品全量 vs 单平台局部重跑对比评测（结果输出到 docs/benchmark_results.json）
uv run python ../scripts/eval_benchmark.py --db /tmp/merchflow_eval.db --out ../docs/benchmark_results.json
```

---

## 二、Docker Compose 模式（PostgreSQL 16 + pgvector）

适用于生产部署或需要真实 `PostgreSQL 16 + pgvector` 环境验证的场景。

### 1. 准备环境变量
在仓库根目录（与 `docker-compose.yml` 同级）创建 `.env`（如不提供关键 Key，则默认以 Mock LLM 模式启动，也可启动后在界面配置）：

```ini
POSTGRES_USER=merchflow
POSTGRES_PASSWORD=merchflow_pass
POSTGRES_DB=merchflow

PRIMARY_LLM_PROVIDER=deepseek
PRIMARY_LLM_BASE_URL=https://api.deepseek.com
PRIMARY_LLM_API_KEY=sk-your-deepseek-key
PRIMARY_LLM_MODEL=deepseek-flash
PRIMARY_FAST_MODEL=deepseek-flash
PRIMARY_VISION_MODEL=deepseek-flash
# 可选独立视觉接口
# VISION_LLM_BASE_URL=
# VISION_LLM_API_KEY=

FALLBACK_LLM_API_KEY=sk-your-qwen-key
EMBEDDING_API_KEY=sk-your-siliconflow-key
FORCE_MOCK_LLM=false
```

### 2. 构建并启动服务

```bash
docker compose up -d --build
```

> 仓库根目录、[`backend/`](backend/.dockerignore) 与 [`frontend/`](frontend/.dockerignore) 均已配置 `.dockerignore`，构建上下文会自动排除 `.env`、本地 `data/`、`.venv/`、`node_modules/` 与 `*.db`，防止本地密钥或产物打入镜像层。

服务清单：
- `postgres` (`pgvector/pgvector:pg16`)：端口 `5432`，内置 `pg_isready` 健康检查；后端启动时自动执行 `CREATE EXTENSION IF NOT EXISTS vector`。
- `backend` (`./backend/Dockerfile`)：端口 `8000`，以 `postgresql+asyncpg://...` 连接数据库，挂载 `backend_data:/app/data` 持久化 `/app/data/exports` 与 `/app/data/uploads`，并使用 `AsyncPostgresSaver` 持久化 LangGraph 工作流状态。
- `frontend` (`./frontend/Dockerfile`)：端口 `8080 -> 80`，Nginx 托管编译后的 Vue 3 静态资源，并将 `/api/` 反向代理到 `backend:8000`（已配置 `client_max_body_size 20m;` 支持单次最多 3 张 5MB 商品实拍图上传，并关闭 `proxy_buffering` / `proxy_cache` 以保障 SSE 实时推送）。

### 3. 访问与验证
- 前端工作台：`http://localhost:8080`
- 后端健康检查：`http://localhost:8000/api/v1/health`
- 查看日志：`docker compose logs -f backend`
- 停止并清理：`docker compose down`（加 `-v` 可清理数据卷）
