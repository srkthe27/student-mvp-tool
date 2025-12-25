from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from database import db
from schemas import TokenData, QuizResultRequest, QuizSubmitRequest
from .oauth2 import get_current_user
from datetime import datetime
import re
from bson import ObjectId
from datetime import datetime

router = APIRouter(
    prefix="/quiz",
    tags=["Quiz"]
)

MCQ_COLLECTION = db["mcq_questions"]
QUIZ_RESULT_COLLECTION = db["quiz_results"]


def parse_mcq_string(mcq_text: str):
    """
    Parse MCQ questions from formatted text string
    Extracts questions and options from the formatted text
    """
    questions = []
    
    # Split by question numbers (e.g., "1.", "2.", etc.)
    question_blocks = re.split(r'\n\*\*\d+\.\s', mcq_text)
    
    # Skip the first split (text before first question)
    question_blocks = question_blocks[1:]
    
    # Extract answer key from the end
    answer_section = mcq_text.split("Answer Key:")[-1] if "Answer Key:" in mcq_text else ""
    answers = {}
    
    # Parse answers from answer section
    for line in answer_section.split('\n'):
        match = re.search(r'(\d+)\.\s+([a-d])', line)
        if match:
            q_num = int(match.group(1))
            answer_letter = match.group(2)
            # Convert letter to index (a=0, b=1, c=2, d=3)
            answers[q_num] = ord(answer_letter) - ord('a')
    
    # Parse each question block
    for idx, block in enumerate(question_blocks, 1):
        # Remove the asterisks from question text
        block = block.replace('**', '')
        
        # Split question and options
        lines = block.split('\n')
        
        if not lines:
            continue
            
        question_text = lines[0].strip()
        if question_text.endswith('**'):
            question_text = question_text[:-2].strip()
        
        # Extract options (lines starting with a), b), c), d))
        options = []
        for line in lines[1:]:
            line = line.strip()
            match = re.match(r'[a-d]\)\s*(.*)', line)
            if match:
                option_text = match.group(1).strip()
                options.append(option_text)
        
        if len(options) >= 4 and question_text:
            correct_answer_idx = answers.get(idx, 0)
            
            questions.append({
                "question": question_text,
                "options": options[:4],  # Take only first 4 options
                "correct_answer": correct_answer_idx
            })
    
    return questions


@router.get("/start/{subject_name}/")
async def start_quiz(subject_name: str, current_user: TokenData = Depends(get_current_user)):
    """
    Fetch MCQ questions for a subject and format them for the frontend
    """
    try:
        mcq_doc = await MCQ_COLLECTION.find_one({"subject_name": subject_name})
        
        if not mcq_doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND, 
                detail=f"No MCQs found for subject {subject_name}"
            )
        
        # Parse the mcq_questions string
        mcq_text = mcq_doc.get("mcq_questions", "")
        
        if not mcq_text:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="MCQ content is empty"
            )
        
        questions = parse_mcq_string(mcq_text)
        
        if not questions:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Could not parse questions from content"
            )
        
        return {
            "subject": subject_name,
            "questions": questions,
            "total_questions": len(questions)
        }
    
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error processing quiz: {str(e)}"
        )


@router.post("/submit/{subject_name}/")
async def submit_quiz(
    subject_name: str,
    request: QuizResultRequest,
    current_user: TokenData = Depends(get_current_user)
):
    """
    Submit quiz results and save to database
    """
    try:
        score = request.score
        total = request.total
        
        if total == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Total questions cannot be zero"
            )
        
        percentage = round((score / total) * 100, 2)
        
        result_data = {
            "email_id": current_user["email_id"],
            "subject_name": subject_name,
            "score": score,
            "total": total,
            "percentage": percentage,
            "created_at": datetime.utcnow()
        }
        
        await QUIZ_RESULT_COLLECTION.insert_one(result_data)
        
        # Calculate XP based on score
        xp_gained = int((percentage / 100) * 100)  # Max 100 XP
        
        return {
            "message": "Quiz submitted successfully",
            "score": score,
            "total": total,
            "percentage": percentage,
            "xp_gained": xp_gained
        }
    
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Error submitting quiz: {str(e)}"
        )


def _to_iso(v):
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.isoformat()
    if isinstance(v, dict) and ('$date' in v):
        return v['$date']
    try:
        return str(v)
    except Exception:
        return None

@router.get("/history/{subject_name}/")
async def get_quiz_history(subject_name: str, current_user: TokenData = Depends(get_current_user)):
    """
    Get quiz history for a user and subject
    """
    raw_history = await QUIZ_RESULT_COLLECTION.find(
        {"email_id": current_user["email_id"], "subject_name": subject_name}
    ).to_list(None)

    # normalize IDs and datetimes for frontend convenience
    history = []
    for h in raw_history:
        normalized = dict(h)
        normalized["_id"] = str(h.get("_id"))
        # keep both _id and string id if helpful (frontend uses _id)
        normalized["created_at"] = _to_iso(h.get("created_at") or h.get("timestamp") or h.get("createdAt"))
        history.append(normalized)

    return {
        "subject": subject_name,
        "history": history,
        "total_attempts": len(history),
        "average_score": round(sum(h.get("percentage", 0) for h in history) / len(history), 2) if history else 0
    }

@router.delete("/deletion/{subject_name}")
async def delete_quiz(subject_name: str, current_user: TokenData = Depends(get_current_user)):
	try:
		email = None
		if isinstance(current_user, dict):
			email = current_user.get("email_id") or current_user.get("email")
		else:
			email = getattr(current_user, "email_id", None) or getattr(current_user, "email", None)

		res = await QUIZ_RESULT_COLLECTION.delete_many({"subject_name": subject_name, "email_id": email})
		return {"deleted_count": res.deleted_count}
	except Exception as e:
		raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@router.delete("/item/{item_id}")
async def delete_quiz_item(item_id: str, current_user: TokenData = Depends(get_current_user)):
	try:
		email = None
		if isinstance(current_user, dict):
			email = current_user.get("email_id") or current_user.get("email")
		else:
			email = getattr(current_user, "email_id", None) or getattr(current_user, "email", None)

		# Accept ObjectId or raw id
		try:
			oid = ObjectId(item_id)
			query = {"_id": oid, "email_id": email}
		except Exception:
			query = {"_id": item_id, "email_id": email}

		res = await QUIZ_RESULT_COLLECTION.delete_one(query)
		if res.deleted_count:
			return {"deleted_count": res.deleted_count}
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Quiz result not found or not owned by user")
	except HTTPException:
		raise
	except Exception as e:
		raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))