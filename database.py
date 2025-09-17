"""
Database integration for Financial Document Analyzer

Provides SQLite/PostgreSQL support for storing:
- Analysis results
- User data
- File metadata
- Task history

Usage:
    # Initialize database
    from database import init_database, SessionLocal
    init_database()
    
    # Use in FastAPI endpoints
    db = SessionLocal()
    result = create_analysis_record(db, ...)
"""

import os
from datetime import datetime
from typing import Optional, List
from sqlalchemy import create_engine, Column, Integer, String, DateTime, Text, Float, Boolean
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from pydantic import BaseModel
import json

# Database configuration
DATABASE_URL = os.getenv('DATABASE_URL', 'sqlite:///./financial_analyzer.db')

# Create engine
engine = create_engine(
    DATABASE_URL,
    # SQLite specific settings
    connect_args={"check_same_thread": False} if "sqlite" in DATABASE_URL else {}
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


# Database Models
class User(Base):
    """User model for storing user information."""
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String, unique=True, index=True, nullable=False)
    email = Column(String, unique=True, index=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    is_active = Column(Boolean, default=True)
    api_key = Column(String, unique=True, index=True)  # For API authentication


class AnalysisResult(Base):
    """Model for storing financial document analysis results."""
    __tablename__ = "analysis_results"

    id = Column(Integer, primary_key=True, index=True)
    task_id = Column(String, unique=True, index=True)  # Celery task ID
    user_id = Column(Integer, index=True, nullable=True)  # Link to user
    
    # File information
    original_filename = Column(String, nullable=False)
    file_size_bytes = Column(Integer)
    file_hash = Column(String, index=True)  # For deduplication
    
    # Analysis parameters
    query = Column(Text, nullable=False)
    analysis_type = Column(String, default="financial_document")
    
    # Results
    analysis_result = Column(Text)  # JSON-encoded analysis result
    executive_summary = Column(Text)
    investment_rating = Column(String)  # Buy/Hold/Sell
    risk_level = Column(String)  # Low/Medium/High
    confidence_score = Column(Float)  # 0-100
    
    # Metadata
    processing_time_seconds = Column(Float)
    status = Column(String, default="pending")  # pending/processing/completed/failed
    error_message = Column(Text, nullable=True)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
    
    # Additional metadata (JSON field)
    metadata = Column(Text)  # JSON-encoded additional data


class FileMetadata(Base):
    """Model for storing uploaded file metadata."""
    __tablename__ = "file_metadata"

    id = Column(Integer, primary_key=True, index=True)
    filename = Column(String, nullable=False)
    original_name = Column(String, nullable=False)
    file_path = Column(String, nullable=False)
    file_hash = Column(String, index=True, unique=True)
    file_size_bytes = Column(Integer)
    mime_type = Column(String)
    
    # Upload info
    uploaded_by = Column(Integer, nullable=True)  # User ID
    uploaded_at = Column(DateTime, default=datetime.utcnow)
    is_temporary = Column(Boolean, default=True)
    expires_at = Column(DateTime, nullable=True)
    
    # Processing status
    is_processed = Column(Boolean, default=False)
    processing_errors = Column(Text, nullable=True)


# Pydantic models for API
class UserCreate(BaseModel):
    username: str
    email: str


class UserResponse(BaseModel):
    id: int
    username: str
    email: str
    created_at: datetime
    is_active: bool
    
    class Config:
        from_attributes = True


class AnalysisResultCreate(BaseModel):
    task_id: Optional[str] = None
    user_id: Optional[int] = None
    original_filename: str
    file_size_bytes: int
    file_hash: Optional[str] = None
    query: str
    analysis_type: str = "financial_document"


class AnalysisResultUpdate(BaseModel):
    analysis_result: Optional[str] = None
    executive_summary: Optional[str] = None
    investment_rating: Optional[str] = None
    risk_level: Optional[str] = None
    confidence_score: Optional[float] = None
    processing_time_seconds: Optional[float] = None
    status: str = "completed"
    error_message: Optional[str] = None
    completed_at: Optional[datetime] = None
    metadata: Optional[str] = None


class AnalysisResultResponse(BaseModel):
    id: int
    task_id: Optional[str]
    original_filename: str
    query: str
    status: str
    investment_rating: Optional[str]
    risk_level: Optional[str]
    confidence_score: Optional[float]
    created_at: datetime
    completed_at: Optional[datetime]
    
    class Config:
        from_attributes = True


# Database operations
def init_database():
    """Initialize the database and create all tables."""
    Base.metadata.create_all(bind=engine)
    print("Database initialized successfully")


def get_db():
    """Dependency to get database session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# User operations
def create_user(db: Session, user: UserCreate) -> User:
    """Create a new user."""
    import secrets
    
    db_user = User(
        username=user.username,
        email=user.email,
        api_key=secrets.token_urlsafe(32)
    )
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user


def get_user_by_email(db: Session, email: str) -> Optional[User]:
    """Get user by email."""
    return db.query(User).filter(User.email == email).first()


def get_user_by_api_key(db: Session, api_key: str) -> Optional[User]:
    """Get user by API key."""
    return db.query(User).filter(User.api_key == api_key).first()


# Analysis operations
def create_analysis_record(db: Session, analysis: AnalysisResultCreate) -> AnalysisResult:
    """Create a new analysis result record."""
    db_analysis = AnalysisResult(**analysis.dict())
    db.add(db_analysis)
    db.commit()
    db.refresh(db_analysis)
    return db_analysis


def update_analysis_result(db: Session, task_id: str, update: AnalysisResultUpdate) -> Optional[AnalysisResult]:
    """Update an existing analysis result."""
    db_analysis = db.query(AnalysisResult).filter(AnalysisResult.task_id == task_id).first()
    if not db_analysis:
        return None
    
    for key, value in update.dict(exclude_unset=True).items():
        setattr(db_analysis, key, value)
    
    if update.status == "completed" and not db_analysis.completed_at:
        db_analysis.completed_at = datetime.utcnow()
    
    db.commit()
    db.refresh(db_analysis)
    return db_analysis


def get_analysis_by_task_id(db: Session, task_id: str) -> Optional[AnalysisResult]:
    """Get analysis result by task ID."""
    return db.query(AnalysisResult).filter(AnalysisResult.task_id == task_id).first()


def get_user_analyses(db: Session, user_id: int, limit: int = 100) -> List[AnalysisResult]:
    """Get all analyses for a user."""
    return db.query(AnalysisResult).filter(
        AnalysisResult.user_id == user_id
    ).order_by(AnalysisResult.created_at.desc()).limit(limit).all()


def get_analyses_by_file_hash(db: Session, file_hash: str) -> List[AnalysisResult]:
    """Get analyses for the same file (deduplication)."""
    return db.query(AnalysisResult).filter(AnalysisResult.file_hash == file_hash).all()


# File operations
def create_file_metadata(db: Session, filename: str, original_name: str, 
                        file_path: str, file_hash: str, file_size: int,
                        user_id: Optional[int] = None, is_temporary: bool = True) -> FileMetadata:
    """Create file metadata record."""
    expires_at = None
    if is_temporary:
        from datetime import timedelta
        expires_at = datetime.utcnow() + timedelta(hours=24)  # Files expire in 24 hours
    
    db_file = FileMetadata(
        filename=filename,
        original_name=original_name,
        file_path=file_path,
        file_hash=file_hash,
        file_size_bytes=file_size,
        uploaded_by=user_id,
        is_temporary=is_temporary,
        expires_at=expires_at,
        mime_type="application/pdf"
    )
    db.add(db_file)
    db.commit()
    db.refresh(db_file)
    return db_file


def get_file_by_hash(db: Session, file_hash: str) -> Optional[FileMetadata]:
    """Get file metadata by hash."""
    return db.query(FileMetadata).filter(FileMetadata.file_hash == file_hash).first()


def cleanup_expired_files(db: Session) -> int:
    """Clean up expired temporary files."""
    now = datetime.utcnow()
    expired_files = db.query(FileMetadata).filter(
        FileMetadata.is_temporary == True,
        FileMetadata.expires_at < now
    ).all()
    
    cleaned = 0
    for file_meta in expired_files:
        try:
            if os.path.exists(file_meta.file_path):
                os.remove(file_meta.file_path)
            db.delete(file_meta)
            cleaned += 1
        except Exception as e:
            print(f"Error cleaning up file {file_meta.file_path}: {e}")
    
    if cleaned > 0:
        db.commit()
    
    return cleaned


# Utility functions
def calculate_file_hash(content: bytes) -> str:
    """Calculate SHA-256 hash of file content."""
    import hashlib
    return hashlib.sha256(content).hexdigest()


def extract_analysis_summary(analysis_text: str) -> dict:
    """Extract key information from analysis text for database storage."""
    # This is a simplified extraction - could be enhanced with NLP
    result = {
        "executive_summary": "",
        "investment_rating": None,
        "risk_level": None,
        "confidence_score": None
    }
    
    text_lower = analysis_text.lower()
    
    # Extract investment rating
    if "strong buy" in text_lower or "buy" in text_lower:
        result["investment_rating"] = "Buy"
    elif "hold" in text_lower:
        result["investment_rating"] = "Hold"
    elif "sell" in text_lower:
        result["investment_rating"] = "Sell"
    
    # Extract risk level
    if "high risk" in text_lower:
        result["risk_level"] = "High"
    elif "low risk" in text_lower:
        result["risk_level"] = "Low"
    else:
        result["risk_level"] = "Medium"
    
    # Extract summary (first 500 characters)
    lines = analysis_text.split('\n')
    summary_lines = [line.strip() for line in lines if line.strip()][:5]
    result["executive_summary"] = ' '.join(summary_lines)[:500]
    
    return result


if __name__ == "__main__":
    # Initialize database when run directly
    init_database()
    print("Database setup completed!")
