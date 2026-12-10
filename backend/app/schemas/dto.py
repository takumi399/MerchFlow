"""Pydantic v2 request/response DTO contracts."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, model_validator

PlatformType = Literal["xiaohongshu", "taobao", "wechat"]
SourceType = Literal["url", "text", "sample", "image"]
ViralStyle = Literal[
    "balanced",
    "contrast_hook",
    "authentic_review",
    "emotional_story",
    "minimal_luxury",
]
KnowledgeCategory = Literal["brand_guideline", "forbidden_rule", "high_conv_example"]
ReviewAction = Literal["approve", "edit_copy", "rerun_platform", "rerun_from_analyze"]


class CreateTaskRequest(BaseModel):
    """Request payload for creating a content generation & audit workflow task."""

    source_type: SourceType
    source_url: str | None = None
    raw_text: str | None = None
    sample_id: str | None = None
    image_urls: list[str] = Field(default_factory=list, max_length=3)
    viral_style: ViralStyle = "balanced"
    platforms: list[PlatformType] = Field(
        default_factory=lambda: ["xiaohongshu", "taobao", "wechat"]
    )
    use_cache: bool = True
    title: str | None = None

    @model_validator(mode="after")
    def validate_inputs(self) -> CreateTaskRequest:
        if not self.platforms:
            raise ValueError("platforms must contain at least one target platform")
        # Deduplicate while preserving order
        self.platforms = list(dict.fromkeys(self.platforms))
        if self.source_type == "url" and not (self.source_url and self.source_url.strip()):
            raise ValueError("source_url is required when source_type='url'")
        if self.source_type == "text" and not (self.raw_text and self.raw_text.strip()):
            raise ValueError("raw_text is required when source_type='text'")
        if self.source_type == "sample" and not (self.sample_id and self.sample_id.strip()):
            raise ValueError("sample_id is required when source_type='sample'")
        if self.source_type == "image":
            cleaned_imgs = [u.strip() for u in self.image_urls if u and u.strip()]
            if not cleaned_imgs:
                raise ValueError("image_urls is required when source_type='image'")
            for u in cleaned_imgs:
                if not u.startswith("/api/v1/uploads/"):
                    raise ValueError("Invalid uploaded image reference")
            self.image_urls = cleaned_imgs[:3]
        return self


class UploadedImageDTO(BaseModel):
    """Metadata returned for an uploaded product image."""

    id: str
    filename: str
    url: str
    mime_type: str
    size_bytes: int


class TaskEventDTO(BaseModel):
    """Persisted SSE event record for task replay."""

    id: int
    event_type: str
    payload: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime


class TaskCreatedResponse(BaseModel):
    """Response returned upon async workflow submission."""

    task_id: str
    thread_id: str
    status: str


class TaskNodeRunDTO(BaseModel):
    """Observability record for a single workflow node execution."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    task_id: str
    run_seq: int
    node_name: str
    branch_key: str | None = None
    attempt: int = 1
    status: str
    cache_hit: bool = False
    provider: str | None = None
    model: str | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    cost_cny: float = 0.0
    latency_ms: int = 0
    input_hash: str | None = None
    output_json: dict[str, Any] | None = None
    error_message: str | None = None
    created_at: datetime


class TaskExportDTO(BaseModel):
    """Metadata for a generated task export artifact."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    task_id: str
    format: str
    file_path: str
    created_at: datetime


class TaskMetricsDTO(BaseModel):
    """Per-task token, cost, cache savings, and latency summary."""

    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    total_tokens: int = 0
    total_cost_cny: float = 0.0
    saved_tokens: int = 0
    cache_hits: int = 0
    node_count: int = 0
    total_latency_ms: int = 0
    revision_round: int = 0


class TaskSummaryResponse(BaseModel):
    """Task list summary view."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    thread_id: str
    title: str
    source_type: str
    sample_id: str | None = None
    platforms: list[str] = Field(default_factory=list)
    use_cache: bool = True
    status: str
    current_node: str | None = None
    revision_round: int = 0
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    total_cost_cny: float = 0.0
    saved_tokens: int = 0
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class TaskDetailResponse(TaskSummaryResponse):
    """Detailed task view including state, node runs, exports, and metrics."""

    source_input: str
    state: dict[str, Any] | None = None
    node_runs: list[TaskNodeRunDTO] = Field(default_factory=list)
    exports: list[TaskExportDTO] = Field(default_factory=list)
    metrics: TaskMetricsDTO = Field(default_factory=TaskMetricsDTO)


class ReviewRequest(BaseModel):
    """HITL review action submitted while a workflow is paused at WAITING_REVIEW."""

    action: ReviewAction
    feedback: str | None = None
    platforms: list[PlatformType] | None = None
    edited_copies: dict[str, dict[str, Any]] | None = None
    edited_analysis: dict[str, Any] | None = None

    @model_validator(mode="after")
    def validate_action_fields(self) -> ReviewRequest:
        if self.action == "rerun_platform" and not self.platforms:
            raise ValueError("platforms is required when action='rerun_platform'")
        if self.platforms:
            self.platforms = list(dict.fromkeys(self.platforms))
        return self


class ReviewResponse(BaseModel):
    """Response returned when resuming a paused HITL task."""

    task_id: str
    status: str
    action: str
    message: str = ""


class KnowledgeDocCreate(BaseModel):
    """Request payload to add a knowledge base document."""

    title: str = Field(..., min_length=1, max_length=255)
    category: KnowledgeCategory
    content: str = Field(..., min_length=1)
    tags: list[str] = Field(default_factory=list)


class KnowledgeDocDTO(BaseModel):
    """Knowledge base document summary."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    category: str
    content: str
    tags: list[str] = Field(default_factory=list)
    is_active: bool = True
    chunk_count: int = 0
    created_at: datetime


class KnowledgeSearchRequest(BaseModel):
    """Hybrid RAG retrieval test query."""

    query: str = Field(..., min_length=1)
    top_k: int = Field(default=5, ge=1, le=20)
    categories: list[KnowledgeCategory] | None = None


class KnowledgeChunkMatchDTO(BaseModel):
    """Scored RAG retrieval chunk match with provenance."""

    chunk_id: str
    doc_id: str
    doc_title: str
    category: str
    content: str
    score: float
    dense_score: float = 0.0
    keyword_score: float = 0.0
    tags: list[str] = Field(default_factory=list)


class SampleProductDTO(BaseModel):
    """Built-in demo e-commerce product payload."""

    id: str
    title: str
    category: str
    price: str
    highlights: list[str]
    raw_text: str


class MetricsSummaryResponse(BaseModel):
    """Platform-wide observability & token savings metrics."""

    total_tasks: int = 0
    completed_tasks: int = 0
    waiting_review_tasks: int = 0
    failed_tasks: int = 0
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    total_tokens: int = 0
    total_cost_cny: float = 0.0
    total_saved_tokens: int = 0
    cache_hit_count: int = 0
    cache_eligible_runs: int = 0
    cache_hit_rate: float = 0.0
    avg_audit_rounds: float = 0.0


def _validate_optional_http_url(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    if not stripped:
        return stripped
    parsed = urlparse(stripped)
    if (
        parsed.scheme.lower() not in {"http", "https"}
        or not parsed.netloc
        or not parsed.hostname
    ):
        raise ValueError("base_url 必须为合法的 http:// 或 https:// 地址")
    return stripped


class LLMSettingsResponse(BaseModel):
    """Safe masked view of active LLM & workflow runtime configuration."""

    primary_llm_provider: str
    primary_llm_base_url: str
    primary_llm_model: str
    primary_fast_model: str
    primary_vision_model: str
    primary_api_key_configured: bool
    primary_api_key_masked: str

    vision_llm_base_url: str
    vision_api_key_configured: bool
    vision_api_key_masked: str

    fallback_llm_provider: str
    fallback_llm_base_url: str
    fallback_llm_model: str
    fallback_api_key_configured: bool
    fallback_api_key_masked: str

    force_mock_llm: bool
    llm_timeout_seconds: float
    max_audit_rounds: int
    effective_mode: Literal["live", "mock"]


class UpdateLLMSettingsRequest(BaseModel):
    """Partial update payload for runtime LLM configuration."""

    primary_llm_provider: str | None = Field(default=None, min_length=1, max_length=64)
    primary_llm_base_url: str | None = Field(default=None, max_length=512)
    primary_llm_model: str | None = Field(default=None, min_length=1, max_length=128)
    primary_fast_model: str | None = Field(default=None, min_length=1, max_length=128)
    primary_vision_model: str | None = Field(default=None, min_length=1, max_length=128)
    primary_llm_api_key: str | None = Field(default=None, max_length=512)
    clear_primary_api_key: bool = False

    vision_llm_base_url: str | None = Field(default=None, max_length=512)
    vision_llm_api_key: str | None = Field(default=None, max_length=512)
    clear_vision_api_key: bool = False

    fallback_llm_provider: str | None = Field(default=None, min_length=1, max_length=64)
    fallback_llm_base_url: str | None = Field(default=None, max_length=512)
    fallback_llm_model: str | None = Field(default=None, min_length=1, max_length=128)
    fallback_llm_api_key: str | None = Field(default=None, max_length=512)
    clear_fallback_api_key: bool = False

    force_mock_llm: bool | None = None
    llm_timeout_seconds: float | None = Field(
        default=None, ge=5.0, le=300.0, allow_inf_nan=False
    )
    max_audit_rounds: int | None = Field(default=None, ge=0, le=5)

    @model_validator(mode="after")
    def validate_urls(self) -> UpdateLLMSettingsRequest:
        non_empty_str_fields = (
            "primary_llm_provider",
            "primary_llm_model",
            "primary_fast_model",
            "primary_vision_model",
            "fallback_llm_provider",
            "fallback_llm_model",
        )
        for field_name in non_empty_str_fields:
            raw_val = getattr(self, field_name)
            if raw_val is not None:
                stripped = raw_val.strip()
                if not stripped:
                    raise ValueError(f"{field_name} 不能为空")
                setattr(self, field_name, stripped)

        if self.primary_llm_base_url is not None:
            checked = _validate_optional_http_url(self.primary_llm_base_url)
            if not checked:
                raise ValueError("primary_llm_base_url 不能为空")
            self.primary_llm_base_url = checked
        if self.fallback_llm_base_url is not None:
            self.fallback_llm_base_url = _validate_optional_http_url(self.fallback_llm_base_url)
        if self.vision_llm_base_url is not None:
            self.vision_llm_base_url = _validate_optional_http_url(self.vision_llm_base_url)
        return self


class TestLLMConnectionRequest(BaseModel):
    """Connection probe request against an OpenAI-compatible chat completions endpoint."""

    target: Literal["primary", "vision", "fallback"] = "primary"
    provider: str = "deepseek"
    base_url: str = Field(min_length=1, max_length=512)
    model: str = Field(min_length=1, max_length=128)
    api_key: str | None = Field(default=None, max_length=512)
    ignore_saved_key: bool = False

    @model_validator(mode="after")
    def validate_url(self) -> TestLLMConnectionRequest:
        checked = _validate_optional_http_url(self.base_url)
        if not checked:
            raise ValueError("base_url 不能为空")
        self.base_url = checked
        self.model = self.model.strip()
        if not self.model:
            raise ValueError("model 不能为空")
        return self


class TestLLMConnectionResponse(BaseModel):
    """Diagnostic result returned by LLM endpoint connectivity probe."""

    ok: bool
    provider: str
    model: str
    latency_ms: int
    message: str


class FetchModelsRequest(BaseModel):
    """Request payload for fetching available models from an OpenAI-compatible /models endpoint."""

    target: Literal["primary", "vision", "fallback"] = "primary"
    base_url: str = Field(min_length=1, max_length=512)
    api_key: str | None = Field(default=None, max_length=512)
    ignore_saved_key: bool = False

    @model_validator(mode="after")
    def validate_url(self) -> FetchModelsRequest:
        checked = _validate_optional_http_url(self.base_url)
        if not checked:
            raise ValueError("base_url 不能为空")
        self.base_url = checked
        return self


class DiscoveredModelDTO(BaseModel):
    """Single model entry discovered from upstream /models API."""

    id: str
    owned_by: str = ""
    suggested_type: Literal["vision", "text"] = "text"


class FetchModelsResponse(BaseModel):
    """Result returned when querying upstream /models endpoint."""

    ok: bool
    models: list[DiscoveredModelDTO] = Field(default_factory=list)
    count: int = 0
    latency_ms: int = 0
    message: str
