from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    web_dist: str = "/web/dist"
    data_dir: str = "/data"
    models_dir: str = "/models"
    work_dir: str = "/work"

    model_config = {"env_prefix": "LS_", "env_file": ".env"}


settings = Settings()