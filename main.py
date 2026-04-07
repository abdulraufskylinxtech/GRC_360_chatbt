# main.py — GRC360 Enterprise Policy AI Assistant API
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Depends, BackgroundTasks, Header
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
import uuid
from datetime import datetime
import os
from typing import Optional, List
import requests as http_requests
import logging
import json
import asyncio

from database import SessionLocal, engine, Base, get_db
import models
import crud
from document_processor import process_document
from chat_chain import setup_smart_llm_chain, setup_default_chain, transform_answer_to_indexed_format
from knowledge_manager import knowledge_manager
from redis_config import redis_manager
from document_cache import document_cache

# Setup logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(
    title="GRC360 Enterprise Policy AI Assistant",
    description="AI-powered multi-policy document analysis with organization scoping, inline citations, and vector search",
    version="4.0.0"
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ══════════════════════════════════════════════════════════
#  REQUEST / RESPONSE MODELS
# ══════════════════════════════════════════════════════════

class UserRequest(BaseModel):
    user_id: str
    email: Optional[str] = None
    org_id: Optional[str] = "default"

class UserResponse(BaseModel):
    user_id: str
    session_id: str
    org_id: str
    message: str
    expires_at: str

class UploadRequest(BaseModel):
    user_id: str
    session_id: str
    file_url: str
    use_ocr: bool = False
    ocr_lang: str = "eng"

class SmartChatRequest(BaseModel):
    user_id: str
    session_id: str
    question: str
    category_filter: Optional[str] = None  # Optional: search only specific category

class ChatResponse(BaseModel):
    user_id: str
    session_id: str
    answer: list
    timestamp: str
    sources: List[str] = []
    used_files: List[str] = []

class UploadResponse(BaseModel):
    file_id: str
    user_id: str
    session_id: str
    message: str
    file_url: str
    file_name: str
    status: str

class FileResponse(BaseModel):
    file_id: str
    user_id: str
    session_id: str
    file_name: str
    file_url: str
    file_type: str
    status: str
    category: Optional[str] = "Document"
    created_at: str

class SessionResponse(BaseModel):
    session_id: str
    user_id: str
    is_active: bool
    expires_at: str
    created_at: str
    file_count: int
    chat_count: int

class OrgDocumentResponse(BaseModel):
    file_id: str
    file_name: str
    file_type: str
    category: str
    status: str
    uploaded_by: str
    created_at: str

class StatsResponse(BaseModel):
    total_users: int
    total_sessions: int
    total_files: int
    active_sessions: int
    vector_store_chunks: Optional[int] = 0


# ══════════════════════════════════════════════════════════
#  AUTHENTICATION MIDDLEWARE
# ══════════════════════════════════════════════════════════

# API key auth is optional — controlled by env var
API_KEY_REQUIRED = os.getenv("REQUIRE_API_KEY", "false").lower() == "true"

async def verify_api_key(x_api_key: Optional[str] = Header(None), db=Depends(get_db)):
    """Verify X-API-Key header if API_KEY_REQUIRED is enabled."""
    if not API_KEY_REQUIRED:
        return None  # Auth disabled — allow all requests
    if not x_api_key:
        raise HTTPException(status_code=401, detail="X-API-Key header required")
    user = crud.verify_api_key(db, x_api_key)
    if not user:
        raise HTTPException(status_code=403, detail="Invalid API key")
    return user


# ══════════════════════════════════════════════════════════
#  HELPERS
# ══════════════════════════════════════════════════════════

def ensure_directories():
    directories = ["uploads", "document_cache", "user_files", "chroma_db"]
    for directory in directories:
        os.makedirs(directory, exist_ok=True)
        logger.info(f" Directory ensured: {directory}")

def download_file_from_url(url: str, save_path: str) -> bool:
    try:
        response = http_requests.get(url, timeout=60)
        if response.status_code == 200:
            with open(save_path, "wb") as f:
                f.write(response.content)
            logger.info(f" File downloaded: {save_path}")
            return True
        else:
            logger.error(f" Download failed: {response.status_code}")
            return False
    except Exception as e:
        logger.error(f" Download error: {str(e)}")
        return False


# ══════════════════════════════════════════════════════════
#  USER REGISTRATION
# ══════════════════════════════════════════════════════════

@app.post("/users/register", response_model=UserResponse)
async def register_user(request: UserRequest, db=Depends(get_db)):
    """Register user with org_id and create a session."""
    try:
        logger.info(f"User registration: {request.user_id} (org: {request.org_id})")

        user = crud.create_or_get_user(db, request.user_id, request.email or "", request.org_id or "default")
        session = crud.create_user_session(db, request.user_id)

        if not session:
            session_id = str(uuid.uuid4())
            session = models.UserSession(
                session_id=session_id,
                user_id=request.user_id,
                is_active=True,
                expires_at=datetime.utcnow() + models.timedelta(days=7)
            )
            db.add(session)
            db.commit()
            db.refresh(session)

        return UserResponse(
            user_id=str(user.user_id),
            session_id=str(session.session_id),
            org_id=str(user.org_id),
            message="User registered and session created successfully",
            expires_at=session.expires_at.isoformat()
        )

    except Exception as e:
        logger.error(f"User registration failed: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Registration failed: {str(e)}")


@app.post("/users/{user_id}/api-key")
async def generate_api_key(user_id: str, db=Depends(get_db)):
    """Generate an API key for a user (for programmatic access)."""
    user = crud.get_user(db, user_id)
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    raw_key = crud.generate_api_key(db, user_id)
    return {
        "user_id": user_id,
        "api_key": raw_key,
        "message": "Store this key securely — it cannot be retrieved again."
    }


@app.get("/users/{user_id}/sessions", response_model=List[SessionResponse])
async def get_user_sessions(user_id: str, db=Depends(get_db)):
    """Get all sessions for a user."""
    try:
        sessions = crud.get_user_sessions(db, user_id)

        session_responses = []
        for session in sessions:
            file_count = db.query(models.File).filter(
                models.File.session_id == session.session_id
            ).count()
            chat_count = db.query(models.Chat).filter(
                models.Chat.session_id == session.session_id
            ).count()

            session_responses.append(SessionResponse(
                session_id=session.session_id,
                user_id=session.user_id,
                is_active=session.is_active and session.expires_at > datetime.utcnow(),
                expires_at=session.expires_at.isoformat(),
                created_at=session.created_at.isoformat(),
                file_count=file_count,
                chat_count=chat_count
            ))

        return session_responses

    except Exception as e:
        logger.error(f"Failed to get sessions: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get sessions: {str(e)}")


# ══════════════════════════════════════════════════════════
#  DOCUMENT UPLOAD
# ══════════════════════════════════════════════════════════

@app.post("/upload")
async def upload_document_url(background_tasks: BackgroundTasks, request: UploadRequest, db=Depends(get_db)):
    """Upload a document from URL."""
    try:
        logger.info(f"URL Upload - User: {request.user_id}")

        if not crud.validate_session(db, request.user_id, request.session_id):
            raise HTTPException(status_code=401, detail="Invalid or expired session")

        # Get user org_id
        org_id = crud.get_user_org_id(db, request.user_id)

        # Extract filename and extension
        from urllib.parse import urlparse, unquote
        parsed_url = urlparse(request.file_url)
        url_path = unquote(parsed_url.path)
        file_name = url_path.split('/')[-1] if url_path.split('/')[-1] else "document"

        ext = os.path.splitext(file_name)[1].lower()
        allowed_types = ['.pdf', '.docx', '.pptx', '.txt']

        # If no valid extension in URL, detect from Content-Disposition or Content-Type
        if ext not in allowed_types:
            try:
                head_resp = http_requests.head(request.file_url, timeout=10, allow_redirects=True)
                content_disp = head_resp.headers.get('Content-Disposition', '')
                content_type = head_resp.headers.get('Content-Type', '')

                if 'filename' in content_disp:
                    import re as re_mod
                    match = re_mod.search(r'filename[*]?=["\']?([^"\';\s]+)', content_disp)
                    if match:
                        file_name = unquote(match.group(1))
                        ext = os.path.splitext(file_name)[1].lower()

                if ext not in allowed_types:
                    type_map = {
                        'application/pdf': '.pdf',
                        'application/vnd.openxmlformats-officedocument.wordprocessingml.document': '.docx',
                        'application/vnd.openxmlformats-officedocument.presentationml.presentation': '.pptx',
                        'text/plain': '.txt'
                    }
                    for mime, fext in type_map.items():
                        if mime in content_type:
                            ext = fext
                            if not file_name.endswith(ext):
                                file_name = file_name + ext
                            break
            except Exception as detect_err:
                logger.warning(f"Could not detect file type from headers: {detect_err}")

        if ext not in allowed_types:
            raise HTTPException(status_code=400, detail=f"File type '{ext}' not supported. Allowed: {allowed_types}")

        # Save file
        user_files_dir = f"user_files/{request.user_id}"
        os.makedirs(user_files_dir, exist_ok=True)
        file_id_str = str(uuid.uuid4())
        permanent_file_path = os.path.abspath(f"{user_files_dir}/{file_id_str}_{file_name}")

        logger.info(f"Downloading file to: {permanent_file_path}")
        success = download_file_from_url(request.file_url, permanent_file_path)

        if not success or not os.path.exists(permanent_file_path) or os.path.getsize(permanent_file_path) == 0:
            raise HTTPException(status_code=400, detail="Failed to download a valid file from URL")

        # Create DB entry with org_id
        db_file = crud.create_file(
            db,
            user_id=request.user_id,
            session_id=request.session_id,
            file_name=file_name,
            file_path=permanent_file_path,
            file_url=request.file_url,
            file_type=ext,
            use_ocr=request.use_ocr,
            org_id=org_id
        )

        # Background processing with org_id
        background_tasks.add_task(
            process_document, db, db_file.file_id, permanent_file_path,
            request.use_ocr, request.file_url, request.ocr_lang, org_id
        )

        return {
            "file_id": db_file.file_id,
            "user_id": request.user_id,
            "message": "File downloaded and processing started."
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Upload failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/upload/file")
async def upload_local_file(
    background_tasks: BackgroundTasks,
    user_id: str = Form(...),
    session_id: str = Form(...),
    use_ocr: bool = Form(False),
    ocr_lang: str = Form("en"),
    file: UploadFile = File(...),
    db=Depends(get_db)
):
    """Upload a local file (PDF, DOCX, PPTX, TXT)."""
    try:
        logger.info(f"Local upload - User: {user_id}, File: {file.filename}")

        if not crud.validate_session(db, user_id, session_id):
            raise HTTPException(status_code=401, detail="Invalid or expired session")

        org_id = crud.get_user_org_id(db, user_id)

        file_name: str = file.filename or "uploaded_file"
        ext: str = os.path.splitext(file_name)[1].lower()
        allowed_types = ['.pdf', '.docx', '.pptx', '.txt']
        if ext not in allowed_types:
            raise HTTPException(status_code=400, detail=f"File type {ext} not supported. Allowed: {allowed_types}")

        user_files_dir = f"user_files/{user_id}"
        os.makedirs(user_files_dir, exist_ok=True)
        file_id_str = str(uuid.uuid4())
        permanent_file_path = os.path.abspath(f"{user_files_dir}/{file_id_str}_{file_name}")

        with open(permanent_file_path, "wb") as f:
            content = await file.read()
            f.write(content)

        if os.path.getsize(permanent_file_path) == 0:
            raise HTTPException(status_code=400, detail="Uploaded file is empty")

        logger.info(f"File saved: {permanent_file_path} ({os.path.getsize(permanent_file_path)} bytes)")

        db_file = crud.create_file(
            db,
            user_id=user_id,
            session_id=session_id,
            file_name=file_name,
            file_path=permanent_file_path,
            file_url=f"local://{permanent_file_path}",
            file_type=ext,
            use_ocr=use_ocr,
            org_id=org_id
        )

        background_tasks.add_task(
            process_document, db, db_file.file_id, permanent_file_path,
            use_ocr, f"local://{permanent_file_path}", ocr_lang, org_id
        )

        return {
            "file_id": db_file.file_id,
            "user_id": user_id,
            "session_id": session_id,
            "message": "File uploaded and processing started.",
            "file_name": file_name,
            "status": "processing"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Local upload failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


# ══════════════════════════════════════════════════════════
#  SMART CHAT (Citation-Aware)
# ══════════════════════════════════════════════════════════

@app.post("/chat/smart", response_model=ChatResponse)
async def smart_chat(request: SmartChatRequest, db=Depends(get_db)):
    """Query across all organization policy documents with inline citations."""
    try:
        if not crud.validate_session(db, request.user_id, request.session_id):
            raise HTTPException(status_code=401, detail="Invalid session")

        logger.info(f"User Query: {request.question}")

        # Get org_id for scoped search
        org_id = crud.get_user_org_id(db, request.user_id)

        # Check greetings
        greetings = ["hi", "hello", "hey", "greetings", "how are you", "who are you", "what's up", "sup", "howdy"]
        is_greeting = request.question.strip().lower() in greetings

        if is_greeting:
            greeting_response = [
                {
                    "answer": "Hello! I'm GRC360 AI Assistant, your enterprise policy companion. I help you find answers across all your organization's policy documents — HR, compliance, risk, and more. How can I assist you today?",
                    "reference": ""
                }
            ]
            crud.create_chat(db, request.user_id, request.session_id, None,
                             request.question, json.dumps(greeting_response),
                             knowledge_manager.get_embedding(request.question), [])
            return ChatResponse(
                user_id=request.user_id, session_id=request.session_id, answer=greeting_response,
                timestamp=datetime.now().isoformat(), sources=[], used_files=[]
            )

        # 1. Perform org-scoped vector search
        relevant_chunks = knowledge_manager.global_search_chunks(
            question=request.question,
            db=db,
            org_id=org_id,
            limit=15,
            category_filter=request.category_filter
        )

        if relevant_chunks:
            context_text = knowledge_manager.build_chunk_context(relevant_chunks)
            used_file_ids = list(set(c["file_id"] for c in relevant_chunks))

            # Build unique source references
            unique_sources = {}
            for c in relevant_chunks:
                cat = c.get('category', 'Document')
                ref = f"{c['file_name']} (Pg {c['page']}, Sec: {c['heading']})"
                if cat not in unique_sources:
                    unique_sources[cat] = set()
                unique_sources[cat].add(ref)

            source_names = [f"{', '.join(list(refs))}" for cat, refs in unique_sources.items()]
            logger.info(f"Retrieval: Found {len(relevant_chunks)} chunks from {len(used_file_ids)} files (org: {org_id})")
        else:
            context_text = "No document context found."
            used_file_ids = []
            source_names = []

        # 2. Build chat history
        chat_history = crud.get_session_chats(db, request.session_id, limit=5)
        history_str = "\n\n".join([f"User: {c.question}\nAI: {c.answer}" for c in reversed(chat_history)])

        # 3. Run LLM chain
        chain = setup_smart_llm_chain(context_text, request.question, history_str, source_names)
        answer = await asyncio.to_thread(chain.invoke, {"question": request.question, "chat_history": history_str})

        # 4. Format response
        answer_output = []

        if isinstance(answer, list) and len(answer) > 0:
            for item in answer:
                if isinstance(item, dict):
                    text = item.get("text", item.get("answer", ""))
                    reference = item.get("reference", "")
                    answer_output.append({
                        "answer": text,
                        "reference": reference
                    })
                else:
                    answer_output.append({
                        "answer": str(item),
                        "reference": ""
                    })
        else:
            answer_str = str(answer) if answer else "This information is not found in the uploaded documents."
            answer_output.append({
                "answer": answer_str,
                "reference": ""
            })

        # Check for empty/invalid responses
        invalid_responses = ["This information is not found in the uploaded documents."]
        answer_str = json.dumps(answer_output)
        if any(ir in answer_str for ir in invalid_responses) or len(used_file_ids) == 0:
            default_chain = setup_default_chain()
            default_answer = await asyncio.to_thread(default_chain.invoke, {})
            answer_output = [{"answer": str(default_answer), "reference": ""}]
            used_file_ids = []
            source_names = []

        # 5. Save chat
        crud.create_chat(db, request.user_id, request.session_id, None,
                         request.question, json.dumps(answer_output),
                         knowledge_manager.get_embedding(request.question), used_file_ids)

        return ChatResponse(
            user_id=request.user_id, session_id=request.session_id, answer=answer_output,
            timestamp=datetime.now().isoformat(), sources=source_names, used_files=used_file_ids
        )

    except Exception as e:
        logger.error(f"Chat failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


# ══════════════════════════════════════════════════════════
#  DOCUMENT MANAGEMENT
# ══════════════════════════════════════════════════════════

@app.get("/sessions/{session_id}/files", response_model=List[FileResponse])
async def get_session_files(session_id: str, user_id: str, db=Depends(get_db)):
    """Get files for a specific session."""
    try:
        if not crud.validate_session(db, user_id, session_id):
            raise HTTPException(status_code=401, detail="Invalid session")

        files = crud.get_session_files(db, session_id)
        return [
            FileResponse(
                file_id=f.file_id,
                user_id=f.user_id,
                session_id=f.session_id,
                file_name=f.file_name,
                file_url=f.file_url or "",
                file_type=f.file_type or "",
                status=f.status,
                category=f.category or "Document",
                created_at=f.created_at.isoformat()
            )
            for f in files
        ]
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get session files: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get files: {str(e)}")


@app.get("/org/{org_id}/documents", response_model=List[OrgDocumentResponse])
async def get_org_documents(org_id: str, category: Optional[str] = None, db=Depends(get_db)):
    """Get all documents for an organization, optionally filtered by category."""
    try:
        files = crud.get_org_documents(db, org_id, category or None)
        return [
            OrgDocumentResponse(
                file_id=f.file_id,
                file_name=f.file_name,
                file_type=f.file_type or "",
                category=f.category or "Document",
                status=f.status,
                uploaded_by=f.user_id,
                created_at=f.created_at.isoformat()
            )
            for f in files
        ]
    except Exception as e:
        logger.error(f"Failed to get org documents: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get documents: {str(e)}")


@app.delete("/documents/{file_id}")
async def delete_document(file_id: str, user_id: str, db=Depends(get_db)):
    """Soft-delete a document and remove it from the vector store."""
    try:
        file = crud.get_file(db, file_id)
        if not file:
            raise HTTPException(status_code=404, detail="File not found")
        if file.user_id != user_id:
            raise HTTPException(status_code=403, detail="Not authorized to delete this file")

        # Remove from ChromaDB
        try:
            from vector_store import delete_by_file_id
            delete_by_file_id(file_id)
        except Exception as chroma_err:
            logger.error(f"ChromaDB delete failed: {chroma_err}")

        # Soft-delete in MySQL
        crud.soft_delete_file(db, file_id)

        return {"message": f"Document {file_id} deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Delete failed: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


# ══════════════════════════════════════════════════════════
#  CHAT HISTORY
# ══════════════════════════════════════════════════════════

@app.get("/sessions/{session_id}/chats")
async def get_session_chats(session_id: str, user_id: str, db=Depends(get_db)):
    """Get chat history for a session."""
    try:
        if not crud.validate_session(db, user_id, session_id):
            raise HTTPException(status_code=401, detail="Invalid session")

        chats = crud.get_session_chats(db, session_id, limit=50)
        return {
            "session_id": session_id,
            "user_id": user_id,
            "total_chats": len(chats),
            "chats": [
                {
                    "question": chat.question,
                    "answer": chat.answer,
                    "timestamp": chat.timestamp.isoformat(),
                    "file_id": chat.file_id
                }
                for chat in reversed(chats)
            ]
        }
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get session chats: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get chats: {str(e)}")


# ══════════════════════════════════════════════════════════
#  STATS & HEALTH
# ══════════════════════════════════════════════════════════

@app.get("/stats", response_model=StatsResponse)
async def get_system_stats(db=Depends(get_db)):
    """Get system statistics including vector store info."""
    try:
        total_users = db.query(models.User).count()
        total_sessions = db.query(models.UserSession).count()
        total_files = db.query(models.File).filter(models.File.is_active == True).count()
        active_sessions = db.query(models.UserSession).filter(
            models.UserSession.is_active == True,
            models.UserSession.expires_at > datetime.utcnow()
        ).count()

        # Get vector store stats
        vector_chunks = 0
        try:
            from vector_store import get_collection_stats
            vs_stats = get_collection_stats()
            vector_chunks = vs_stats.get("total_chunks", 0)
        except Exception:
            pass

        return StatsResponse(
            total_users=total_users,
            total_sessions=total_sessions,
            total_files=total_files,
            active_sessions=active_sessions,
            vector_store_chunks=vector_chunks
        )
    except Exception as e:
        logger.error(f"Failed to get stats: {str(e)}")
        raise HTTPException(status_code=500, detail=f"Failed to get stats: {str(e)}")


@app.get("/health")
async def health_check(db=Depends(get_db)):
    """Health check endpoint."""
    try:
        total_files = db.query(models.File).count()
        total_users = db.query(models.User).count()
        active_sessions = db.query(models.UserSession).filter(
            models.UserSession.is_active == True,
            models.UserSession.expires_at > datetime.utcnow()
        ).count()

        return {
            "status": "healthy",
            "service": "GRC360 Enterprise Policy AI Assistant",
            "timestamp": datetime.now().isoformat(),
            "version": "4.0.0",
            "stats": {
                "total_users": total_users,
                "total_files": total_files,
                "active_sessions": active_sessions
            }
        }
    except Exception as e:
        logger.error(f"Health check failed: {str(e)}")
        return {"status": "error", "message": str(e)}


# ══════════════════════════════════════════════════════════
#  STARTUP
# ══════════════════════════════════════════════════════════

@app.on_event("startup")
async def startup_event():
    """Initialize application on startup."""
    try:
        ensure_directories()

        with engine.connect() as conn:
            logger.info("Database connection successful!")

        if redis_manager.redis_available:
            logger.info("Redis connection successful!")
        else:
            logger.info("Redis not available, using in-memory storage")

        if knowledge_manager.model:
            logger.info("Knowledge manager initialized!")

        # Initialize ChromaDB
        try:
            from vector_store import get_collection_stats
            vs_stats = get_collection_stats()
            logger.info(f"ChromaDB ready: {vs_stats['total_chunks']} chunks indexed")
        except Exception as e:
            logger.warning(f"ChromaDB initialization: {e}")

        # Clean up expired sessions
        expired_count = crud.cleanup_expired_sessions(SessionLocal())
        if expired_count > 0:
            logger.info(f"Cleaned up {expired_count} expired sessions")

        logger.info("GRC360 Enterprise Policy AI Assistant v4.0.0 started!")
        logger.info("Available at: http://127.0.0.1:8000")
        logger.info("Frontend: http://127.0.0.1:8000/app")
        logger.info("API Docs: http://127.0.0.1:8000/docs")
        logger.info("Features: Org scoping, Vector search, Inline citations, Multi-policy RAG")

    except Exception as e:
        logger.error(f"Startup error: {e}")


# ═══ Root redirect to frontend ═══
@app.get("/", include_in_schema=False)
async def root_redirect():
    return RedirectResponse(url="/app/index.html")


# ═══ Serve frontend static files (MUST be LAST) ═══
frontend_dir = os.path.join(os.path.dirname(__file__), "frontend")
if os.path.isdir(frontend_dir):
    app.mount("/app", StaticFiles(directory=frontend_dir, html=True), name="frontend")


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8001)
