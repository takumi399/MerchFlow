"""Built-in sample products and default RAG knowledge package."""

from app.data.samples import BUILTIN_SAMPLES, get_sample_by_id
from app.data.seed_knowledge import DEFAULT_KNOWLEDGE_DOCS

__all__ = ["BUILTIN_SAMPLES", "DEFAULT_KNOWLEDGE_DOCS", "get_sample_by_id"]
