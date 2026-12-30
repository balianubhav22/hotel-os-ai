from __future__ import annotations

import secrets
from functools import lru_cache
from pathlib import Path
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "HOTEL OS AI"
    APP_ENV: str = "development"
    DEBUG: bool = False
    API_V1_STR: str = "/api/v1"

    DATABASE_URL: str = f"sqlite:///{(BACKEND_DIR / 'hotel_os.db').as_posix()}"
    REDIS_URL: str = ""

    SECRET_KEY: str = ""
    ENCRYPTION_KEY: str = ""
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 720
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    FRONTEND_URL: str = "http://localhost:3000"
    BACKEND_URL: str = "http://localhost:8000"

    DEFAULT_CURRENCY: str = "INR"
    DEFAULT_TIMEZONE: str = "Asia/Kolkata"
    DEFAULT_LANGUAGE: str = "en"

    BOOKING_HOLD_MINUTES: int = 30
    RATE_LIMIT_PER_MINUTE: int = 240

    # External integration credentials (never hardcoded)
    LLM_PROVIDER: str = "none"
    LLM_API_KEY: str = ""
    LLM_MODEL: str = ""
    LLM_BASE_URL: str = ""

    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = ""

    WHATSAPP_ACCESS_TOKEN: str = ""
    WHATSAPP_PHONE_NUMBER_ID: str = ""
    WHATSAPP_VERIFY_TOKEN: str = ""
    WHATSAPP_APP_SECRET: str = ""

    VOICE_PROVIDER: str = "none"
    VOICE_API_KEY: str = ""
    VOICE_WEBHOOK_SECRET: str = ""

    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USERNAME: str = ""
    SMTP_PASSWORD: str = ""
    SMTP_FROM_EMAIL: str = ""

    SMS_PROVIDER: str = "none"
    SMS_API_KEY: str = ""
    SMS_SENDER_ID: str = ""

    UPLOAD_DIR: str = str(BACKEND_DIR / "uploads")
    BACKUP_DIR: str = str(BACKEND_DIR / "backups")

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.CORS_ORIGINS.split(",") if o.strip()]

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.startswith("sqlite")

    @property
    def effective_secret_key(self) -> str:
        if self.SECRET_KEY:
            return self.SECRET_KEY
        # Persist a generated local secret file so sessions survive restarts in dev
        secret_file = BACKEND_DIR / ".local_secret_key"
        if secret_file.exists():
            return secret_file.read_text(encoding="utf-8").strip()
        generated = secrets.token_hex(32)
        secret_file.write_text(generated, encoding="utf-8")
        return generated


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
