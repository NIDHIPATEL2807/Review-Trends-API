"""Application settings, loaded from environment / .env."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Database
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/canvasott"

    # Celery / Redis
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    # LLM provider: "groq" or "gemini"
    llm_provider: str = "groq"

    # Groq
    groq_api_key: str | None = None
    groq_classifier_model: str = "openai/gpt-oss-120b"
    groq_router_model: str = "openai/gpt-oss-120b"

    # Gemini
    gemini_api_key: str | None = None
    gemini_reply_model: str = "gemini-3.6-flash"
    gemini_judge_model: str = "gemini-3.6-flash"

    # Pagination
    page_size: int = 15

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )


settings = Settings()
