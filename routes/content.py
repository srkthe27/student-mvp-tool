from fastapi import APIRouter, Depends, HTTPException, status
from database import db
from .oauth2 import get_current_user

router = APIRouter(
    prefix="/content",
    tags=["Content Management"]
)

MCQ_COLLECTION = db["mcq_questions"]
FLASHCARD_COLLECTION = db["flashcards"]
SUMMARY_COLLECTION = db["summaries"]

@router.get("/list/{subject}")
async def list_generated_content(subject: str, current_user: dict = Depends(get_current_user)):
    email_id = current_user["email_id"]

    mcqs = await MCQ_COLLECTION.find(
        {"email_id": email_id, "subject_name": subject},
        {"_id": 0}
    ).to_list(length=None)

    flashcards = await FLASHCARD_COLLECTION.find(
        {"email_id": email_id, "subject_name": subject},
        {"_id": 0}
    ).to_list(length=None)

    summaries = await SUMMARY_COLLECTION.find(
        {"email_id": email_id, "subject_name": subject},
        {"_id": 0}
    ).to_list(length=None)

    if not (mcqs or flashcards or summaries):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No content found for this subject")

    return {
        "status": status.HTTP_200_OK,
        "subject": subject,
        "data": {
            "mcqs": mcqs,
            "flashcards": flashcards,
            "summaries": summaries
        }
    }

@router.delete("/delete/{subject}/{content_type}")
async def delete_content_type(subject: str, content_type: str, current_user: dict = Depends(get_current_user)):
    email_id = current_user["email_id"]
    content_type = content_type.lower()

    if content_type not in ["mcq", "flashcard", "summary"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid content type")

    collection_map = {
        "mcq": MCQ_COLLECTION,
        "flashcard": FLASHCARD_COLLECTION,
        "summary": SUMMARY_COLLECTION
    }

    collection = collection_map[content_type]
    result = await collection.delete_many({"email_id": email_id, "subject_name": subject})

    if result.deleted_count == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No matching content found")

    return {
        "status": status.HTTP_200_OK,
        "message": f"Deleted {result.deleted_count} {content_type}(s) for subject '{subject}'"
    }

@router.delete("/delete_all/{subject}")
async def delete_all_content(subject: str, current_user: dict = Depends(get_current_user)):
    email_id = current_user["email_id"]

    total_deleted = 0
    for collection in [MCQ_COLLECTION, FLASHCARD_COLLECTION, SUMMARY_COLLECTION]:
        result = await collection.delete_many({"email_id": email_id, "subject_name": subject})
        total_deleted += result.deleted_count

    if total_deleted == 0:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No content found to delete")

    return {
        "status": status.HTTP_200_OK,
        "message": f"Deleted {total_deleted} items (MCQs, flashcards, summaries) for subject '{subject}'"
    }
