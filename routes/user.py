from urllib import request
from database import db
from models import User
from datetime import datetime
from .oauth2 import get_current_user
from .token import create_access_token
from schemas import ShowUser, TokenData, UpdateUser
from passlib.context import CryptContext
from fastapi.security import OAuth2PasswordRequestForm
from fastapi import APIRouter, HTTPException, status, Depends

router = APIRouter(
    prefix='/user',
    tags=["User"]
)

PWD_CONTEX = CryptContext(schemes=["bcrypt"],deprecated="auto")

USER_COLLECTION = db['users']

def verify_password(password,hashed_password):
    return PWD_CONTEX.verify(password,hashed_password)

def hash_password(password):
    return PWD_CONTEX.hash(password)

@router.post('/signup/')
async def create_user(request: ShowUser,status_code=status.HTTP_200_OK):
    new_user = User(
        name= request.name,
        email_id= request.email_id,
        password=hash_password(request.password),
        age= request.age,
        plan= request.plan,
        role= request.role
    )
    if not new_user.name or not new_user.email_id or not new_user.password:
        raise HTTPException(status_code=status.HTTP_206_PARTIAL_CONTENT,detail="Few fields are missing")

    existing_user = await USER_COLLECTION.find_one({"email_id": new_user.email_id})
    if existing_user:
        raise HTTPException(status_code=status.HTTP_302_FOUND,detail=f"User {new_user.email_id} is already registred")
    if new_user.age > 100 or new_user.age < 0:
        raise HTTPException(status_code=status.HTTP_406_NOT_ACCEPTABLE,detail="Age must be between 0 and 100") 
    
    try:
        await USER_COLLECTION.insert_one(new_user.dict())
        print(new_user.dict())
        return {'status': status.HTTP_200_OK, 'message': "User created successfully"}
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,detail=f"An error {e} occurs")
    
@router.post('/login/')
async def login(request: OAuth2PasswordRequestForm = Depends(),status_code=status.HTTP_200_OK):

    print("Received username:", request.username)
    print("Received password:", request.password)
    
    user = await USER_COLLECTION.find_one({"email_id": request.username})

    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail="User not found, Please signup")
    if not verify_password(request.password,user['password']):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,detail="Invalid Credentials")
    try:
        access_token = create_access_token({"sub": user['email_id']})
        return {"access_token": access_token, "token_type": "bearer"}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Could not create access token"
        )

@router.patch('/update/')
async def update_user_profile(
    request: UpdateUser,current_user: TokenData = Depends(get_current_user)):

    user = await USER_COLLECTION.find_one({"email_id": current_user['email_id']})
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found, Please signup")

    print("Raw request body:", request.dict())
    print("After exclude_unset:", request.dict(exclude_unset=True))
    print("After exclude_none:", request.dict(exclude_unset=True, exclude_none=True))

    update_data = request.dict(exclude_unset=True, exclude_none=True)

    if "age" in update_data and (update_data["age"] < 0 or update_data["age"] > 100):
        raise HTTPException(status_code=status.HTTP_406_NOT_ACCEPTABLE, detail="Age must be between 0 and 100")

    update_data["updated_at"] = datetime.utcnow()
    print(update_data)

    try:
        await USER_COLLECTION.update_one({"_id": user["_id"]}, {"$set": update_data})
        return {"status": status.HTTP_200_OK, "message": "User profile updated successfully"}
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"An error occurred: {e}"
        )

@router.delete('/delete/{email_id}')
async def delete_user(email_id: str, current_user: TokenData = Depends(get_current_user)):
    user = await USER_COLLECTION.find_one({'email_id':current_user['email_id']})
    if not user:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND,detail=f'User with {current_user["email_id"]} not found')
    if email_id == user['email_id']:
        try:
            await USER_COLLECTION.delete_one({'_id':user['_id']})
            return {'status':status.HTTP_200_OK,'message':f'User with email_id {current_user["email_id"]} deleted successfully'}
        except Exception as e:
            raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,detail=f'An error {e} occurs')
    else:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,detail="You are not authorized to delete this account")
        