from functools import lru_cache
from typing import List

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # Application
    app_name: str = "MeetMind AI"
    app_env: str = "development"
    debug: bool = True
    frontend_url: str = "http://localhost:5173"
    backend_url: str = "http://localhost:8000"
    default_timezone: str = "Asia/Kolkata"

    # Security
    jwt_secret_key: str = "dev-only-insecure-secret-change-me-in-env"
    jwt_algorithm: str = "HS256"
    jwt_access_token_expire_minutes: int = 1440
    token_encryption_key: str = ""

    # MongoDB
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "meetmind_ai"

    # Google Gemini AI
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"

    # Google OAuth 2.0
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/auth/google/callback"

    # Google Cloud Pub/Sub
    google_cloud_project_id: str = ""
    gmail_pubsub_topic: str = ""
    pubsub_verification_token: str = ""

    # Background sync & automation
    backup_sync_interval_minutes: int = 15
    watch_renewal_hours_before_expiry: int = 24
    enable_background_worker: bool = False

    @property
    def cors_origins(self) -> List[str]:
        origins = {
            self.frontend_url.rstrip("/"),
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:3000",
        }
        return list(origins)

    @property
    def is_gemini_configured(self) -> bool:
        key = (self.gemini_api_key or "").strip()
        return bool(key and not key.startswith("your-"))

    @property
    def is_google_oauth_configured(self) -> bool:
        cid = (self.google_client_id or "").strip()
        sec = (self.google_client_secret or "").strip()
        return bool(
            cid
            and sec
            and not cid.startswith("your-")
            and not sec.startswith("your-")
        )

    @property
    def is_pubsub_configured(self) -> bool:
        topic = (self.gmail_pubsub_topic or "").strip()
        return bool(topic and "your-gcp-project-id" not in topic)

    @property
    def is_encryption_key_configured(self) -> bool:
        key = (self.token_encryption_key or "").strip()
        return bool(key and not key.startswith("replace-with-"))

    @property
    def google_scopes(self) -> List[str]:
        return [
            "openid",
            "https://www.googleapis.com/auth/userinfo.email",
            "https://www.googleapis.com/auth/userinfo.profile",
            "https://www.googleapis.com/auth/gmail.readonly",
            "https://www.googleapis.com/auth/calendar.events",
            "https://www.googleapis.com/auth/calendar.readonly",
        ]


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
