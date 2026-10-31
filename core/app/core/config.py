from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    web_dist: str = "/web/dist"
    data_dir: str = "/data"
    models_dir: str = "/models"
    work_dir: str = "/work"
    ttl_hours: float = 24.0
    device: str = "auto"  # auto | cpu | cuda (solo afecta a demucs; el resto es CPU)
    # Seguridad local (plan §10.3)
    max_upload_mb: int = 500
    max_duration_s: float = 3600.0
    allow_model_downloads: bool = True

    model_config = {"env_prefix": "LS_", "env_file": ".env"}


settings = Settings()