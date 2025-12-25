from datetime import datetime
from typing import Optional, Dict, Any
from pydantic import BaseModel,EmailStr

# ============For User Registration============
class ShowUser(BaseModel): 
    name: str
    email_id: EmailStr
    password: str
    age: int
    role: str
    plan: str

class LoginUser(BaseModel):
    email_id: EmailStr
    password: str

class UpdateUser(BaseModel):
    name: Optional[str] = None
    age: Optional[int] = None
    role: Optional[str] = None

# ===========For File Uploading============ 
# class DisplaySubject(BaseModel):
#     subject_name: str
# ============For Token Data============
class Token(BaseModel):
    access_token:str
    token_type:str

class TokenData(BaseModel):
    email_id: str

# ===========For LLM Generation============ 
class Prompt(BaseModel):
    llm_prompt: Optional[str] = None
    subject_name: str
    type_of_request: str

class QuizSubmitRequest(BaseModel):
    answers: dict  # format: {"0": 0, "1": 2, ...} - question_index: selected_option_index

class QuizResultRequest(BaseModel):
    score: int
    total: int