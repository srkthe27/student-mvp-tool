from datetime import datetime
from pydantic import BaseModel, Field

class User(BaseModel):
    name: str
    email_id: str
    password: str
    age: int  
    role: str 
    plan: str | None
    created_at: datetime = Field(default_factory=datetime.utcnow)
    updated_at: datetime = Field(default_factory=datetime.utcnow)
