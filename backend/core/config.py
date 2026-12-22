from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Business Email Intelligence API"
    app_version: str = "0.1.0"
    debug: bool = False

    fernet_encryption_key: str

    database_url: str
    groq_api_key: str
    groq_model: str = "openai/gpt-oss-20b"

    google_client_id: str
    google_client_secret: str
    google_redirect_uri: str
    google_cookie_secure: bool = False

    admin_username: str
    admin_password_hash: str
    jwt_secret_key: SecretStr
    jwt_access_token_expire_minutes: int = 30

    frontend_origins: str = (
        "http://localhost:5500,http://127.0.0.1:5500"
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
