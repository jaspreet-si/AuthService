from datetime import datetime
from pydantic import BaseModel,EmailStr,Field,ConfigDict
from uuid import UUID

class UserResponse(BaseModel):
    id:UUID
    full_name:str
    username:str
    email:EmailStr
    is_active:bool
    created_at:datetime
    updated_at:datetime
    model_config = ConfigDict(from_attributes=True)

class UserUpdateRequest(BaseModel):
    full_name:str = Field(min_length=1,max_length=255)
    email:EmailStr
    username:str = Field(min_length=1,max_length=100)

class UserPatchRequest(BaseModel):
    full_name:str | None = Field(default=None,min_length=1,max_length=255)
    email:EmailStr | None = Field(default=None)
    username:str | None = Field(default=None,min_length=1,max_length=100)