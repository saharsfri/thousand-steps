from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "sqlite:///./app.db"
    secret_key: str = "change-me-in-production"
    base_url: str = "http://localhost:8000"
    access_token_minutes: int = 60 * 12
    rotate_seconds: int = 60          # طول پنجره‌ی QR چرخشی
    scan_rate_limit: int = 10         # حداکثر اسکن در دقیقه برای هر کاربر
    admin_student_id: str = "admin"
    admin_password: str = "admin1234"


settings = Settings()
