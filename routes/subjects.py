from fastapi import APIRouter, Depends, HTTPException, status
from database import db
from .oauth2 import get_current_user
from schemas import TokenData

router = APIRouter(
    prefix="/subjects",
    tags=["Subjects"]
)

PDF_COLLECTION = db["pdf_content"]

@router.get("/list-subjects/")
async def list_subjects(current_user: TokenData = Depends(get_current_user)):
    try:
        subjects = await PDF_COLLECTION.distinct("subject", {"uploaded_by": current_user['email_id']})
        return {"subjects": subjects}
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Error retrieving subjects: {str(e)}")
    
@router.delete("/delete-subject/{subject_name}/")
async def delete_subject(subject_name: str, current_user: TokenData = Depends(get_current_user)):
    try:
        delete_result = await PDF_COLLECTION.delete_many({"uploaded_by": current_user['email_id'], "subject": subject_name})
        if delete_result.deleted_count == 0:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No documents found for the specified subject")
        return {"message": f"Deleted {delete_result.deleted_count} documents for subject '{subject_name}'"}
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Error deleting subject: {str(e)}")