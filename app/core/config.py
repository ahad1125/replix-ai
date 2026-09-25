from pydantic_settings import BaseSettings,SettingsConfigDict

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
    
    
    
    model_config=SettingsConfigDict(env_file='.env',case_sensitive=False)
    

settings=Settings()