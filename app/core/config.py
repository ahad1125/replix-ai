from pydantic_settings import BaseSettings,SettingsConfigDict

class Settings(BaseSettings):
    environment: str = 'development'
    database_url: str
    redis_url: str
    secret_key: str
    jwt_algorithm: str = 'HS256'
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7
    
    
    model_config=SettingsConfigDict(env_file='.env',case_sensitive=False)
    

settings=Settings()