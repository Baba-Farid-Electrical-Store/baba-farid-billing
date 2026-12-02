import os
import secrets
from functools import lru_cache

from pydantic import SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"  # set to "production" on the real deployment
    database_url: str = "sqlite+aiosqlite:///./data/app.db"

    # Auth
    jwt_secret: SecretStr = SecretStr("")
    access_token_minutes: int = 15
    refresh_token_days: int = 30
    login_max_failures: int = 5
    login_window_seconds: int = 900

    # Odoo (JSON-2 API)
    odoo_url: str = "http://localhost:8069"
    odoo_db: str = "baba-farid-electrical-store"
    odoo_api_key: SecretStr = SecretStr("")
    odoo_timeout: float = 20.0
    # Shared secret sent as the X-Tunnel-Secret header. The Caddy gate on the Odoo PC refuses every request without it.
    tunnel_secret: SecretStr = SecretStr("")

    # Serverless (Vercel): no disk, no background tasks, no memory between requests
    serverless: bool = bool(os.getenv("VERCEL"))
    cron_secret: SecretStr = SecretStr("")  # Vercel Cron sends this as a Bearer token to /internal/cleanup

    # Havells dealer portal
    havells_base_url: str = "https://customer.havells.com"
    havells_user: str = ""
    havells_pass: SecretStr = SecretStr("")

    # GSTIN details lookup (optional). A GST-search API subscription; {gstin} and {key} are substituted.
    # Default shape is Appyflow's verifyGST. Set GST_API_KEY_HEADER to send the key as a header instead.
    gst_api_url: str = "https://appyflow.in/api/verifyGST?gstNo={gstin}&key_secret={key}"
    gst_api_key: SecretStr = SecretStr("")
    gst_api_key_header: str = ""

    # Business rules
    # Prices in the API are always GST-inclusive. Odoo stores them before tax by default, so the API converts.
    # Set true only if your Odoo sale taxes are "included in price" (then Odoo already stores inclusive prices).
    odoo_prices_tax_included: bool = False
    allowed_gst_rates: str = "0,5,18,40"

    # HTTP
    cors_origins: str = ""  # comma separated, only needed if a web app on another origin calls this API
    allowed_hosts: str = "*"  # comma separated Host headers, e.g. "billing.example.com"
    trust_proxy_headers: bool = False  # true only behind Caddy / Cloudflare Tunnel / nginx
    docs_in_production: bool = False
    max_body_bytes: int = 1_000_000

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"

    @property
    def docs_enabled(self) -> bool:
        return (not self.is_production) or self.docs_in_production

    @property
    def gst_rates(self) -> set[float]:
        return {float(x) for x in self.allowed_gst_rates.split(",") if x.strip()}

    @property
    def cors_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def host_list(self) -> list[str]:
        return [h.strip() for h in self.allowed_hosts.split(",") if h.strip()] or ["*"]

    @model_validator(mode="after")
    def _check(self):
        if self.is_production:
            problems = []
            if len(self.jwt_secret.get_secret_value()) < 32:
                problems.append("JWT_SECRET must be at least 32 characters")
            if not self.odoo_api_key.get_secret_value():
                problems.append("ODOO_API_KEY is required")
            if self.serverless:
                if self.database_url.startswith("sqlite"):
                    problems.append("DATABASE_URL must be PostgreSQL on Vercel (it has no persistent disk)")
                if not self.odoo_url.startswith("https://"):
                    problems.append("ODOO_URL must be the https:// tunnel address")
                if len(self.tunnel_secret.get_secret_value()) < 32:
                    problems.append("TUNNEL_SECRET must be at least 32 characters (the same value as in the Caddyfile on the Odoo PC)")
                if len(self.cron_secret.get_secret_value()) < 16:
                    problems.append("CRON_SECRET must be at least 16 characters")
            if problems:
                raise ValueError("; ".join(problems))
        if self.serverless:
            self.trust_proxy_headers = True
        elif not self.jwt_secret.get_secret_value():
            # Development convenience: ephemeral secret, tokens die on restart.
            self.jwt_secret = SecretStr(secrets.token_urlsafe(48))
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
