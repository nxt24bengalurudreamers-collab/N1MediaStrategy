"""Runtime settings, all read from environment variables (doc/architecture/06 and 12 section 13).

No secret has a default. Paths resolve against PROJECT_ROOT.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

PROJECT_ROOT = Path(os.environ.get("PROJECT_ROOT", Path(__file__).resolve().parents[4]))
PLATFORM_DIR = PROJECT_ROOT / "platform_svc"


def _env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    return value if value not in (None, "") else default


def _int(name: str, default: int) -> int:
    return int(_env(name, str(default)))


def _float(name: str, default: float) -> float:
    return float(_env(name, str(default)))


def _bool(name: str, default: bool) -> bool:
    return str(_env(name, str(default))).lower() in ("1", "true", "yes", "on")


def _path(value: str) -> Path:
    p = Path(value)
    return p if p.is_absolute() else PROJECT_ROOT / p


@dataclass(frozen=True)
class Settings:
    app_env: str = field(default_factory=lambda: _env("APP_ENV", "local"))
    database_url: str = field(default_factory=lambda: _env("DATABASE_URL", "sqlite:///localOnly/control.db"))
    object_store_base_uri: str = field(default_factory=lambda: _env("OBJECT_STORE_BASE_URI", "localOnly"))
    object_store_endpoint: str | None = field(default_factory=lambda: _env("OBJECT_STORE_ENDPOINT"))
    demo_data_root: str = field(default_factory=lambda: _env(
        "DEMO_DATA_ROOT",
        "doc/data/CH031_DV360_Synthetic_Datasets/CH031_DV360_Synthetic_Datasets"))
    campaign_folders_root: str = field(default_factory=lambda: _env(
        "CAMPAIGN_FOLDERS_ROOT", _env("DEMO_DATA_ROOT", "doc/data/CH031_DV360_Synthetic_Datasets/CH031_DV360_Synthetic_Datasets")))

    llm_provider: str = field(default_factory=lambda: _env("LLM_PROVIDER", "mock"))
    llm_fallback_provider: str = field(default_factory=lambda: _env("LLM_FALLBACK_PROVIDER", "none"))
    # The mock model name is a default only for the mock provider. A real provider with no model stays unset,
    # so the adapter reports LLM_NOT_CONFIGURED instead of sending a made-up model name.
    llm_model: str | None = field(default_factory=lambda: _env(
        "LLM_MODEL", "mock-deterministic" if _env("LLM_PROVIDER", "mock") == "mock" else None))
    llm_base_url: str | None = field(default_factory=lambda: _env("LLM_BASE_URL"))
    llm_api_key: str | None = field(default_factory=lambda: _env("LLM_API_KEY"))
    # OpenRouter key: read from the variable named OpenRouter_APIkey (decision D-051), not LLM_API_KEY.
    openrouter_api_key: str | None = field(default_factory=lambda: _env("OPENROUTER_API_KEY", _env("OpenRouter_APIkey")))
    openrouter_api_type: str | None = field(default_factory=lambda: _env("OPENROUTER_API_TYPE"))
    openrouter_endpoint: str | None = field(default_factory=lambda: _env("OPENROUTER_ENDPOINT"))
    openrouter_model: str | None = field(default_factory=lambda: _env("OPENROUTER_MODEL"))
    openrouter_json_mode: bool = field(default_factory=lambda: _bool("OPENROUTER_JSON_MODE", True))
    openrouter_site_url: str | None = field(default_factory=lambda: _env("OPENROUTER_SITE_URL"))
    openrouter_app_title: str | None = field(default_factory=lambda: _env("OPENROUTER_APP_TITLE"))
    llm_api_version: str | None = field(default_factory=lambda: _env("LLM_API_VERSION"))
    llm_service_line: str | None = field(default_factory=lambda: _env("LLM_SERVICE_LINE"))
    llm_brand: str | None = field(default_factory=lambda: _env("LLM_BRAND"))
    llm_project: str | None = field(default_factory=lambda: _env("LLM_PROJECT"))
    llm_timeout_seconds: float = field(default_factory=lambda: _float("LLM_TIMEOUT_SECONDS", 60))
    llm_max_retries: int = field(default_factory=lambda: _int("LLM_MAX_RETRIES", 2))
    llm_max_output_tokens: int = field(default_factory=lambda: _int("LLM_MAX_OUTPUT_TOKENS", 8000))
    aws_region: str | None = field(default_factory=lambda: _env("AWS_REGION"))
    gcp_project_id: str | None = field(default_factory=lambda: _env("GCP_PROJECT_ID"))
    gcp_location: str | None = field(default_factory=lambda: _env("GCP_LOCATION", "us-central1"))
    gcp_service_account_file: str | None = field(default_factory=lambda: _env("GCP_SERVICE_ACCOUNT_FILE"))

    auth_mode: str = field(default_factory=lambda: _env("AUTH_MODE", "stub"))
    auth_pbkdf2_iterations: int = field(default_factory=lambda: _int("AUTH_PBKDF2_ITERATIONS", 310000))
    session_ttl_hours: int = field(default_factory=lambda: _int("SESSION_TTL_HOURS", 8))
    login_max_failures: int = field(default_factory=lambda: _int("LOGIN_MAX_FAILURES", 5))
    max_upload_mb: int = field(default_factory=lambda: _int("MAX_UPLOAD_MB", 25))

    default_window_days: int = field(default_factory=lambda: _int("DEFAULT_WINDOW_DAYS", 15))
    default_horizon_days: int = field(default_factory=lambda: _int("DEFAULT_HORIZON_DAYS", 15))
    max_step_size_pct: float = field(default_factory=lambda: _float("MAX_STEP_SIZE_PCT", 20))
    pacing_band_low_pct: float = field(default_factory=lambda: _float("PACING_BAND_LOW_PCT", 90))
    pacing_band_high_pct: float = field(default_factory=lambda: _float("PACING_BAND_HIGH_PCT", 110))
    kpi_good_index: float = field(default_factory=lambda: _float("KPI_GOOD_INDEX", 0.95))
    tracking_break_min_clicks: int = field(default_factory=lambda: _int("TRACKING_BREAK_MIN_CLICKS", 100))
    pii_scan_on_upload: bool = field(default_factory=lambda: _bool("PII_SCAN_ON_UPLOAD", True))

    seed_users_file: str = field(default_factory=lambda: _env("SEED_USERS_FILE", "platform_svc/config/seed_users.json"))
    environments_file: str = field(default_factory=lambda: _env("ENVIRONMENTS_FILE", "platform_svc/config/environments.json"))
    use_cases_file: str = field(default_factory=lambda: _env("USE_CASES_FILE", "platform_svc/config/demo_use_cases.json"))
    channel_mix_priors_file: str = field(default_factory=lambda: _env(
        "CHANNEL_MIX_PRIORS_FILE", "strategy_svc/config/channel_mix_priors.json"))

    @property
    def campaign_root(self) -> Path:
        return _path(self.campaign_folders_root)

    @property
    def store_is_s3(self) -> bool:
        return self.object_store_base_uri.startswith("s3://")

    @property
    def local_store_root(self) -> Path:
        return _path(self.object_store_base_uri)

    def resolve(self, relative: str) -> Path:
        return _path(relative)


_settings: Settings | None = None


def get_settings() -> Settings:
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings


def reset_settings() -> None:
    """Used by tests after they change environment variables."""
    global _settings
    _settings = None
