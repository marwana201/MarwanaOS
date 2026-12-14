"""Backend configuration via environment variables (pydantic-settings)."""

from __future__ import annotations

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="MARWANA_",
        extra="ignore",
    )

    # --- database -----------------------------------------------------
    database_url: str = "sqlite:///./marwanaos_dev.db"

    # --- tokens ---------------------------------------------------------
    jwt_secret: str = "dev-only-insecure-secret-change-me"
    jwt_algorithm: str = "HS256"
    access_token_ttl_seconds: int = 900          # 15 minutes
    refresh_token_ttl_seconds: int = 2_592_000   # 30 days

    # --- registration policy -------------------------------------------
    registration_enabled: bool = False

    # --- development helpers --------------------------------------------
    dev_mode: bool = False
    dev_outbox_path: str = ""   # optional JSONL file for the dev email outbox
    cors_origins: str = ""

    # --- argon2id --------------------------------------------------------
    argon2_time_cost: int = 3
    argon2_memory_cost: int = 65536
    argon2_parallelism: int = 4

    # --- rate limiting ---------------------------------------------------
    rate_limit_login_per_minute: int = 5
    rate_limit_register_per_hour: int = 10
    rate_limit_refresh_per_minute: int = 30

    # --- Phase E: MarwanaOS Share ---------------------------------------
    # Local-development document storage root. Must live outside any
    # publicly served directory; keys are server-generated.
    share_storage_dir: str = "./data/share_storage"
    share_max_bytes: int = 25 * 1024 * 1024      # 25 MiB per document
    # WP-Connected-6: storage backend selection. "local" (default,
    # dev) or "supabase" (hosted object storage via REST API).
    share_storage_backend: str = "local"
    # Supabase project URL, e.g. https://<ref>.supabase.co — public,
    # not a secret. Server-side only.
    supabase_url: str = ""
    # Supabase service-role key — SERVER-SIDE SECRET ONLY. Never
    # ship to the desktop client.
    supabase_service_key: str = ""
    share_storage_bucket: str = "share-documents"
    # Postgres pool tuning for hosted deployments (ignored on sqlite).
    database_pool_size: int = 5
    database_max_overflow: int = 10
    # Seconds to wait for a new Postgres connection before failing the
    # request — bounds stalls when the pooler/DB is unreachable instead
    # of hanging on the OS TCP timeout.
    database_connect_timeout: int = 10
    # Public base URL used when handing share links to users, e.g.
    # "http://127.0.0.1:8000". The /s/<token> page is served by the API.
    share_public_base_url: str = "http://127.0.0.1:8000"
    # Rate limits for public (unauthenticated) share endpoints.
    rate_limit_share_view_per_minute: int = 60
    rate_limit_share_password_per_minute: int = 10
    # WP-SHARE-03: gedeelde secret tussen de website Pages-Function en
    # deze backend. Alleen requests met een kloppende
    # X-MarwanaOS-Proxy-Key mogen X-Forwarded-For/ip doorgeven aan
    # client_ip() — voorkomt rate-limit-vervaging via Cloudflare.
    # Leeg = trust XFF nooit (veiliger default).
    share_proxy_key: str = ""

    # --- Phase F: Invitations -------------------------------------------
    invitations_enabled: bool = True
    invitation_default_ttl_hours: int = 168      # 7 days
    invitation_max_ttl_hours: int = 720          # 30 days
    rate_limit_invite_create_per_day: int = 20   # per inviter account
    rate_limit_invite_token_per_minute: int = 10  # public token guessing
    # Public base URL for invitation links (/i/<token> page).
    invitation_public_base_url: str = "http://127.0.0.1:8000"

    # --- Phase G: Chat ---------------------------------------------------
    chat_enabled: bool = True
    chat_max_message_chars: int = 4000
    chat_edit_window_minutes: int = 60        # own-message edit window
    chat_group_max_members: int = 50
    rate_limit_chat_message_per_minute: int = 60   # per sender+conv
    rate_limit_chat_typing_per_minute: int = 30

    # --- Phase H: Workspaces ---------------------------------------------
    workspaces_enabled: bool = True
    workspace_max_per_user: int = 25          # owned+member workspaces
    workspace_max_members: int = 200
    workspace_max_projects: int = 100
    rate_limit_workspace_create_per_day: int = 10

    def supabase_configured(self) -> bool:
        return bool(self.supabase_url and self.supabase_service_key
                    and self.share_storage_bucket)

    def production_warnings(self) -> list[str]:
        """Actionable config problems when running production-like."""
        out = []
        if self.is_production_like:
            if self.database_url.startswith("sqlite"):
                out.append("MARWANA_DATABASE_URL is still the SQLite "
                           "dev default — set a PostgreSQL URL.")
            if self.share_storage_backend == "supabase"                     and not self.supabase_configured():
                out.append("share_storage_backend=supabase but "
                           "supabase_url/service_key/bucket missing.")
            if not str(self.share_public_base_url).startswith("https"):
                out.append("share_public_base_url is not HTTPS — "
                           "share links will be insecure/unreachable.")
        return out

    @property
    def is_production_like(self) -> bool:
        """True when the insecure dev defaults must not be relied upon."""
        return (
            not self.dev_mode
            or self.jwt_secret == "dev-only-insecure-secret-change-me"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
