from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    app_name: str = "YouTube Shorts AI Agent V2"
    spawning_mode: str = "dynamic"
    organization_mode: str = "hierarchical"
    publishing_mode: str = "private"
    interface_mode: str = "both"
    llm_provider: str = "groq"
    llm_model: str = "openai/gpt-oss-120b"
    agent_workspace: str = "workspace"
    app_env: str = "development"
    api_host: str = "127.0.0.1"
    api_port: int = 8000
    timezone: str = "Asia/Kolkata"

    mysql_host: str = "127.0.0.1"
    mysql_port: int = 3306
    mysql_user: str = "root"
    mysql_password: str = ""
    mysql_database: str = "yt_shorts_agent"

    redis_url: str = "redis://127.0.0.1:6379/0"
    celery_result_backend: str = "redis://127.0.0.1:6379/1"

    google_api_key: str = ""
    groq_api_key: str = ""
    anthropic_api_key: str = ""
    tts_voice: str = "en-US-AriaNeural"

    youtube_api_key: str = ""
    youtube_client_secrets_file: str = "credentials/youtube_client_secret.json"
    youtube_token_file: str = "credentials/youtube_token.json"
    youtube_privacy_status: str = "private"
    youtube_category_id: str = "22"

    # Shared video engine (used by both V1 and V2). Scene art comes from Cloudflare Workers AI (FLUX);
    # without credentials, or with IMAGE_PROVIDER=none, scenes fall back to plain text cards.
    image_provider: str = "cloudflare"  # cloudflare | none
    cloudflare_account_id: str = ""
    cloudflare_api_token: str = ""
    image_model: str = "@cf/black-forest-labs/flux-1-schnell"
    image_steps: int = 20
    visual_style: str = (
        "flat 2D cartoon illustration, bold clean outlines, vibrant colors, expressive friendly characters, "
        "simple uncluttered background, animated storybook style, no text, no letters, no watermark"
    )
    keep_render_frames: bool = False

    pexels_api_key: str = ""
    daily_video_limit: int = 1
    daily_publish_hour: int = 9
    daily_publish_minute: int = 0
    auto_publish: bool = False
    default_niches: str = "AI and technology,science facts,mysteries and history"

    video_width: int = 1080
    video_height: int = 1920
    video_fps: int = 30
    video_max_seconds: int = 55
    media_dir: str = "media"
    log_level: str = "INFO"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def database_url(self) -> str:
        from urllib.parse import quote_plus
        password = quote_plus(self.mysql_password)
        user = quote_plus(self.mysql_user)
        return (
            f"mysql+pymysql://{user}:{password}@{self.mysql_host}:"
            f"{self.mysql_port}/{self.mysql_database}?charset=utf8mb4"
        )

    @property
    def niches(self) -> list[str]:
        return [x.strip() for x in self.default_niches.split(",") if x.strip()]

    @property
    def media_path(self) -> Path:
        p = Path(self.media_dir)
        p.mkdir(parents=True, exist_ok=True)
        return p

@lru_cache
def get_settings() -> Settings:
    return Settings()

settings = get_settings()
