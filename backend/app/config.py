"""Application configuration loaded via pydantic-settings."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings for MerchFlow backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str = "sqlite+aiosqlite:///./data/merchflow.db"
    checkpointer_db_path: str = "./data/checkpoints.db"
    export_dir: str = "./data/exports"
    upload_dir: str = "./data/uploads"

    primary_llm_provider: str = "deepseek"
    primary_llm_base_url: str = "https://api.deepseek.com"
    primary_llm_api_key: str = ""
    primary_llm_model: str = "deepseek-flash"
    primary_fast_model: str = "deepseek-flash"
    primary_vision_model: str = "deepseek-flash"
    vision_llm_base_url: str = ""
    vision_llm_api_key: str = ""

    fallback_llm_provider: str = "qwen"
    fallback_llm_base_url: str = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    fallback_llm_api_key: str = ""
    fallback_llm_model: str = "qwen-plus"

    embedding_api_key: str = ""
    embedding_base_url: str = "https://api.siliconflow.cn/v1"
    embedding_model: str = "BAAI/bge-m3"

    max_audit_rounds: int = 2
    llm_timeout_seconds: float = 60.0
    force_mock_llm: bool = False

    ssrf_allow_tun_fake_ip: bool = False
    cors_origins: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:8080",
        "http://127.0.0.1:8080",
    ]


settings = Settings()
