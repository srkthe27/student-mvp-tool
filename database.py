import os
from dotenv import load_dotenv
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorClient

load_dotenv()

MONGODB_URL = os.getenv("MONGODB_URL")
if not MONGODB_URL:
    raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Mongo db url is not found")

client = AsyncIOMotorClient(MONGODB_URL)
db = client["student-mvp"]

async def init_db():
    await db.users.create_index("email_id", unique=True)