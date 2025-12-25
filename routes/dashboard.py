from fastapi import APIRouter, Depends, HTTPException, status
from database import db
from schemas import TokenData
from .oauth2 import get_current_user
from datetime import datetime

router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"]
)

QUIZ_RESULT_COLLECTION = db["quiz_results"]
FLASHCARD_COLLECTION = db["flashcards"]
SUMMARY_COLLECTION = db["summaries"]
MCQ_COLLECTION = db["mcq_questions"]

# XP Configuration
XP_PER_LEVEL = 500


@router.get("/overview")
async def get_overview(current_user: TokenData = Depends(get_current_user)):
    """
    Get user's overall stats and level information
    """
    email_id = current_user["email_id"]
    
    # Get all quiz results for this user
    quiz_results = await QUIZ_RESULT_COLLECTION.find(
        {"email_id": email_id}
    ).to_list(None)
    
    # Calculate total XP from all quiz results
    total_xp = sum(int((result.get("percentage", 0) / 100) * 100) for result in quiz_results)
    
    # Calculate level (each level = 500 XP)
    level = (total_xp // XP_PER_LEVEL) + 1
    xp_in_current_level = total_xp % XP_PER_LEVEL
    xp_to_next_level = XP_PER_LEVEL - xp_in_current_level
    
    # Count totals
    total_mcqs = await MCQ_COLLECTION.count_documents({"email_id": email_id})
    total_flashcards = await FLASHCARD_COLLECTION.count_documents({"email_id": email_id})
    total_summaries = await SUMMARY_COLLECTION.count_documents({"email_id": email_id})
    
    # Count unique subjects
    subjects = await QUIZ_RESULT_COLLECTION.distinct("subject_name", {"email_id": email_id})
    
    return {
        "data": {
            "overview": {
                "total_xp": total_xp,
                "total_mcqs": total_mcqs,
                "total_flashcards": total_flashcards,
                "total_summaries": total_summaries,
                "subjects_attempted": len(subjects),
                "level_info": {
                    "level": level,
                    "xp_in_current_level": xp_in_current_level,
                    "xp_to_next_level": xp_to_next_level,
                    "next_level_xp": XP_PER_LEVEL
                }
            }
        }
    }


@router.get("/stats")
async def get_stats(current_user: TokenData = Depends(get_current_user)):
    """
    Get subject-wise performance stats
    """
    email_id = current_user["email_id"]
    
    # Get all quiz results grouped by subject
    quiz_results = await QUIZ_RESULT_COLLECTION.find(
        {"email_id": email_id}
    ).to_list(None)
    
    # Group by subject and calculate average
    subject_stats = {}
    for result in quiz_results:
        subject = result.get("subject_name", "Unknown")
        percentage = result.get("percentage", 0)
        
        if subject not in subject_stats:
            subject_stats[subject] = {"scores": [], "attempts": 0}
        
        subject_stats[subject]["scores"].append(percentage)
        subject_stats[subject]["attempts"] += 1
    
    # Calculate averages
    stats = []
    for subject, data in subject_stats.items():
        avg_score = sum(data["scores"]) / len(data["scores"]) if data["scores"] else 0
        stats.append({
            "subject": subject,
            "avg_score": round(avg_score, 2),
            "attempts": data["attempts"],
            "total_xp": sum(int((score / 100) * 100) for score in data["scores"])
        })
    
    # Sort by subject name
    stats.sort(key=lambda x: x["subject"])
    
    return stats


@router.get("/recent")
async def get_recent(
    page: int = 1,
    limit: int = 5,
    current_user: TokenData = Depends(get_current_user)
):
    """
    Get recent quiz activity
    """
    email_id = current_user["email_id"]
    skip = (page - 1) * limit
    
    # Get recent quiz results
    recent = await QUIZ_RESULT_COLLECTION.find(
        {"email_id": email_id}
    ).sort("created_at", -1).skip(skip).limit(limit).to_list(None)
    
    # Calculate XP for each result and format response
    data = []
    for result in recent:
        xp_earned = int((result.get("percentage", 0) / 100) * 100)
        data.append({
            "subject_name": result.get("subject_name", "Unknown"),
            "score": result.get("score", 0),
            "total": result.get("total", 0),
            "percentage": result.get("percentage", 0),
            "xp_earned": xp_earned,
            "created_at": result.get("created_at", datetime.utcnow()).isoformat()
        })
    
    return {
        "data": data,
        "page": page,
        "limit": limit
    }


@router.get("/level-progress")
async def get_level_progress(current_user: TokenData = Depends(get_current_user)):
    """
    Get detailed level progress information
    """
    email_id = current_user["email_id"]
    
    # Get all quiz results
    quiz_results = await QUIZ_RESULT_COLLECTION.find(
        {"email_id": email_id}
    ).to_list(None)
    
    total_xp = sum(int((result.get("percentage", 0) / 100) * 100) for result in quiz_results)
    level = (total_xp // XP_PER_LEVEL) + 1
    xp_in_current_level = total_xp % XP_PER_LEVEL
    xp_to_next_level = XP_PER_LEVEL - xp_in_current_level
    progress_percentage = (xp_in_current_level / XP_PER_LEVEL) * 100
    
    return {
        "current_level": level,
        "total_xp": total_xp,
        "xp_in_current_level": xp_in_current_level,
        "xp_to_next_level": xp_to_next_level,
        "xp_for_next_level": XP_PER_LEVEL,
        "progress_percentage": round(progress_percentage, 2)
    }