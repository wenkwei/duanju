from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/ai_duanju"
    jwt_secret: str = "change-me-to-a-random-secret"
    jwt_algorithm: str = "HS256"
    jwt_ttl: int = 7 * 24 * 3600
    kling_api_key: str = ""
    kling_api_secret: str = ""
    tongyi_api_key: str = ""
    payment_app_id: str = ""
    payment_app_secret: str = ""
    cors_origins: str = "http://localhost:8020,https://yourdomain.com"
    model_config = {"env_prefix": "DUANJU_", "env_file": ".env"}

settings = Settings()
