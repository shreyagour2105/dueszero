"""Configuration management for DuesZero backend."""

from pathlib import Path
from typing import Literal, Optional
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    # Application
    APP_NAME: str = "DuesZero"
    APP_VERSION: str = "0.1.0"
    DEBUG: bool = False
    API_V1_STR: str = "/api/v1"

    # Security
    SECRET_KEY: str = "dev-only-change-me"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=720, ge=5, le=1440)
    APPROVAL_TTL_DAYS: int = Field(default=7, ge=1, le=30)

    # Supabase
    SUPABASE_URL: Optional[str] = None
    SUPABASE_ANON_KEY: Optional[str] = None
    SUPABASE_SERVICE_ROLE_KEY: Optional[str] = None
    SUPABASE_STORAGE_BUCKET: str = "documents"

    # LangGraph
    RECOVERY_MODEL_PROVIDER: Literal["deterministic", "gemini", "openai", "openai-compatible"] = "deterministic"
    RECOVERY_MODEL_BASE_URL: Optional[str] = None
    GEMINI_API_KEY: Optional[str] = None
    OPENAI_API_KEY: Optional[str] = None
    RECOVERY_MODEL_API_KEY: Optional[str] = None
    LANGGRAPH_MODEL: str = ""
    RECOVERY_MODEL_REQUIRED: bool = False
    RECOVERY_MODEL_TIMEOUT: int = Field(default=20, ge=1, le=60)
    LANGGRAPH_TEMPERATURE: float = 0.1
    LANGGRAPH_MAX_STEPS: int = Field(default=5, ge=1, le=10)

    # Olostep (partner integration)
    OLOSTEP_API_KEY: Optional[str] = None
    OLOSTEP_BASE_URL: str = "https://api.olostep.com"
    OLOSTEP_TIMEOUT: int = 30
    OLOSTEP_CREDIT_BUDGET: int = 1000

    # Crustdata (optional partner integration)
    CRUSTDATA_API_KEY: Optional[str] = None
    CRUSTDATA_BASE_URL: str = "https://api.crustdata.com"
    CRUSTDATA_API_VERSION: str = "2025-11-01"
    CRUSTDATA_TIMEOUT: int = 30

    # n8n (automation)
    N8N_BASE_URL: Optional[str] = None
    N8N_WEBHOOK_SECRET: Optional[str] = None

    # Email (Resend)
    RESEND_API_KEY: Optional[str] = None
    RESEND_FROM_EMAIL: str = "noreply@dueszero.in"

    # Persistence
    DATABASE_BACKEND: Literal["sqlite", "turso"] = "sqlite"
    DATABASE_PATH: str = "data/dueszero.db"
    TURSO_DATABASE_URL: Optional[str] = None
    TURSO_OPERATION_TIMEOUT: float = Field(default=8, ge=0.1, le=30)
    TURSO_AUTH_TOKEN: Optional[SecretStr] = None
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Policy defaults (INR)
    POLICY_MAX_AUTO_DISCOUNT_PCT: float = 5.0
    RECOVERY_INTERVAL_SECONDS: int = Field(default=300, ge=30)

    # Environment
    ENVIRONMENT: str = "development"

    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
