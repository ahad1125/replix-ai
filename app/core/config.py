from pydantic_settings import BaseSettings,SettingsConfigDict
from pydantic import field_validator

class Settings(BaseSettings):
    environment: str = 'development'
    database_url: str
    redis_url: str
    secret_key: str
    jwt_algorithm: str = 'HS256'
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    
    gemini_api_key: str
    gemini_model: str = "gemini-3.1-flash-lite" 
    
    whatsapp_access_token: str
    whatsapp_phone_number_id: str
    whatsapp_business_account_id: str
    whatsapp_app_secret: str
    whatsapp_verify_token: str
    
    allowed_origins: str = "http://localhost:5173,http://localhost:3000"
    
    model_config=SettingsConfigDict(env_file='.env',case_sensitive=False)
    
    @field_validator("secret_key")
    @classmethod
    def validate_secret_key(cls, v: str, info) -> str:
        env = info.data.get("environment", "development")
        if env != "test" and (not v or v in ("changeme", "your-secret-key-min-32-chars-change-this")):
            raise ValueError(
                "Critical Security Risk: SECRET_KEY is unset or using default placeholder! "
                "Run: python -c 'import secrets; print(secrets.token_hex(32))' and set it in .env"
            )
        return v
    
    @property
    def allowed_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]
     
    

settings=Settings()
