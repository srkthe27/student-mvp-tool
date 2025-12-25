import uvicorn
from fastapi import FastAPI
from database import init_db
from utils import encoder_model_download
from fastapi.middleware.cors import CORSMiddleware
from routes import (
    user, 
    file_uploading, 
    llm_operations, 
    subjects, 
    quiz,
    dashboard,
    content,
    flashcards,
    summary
    )

async def lifespan(app:FastAPI):
    await init_db()
    encoder_model_download
    yield

app = FastAPI(lifespan=lifespan)


@app.middleware("http")
async def log_requests(request, call_next):
    client = request.client.host if request.client else 'unknown'
    print(f"Incoming request from {client}: {request.method} {request.url.path}")
    response = await call_next(request)
    return response

origins = [
    "http://localhost:8080",
    "http://127.0.0.1:8080",
    "http://10.24.44.184:8080/",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(user.router)
app.include_router(quiz.router)
app.include_router(summary.router)
app.include_router(content.router)
app.include_router(subjects.router)
app.include_router(dashboard.router)
app.include_router(flashcards.router)
app.include_router(file_uploading.router)
app.include_router(llm_operations.router)

if __name__ == "__main__":
    uvicorn.run("main:app",host="127.0.0.1",port=8000,reload=True)