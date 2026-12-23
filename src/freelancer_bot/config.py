from dataclasses import dataclass
import os


def _bool(name, default=False):
    value = os.environ.get(name)
    if value is None or value == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _int(name, default=0):
    value = os.environ.get(name)
    try:
        return int(value) if value not in (None, "") else default
    except ValueError:
        return default


def _float(name, default=0.0):
    value = os.environ.get(name)
    try:
        return float(value) if value not in (None, "") else default
    except ValueError:
        return default


def _csv(name):
    return tuple(
        item.strip().lower()
        for item in (os.environ.get(name) or "").split(",")
        if item.strip()
    )


@dataclass(frozen=True)
class Settings:
    fln_oauth_token: str | None
    fln_url: str | None
    database_url: str | None
    dry_run: bool
    projects_limit: int
    poll_interval_seconds: int
    project_seen_ttl_seconds: int
    bid_proposal_variant: str
    openrouter_api_key: str
    openrouter_base_url: str
    openrouter_model: str
    openrouter_site_url: str
    openrouter_app_name: str
    bid_require_skill_match: bool
    bid_skip_preferred_only: bool
    bid_skip_qualification_required: bool
    bid_skip_nda: bool
    bid_min_bid_count: int
    bid_max_bid_count: int
    bid_max_age_hours: float
    bid_min_budget: float
    bid_max_budget: float
    bid_allowed_languages: tuple[str, ...]
    bid_allowed_countries: tuple[str, ...]
    bid_min_client_rating: float
    bid_min_client_reviews: int
    bid_require_payment_verified: bool
    bid_pricing_strategy: str
    bid_default_milestone: int
    bid_max_risk_score: float
    bid_history_db: str
    log_file: str
    log_level: str
    max_bids_per_cycle: int
    max_bids_per_day: int
    min_seconds_between_bids: int
    max_daily_bid_value: float
    api_max_retries: int
    api_backoff_base_seconds: float
    api_timeout_seconds: int
    openrouter_timeout_seconds: int
    openrouter_max_retries: int
    openrouter_daily_cost_limit: float
    log_json: bool
    blocked_keywords: tuple[str, ...]
    profile_pdf_path: str
    message_poll_interval_seconds: int
    message_state_file: str
    auto_reply_enabled: bool
    whatsapp_provider: str
    whatsapp_to: str
    whatsapp_access_token: str
    whatsapp_phone_number_id: str
    whatsapp_template_name: str
    whatsapp_template_language: str
    twilio_account_sid: str
    twilio_auth_token: str
    twilio_from: str

    @classmethod
    def from_env(cls):
        return cls(
            fln_oauth_token=os.environ.get("FLN_OAUTH_TOKEN") or None,
            fln_url=os.environ.get("FLN_URL") or None,
            database_url=os.environ.get("DATABASE_URL") or None,
            dry_run=_bool("DRY_RUN", False),
            projects_limit=_int("PROJECTS_LIMIT", 100),
            poll_interval_seconds=_int("POLL_INTERVAL_SECONDS", 180),
            project_seen_ttl_seconds=_int("PROJECT_SEEN_TTL_SECONDS", 3600),
            bid_proposal_variant=os.environ.get("BID_PROPOSAL_VARIANT") or "",
            openrouter_api_key=os.environ.get("OPENROUTER_API_KEY") or "",
            openrouter_base_url=(
                os.environ.get("OPENROUTER_BASE_URL")
                or "https://openrouter.ai/api/v1"
            ),
            openrouter_model=(
                os.environ.get("OPENROUTER_MODEL")
                or "deepseek/deepseek-v4.1-flash"
            ),
            openrouter_site_url=os.environ.get("OPENROUTER_SITE_URL") or "",
            openrouter_app_name=(
                os.environ.get("OPENROUTER_APP_NAME") or "Freelancer-Bot"
            ),
            bid_require_skill_match=_bool("BID_REQUIRE_SKILL_MATCH", True),
            bid_skip_preferred_only=_bool("BID_SKIP_PREFERRED_ONLY", True),
            bid_skip_qualification_required=_bool(
                "BID_SKIP_QUALIFICATION_REQUIRED", True
            ),
            bid_skip_nda=_bool("BID_SKIP_NDA", False),
            bid_min_bid_count=_int("BID_MIN_BID_COUNT", 0),
            bid_max_bid_count=_int("BID_MAX_BID_COUNT", 0),
            bid_max_age_hours=_float("BID_MAX_AGE_HOURS", 0.0),
            bid_min_budget=_float("BID_MIN_BUDGET", 0.0),
            bid_max_budget=_float("BID_MAX_BUDGET", 0.0),
            bid_allowed_languages=_csv("BID_ALLOWED_LANGUAGES"),
            bid_allowed_countries=_csv("BID_ALLOWED_COUNTRIES"),
            bid_min_client_rating=_float("BID_MIN_CLIENT_RATING", 0.0),
            bid_min_client_reviews=_int("BID_MIN_CLIENT_REVIEWS", 0),
            bid_require_payment_verified=_bool(
                "BID_REQUIRE_PAYMENT_VERIFIED", False
            ),
            bid_pricing_strategy=(
                os.environ.get("BID_PRICING_STRATEGY") or "competitive"
            ).strip().lower(),
            bid_default_milestone=_int("BID_DEFAULT_MILESTONE", 100),
            bid_max_risk_score=_float("BID_MAX_RISK_SCORE", 60.0),
            bid_history_db=os.environ.get("BID_HISTORY_DB") or "bid_history.db",
            log_file=os.environ.get("LOG_FILE") or "my_app.log",
            log_level=os.environ.get("LOG_LEVEL") or "INFO",
            max_bids_per_cycle=_int("MAX_BIDS_PER_CYCLE", 1),
            max_bids_per_day=_int("MAX_BIDS_PER_DAY", 5),
            min_seconds_between_bids=_int("MIN_SECONDS_BETWEEN_BIDS", 30),
            max_daily_bid_value=_float("MAX_DAILY_BID_VALUE", 2000.0),
            api_max_retries=_int("API_MAX_RETRIES", 3),
            api_backoff_base_seconds=_float("API_BACKOFF_BASE_SECONDS", 1.0),
            api_timeout_seconds=_int("API_TIMEOUT_SECONDS", 30),
            openrouter_timeout_seconds=_int("OPENROUTER_TIMEOUT_SECONDS", 60),
            openrouter_max_retries=_int("OPENROUTER_MAX_RETRIES", 2),
            openrouter_daily_cost_limit=_float("OPENROUTER_DAILY_COST_LIMIT", 0.0),
            log_json=_bool("LOG_JSON", False),
            blocked_keywords=_csv("BID_BLOCKED_KEYWORDS"),
            profile_pdf_path=(
                os.environ.get("PROFILE_PDF_PATH")
                or os.path.expanduser("~/Downloads/Profile.pdf")
            ),
            message_poll_interval_seconds=_int("MESSAGE_POLL_INTERVAL_SECONDS", 30),
            message_state_file=os.environ.get("MESSAGE_STATE_FILE") or "message_state.json",
            auto_reply_enabled=_bool("AUTO_REPLY_ENABLED", True),
            whatsapp_provider=(os.environ.get("WHATSAPP_PROVIDER") or "").strip().lower(),
            whatsapp_to=os.environ.get("WHATSAPP_TO") or "",
            whatsapp_access_token=os.environ.get("WHATSAPP_ACCESS_TOKEN") or "",
            whatsapp_phone_number_id=os.environ.get("WHATSAPP_PHONE_NUMBER_ID") or "",
            whatsapp_template_name=os.environ.get("WHATSAPP_TEMPLATE_NAME") or "",
            whatsapp_template_language=os.environ.get("WHATSAPP_TEMPLATE_LANGUAGE") or "en_US",
            twilio_account_sid=os.environ.get("TWILIO_ACCOUNT_SID") or "",
            twilio_auth_token=os.environ.get("TWILIO_AUTH_TOKEN") or "",
            twilio_from=os.environ.get("TWILIO_FROM") or "",
        )


NDA_ENV_FIELDS = {
    "fullname": "FREELANCER_FULL_NAME",
    "address": "FREELANCER_ADDRESS",
    "city": "FREELANCER_CITY",
    "state": "FREELANCER_STATE",
    "phone": "FREELANCER_PHONE",
    "country": "FREELANCER_COUNTRY",
}


def load_nda_identity():
    identity = {}
    missing = []
    for field, env_name in NDA_ENV_FIELDS.items():
        value = os.environ.get(env_name)
        if not value:
            missing.append(env_name)
            identity[field] = ""
        else:
            identity[field] = value
    return identity, missing
