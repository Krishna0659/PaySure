from pydantic_settings import BaseSettings
from pydantic import Field, model_validator
from urllib.parse import urlsplit
from pathlib import Path
from typing import List, Literal


class Settings(BaseSettings):
    # ─── App ────────────────────────────────────────────────
    APP_NAME: str = "PaySure"
    APP_ENV: str = "development"
    DEBUG: bool = False
    OPENAPI_ENABLED: bool = False
    ALLOWED_HOSTS: str = "localhost,127.0.0.1,testserver"
    TRUSTED_PROXY_IPS: str = "127.0.0.1"
    SHARED_RATE_LIMITS: bool = True
    HTTP_IP_LIMIT: int = Field(default=180, ge=1, le=10000)
    HTTP_IDENTITY_LIMIT: int = Field(default=120, ge=1, le=10000)
    OPERATIONS_GATE_REQUIRED: bool = False
    CONTRACT_POLICY_APPROVED: bool = False
    CONTRACT_POLICY_APPROVAL_REF: str = ""
    SECRET_KEY: str

    # ─── JWT ────────────────────────────────────────────────
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60

    # ─── Database ───────────────────────────────────────────
    DATABASE_URL: str

    # ─── Clerk ──────────────────────────────────────────────
    # Only Clerk v2 browser session tokens are accepted. Trust is deployment-owned.
    CLERK_TOKEN_TYPE: Literal["session_v2"] = "session_v2"
    CLERK_ISSUER: str = ""
    CLERK_JWKS_URL: str = ""
    CLERK_AUTHORIZED_PARTIES: str = ""
    CLERK_AUDIENCE: str = ""  # Set only if the session token has this audience.
    CLERK_JWKS_TTL_SECONDS: int = Field(default=300, ge=30, le=600)
    CLERK_JWKS_REFRESH_SECONDS: int = Field(default=30, ge=5, le=60)
    ADMIN_MAX_FACTOR_AGE_MINUTES: int = Field(default=10, ge=1, le=15)
    ADMIN_BOOTSTRAP_ENABLED: bool = False
    CLERK_SECRET_KEY: str = ""
    CLERK_PUBLISHABLE_KEY: str = ""

    # ─── Razorpay ───────────────────────────────────────────
    # Off in every environment, including development, until explicitly approved.
    LIVE_MONEY_ENABLED: bool = False
    REUSABLE_BALANCES_APPROVED: bool = False
    ROUTE_SETTLEMENT_APPROVED: bool = False
    ROUTE_APPROVAL_REF: str = ""
    BENEFICIARY_HOLD_HOURS: int = Field(default=48, ge=0, le=168)
    MAX_TRANSFER_PAISE: int = Field(default=10000000, ge=1, le=100000000)
    DAILY_TRANSFER_PAISE: int = Field(default=10000000, ge=1, le=100000000)
    CHARGEBACK_LOSS_POLICY_APPROVED: bool = False
    PRIVACY_RETENTION_APPROVED: bool = False
    PRIVACY_RETENTION_APPROVAL_REF: str = ""
    PROFILE_RETENTION_DAYS: int | None = Field(default=None, ge=0)
    TAX_POLICY_APPROVED: bool = False
    TAX_POLICY_APPROVAL_REF: str = ""
    PAYMENT_OPERATING_MODEL_APPROVED: bool = False
    PAYMENT_OPERATING_MODEL_APPROVAL_REF: str = ""
    RAZORPAY_KEY_ID: str = ""
    RAZORPAY_KEY_SECRET: str = ""
    RAZORPAY_WEBHOOK_SECRET: str = ""

    DISPUTE_EVIDENCE_HOURS: int = Field(default=48, ge=0, le=168)
    DISPUTE_DECISION_DAYS: int = Field(default=7, ge=1, le=30)
    REVISION_LIMIT: int = Field(default=3, ge=1, le=10)
    ABANDONMENT_NOTICE_DAYS: int = Field(default=7, ge=1, le=30)

    # ─── Email ──────────────────────────────────────────────
    EMAIL_PROVIDER: str = ""  # sendgrid; absent configuration holds the outbox visibly
    EMAIL_FROM: str = ""  # e.g. "noreply@paysure.app"
    SENDGRID_API_KEY: str = ""
    SENDGRID_WEBHOOK_PUBLIC_KEY: str = ""
    FRONTEND_URL: str = "http://localhost:5173"  # for email deep links

    # ─── CORS ───────────────────────────────────────────────
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://localhost:3000"

    @model_validator(mode="after")
    def production_contract(self):
        if self.APP_ENV != "production":
            return self
        if (
            self.DEBUG
            or not self.SHARED_RATE_LIMITS
            or not self.OPERATIONS_GATE_REQUIRED
        ):
            raise ValueError(
                "Production requires debug off, shared quotas and the persisted money gate"
            )
        if len(self.SECRET_KEY) < 32 or self.SECRET_KEY.startswith(
            ("test", "your", "change")
        ):
            raise ValueError("Production requires a managed random secret")
        origins = self.allowed_origins_list
        if not origins or any(
            urlsplit(o).scheme != "https"
            or not urlsplit(o).hostname
            or urlsplit(o).path
            or urlsplit(o).query
            or urlsplit(o).fragment
            or urlsplit(o).username
            or "*" in o
            for o in origins
        ):
            raise ValueError("Exact HTTPS origins required")
        if self.FRONTEND_URL not in origins:
            raise ValueError("Frontend must match a configured origin")
        if (
            not self.ALLOWED_HOSTS
            or any(c in self.ALLOWED_HOSTS for c in ("*", "/", ":"))
            or "testserver" in self.ALLOWED_HOSTS
        ):
            raise ValueError("Exact production hostnames required")
        if not self.TRUSTED_PROXY_IPS or "*" in self.TRUSTED_PROXY_IPS:
            raise ValueError("Proxy trust must be an explicit IP/CIDR allowlist")
        if (
            not self.CLERK_ISSUER.startswith("https://")
            or self.CLERK_JWKS_URL != self.CLERK_ISSUER + "/.well-known/jwks.json"
            or set(self.CLERK_AUTHORIZED_PARTIES.split(",")) != set(origins)
        ):
            raise ValueError(
                "Configured Clerk issuer, fixed JWKS and exact authorized parties required"
            )
        if (
            self.EMAIL_PROVIDER != "sendgrid"
            or not self.SENDGRID_API_KEY
            or not self.EMAIL_FROM
        ):
            raise ValueError("Production notification provider required")
        if not self.DATABASE_URL.startswith(
            ("postgresql://", "postgresql+psycopg2://")
        ):
            raise ValueError("PostgreSQL required")
        if self.RAZORPAY_KEY_ID and not self.RAZORPAY_KEY_ID.startswith("rzp_live_"):
            raise ValueError("Production cannot share test payment resources")
        if self.LIVE_MONEY_ENABLED and not all(
            (
                self.PAYMENT_OPERATING_MODEL_APPROVED,
                self.PAYMENT_OPERATING_MODEL_APPROVAL_REF,
                self.ROUTE_SETTLEMENT_APPROVED,
                self.ROUTE_APPROVAL_REF,
                self.PRIVACY_RETENTION_APPROVED,
                self.PRIVACY_RETENTION_APPROVAL_REF,
                self.PROFILE_RETENTION_DAYS is not None,
                self.TAX_POLICY_APPROVED,
                self.TAX_POLICY_APPROVAL_REF,
                self.CONTRACT_POLICY_APPROVED,
                self.CONTRACT_POLICY_APPROVAL_REF,
                self.RAZORPAY_KEY_SECRET,
                self.RAZORPAY_WEBHOOK_SECRET,
                self.RAZORPAY_KEY_ID.startswith("rzp_live_"),
            )
        ):
            raise ValueError(
                "Money remains disabled until partner, contract, privacy and tax approvals are recorded"
            )
        return self

    @property
    def allowed_origins_list(self) -> List[str]:
        # Splits the comma-separated ALLOWED_ORIGINS string into a Python list
        return [origin.strip() for origin in self.ALLOWED_ORIGINS.split(",")]

    model_config = {
        "env_file": ".env",
        "secrets_dir": "/run/secrets" if Path("/run/secrets").is_dir() else None,
        "env_file_encoding": "utf-8",
        "case_sensitive": True,
        "extra": "ignore",  # Ignores any extra vars in .env that aren't defined here
    }


# Single shared instance — import this everywhere in the app
settings = Settings()
