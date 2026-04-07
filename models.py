from sqlalchemy import Column, String, Text, DateTime, Boolean, ForeignKey, Integer
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import relationship
from datetime import datetime, timedelta
import uuid

Base = declarative_base()

def get_expiry_time():
    return datetime.utcnow() + timedelta(days=7)

class User(Base):
    __tablename__ = "users"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(100), unique=True, nullable=False)
    email = Column(String(255))
    org_id = Column(String(100), nullable=False, default="default", index=True)
    api_key_hash = Column(String(255), nullable=True)  # For API key auth
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    sessions = relationship("UserSession", back_populates="user")
    uploaded_files = relationship("File", back_populates="uploader")

class UserSession(Base):
    __tablename__ = "user_sessions"
    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String(50), unique=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(100), ForeignKey("users.user_id"))
    is_active = Column(Boolean, default=True)
    expires_at = Column(DateTime, default=get_expiry_time)
    created_at = Column(DateTime, default=datetime.utcnow)
    user = relationship("User", back_populates="sessions")
    files = relationship("File", back_populates="session")
    chats = relationship("Chat", back_populates="session")

class File(Base):
    __tablename__ = "files"
    id = Column(Integer, primary_key=True, index=True)
    file_id = Column(String(36), unique=True, index=True, default=lambda: str(uuid.uuid4()))
    user_id = Column(String(100), ForeignKey("users.user_id"))
    session_id = Column(String(36), ForeignKey("user_sessions.session_id"))
    org_id = Column(String(100), nullable=False, default="default", index=True)
    file_name = Column(String(255))
    file_path = Column(String(500))
    file_url = Column(String(500))
    file_type = Column(String(50))
    use_ocr = Column(Boolean, default=False)
    extracted_text = Column(Text)
    text_embedding = Column(Text)
    status = Column(String(50), default="processing")
    is_active = Column(Boolean, default=True)  # Soft-delete flag
    category = Column(String(100), default="Document")
    created_at = Column(DateTime, default=datetime.utcnow)
    uploader = relationship("User", back_populates="uploaded_files")
    session = relationship("UserSession", back_populates="files")
    chats = relationship("Chat", back_populates="file")

class Chat(Base):
    __tablename__ = "chats"
    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(String(100), ForeignKey("users.user_id"))
    session_id = Column(String(36), ForeignKey("user_sessions.session_id"))
    file_id = Column(String(36), ForeignKey("files.file_id"), nullable=True)
    question = Column(Text)
    answer = Column(Text)
    question_embedding = Column(Text)
    used_files = Column(Text)
    timestamp = Column(DateTime, default=datetime.utcnow)
    session = relationship("UserSession", back_populates="chats")
    file = relationship("File", back_populates="chats")

class KnowledgeChunk(Base):
    __tablename__ = "knowledge_chunks"
    id = Column(Integer, primary_key=True, index=True)
    chunk_id = Column(String(36), unique=True, index=True, default=lambda: str(uuid.uuid4()))
    file_id = Column(String(36), ForeignKey("files.file_id"))
    content = Column(Text)
    embedding = Column(Text)
    chunk_index = Column(Integer)
    page_number = Column(Integer, nullable=True) # Structural Reference
    heading = Column(String(500), nullable=True)  # Structural Reference
    created_at = Column(DateTime, default=datetime.utcnow)
    file = relationship("File")