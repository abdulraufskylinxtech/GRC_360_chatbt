# crud.py — Database operations with org_id support
from sqlalchemy import text
from datetime import datetime, timedelta
from typing import Optional
import models, uuid, json
import hashlib, secrets

# ══════════════════════════════════════════════════════════
#  USER MANAGEMENT
# ══════════════════════════════════════════════════════════

def create_or_get_user(db, user_id: str, email: Optional[str] = None, org_id: str = "default"):
    user = db.query(models.User).filter(models.User.user_id == user_id).first()
    if not user:
        user = models.User(user_id=user_id, email=email, org_id=org_id)
        db.add(user)
        db.commit()
        db.refresh(user)
    elif org_id and org_id != "default" and user.org_id != org_id:
        # Update org_id if provided and different
        user.org_id = org_id
        db.commit()
        db.refresh(user)
    return user


def get_user(db, user_id: str):
    return db.query(models.User).filter(models.User.user_id == user_id).first()


def get_user_org_id(db, user_id: str) -> str:
    """Get the org_id for a user. Returns 'default' if not found."""
    user = db.query(models.User).filter(models.User.user_id == user_id).first()
    return user.org_id if user else "default"


# ══════════════════════════════════════════════════════════
#  API KEY AUTH
# ══════════════════════════════════════════════════════════

def generate_api_key(db, user_id: str) -> str:
    """Generate and store a hashed API key for a user. Returns the raw key."""
    raw_key = f"grc360_{secrets.token_urlsafe(32)}"
    key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
    user = db.query(models.User).filter(models.User.user_id == user_id).first()
    if user:
        user.api_key_hash = key_hash
        db.commit()
    return raw_key


def verify_api_key(db, api_key: str):
    """Verify an API key and return the associated user, or None."""
    if not api_key:
        return None
    key_hash = hashlib.sha256(api_key.encode()).hexdigest()
    return db.query(models.User).filter(models.User.api_key_hash == key_hash).first()


# ══════════════════════════════════════════════════════════
#  SESSION MANAGEMENT
# ══════════════════════════════════════════════════════════

def create_user_session(db, user_id: str):
    session = models.UserSession(session_id=str(uuid.uuid4()), user_id=user_id)
    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def validate_session(db, user_id: str, session_id: str):
    return db.query(models.UserSession).filter(
        models.UserSession.session_id == session_id,
        models.UserSession.user_id == user_id,
        models.UserSession.is_active == True,
        models.UserSession.expires_at > datetime.utcnow()
    ).first() is not None


def get_user_sessions(db, user_id):
    return db.query(models.UserSession).filter(
        models.UserSession.user_id == user_id
    ).all()


def cleanup_expired_sessions(db):
    result = db.execute(
        text("UPDATE user_sessions SET is_active = 0 WHERE expires_at <= NOW() AND is_active = 1")
    )
    db.commit()
    return result.rowcount


# ══════════════════════════════════════════════════════════
#  FILE MANAGEMENT
# ══════════════════════════════════════════════════════════

def create_file(db, user_id, session_id, file_name, file_path, file_url, file_type, use_ocr, org_id="default"):
    db_file = models.File(
        user_id=user_id,
        session_id=session_id,
        org_id=org_id,
        file_name=file_name,
        file_path=file_path,
        file_url=file_url,
        file_type=file_type,
        use_ocr=use_ocr
    )
    db.add(db_file)
    db.commit()
    db.refresh(db_file)
    return db_file


def update_file_status(db, file_id, status, extracted_text=None, embedding=None):
    file = db.query(models.File).filter(models.File.file_id == file_id).first()
    if file:
        file.status = status
        if extracted_text:
            file.extracted_text = extracted_text
        if embedding:
            file.text_embedding = json.dumps(embedding)
        db.commit()
    return file


def get_file(db, file_id: str):
    return db.query(models.File).filter(models.File.file_id == file_id).first()


def get_all_files(db):
    return db.query(models.File).filter(
        models.File.status == "completed",
        models.File.is_active == True
    ).all()


def get_session_files(db, session_id):
    return db.query(models.File).filter(
        models.File.session_id == session_id,
        models.File.is_active == True
    ).all()


def get_org_documents(db, org_id: str, category: Optional[str] = None):
    """Get all active documents for an organization, optionally filtered by category."""
    query = db.query(models.File).filter(
        models.File.org_id == org_id,
        models.File.is_active == True
    )
    if category:
        query = query.filter(models.File.category == category)
    return query.order_by(models.File.created_at.desc()).all()


def soft_delete_file(db, file_id: str) -> bool:
    """Soft-delete a file by setting is_active=False."""
    file = db.query(models.File).filter(models.File.file_id == file_id).first()
    if file:
        file.is_active = False
        db.commit()
        return True
    return False


# ══════════════════════════════════════════════════════════
#  KNOWLEDGE CHUNKS
# ══════════════════════════════════════════════════════════

def create_knowledge_chunk(db, file_id, content, embedding, chunk_index, page_number=None, heading=None):
    chunk = models.KnowledgeChunk(
        file_id=file_id,
        content=content,
        embedding=json.dumps(embedding),
        chunk_index=chunk_index,
        page_number=page_number,
        heading=heading
    )
    db.add(chunk)
    db.commit()
    return chunk


def get_file_chunks(db, file_id: str):
    return db.query(models.KnowledgeChunk).filter(
        models.KnowledgeChunk.file_id == file_id
    ).all()


# ══════════════════════════════════════════════════════════
#  CHAT
# ══════════════════════════════════════════════════════════

def create_chat(db, user_id, session_id, file_id, question, answer, question_embedding=None, used_files=None):
    chat = models.Chat(
        user_id=user_id,
        session_id=session_id,
        file_id=file_id,
        question=question,
        answer=answer,
        question_embedding=json.dumps(question_embedding) if question_embedding else None,
        used_files=json.dumps(used_files) if used_files else None
    )
    db.add(chat)
    db.commit()
    return chat


def get_session_chats(db, session_id, limit=5):
    return db.query(models.Chat).filter(
        models.Chat.session_id == session_id
    ).order_by(models.Chat.timestamp.desc()).limit(limit).all()
