# import os
# import json
# import chromadb
# from database import db
# from datetime import datetime
# from .oauth2 import get_current_user
# from schemas import TokenData, Prompt
# from google import generativeai as genai
# from utils import Embedding, formatter
# from fastapi import APIRouter, HTTPException, status, Depends

# API_KEY = os.getenv("GEMINI_API_KEY")
# HUGGINGFACEHUB_API_TOKEN = os.getenv("HUGGINGFACEHUB_API_TOKEN")

# PDF_COLLECTION = db["pdf_content"]
# LLM_COLLECTION = db["llm_operations"]
# FLASHCARDS_COLLECTION = db["flashcards"]
# MCQ_COLLECTION = db["mcq_questions"]
# SUMMARY_COLLECTION = db["summaries"]

# router = APIRouter(
#     prefix="/llm",
#     tags=["LLM Operations"]
# )

# if not API_KEY:
#     raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED,detail="Gemini API key is not found")
# if not HUGGINGFACEHUB_API_TOKEN:
#     raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED,detail="Hugging Face API key is not set.")

# client = genai.configure(api_key=API_KEY)

# model = genai.GenerativeModel('models/gemma-3-27b-it')

# current_dir = os.getcwd()
# data_folder_path = os.path.join(current_dir,"data")

# chroma_client = chromadb.PersistentClient(path=data_folder_path)
# model_path = "./sentence-transformers/all-mpnet-base-v2"
# local_ef = Embedding.LocalHuggingFaceEmbeddingFunction(model_path=model_path)

# def embedding_function(collection_name,content):
            
#             collection_name = chroma_client.get_or_create_collection(name=collection_name,embedding_function=local_ef)
#             collections = chroma_client.list_collections()
#             print(collections)

#             texts = [doc["content"] for doc in content if "content" in doc]
#             ids = [str(doc["_id"]) for doc in content]
            
#             collection_name.add(
#             ids=ids,
#             documents=texts
#             )
#             print("Added MongoDB documents to ChromaDB successfully!")

#             query = "What does it talk about?"
#             results = collection_name.query(query_texts=[query], n_results=3, include=['documents', 'distances'])
#             retrieved_docs = results['documents'][0]
#             return retrieved_docs

# def summarize_retrieved_docs(retrieved_docs):
#     for i, doc in enumerate(retrieved_docs):
#         response = model.generate_content(
#             f"Summarize the following document in 150 words:\n{doc}"
#         )
#         retrieved_docs[i] = response.text
#     return "\n".join(retrieved_docs)

# def generated_content(summarizer):
#     response = model.generate_content(
#         contents=summarizer
#         )
#     print(response)
#     return response

# @router.post(path='/generate_content/')
# async def generate_response(request: Prompt, current_user: TokenData = Depends(get_current_user)):
    
#     prompt = request.llm_prompt
#     subject_name = request.subject_name
#     email_id = current_user['email_id']
#     type_of_request = request.type_of_request

#     content = await PDF_COLLECTION.find(
#         {'uploaded_by': email_id, 'subject': subject_name},
#         {'content': 1, '_id': 1}
#     ).to_list(length=None)

#     if not content:
#         raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No content found")
    
#     try:
#         if subject_name:

#             retrieved_docs = embedding_function(subject_name,content)
#             summarizer = summarize_retrieved_docs(retrieved_docs)
#             final_prompt = prompt + summarizer
#             response = generated_content(prompt+summarizer)
#             formated_op = formatter.format_llm_output(response.text,type_of_request)

#             if type_of_request == "flashcards":
#                 flashcard_document = {
#                     "pdf_id": content[0]["_id"],
#                     "email_id": email_id,
#                     'prompt': final_prompt,
#                     "subject_name": subject_name,
#                     "flashcards": formated_op,
#                     "created_at": datetime.utcnow()
#                 }
#                 await FLASHCARDS_COLLECTION.insert_one(flashcard_document)
#                 return {'Prompt': final_prompt, 'response': formated_op, 'Status': status.HTTP_200_OK, 'Details': 'Flashcards created successfully'}
#             elif type_of_request == "mcq":
#                 mcq_document = {
#                     "pdf_id": content[0]["_id"],
#                     "email_id": email_id,
#                     'prompt': final_prompt,
#                     "subject_name": subject_name,
#                     "mcq_questions": formated_op,
#                     "created_at": datetime.utcnow()
#                 }
#                 await MCQ_COLLECTION.insert_one(mcq_document)
#                 return {'Prompt': final_prompt, 'Status': status.HTTP_200_OK, 'Details': 'MCQ created successfully view in quiz section'}
#             elif type_of_request == "summary":
#                 summary_document = {
#                     "pdf_id": content[0]["_id"],
#                     "email_id": email_id,
#                     'prompt': final_prompt,
#                     "subject_name": subject_name,
#                     "summary": formated_op,
#                     "created_at": datetime.utcnow()
#                 }
#                 await SUMMARY_COLLECTION.insert_one(summary_document)
#                 return {'Prompt': final_prompt, 'response': formated_op, 'Status': status.HTTP_200_OK, 'Details': 'Summary created successfully'}
#             else:
#                 raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Choose valid Type of Request')
#         else:
#             raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail='Choose valid Subject Name')
    
#     except Exception as e:
#         return HTTPException(status_code=status.HTTP_400_BAD_REQUEST,detail=f"An error {e} occured")
# routers/llm_router.py
import os
import json
import logging
import asyncio
import chromadb
import traceback

from database import db
from .oauth2 import get_current_user
from schemas import TokenData, Prompt
from utils import Embedding, formatter
from google import generativeai as genai
from datetime import datetime, timedelta
from pymongo import errors as pymongo_errors
from typing import Dict, Any, List, Optional
from chromadb.api.models.Collection import Collection
from fastapi import APIRouter, HTTPException, status, Depends


API_KEY = os.getenv("GEMINI_API_KEY")
HUGGINGFACEHUB_API_TOKEN = os.getenv("HUGGINGFACEHUB_API_TOKEN")

if not API_KEY:
    raise RuntimeError("Gemini API key not found. Set GEMINI_API_KEY in environment.")
if not HUGGINGFACEHUB_API_TOKEN:
    raise RuntimeError("Hugging Face API key not found. Set HUGGINGFACEHUB_API_TOKEN in environment.")

PDF_COLLECTION = db["pdf_content"]
LLM_COLLECTION = db["llm_operations"]
FLASHCARDS_COLLECTION = db["flashcards"]
MCQ_COLLECTION = db["mcq_questions"]
SUMMARY_COLLECTION = db["summaries"]

router = APIRouter(prefix="/llm", tags=["LLM Operations"])

genai.configure(api_key=API_KEY)
MODEL_NAME = "models/gemma-3-1b-it"
model = genai.GenerativeModel(MODEL_NAME)

current_dir = os.getcwd()
data_folder_path = os.path.join(current_dir, "data")
chroma_client = chromadb.PersistentClient(path=data_folder_path)

MODEL_PATH = "./sentence-transformers/all-mpnet-base-v2"
local_ef = Embedding.LocalHuggingFaceEmbeddingFunction(model_path=MODEL_PATH)

_chroma_collections_cache: Dict[str, Collection] = {}
_summary_cache: Dict[str, Dict[str, Any]] = {}

SUMMARY_CACHE_TTL = timedelta(minutes=60)

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("llm_router")


async def run_blocking(func, *args, **kwargs):
    """Run blocking function in a threadpool and return result."""
    return await asyncio.to_thread(func, *args, **kwargs)


def _get_or_create_collection_sync(name: str):
    """Sync helper to get or create a chroma collection and cache it."""

    if name in _chroma_collections_cache:
        return _chroma_collections_cache[name]

    try:
        collection = chroma_client.get_or_create_collection(name=name, embedding_function=local_ef)
        _chroma_collections_cache[name] = collection
        logger.info(f"Chroma collection ready: {name}")
        return collection
    except Exception as e:
        logger.exception("Failed to get/create chroma collection")
        raise


async def get_or_create_collection(name: str):
    return await run_blocking(_get_or_create_collection_sync, name)


async def add_documents_to_collection(collection, docs: List[Dict[str, Any]]):
    """
    Add docs to collection. `docs` is list of {"id": str, "document": str, "metadata": {...}}
    This is a best-effort dedup: if id already present, we skip adding that id.
    """
    existing_ids = []
    try:
        res = collection.get(include=["ids"])
        existing_ids = res.get("ids", [])
    except Exception:
        existing_ids = []

    to_add_ids = []
    to_add_documents = []
    to_add_metadatas = []

    for d in docs:
        if d["id"] in existing_ids:
            logger.debug(f"Skipping already-present doc id {d['id']}")
            continue
        to_add_ids.append(d["id"])
        to_add_documents.append(d["document"])
        to_add_metadatas.append(d.get("metadata", {}))

    if not to_add_ids:
        logger.info("No new documents to add to Chroma collection.")
        return

    def _add():
        collection.add(ids=to_add_ids, documents=to_add_documents, metadatas=to_add_metadatas)

    await run_blocking(_add)
    logger.info(f"Added {len(to_add_ids)} new documents to Chroma.")


async def query_collection(collection, query_text: str, n_results: int = 3):
    """Run a chroma query in threadpool."""
    def _query():
        return collection.query(query_texts=[query_text], n_results=n_results, include=["documents", "distances", "metadatas"])
    return await run_blocking(_query)


async def generate_with_gemini(prompt: str, max_output_tokens: int = 512):
    """
    Generate a response from Gemini model using the latest API syntax.
    """
    def _call():
        model = genai.GenerativeModel(MODEL_NAME)
        response = model.generate_content(
            contents=prompt,
            generation_config={"max_output_tokens": max_output_tokens}
        )
        return response

    return await run_blocking(_call)

BASE_SYSTEM_INSTRUCTION = (
    "You are an expert educator and content creator for school students. "
    "Write clear, age-appropriate, and well-structured outputs. "
    "When creating questions or flashcards, ensure answers are accurate and concise."
)

PROMPT_TEMPLATES = {
    "flashcards": (
        BASE_SYSTEM_INSTRUCTION
        + "\n\nCONTEXT:\n{context}\n\n"
        + "TASK: Create flashcards from the above context. For each flashcard provide:\n"
        "- Title (short)\n- Question (clear)\n- Answer (concise, 1-3 sentences)\n- Difficulty level (easy/medium/hard)\n\n"
        "Output as a JSON array of objects: [{\"title\":..., \"question\":..., \"answer\":..., \"difficulty\":...}, ...]."
    ),
    "mcq": (
        BASE_SYSTEM_INSTRUCTION
        + "\n\nCONTEXT:\n{context}\n\n"
        + "TASK: From the context, generate multiple-choice questions (MCQs). "
        "Each question object should include: question, options (4 options), correct_option (index or value), and a short explanation (1-2 sentences).\n\n"
        "Output as a JSON array: [{\"question\":..., \"options\":[...], \"answer\":..., \"explanation\":...}, ...]"
    ),
    "summary": (
        BASE_SYSTEM_INSTRUCTION
        + "\n\nCONTEXT:\n{context}\n\n"
        + "TASK: Produce a clear, structured summary of the context in approximately 150 words. "
        "If the context contains steps or lists, preserve that structure using bullets when appropriate. Output plain text only."
    ),
    # fallback generic
    "generic": BASE_SYSTEM_INSTRUCTION + "\n\nCONTEXT:\n{context}\n\nTASK: {task}\n"
}

async def create_or_get_summary_cache_key(email: str, subject: str) -> str:
    return f"{email}::{subject}"

async def get_cached_summary(email: str, subject: str) -> Optional[str]:
    key = await create_or_get_summary_cache_key(email, subject)
    entry = _summary_cache.get(key)
    if entry and entry["expires_at"] > datetime.utcnow():
        logger.debug("Using cached summary.")
        return entry["summary"]
    _summary_cache.pop(key, None)
    return None


async def set_summary_cache(email: str, subject: str, summary: str):
    key = await create_or_get_summary_cache_key(email, subject)
    _summary_cache[key] = {
        "summary": summary,
        "expires_at": datetime.utcnow() + SUMMARY_CACHE_TTL
    }
    logger.debug("Summary cached.")

async def prepare_documents_for_chroma(content_docs: List[Dict[str, Any]]):
    """
    Convert Mongo documents to the form expected by chroma insertion:
    [{'id': str(_id), 'document': '...text...', 'metadata': {...}}, ...]
    """
    docs = []
    for d in content_docs:
        text = d.get("content", "")
        doc_id = str(d.get("_id"))
        metadata = {"source": d.get("source", "pdf"), "pdf_id": doc_id}
        docs.append({"id": doc_id, "document": text, "metadata": metadata})
    return docs

async def summarize_retrieved_docs_via_gemini(retrieved_docs: List[str]) -> str:
    """
    Join retrieved docs and ask the model to produce a concise 150-word summary.
    Use cache if helpful.
    """
    # combine snippets with separators
    context = "\n\n---\n\n".join(retrieved_docs)
    prompt = (
        BASE_SYSTEM_INSTRUCTION
        + "\n\nCONTEXT SNIPPETS:\n"
        + context
        + "\n\nTASK: Summarize the above snippets into a single coherent summary of approximately 150 words. "
          "Keep it structured and student-friendly. Output plain text only."
    )

    response = await generate_with_gemini(prompt, max_output_tokens=512)
    text = getattr(response, "text", None)
    if not text or not str(text).strip():
        logger.error("Gemini returned empty summary.")
        raise HTTPException(status_code=500, detail="Gemini returned an empty summary.")
    return text.strip()

@router.post("/generate_content/")
async def generate_response(request: Prompt, current_user: TokenData = Depends(get_current_user)):
    """
    Primary endpoint that:
    - loads user's PDF content for a subject
    - stores/queries Chroma embeddings for that subject
    - retrieves top-k docs
    - summarizes them (cached)
    - generates final content for flashcards/mcq/summary using Gemini
    - stores the output into MongoDB and returns the created doc id + response
    """
    email_id = current_user.get("email_id")
    prompt_text: str = request.llm_prompt or ""
    subject_name: str = request.subject_name or ""
    type_of_request: str = request.type_of_request or ""

    if not subject_name:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="subject_name required")
    if type_of_request not in ("flashcards", "mcq", "summary"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="type_of_request must be one of flashcards, mcq, summary")

    try:
        content_cursor = PDF_COLLECTION.find(
            {"uploaded_by": email_id, "subject": subject_name},
            {"content": 1, "_id": 1}
        )
        content = await content_cursor.to_list(length=None)
    except Exception as e:
        logger.exception("MongoDB failure when fetching PDF content")
        raise HTTPException(status_code=500, detail="Failed to fetch content from database")

    if not content:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No content found for this subject")

    try:
        collection = await get_or_create_collection(subject_name)

        docs_for_chroma = await prepare_documents_for_chroma(content)
        await add_documents_to_collection(collection, docs_for_chroma)

        query_text = prompt_text if prompt_text.strip() else "Summarize the main points."
        query_results = await query_collection(collection, query_text, n_results=3)

        retrieved_docs = []
        raw_docs = query_results.get("documents", [])
        if raw_docs:
            if isinstance(raw_docs[0], list):
                retrieved_docs = raw_docs[0]
            else:
                retrieved_docs = raw_docs

        if not retrieved_docs:
            logger.warning("Chroma returned no docs; falling back to original PDFs")
            retrieved_docs = [d["content"] for d in content[:3]]

        cached_summary = await get_cached_summary(email_id, subject_name)
        if cached_summary:
            summarizer = cached_summary
        else:
            summarizer = await summarize_retrieved_docs_via_gemini(retrieved_docs)
            await set_summary_cache(email_id, subject_name, summarizer)

        template = PROMPT_TEMPLATES.get(type_of_request, PROMPT_TEMPLATES["generic"])
        final_prompt = template.format(context=summarizer, task=prompt_text)

        if type_of_request in ("flashcards", "mcq"):
            final_prompt += "\n\nIMPORTANT: Output valid JSON only. No extra commentary."

        response = await generate_with_gemini(final_prompt, max_output_tokens=2048)
        model_text = getattr(response, "text", None)
        if not model_text or not str(model_text).strip():
            logger.error("Gemini returned empty final content")
            raise HTTPException(status_code=500, detail="Gemini returned empty result.")
        
        try:
            formatted_op = formatter.format_llm_output(model_text, type_of_request)
        except Exception as e:
            logger.exception("Formatter failed")
            formatted_op = {"raw_text": model_text, "format_error": str(e)}

        save_doc = {
            "pdf_id": content[0]["_id"],
            "email_id": email_id,
            "prompt": final_prompt,
            "subject_name": subject_name,
            "created_at": datetime.utcnow(),
        }

        if type_of_request == "flashcards":
            save_doc["flashcards"] = formatted_op
            target_coll = FLASHCARDS_COLLECTION
        elif type_of_request == "mcq":
            save_doc["mcq_questions"] = formatted_op
            target_coll = MCQ_COLLECTION
        else:
            save_doc["summary"] = formatted_op
            target_coll = SUMMARY_COLLECTION

        insert_result = await target_coll.insert_one(save_doc)
        created_id = str(insert_result.inserted_id)

        try:
            llm_entry = {
                "email_id": email_id,
                "subject_name": subject_name,
                "type": type_of_request,
                "prompt_preview": (final_prompt[:1000] + "...") if len(final_prompt) > 1000 else final_prompt,
                "created_at": datetime.utcnow(),
                "ref_id": created_id
            }
            await LLM_COLLECTION.insert_one(llm_entry)
        except Exception:
            logger.exception("Failed to log LLM operation (non-fatal)")

        return {
            "status": "success",
            "created_id": created_id,
            "type": type_of_request,
            "response_preview": (formatted_op if isinstance(formatted_op, str) else str(formatted_op))[:1500],
            "details": f"{type_of_request} created successfully"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.exception("Unhandled exception in generate_response")
        tb = traceback.format_exc()
        raise HTTPException(status_code=500, detail=f"An internal error occurred: {e}\n{tb[:2000]}")
