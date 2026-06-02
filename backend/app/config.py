from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/media_analyzer"
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"

    storage_path: str = "./storage"
    max_video_duration_sec: int = 1800
    max_file_size_bytes: int = 1_073_741_824
    max_concurrent_tasks: int = 3

    youtube_api_key: str | None = None
    instagram_cookies_file: str | None = None

    llm_api_base: str | None = None
    llm_api_key: str | None = None
    llm_model: str = "gpt-4o-mini"

    whisper_model: str = "base"
    # Унифицированный профиль под разное железо:
    # gpu (NVIDIA), apple (Mac), cpu (универсально).
    whisper_runtime: Literal["gpu", "apple", "cpu"] = "gpu"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "auto"


@lru_cache
def get_settings() -> Settings:
    return Settings()
