"""Application settings (environment variables / .env)."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]  # project root


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=(ROOT / ".env", ROOT / "backend" / ".env"), env_file_encoding="utf-8", extra="ignore")

    app_name: str = "AI Resume Analyzer & ATS Optimizer"
    app_env: str = Field("development", description="development | test | production")
    secret_key: str = "change-me-in-production-please-use-32+chars"
    access_token_expire_minutes: int = 60 * 24
    jwt_algorithm: str = "HS256"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # PostgreSQL (Supabase) in production: postgresql+psycopg://...  SQLite fallback for tests / zero-setup demo
    database_url: str = f"sqlite:///{(ROOT / 'database' / 'app.db').as_posix()}"

    # Authentication: "supabase" (Supabase Auth: email verification, password reset e-mails) or "local" (bcrypt + JWT)
    auth_provider: str = "auto"  # auto = supabase when SUPABASE_URL + SUPABASE_ANON_KEY are set
    supabase_url: str | None = None
    supabase_anon_key: str | None = None          # public "anon"/publishable key (safe in the browser)
    supabase_jwt_secret: str | None = None        # only for projects still on the legacy HS256 JWT secret
    supabase_service_role_key: str | None = None  # optional: lets account deletion also remove the Supabase auth user
    supabase_jwt_audience: str = "authenticated"
    models_dir: Path = ROOT / "models"
    upload_dir: Path = ROOT / "uploads"
    max_upload_mb: int = 5
    load_sbert: bool = True
    threadpool_size: int = 40  # worker threads for sync endpoints; keep small (e.g. 4) on 512 MB hosts
    plans_config: Path = ROOT / "backend" / "app" / "core" / "plans.json"

    # Generative AI (configurable provider): anthropic | gemini | openai | rule_based
    llm_provider: str = "anthropic"
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-opus-5-5"
    anthropic_effort: str = "medium"
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.8-flash"
    # tried in order when the main model is overloaded (503), rate-limited or timing out
    gemini_fallback_models: str = "gemini-3.7-flash,gemini-3.5-flash-lite,gemini-3.1-flash-lite"
    gemini_patience_seconds: float = 30.0  # wait this long on a model before trying the next (the last one gets the full timeout)
    gemini_thinking_level: str | None = "low"  # minimal | low | medium | high; empty = model default
    openai_api_key: str | None = None
    openai_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 60.0

    # Payments: razorpay (real) | dev (simulated checkout, development only)
    payment_provider: str = "razorpay"
    razorpay_key_id: str | None = None
    razorpay_key_secret: str | None = None
    razorpay_webhook_secret: str | None = None
    currency: str = "INR"
    pro_monthly_price: int = 29900   # minor units (paise): Rs 299.00
    pro_yearly_price: int = 249900   # Rs 2,499.00
    pro_monthly_days: int = 30
    pro_yearly_days: int = 365
    dev_payment_secret: str = "dev-only-signing-secret"
    admin_emails: str = ""

    @field_validator("app_env")
    @classmethod
    def _env(cls, v: str) -> str:
        v = v.lower()
        if v not in {"development", "test", "production"}:
            raise ValueError("APP_ENV must be development, test or production")
        return v

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def admin_list(self) -> set[str]:
        return {e.strip().lower() for e in self.admin_emails.split(",") if e.strip()}

    @property
    def effective_auth_provider(self) -> str:
        if self.auth_provider in ("supabase", "local"):
            return self.auth_provider
        return "supabase" if (self.supabase_url and self.supabase_anon_key) else "local"

    @property
    def razorpay_enabled(self) -> bool:
        return bool(self.razorpay_key_id and self.razorpay_key_secret)

    @property
    def effective_payment_provider(self) -> str:
        """Real Razorpay when keys exist; the simulated gateway only outside production."""
        if self.payment_provider == "razorpay" and self.razorpay_enabled:
            return "razorpay"
        if not self.is_production:
            return "dev"
        return "unconfigured"

    def validate_for_production(self) -> list[str]:
        problems = []
        if self.is_production:
            if self.secret_key.startswith("change-me") or len(self.secret_key) < 32:
                problems.append("SECRET_KEY must be a random string of 32+ characters")
            if not self.razorpay_enabled:
                problems.append("RAZORPAY_KEY_ID / RAZORPAY_KEY_SECRET are required in production")
            if not self.razorpay_webhook_secret:
                problems.append("RAZORPAY_WEBHOOK_SECRET is required in production")
        return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
