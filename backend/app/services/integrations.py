from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import IntegrationConfig
from app.security import decrypt_secret, encrypt_secret


DEFAULT_INTEGRATIONS = [
    {
        "provider_key": "llm",
        "display_name": "LLM Provider (OpenAI-compatible / Gemini)",
        "config_json": {"provider": "openai_compatible", "base_url": "", "model": ""},
        "status": "Adapter ready — using verified local tool engine until API key is configured",
    },
    {
        "provider_key": "razorpay",
        "display_name": "Razorpay Payments & Webhooks",
        "config_json": {"currency": "INR", "webhook_path": "/api/v1/webhooks/razorpay"},
        "status": "Adapter ready — server-side HMAC verification enabled; configure Key ID & Secret",
    },
    {
        "provider_key": "whatsapp",
        "display_name": "WhatsApp Business Cloud API",
        "config_json": {"phone_number_id": "", "webhook_path": "/api/v1/webhooks/whatsapp"},
        "status": "Adapter ready — messages logged to shared inbox; configure Cloud API token",
    },
    {
        "provider_key": "voice",
        "display_name": "Voice AI Telephony Provider",
        "config_json": {"provider": "custom_sip", "languages": ["en", "hi", "pa"]},
        "status": "Adapter ready — AI disclosure & transcript API active; configure SIP/voice keys",
    },
    {
        "provider_key": "smtp",
        "display_name": "Email Provider (SMTP)",
        "config_json": {"host": "", "port": 587, "from_email": ""},
        "status": "Adapter ready — configure SMTP host & credentials for live email delivery",
    },
    {
        "provider_key": "sms",
        "display_name": "SMS Gateway (DLT India)",
        "config_json": {"provider": "custom", "sender_id": ""},
        "status": "Adapter ready — configure DLT sender ID & API key for live SMS",
    },
]


def get_integration_secret_map(db: Session, provider_key: str) -> dict[str, str]:
    cfg = db.execute(select(IntegrationConfig).where(IntegrationConfig.provider_key == provider_key)).scalar_one_or_none()
    if cfg and cfg.secrets_encrypted:
        try:
            return json.loads(decrypt_secret(cfg.secrets_encrypted) or "{}")
        except Exception:
            return {}
    return {}


def update_integration_config(
    db: Session,
    provider_key: str,
    mode: str,
    is_enabled: bool,
    config_json: dict[str, Any],
    secrets_update: dict[str, str] | None = None,
) -> IntegrationConfig:
    cfg = db.execute(select(IntegrationConfig).where(IntegrationConfig.provider_key == provider_key)).scalar_one_or_none()
    if not cfg:
        raise ValueError(f"Unknown provider_key: {provider_key}")
    cfg.mode = mode
    cfg.is_enabled = is_enabled
    cfg.config_json = config_json
    if secrets_update:
        existing = get_integration_secret_map(db, provider_key)
        for k, v in secrets_update.items():
            if v:
                existing[k] = v
        cfg.secrets_encrypted = encrypt_secret(json.dumps(existing))
    cfg.last_checked_at = datetime.now(timezone.utc)
    has_secrets = bool(get_integration_secret_map(db, provider_key))
    if is_enabled and mode == "live" and not has_secrets:
        cfg.last_status_message = "Live mode selected, but API credentials are still missing"
    elif is_enabled and has_secrets:
        cfg.last_status_message = f"Configured in {mode} mode (credentials stored encrypted)"
    else:
        cfg.last_status_message = "Adapter ready — credentials not configured"
    db.flush()
    return cfg


def check_system_runtime_status() -> dict[str, Any]:
    redis_status = "not_configured"
    if settings.REDIS_URL:
        try:
            import redis  # type: ignore
            r = redis.from_url(settings.REDIS_URL, socket_connect_timeout=1)
            r.ping()
            redis_status = "connected"
        except Exception:
            redis_status = "configured_unreachable_fallback_in_memory"
    db_engine = "sqlite" if settings.is_sqlite else "postgresql"
    return {
        "database_engine": db_engine,
        "redis_status": redis_status,
        "currency": settings.DEFAULT_CURRENCY,
        "timezone": settings.DEFAULT_TIMEZONE,
        "app_env": settings.APP_ENV,
        "llm_env_configured": bool(settings.LLM_API_KEY and settings.LLM_MODEL),
        "razorpay_env_configured": bool(settings.RAZORPAY_KEY_ID and settings.RAZORPAY_KEY_SECRET),
        "whatsapp_env_configured": bool(settings.WHATSAPP_ACCESS_TOKEN and settings.WHATSAPP_PHONE_NUMBER_ID),
        "backup_dir_exists": os.path.isdir(settings.BACKUP_DIR),
    }
