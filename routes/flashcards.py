from fastapi import APIRouter, Depends, HTTPException, status
from database import db
from schemas import TokenData
from .oauth2 import get_current_user
from datetime import datetime
import re
import logging
from bson import ObjectId

# ensure logging prints to stdout during dev
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/flashcards",
    tags=["Flashcards"]
)

FLASHCARD_COLLECTION = db["flashcards"]


def parse_flashcard_string(flashcard_text: str):
	"""
	Parse potentially multiple flashcards from a text block.
	Extract multiple front/back pairs per card block (handles repeated markers).
	"""
	flashcards = []

	if not flashcard_text or not isinstance(flashcard_text, str):
		return flashcards

	# Remove common title patterns at the start
	flashcard_text = re.sub(r'^#+\s*Flashcard[s]?:?.*?\n', '', flashcard_text.strip(), flags=re.IGNORECASE | re.MULTILINE)

	# Split on separator lines (---, ===, ***, ___)
	cards = re.split(r'\n\s*[-=*_]{3,}\s*\n', flashcard_text.strip(), flags=re.MULTILINE)

	def _coerce_and_append(f, b):
		# cleanup and append if valid
		f = re.sub(r'\*{1,3}([^*]+)\*{1,3}', r'\1', f).strip()
		b = re.sub(r'\*{1,3}([^*]+)\*{1,3}', r'\1', b).strip()
		f = re.sub(r'^[\(\[\{]\s*', '', f); f = re.sub(r'\s*[\)\]\}]$', '', f)
		b = re.sub(r'^[\(\[\{]\s*', '', b); b = re.sub(r'\s*[\)\]\}]$', '', b)
		f = ' '.join(f.split())
		b = '\n'.join(line.strip() for line in b.split('\n') if line.strip())
		if len(f) >= 3 and len(b) >= 3 and f.lower() != b.lower():
			flashcards.append({"front": f, "back": b})

	for card_block in cards:
		if not card_block.strip():
			continue

		# Remove tips/instructions/notes at end
		card_block = re.split(r'\n\s*\*{0,2}\s*Tips?\s*:?\s*\*{0,2}', card_block, flags=re.IGNORECASE)[0]
		card_block = re.split(r'\n\s*\*{0,2}\s*Instructions?\s*:?\s*\*{0,2}', card_block, flags=re.IGNORECASE)[0]
		card_block = re.split(r'\n\s*\*{0,2}\s*Notes?\s*:?\s*\*{0,2}', card_block, flags=re.IGNORECASE)[0]
		if not card_block.strip():
			continue

		worked = False

		# 1) Repeated Front/Back markers: find all front and back markers and pair each front with the next back
		front_pat = re.compile(r'\*{0,2}\s*[\(\[]?\s*Front\b[^\)\]]*[\)\]]?\s*\*{0,2}|\*\*\s*FRONT:?\s*\*\*', re.IGNORECASE)
		back_pat = re.compile(r'\*{0,2}\s*[\(\[]?\s*Back\b[^\)\]]*[\)\]]?\s*\*{0,2}|\*\*\s*BACK:?\s*\*\*', re.IGNORECASE)
		fronts = list(front_pat.finditer(card_block))
		backs = list(back_pat.finditer(card_block))
		if fronts and backs:
			# for each front, find first back after it
			for f_m in fronts:
				b_m = next((b for b in backs if b.start() > f_m.end()), None)
				if b_m:
					f_text = card_block[f_m.end():b_m.start()].strip()
					# back may extend to next front or next back; try to find end as next front or end of block
					next_marker_start = None
					nf = next((nf for nf in fronts if nf.start() > f_m.start()), None)
					if nf:
						next_marker_start = nf.start()
					else:
						# no next front; if there is a back after this one, use its start as delimiter for subsequent pairing
						nb = next((bb for bb in backs if bb.start() > b_m.start()), None)
						if nb:
							next_marker_start = nb.start()
					if next_marker_start:
						b_text = card_block[b_m.end():next_marker_start].strip()
					else:
						b_text = card_block[b_m.end():].strip()
					_coerce_and_append(f_text, b_text)
					worked = True
			if worked:
				continue

		# 2) Repeated Q/A markers: pair each Q with the next A
		q_pat = re.compile(r'\b(Q|Question)\s*[:\-]?', re.IGNORECASE)
		a_pat = re.compile(r'\b(A|Answer)\s*[:\-]?', re.IGNORECASE)
		qs = list(q_pat.finditer(card_block))
		as_ = list(a_pat.finditer(card_block))
		if qs and as_:
			for q_m in qs:
				a_m = next((a for a in as_ if a.start() > q_m.end()), None)
				if a_m:
					f_text = card_block[q_m.end():a_m.start()].strip()
					# back until next Q or end
					next_q = next((qq for qq in qs if qq.start() > q_m.start()), None)
					if next_q:
						b_text = card_block[a_m.end():next_q.start()].strip()
					else:
						b_text = card_block[a_m.end():].strip()
					_coerce_and_append(f_text, b_text)
					worked = True
			if worked:
				continue

		# 3) Numbered list pattern: pair items (1 & 2, 3 & 4, ...)
		num_pat = re.compile(r'^[\s]*(\d+)[\.\)]\s*', re.MULTILINE)
		nums = list(num_pat.finditer(card_block))
		if len(nums) >= 2:
			# take adjacent pairs
			for i in range(0, len(nums) - 1, 2):
				start_f = nums[i].end()
				end_f = nums[i+1].start()
				f_text = card_block[start_f:end_f].strip()
				# back: from second item end to next item start or end
				if i + 2 < len(nums):
					end_b = nums[i+2].start()
					b_text = card_block[nums[i+1].end():end_b].strip()
				else:
					b_text = card_block[nums[i+1].end():].strip()
				_coerce_and_append(f_text, b_text)
				worked = True
			if worked:
				continue

		# 4) Repeated bold markers used as labels: use pairs of bold markers
		bold_markers = list(re.finditer(r'\*\*[^*]+\*\*', card_block))
		if len(bold_markers) >= 2:
			for i in range(0, len(bold_markers)-1, 2):
				f_text = card_block[bold_markers[i].end():bold_markers[i+1].start()].strip()
				if i+2 < len(bold_markers):
					b_text = card_block[bold_markers[i+1].end():bold_markers[i+2].start()].strip()
				else:
					b_text = card_block[bold_markers[i+1].end():].strip()
				_coerce_and_append(f_text, b_text)
				worked = True
			if worked:
				continue

		# 5) Fallback: try to extract a single pair as before (Front...Back or paragraph split)
		# attempt Front/Back single extraction
		m_front = re.search(r'\*{0,2}\s*[\(\[]?\s*Front\b[^\*\)]*\)?\s*\*{0,2}', card_block, re.IGNORECASE)
		m_back = re.search(r'\*{0,2}\s*[\(\[]?\s*Back\b[^\*\)]*\)?\s*\*{0,2}', card_block, re.IGNORECASE)
		if m_front and m_back and m_front.end() < m_back.start():
			f_text = card_block[m_front.end():m_back.start()].strip()
			b_text = card_block[m_back.end():].strip()
			_coerce_and_append(f_text, b_text)
			continue

		# paragraph split fallback
		paragraphs = [p.strip() for p in re.split(r'\n\s*\n+', card_block) if p.strip()]
		if len(paragraphs) >= 2:
			_coerce_and_append(paragraphs[0], '\n\n'.join(paragraphs[1:]))
			continue

		# last resort: split on first non-empty line vs rest
		lines = [l.strip() for l in card_block.splitlines() if l.strip()]
		if len(lines) >= 2:
			_coerce_and_append(lines[0], '\n'.join(lines[1:]))

	return flashcards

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

@router.get("/list/{subject_name}")
async def list_flashcards(subject_name: str, debug: bool = False, current_user: TokenData = Depends(get_current_user)):
    """
    Get all flashcards for a subject (supports multiple flashcard documents per subject)
    """
    try:
        # Find ALL flashcard documents for this subject
        # Note: find() returns a cursor, not a coroutine, so we don't await it directly
        cursor = FLASHCARD_COLLECTION.find(
            {"subject_name": subject_name, "email_id": current_user["email_id"]}
        )
        # Convert cursor to list - THIS is what we await
        flashcard_docs = await cursor.to_list(length=None)
        
        if not flashcard_docs:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"No flashcards found for subject {subject_name}"
            )
        
        all_flashcards = []
        all_tips = []
        earliest_created = None
        latest_reviewed = None
        total_reviews = 0
        
        # Process each flashcard document
        documents = []
        for flashcard_doc in flashcard_docs:
            # Track metadata
            if flashcard_doc.get("created_at"):
                if earliest_created is None or flashcard_doc["created_at"] < earliest_created:
                    earliest_created = flashcard_doc["created_at"]
            
            if flashcard_doc.get("last_reviewed"):
                if latest_reviewed is None or flashcard_doc["last_reviewed"] > latest_reviewed:
                    latest_reviewed = flashcard_doc["last_reviewed"]
            
            if flashcard_doc.get("review_count"):
                total_reviews += flashcard_doc["review_count"]
            
            # Extract flashcard content
            raw = (
                flashcard_doc.get("flashcards")
                or flashcard_doc.get("content")
                or flashcard_doc.get("text")
                or flashcard_doc.get("data")
                or flashcard_doc.get("cards")
                or flashcard_doc.get("flashcard_text")
                or None
            )

            # Unwrap if nested
            if isinstance(raw, dict):
                if "flashcards" in raw and isinstance(raw["flashcards"], (list, str, dict)):
                    raw = raw["flashcards"]
                elif "cards" in raw and isinstance(raw["cards"], (list, str, dict)):
                    raw = raw["cards"]

            if raw is None:
                logger.warning(f"Empty flashcard content in doc {flashcard_doc.get('_id')}")
                continue

            # Extract tips if present
            tips_text = None
            if isinstance(raw, str):
                tips_match = re.search(r'(\n\s*\*\*\s*Tips[\s\S]*$)|(\n\s*Tips[\s\S]*$)', raw, re.IGNORECASE)
                if tips_match:
                    tips_text = (tips_match.group(1) or tips_match.group(2) or "").strip()
                    if tips_text:
                        all_tips.append(tips_text)
                    raw_for_parse = raw[:tips_match.start()].strip()
                else:
                    raw_for_parse = raw
            else:
                raw_for_parse = raw

            # Parse flashcards from this document
            parsed_cards = None
            
            if isinstance(raw_for_parse, list):
                normalized = []
                for item in raw_for_parse:
                    if isinstance(item, dict):
                        front = item.get("front") or item.get("question") or item.get("q") or item.get("term")
                        back = item.get("back") or item.get("answer") or item.get("a") or item.get("definition")
                        if front and back:
                            normalized.append({"front": str(front).strip(), "back": str(back).strip()})
                    else:
                        txt = str(item).strip()
                        parsed = parse_flashcard_string(txt)
                        if parsed:
                            normalized.extend(parsed)
                parsed_cards = normalized

            elif isinstance(raw_for_parse, dict):
                if "flashcards" in raw_for_parse and isinstance(raw_for_parse["flashcards"], list):
                    raw_list = raw_for_parse["flashcards"]
                    parsed_cards = []
                    for item in raw_list:
                        if isinstance(item, dict) and item.get("front") and item.get("back"):
                            parsed_cards.append({"front": str(item["front"]).strip(), "back": str(item["back"]).strip()})
                elif "cards" in raw_for_parse and isinstance(raw_for_parse["cards"], list):
                    parsed_cards = []
                    for item in raw_for_parse["cards"]:
                        if isinstance(item, dict) and item.get("front") and item.get("back"):
                            parsed_cards.append({"front": str(item["front"]).strip(), "back": str(item["back"]).strip()})
                else:
                    raw_str = str(raw_for_parse.get("text") or raw_for_parse.get("content") or raw_for_parse)
                    parsed_cards = parse_flashcard_string(raw_str)

            elif isinstance(raw_for_parse, (bytes, bytearray)):
                try:
                    raw_str = raw_for_parse.decode("utf-8")
                except Exception:
                    raw_str = str(raw_for_parse)
                parsed_cards = parse_flashcard_string(raw_str)

            elif isinstance(raw_for_parse, str):
                parsed_cards = parse_flashcard_string(raw_for_parse)

            else:
                parsed_cards = parse_flashcard_string(str(raw_for_parse))

            # Add parsed cards to the collection
            if parsed_cards:
                # Build per-document entries
                documents.append({
                    "_id": str(flashcard_doc.get("_id")),
                    "filename": flashcard_doc.get("filename") or flashcard_doc.get("title") or None,
                    "pdf_id": str(flashcard_doc.get("pdf_id")) if flashcard_doc.get("pdf_id") else None,
                    "created_at": _to_iso(flashcard_doc.get("created_at") or flashcard_doc.get("createdAt")),
                    "last_reviewed": _to_iso(flashcard_doc.get("last_reviewed") or flashcard_doc.get("lastReview") or flashcard_doc.get("last_reviewed")),
                    "review_count": flashcard_doc.get("review_count"),
                    "flashcards": parsed_cards
                })
                all_flashcards.extend(parsed_cards)
            else:
                logger.warning(f"No flashcards parsed from doc {flashcard_doc.get('_id')}")
                if debug:
                    logger.info(f"Raw content type: {type(raw)}, preview: {str(raw)[:500]}")

        # Build response
        if not all_flashcards:
            logger.info(f"No flashcards parsed for subject={subject_name} across {len(flashcard_docs)} documents")
            resp = {
                "subject": subject_name,
                "flashcards": [],
                "total_flashcards": 0,
                "total_documents": len(flashcard_docs),
                "parse_error": "Could not parse flashcards from stored content.",
                "created_at": earliest_created
            }
            if all_tips:
                resp["tips"] = "\n\n---\n\n".join(all_tips)
            return resp

        resp = {
            "subject": subject_name,
            "flashcards": all_flashcards,
            "documents": documents,
            "total_flashcards": len(all_flashcards),
            "total_documents": len(flashcard_docs),
            "created_at": _to_iso(earliest_created),
            "last_reviewed": _to_iso(latest_reviewed),
            "total_review_count": total_reviews
        }
        
        if all_tips:
            resp["tips"] = "\n\n---\n\n".join(all_tips)
        
        if debug:
            resp["document_ids"] = [str(doc.get("_id")) for doc in flashcard_docs]
        
        return resp
    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Error processing list_flashcards")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error processing flashcards: {str(e)}"
        )

@router.get("/subjects")
async def get_flashcard_subjects(current_user: TokenData = Depends(get_current_user)):
    """
    Get all subjects that have flashcards for the current user
    """
    try:
        subjects = await FLASHCARD_COLLECTION.distinct(
            "subject_name",
            {"email_id": current_user["email_id"]}
        )
        
        return {"subjects": subjects,"total_subjects": len(subjects)}
    
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error fetching flashcard subjects: {str(e)}"
        )

@router.post("/mark-reviewed/{subject_name}")
async def mark_flashcards_reviewed(
    subject_name: str,
    current_user: TokenData = Depends(get_current_user)
):
    """
    Mark all flashcards for a subject as reviewed
    (Updates ALL flashcard documents with this subject_name)
    """
    try:
        logger.info(f"mark-reviewed called for subject={subject_name} by user={current_user.get('email_id')}")
        print(f"mark-reviewed called for subject={subject_name} by user={current_user.get('email_id')}")

        filter_obj = {"subject_name": subject_name, "email_id": current_user["email_id"]}

        cursor = FLASHCARD_COLLECTION.find(filter_obj, {"_id": 1, "review_count": 1})
        docs = await cursor.to_list(length=None)
        
        if not docs:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Flashcard set not found"
            )
        for doc in docs:
            if "review_count" in doc:
                rc = doc["review_count"]
                if not isinstance(rc, (int, float)):
                    logger.info(f"Coercing non-numeric review_count to 0 for doc id={doc.get('_id')}")
                    await FLASHCARD_COLLECTION.update_one(
                        {"_id": doc["_id"]},
                        {"$set": {"review_count": 0}}
                    )

        # Update ALL documents for this subject
        update_obj = {
            "$set": {"last_reviewed": datetime.utcnow()},
            "$inc": {"review_count": 1}
        }
        
        logger.info(f"Running update_many with filter={filter_obj} update={update_obj}")
        
        try:
            result = await FLASHCARD_COLLECTION.update_many(filter_obj, update_obj)
        except Exception as e:
            logger.exception(f"Mongo update_many failed for filter={filter_obj}, attempting fallback set")
            try:
                fallback_update = {
                    "$set": {
                        "last_reviewed": datetime.utcnow(),
                        "review_count": 1
                    }
                }
                logger.info(f"Attempting fallback update_many with filter={filter_obj} update={fallback_update}")
                result = await FLASHCARD_COLLECTION.update_many(filter_obj, fallback_update)
            except Exception as fallback_error:
                logger.exception(f"Fallback update failed for filter={filter_obj}")
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Database update failed: {str(e)}"
                )

        if result.matched_count == 0:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Flashcard set not found"
            )

        return {
            "message": "Flashcards marked as reviewed",
            "subject": subject_name,
            "documents_updated": result.modified_count,
            "documents_matched": result.matched_count
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.exception(f"Error updating flashcards for subject={subject_name} user={current_user.get('email_id')}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Error updating flashcards: {str(e)}"
        )
    
@router.delete("/flashcards/{subject_name}")
async def delete_flashcards(subject_name: str, current_user: TokenData = Depends(get_current_user)):
    try:
        email = current_user['email_id']
        delete_flashcards = await FLASHCARD_COLLECTION.delete_many(
            {"subject_name": subject_name, "email_id": email}
        )
        return {"deleted_count": delete_flashcards.deleted_count}
    except Exception as e:
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

@router.delete("/doc/{doc_id}")
async def delete_flashcard_document(doc_id: str, current_user: TokenData = Depends(get_current_user)):
	try:
		# robust email extraction
		email = None
		if isinstance(current_user, dict):
			email = current_user.get("email_id") or current_user.get("email") or current_user.get("sub")
		else:
			email = getattr(current_user, "email_id", None) or getattr(current_user, "email", None) or getattr(current_user, "sub", None)

		# attempt ObjectId, fallback to string id
		try:
			oid = ObjectId(doc_id)
			query = {"_id": oid, "email_id": email}
		except Exception:
			query = {"_id": doc_id, "email_id": email}

		res = await FLASHCARD_COLLECTION.delete_one(query)
		if res.deleted_count:
			return {"deleted_count": res.deleted_count}
		raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Flashcard document not found or not owned by user")
	except HTTPException:
		raise
	except Exception as e:
		logger.exception("Error deleting flashcard document")
		raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))