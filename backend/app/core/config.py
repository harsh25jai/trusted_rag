# backend/app/core/config.py

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # App
    app_name: str = "Trusted RAG Backend"
    environment: str = "local"
    debug: bool = True

    # Qdrant
    qdrant_url: str = "http://qdrant:6333"
    qdrant_collection: str = "documents"

    # LLM / Ollama (generation only in v2)
    llm_base_url: str = "http://ollama:11434"
    llm_model_name: str = "llama3.2:1b"

    # Embeddings (local sentence-transformers model)
    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"

    # RAG Pipeline parameters
    retrieval_top_k: int = 10
    factual_score_threshold: float = 0.8
    max_retries: int = 1

    # Timeouts (seconds)
    llm_timeout_seconds: int = 60
    qdrant_timeout_seconds: int = 5

    # Redis / Worker
    redis_host: str = "redis"
    redis_port: int = 6379
    ingestion_queue_name: str = "ingestion_jobs"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="",
        extra="ignore",
    )


settings = Settings()
