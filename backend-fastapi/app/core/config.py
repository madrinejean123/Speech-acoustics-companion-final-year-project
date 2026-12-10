from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="SC_")

    app_name: str = "Speech Companion API"
    host: str = "0.0.0.0"
    port: int = 8000

    model_dir: str = "app/models/weights"
    prediction_model_dir: str | None = None
    tts_model_dir: str | None = None

    # Stage 2 runs a public pretrained checkpoint zero-shot (no fine-tuning,
    # no custom weights to export) — see DECISIONS.md.
    asr_model_id: str = "facebook/mms-1b-all"

    # Stage 4 — only speaker-latents live here, never raw enrollment audio.
    voices_dir: str = "app/models/voices"
    tts_model_id: str = "tts_models/multilingual/multi-dataset/xtts_v2"


@lru_cache
def get_settings() -> Settings:
    return Settings()
