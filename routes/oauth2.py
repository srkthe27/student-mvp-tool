from database import db
from schemas import TokenData
from .token import verify_token
from fastapi import Depends,HTTPException,status
from fastapi.security import OAuth2PasswordBearer

USER_COLLECTION = db["users"]
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/user/login")

async def get_current_user(data:str = Depends(oauth2_scheme)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate":"Bearer"}
    )
    token_data: TokenData = verify_token(data, credentials_exception)

    user = await USER_COLLECTION.find_one({"email_id": token_data.email_id})
    if not user:
        raise HTTPException(status_code=404, detail="User not found")

    return user