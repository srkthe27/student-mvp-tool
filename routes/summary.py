from fastapi import APIRouter, Depends, HTTPException, status
from database import db
from .oauth2 import get_current_user
from schemas import TokenData
import logging
from bson import ObjectId
from datetime import datetime

logger = logging.getLogger(__name__)

router = APIRouter(
    tags=["summaries"]
    )

PDF_COLLECTION = db["pdf_content"]
SUMMARIES_COLLECTION = db["summaries"]

def _to_iso(v):
    # convert datetimes or {"$date": "..."} dicts to ISO strings; fallback to str or None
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

@router.get("/summaries/{subject_name}")
async def get_summaries(subject_name: str, current_user: TokenData = Depends(get_current_user)):
    """
    Return stored summaries/content for a subject for the current user.
    Subject names are stored with underscores (e.g., It_in_Agriculture).
    """
    print(current_user)
    try:
        # Log current_user for debugging (shows which key holds email)
        try:
            logger.debug("current_user (raw): %r", current_user)
        except Exception:
            logger.debug("current_user (raw) not printable")

        # Robustly extract email from TokenData (supports dict or object)
        email = None
        if isinstance(current_user, dict):
            email = current_user.get("email_id") or current_user.get("email") or current_user.get("sub")
            print("Extracted email from dict:", email)
        else:
            email = getattr(current_user, "email_id", None) or getattr(current_user, "email", None) or getattr(current_user, "sub", None)
            print("Extracted email from object:", email)

        logger.info("=" * 80)
        logger.info("GET /summaries/%s called", subject_name)
        logger.info("Authenticated user email (extracted): %s", email)

        results = []

        # Query PDFs uploaded by this exact subject and this user
        # Accept multiple owner fields (uploaded_by, email_id, email) for robustness
        pdf_query = {
            "subject": subject_name,
            "$or": [
                {"uploaded_by": email},
                {"email_id": email},
                {"email": email}
            ]
        }
        logger.debug("Querying PDF_COLLECTION with: %s", pdf_query)
        pdf_docs = await PDF_COLLECTION.find(pdf_query).to_list(length=200)
        logger.debug("PDF query returned %d documents", len(pdf_docs))
        # PDFs
        for d in pdf_docs:
            results.append({
                "_id": str(d.get("_id")),
                "source": "pdf",
                "filename": d.get("filename") or d.get("title") or None,
                "subject": d.get("subject"),
                "summary": d.get("content") or d.get("summary"),
                "uploaded_at": _to_iso(d.get("upload_date") or d.get("created_at") or d.get("uploaded_at"))
            })

        # Query generated summaries for this user (if collection exists)
        if SUMMARIES_COLLECTION is not None:
            gen_query = {
                "subject_name": subject_name,
                "$or": [
                    {"email_id": email},
                    {"email": email},
                    {"uploaded_by": email}
                ]
            }
            logger.debug("Querying SUMMARIES_COLLECTION with: %s", gen_query)
            try:
                gen_docs = await SUMMARIES_COLLECTION.find({"subject_name": subject_name, "email_id": email}).to_list(length=200)
                logger.debug("Generated summaries query returned %d documents", len(gen_docs))
                # generated
                for g in gen_docs:
                    results.append({
                        "_id": str(g.get("_id")),
                        "source": "generated",
                        "filename": f"Summary - {g.get('subject_name', 'Unknown')}",
                        "summary": (g.get("summary") or g.get("content") or g.get("prompt") or ""),
                        "created_at": _to_iso(g.get("created_at") or g.get("createdAt") or g.get("timestamp"))
                    })
            except Exception as summ_err:
                logger.exception("Error querying summaries collection: %s", summ_err)

        # If no results for this user, perform a debug probe (log only)
        if not results:
            logger.info("No results found for subject=%r and user=%r. Performing debug probe for subject existence...", subject_name, email)
            try:
                any_pdf = await PDF_COLLECTION.find({"subject": subject_name}).to_list(length=10)
                any_gen = []
                if SUMMARIES_COLLECTION is not None:
                    any_gen = await SUMMARIES_COLLECTION.find({"subject_name": subject_name}).to_list(length=10)
                logger.info("Probe: found %d PDF docs and %d generated summaries for subject %s (no user filter)", len(any_pdf), len(any_gen), subject_name)
                if any_pdf:
                    owners = list({p.get("uploaded_by") or p.get("email_id") or p.get("email") for p in any_pdf})
                    logger.info("Probe: PDF owners for this subject: %s", owners[:10])
                if any_gen:
                    gen_owners = list({g.get("email_id") or g.get("email") or g.get("uploaded_by") for g in any_gen})
                    logger.info("Probe: Generated-summary owners for this subject: %s", gen_owners[:10])
            except Exception:
                logger.exception("Error during debug probe for subject existence")

            error_msg = (
                f"No summaries/content found for subject '{subject_name}' for user '{email}'. "
                f"Check backend logs (debug probe) to inspect which user owns existing documents for this subject."
            )
            logger.warning(error_msg)
            logger.info("=" * 80)
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=error_msg)

        logger.info("SUCCESS: Returning %d items for subject '%s' to user '%s'", len(results), subject_name, email)
        logger.info("=" * 80)
        return {"subject": subject_name, "total": len(results), "items": results}

    except HTTPException:
        print(current_user)
        raise
    except Exception as e:
        print(current_user)
        logger.exception("EXCEPTION in get_summaries for subject=%s", subject_name)
        logger.info("=" * 80)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@router.delete("/summaries/{subject_name}")
async def delete_summaries(subject_name: str, current_user: TokenData = Depends(get_current_user)):
    try:
        email = current_user['email_id']
        delete_summary = await SUMMARIES_COLLECTION.delete_many(
            {"subject_name": subject_name, "email_id": email}
        )
        return {"deleted_count": delete_summary.deleted_count}
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@router.delete("/summaries/item/{item_id}")
async def delete_summary_item(item_id: str, current_user: TokenData = Depends(get_current_user)):
	try:
		# robustly extract email from TokenData
		email = None
		if isinstance(current_user, dict):
			email = current_user.get("email_id") or current_user.get("email") or current_user.get("sub")
		else:
			email = getattr(current_user, "email_id", None) or getattr(current_user, "email", None) or getattr(current_user, "sub", None)

		# Accept either ObjectId or plain string id stored by older code
		try:
			oid = ObjectId(item_id)
			query = {"_id": oid}
		except Exception:
			# fallback to string id query
			query = {"_id": item_id}

		# ensure ownership by one of the known owner fields
		query["$or"] = [{"email_id": email}, {"email": email}, {"uploaded_by": email}]

		res = await SUMMARIES_COLLECTION.delete_one(query)
		if res.deleted_count:
			return {"deleted_count": res.deleted_count}
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Summary item not found or not owned by user")
	except HTTPException:
		raise
	except Exception as e:
		raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))
