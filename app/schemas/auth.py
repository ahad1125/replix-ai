from pydantic import BaseModel, EmailStr, Field

class LoginRequest(BaseModel):
    email: str
    password: str
    
    
class TokenResponse(BaseModel):
    access_token: str
    token_type: str = 'bearer'

class ChangePasswordRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8)
    
class ProfileUpdateRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=255)