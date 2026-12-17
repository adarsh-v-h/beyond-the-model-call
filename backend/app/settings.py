from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=PROJECT_DIR / ".env", case_sensitive=False, extra="ignore"
    )

    nvidia_api_key: SecretStr
    nvidia_base_url: str
    nvidia_model: str
    nvidia_fallback_model: str
    embedding_model: str
    db_host: str
    db_port: int
    db_name: str
    db_test_name: str
    db_user: str
    db_password: SecretStr
    backend_host: str
    backend_port: int
    frontend_port: int
