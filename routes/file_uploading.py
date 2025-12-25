import pytesseract
from database import db
from datetime import datetime
from .oauth2 import get_current_user
from pdf2image import convert_from_bytes
from schemas import TokenData
from fastapi.responses import JSONResponse
from fastapi import APIRouter, UploadFile, File, HTTPException, status, Depends,Form

router = APIRouter(
    prefix="/file",
    tags=["File Processing"]
)

PDF_COLLECTION = db["pdf_content"]

@router.post("/upload-pdf/")
async def upload_pdf(subject_name: str = Form(...),file: UploadFile = File(...), current_user: TokenData = Depends(get_current_user)):
   
    if not file.filename.endswith(".pdf"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="File must be a PDF")

    try:
        pdf_bytes = await file.read()

        images = convert_from_bytes(pdf_bytes)

        extracted_text = ""
        for page_num, image in enumerate(images, start=1):
            text = pytesseract.image_to_string(image)
            extracted_text += f"\n\n--- Page {page_num} ---\n{text}"

        document = {
            "filename": file.filename,
            "uploaded_by": current_user['email_id'],
            "subject": subject_name,
            "content": extracted_text,
            "upload_date": datetime.utcnow()
        }

        result = await PDF_COLLECTION.insert_one(document)

        return JSONResponse(
            content={
                "message": "PDF uploaded successfully",
                "file_id": str(result.inserted_id),
                "filename": file.filename
            },
            status_code=status.HTTP_201_CREATED
        )

    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=f"Error processing PDF: {str(e)}")