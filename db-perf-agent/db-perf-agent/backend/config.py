from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    openai_api_key: str = ""
    openai_model: str = "gpt-4o"
    mock_mode: bool = True

    jwt_secret: str = "dbperf_jwt_secret_change_in_prod"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440

    database_url: str = "sqlite+aiosqlite:///./dbperf.db"
    platform_domain: str = "dbperf.aieksops.com"
    max_queries: int = 10

    model_config = {"env_file": ".env", "case_sensitive": False}


settings = Settings()
