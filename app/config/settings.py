"""Application configuration using Pydantic Settings."""
from functools import lru_cache
from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""
    
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore"
    )
    
    # App
    APP_NAME: str = "Apex Quiz API"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    ENVIRONMENT: str = "development"
    
    # Server
    HOST: str = "0.0.0.0"
    PORT: int = 8000
    
    # Security
    SECRET_KEY: str = "your-secret-key-change-in-production"
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7
    JWT_ISSUER: str = "apex-quiz"
    JWT_AUDIENCE: str = "apex-quiz-api"

    # Firebase Admin token verification (ID tokens from the web client)
    FIREBASE_PROJECT_ID: str = ""

    # Database
    DATABASE_URL: str = "sqlite+aiosqlite:///./apex_quiz.db"
    
    # Subscription Tiers
    FREE_QUESTION_MAX: int = 10
    FREE_QUESTION_MIN: int = 5
    PREMIUM_QUESTION_MAX: int = 50
    PREMIUM_QUESTION_MIN: int = 10
    
    # PDF Processing
    PDF_MAX_MB: int = 20
    PDF_MAX_PAGES: int = 50
    PDF_MAX_EXTRACTED_CHARS: int = 300_000
    PDF_PROCESS_TIMEOUT_SECONDS: float = 50.0
    STRUCTURE_QUALITY_THRESHOLD: float = 0.6
    
    # Gemini AI
    GEMINI_API_KEY: str = ""
    GEMINI_FLASH_MODEL: str = "gemini-3.6-flash"
    # Comma-separated failover chain, tried in order when the primary model
    # times out or returns a retryable status (429/503/etc.).
    GEMINI_FALLBACK_MODELS: str = "gemini-3.5-flash-lite,gemini-3.5-flash,gemini-3.1-flash-lite"
    # Per-model request timeout in seconds. Failover happens after this.
    GEMINI_REQUEST_TIMEOUT: float = 30.0
    # One extra pass over the model chain for transient 503/429 responses.
    GEMINI_MAX_ATTEMPTS: int = 2
    GEMINI_RETRY_DELAY: float = 1.5
    GEMINI_TEMPERATURE: float = 0.05
    GEMINI_MAX_OUTPUT_TOKENS: int = 2048

    # Study Aid Generation (NotebookLM-style grounded flashcards/quizzes)
    STUDY_AID_CHUNK_SIZE: int = 12000
    STUDY_AID_CHUNK_OVERLAP: int = 400
    STUDY_AID_MAX_CHUNKS: int = 8
    STUDY_AID_CONCURRENCY: int = 3
    STUDY_AID_MAX_OUTPUT_TOKENS: int = 8192
    STUDY_AID_GROUNDING_MIN_CHARS: int = 8
    
    # Paystack payments
    PAYSTACK_SECRET_KEY: str = ""
    PAYSTACK_PUBLIC_KEY: str = ""
    PAYSTACK_PLAN_CODE: str = ""
    PAYSTACK_CURRENCY: str = "NGN"
    # Amount in the currency's smallest unit (e.g. 255000 = ₦2,550.00).
    PAYSTACK_AMOUNT: int = 255000
    # Length of premium granted per one-time payment (Paystack plan interval).
    PAYSTACK_PLAN_INTERVAL: str = "monthly"
    PAYSTACK_CALLBACK_URL: str = "http://localhost:5175/payment/callback"

    # Redis Cache
    REDIS_URL: str = "redis://localhost:6379/0"
    CACHE_TTL_SECONDS: int = 3600
    
    # CORS
    CORS_ORIGINS: list[str] = [
        "http://localhost:3000",
        "http://localhost:5173",
        "http://localhost:5175",
        "http://127.0.0.1:3000",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5175",
    ]
    
    # Rate Limiting
    RATE_LIMIT_REQUESTS: int = 100
    RATE_LIMIT_WINDOW: int = 60
    RATE_LIMIT_AUTH_REQUESTS: int = 10
    RATE_LIMIT_AI_REQUESTS: int = 20
    TRUST_PROXY_HEADERS: bool = False

    # Arena (real-time competitive mode)
    ARENA_ENABLED: bool = False
    ARENA_MAX_PLAYERS_FREE: int = 25
    ARENA_MAX_PLAYERS_PREMIUM: int = 100
    ARENA_MAX_SPECTATORS: int = 200
    ARENA_MAX_ROOMS_FREE: int = 1
    ARENA_MAX_ROOMS_PREMIUM: int = 5
    ARENA_MAX_QUESTIONS_FREE: int = 20
    ARENA_MAX_QUESTIONS_PREMIUM: int = 50
    ARENA_AI_GENERATIONS_FREE_MONTHLY: int = 5
    ARENA_AI_GENERATIONS_PREMIUM_MONTHLY: int = 100
    ARENA_BASE_POINTS: int = 100
    ARENA_SPEED_BONUS_MAX: int = 50
    ARENA_ANSWER_GRACE_MS: int = 250
    ARENA_DEFAULT_QUESTION_TIMER_SECONDS: int = 20
    ARENA_MAX_QUESTION_TIMER_SECONDS: int = 120
    ARENA_DEFAULT_LATE_JOIN_CUTOFF_PCT: int = 50
    ARENA_GUEST_SESSION_TTL_HOURS: int = 24
    ARENA_WS_TICKET_TTL_SECONDS: int = 60
    ARENA_WS_HEARTBEAT_SECONDS: int = 20
    ARENA_WS_MAX_MESSAGE_BYTES: int = 16384
    ARENA_LEASE_TTL_SECONDS: int = 15
    ARENA_LEASE_HEARTBEAT_SECONDS: int = 5
    ARENA_EVENT_RETENTION_DAYS: int = 30
    ARENA_AUDIT_RETENTION_DAYS: int = 365
    ARENA_RESULTS_RETENTION_DAYS: int = 30
    ARENA_REACTION_RATE_PER_MINUTE: int = 10
    ARENA_PIN_LENGTH: int = 6

    # Event Arena
    ARENA_EVENT_MAX_PLAYERS_FREE: int = 100
    ARENA_EVENT_MAX_PLAYERS_PREMIUM: int = 500
    ARENA_EVENT_INVITE_CODE_LENGTH: int = 8
    ARENA_EVENT_MAX_QUESTIONS_FREE: int = 20
    ARENA_EVENT_MAX_QUESTIONS_PREMIUM: int = 50

    # Security headers
    ENABLE_SECURITY_HEADERS: bool = True
    HSTS_MAX_AGE: int = 31536000

    # Logging
    LOG_LEVEL: str = "INFO"
    
    @property
    def pdf_max_bytes(self) -> int:
        return self.PDF_MAX_MB * 1024 * 1024

    @model_validator(mode="after")
    def _validate_security_config(self) -> "Settings":
        """Reject unsafe defaults in production instead of silently shipping them."""
        if self.ENVIRONMENT.lower() in {"production", "prod"}:
            if (
                self.SECRET_KEY == "your-secret-key-change-in-production"
                or len(self.SECRET_KEY) < 32
            ):
                raise ValueError(
                    "SECRET_KEY must be a unique value of at least 32 characters in production"
                )
            if "*" in self.CORS_ORIGINS:
                raise ValueError("Wildcard CORS origins are not allowed in production")
            if self.ARENA_ENABLED and self.DATABASE_URL.startswith("sqlite"):
                raise ValueError(
                    "Arena requires PostgreSQL in production; set DATABASE_URL "
                    "to a PostgreSQL URL"
                )
        if self.ARENA_LEASE_HEARTBEAT_SECONDS >= self.ARENA_LEASE_TTL_SECONDS:
            raise ValueError(
                "ARENA_LEASE_HEARTBEAT_SECONDS must be less than "
                "ARENA_LEASE_TTL_SECONDS"
            )
        if (
            self.ARENA_DEFAULT_QUESTION_TIMER_SECONDS
            > self.ARENA_MAX_QUESTION_TIMER_SECONDS
        ):
            raise ValueError(
                "ARENA_DEFAULT_QUESTION_TIMER_SECONDS exceeds "
                "ARENA_MAX_QUESTION_TIMER_SECONDS"
            )
        return self


@lru_cache
def get_settings() -> Settings:
    """Cached settings instance."""
    return Settings()