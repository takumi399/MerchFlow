# MerchFlow · 品效工坊 — Product Truth

## What MerchFlow Is
MerchFlow（品效工坊）is an **Agentic E-Commerce Copywriting & Compliance Proofing Studio** built on FastAPI, LangGraph, PostgreSQL (`pgvector` / SQLite fallback), and a zero-sidebar Vue 3 Editorial Artifacts Studio.

## Target Audience & Usage Scene
- **Primary users**: E-commerce brand operators, growth marketers, and AI application reviewers inspecting a production-grade Agentic workflow.
- **Core jobs**:
  1. Ingest a product brief via **4 input modes**: **商品识图** (1–3 product photos `<= 5 MB` with magic-byte validation, Base64 multimodal Vision extraction + optional note), built-in samples, SSRF-protected URLs, or pasted product text.
  2. Choose from **5 viral copywriting styles** (`balanced`, `contrast_hook`, `authentic_review`, `emotional_story`, `minimal_luxury`) and target publishing platforms (`xiaohongshu`, `taobao`, `wechat`).
  3. Automatically retrieve brand guidelines, Chinese Advertising Law forbidden-word rules, and high-converting copy examples via hybrid RAG (`0.60` dense cosine + `0.40` char n-gram/tag overlap).
  4. Watch the LangGraph state machine extract selling points, draft multi-platform copy in parallel (`asyncio.gather`), self-audit against Advertising Law rules + LLM quality scoring, and automatically loop back to rewrite violations (Evaluator-Optimizer).
  5. Pause at `WAITING_REVIEW` (`interrupt()`) to inspect citations, edit selling points (marking downstream `copywrite`/`audit` runs `STALE`), rewrite or rerun a single platform (`rerun_platform`) while preserving upstream analysis and untouched platforms, and approve to export 4-sheet `.xlsx` and `.md`.
  6. Configure any OpenAI-compatible provider at runtime via the **Model Settings Drawer** (`/api/v1/settings/llm/*`, live `/models` discovery with `vision`/`text` classification, separate `primary_llm_model` / `primary_fast_model` / `primary_vision_model` + optional independent Vision endpoint, persisted in `app_settings`), maintain the RAG knowledge base, and monitor cumulative token/cost telemetry.

## Non-Negotiable Constraints
- Preserve 100% of `/api/v1/*` REST and SSE endpoints and payload contracts.
- Zero Element Plus (`element-plus`, `@element-plus/icons-vue` removed); custom lightweight accessible Vue 3 primitives only, consuming design tokens exclusively from `frontend/src/styles/tokens.css`.
- Studio clarity: a single `56px` translucent header hosts navigation (`工作台` / `知识库` / `评测看板`), task history popover, and runtime LLM drawer trigger; the viewport below is dedicated exclusively to either the centered `HeroComposer` or the 43%/57% Narrative-and-Artifact split desk (never persistent sidebars or KPI card walls).
