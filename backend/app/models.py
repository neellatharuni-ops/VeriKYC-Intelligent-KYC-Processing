"""SQLAlchemy ORM models for VeriKYC."""
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from .database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(64), unique=True, nullable=False, index=True)
    email = Column(String(120), unique=True, nullable=False, index=True)
    full_name = Column(String(120), nullable=False)
    role = Column(String(32), nullable=False)  # "kyc_executive" | "senior_checker"
    password_hash = Column(String(256), nullable=False)
    branch_name = Column(String(120), default="Kurnool Main Branch")
    is_demo = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)


class Document(Base):
    __tablename__ = "documents"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(String(32), unique=True, nullable=False, index=True)
    application_id = Column(String(64), nullable=True, index=True)
    original_filename = Column(String(255), nullable=False)
    stored_path = Column(String(512), nullable=False)
    file_type = Column(String(16), nullable=False)
    file_size_bytes = Column(Integer, nullable=False, default=0)

    document_type = Column(String(64), nullable=False, default="Unclassified")
    predicted_document_type = Column(String(64), nullable=True)
    classification_confidence = Column(Float, nullable=True)
    classification_manual_override = Column(Boolean, default=False)
    requires_manual_classification = Column(Boolean, default=False)

    processing_status = Column(String(32), nullable=False, default="uploaded")
    validation_status = Column(String(32), nullable=False, default="PENDING")
    extraction_method = Column(String(128), nullable=True)
    page_count = Column(Integer, default=1)

    is_demo = Column(Boolean, default=False, index=True)
    demo_case_label = Column(String(128), nullable=True)

    uploaded_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    assigned_reviewer_id = Column(Integer, ForeignKey("users.id"), nullable=True)

    upload_duration_ms = Column(Float, nullable=True)
    ocr_duration_ms = Column(Float, nullable=True)
    validation_duration_ms = Column(Float, nullable=True)
    total_duration_ms = Column(Float, nullable=True)
    error_message = Column(Text, nullable=True)

    uploaded_at = Column(DateTime(timezone=True), default=utcnow, index=True)
    processed_at = Column(DateTime(timezone=True), nullable=True)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    uploaded_by = relationship("User", foreign_keys=[uploaded_by_id])
    assigned_reviewer = relationship("User", foreign_keys=[assigned_reviewer_id])
    pages = relationship("DocumentPage", back_populates="document", cascade="all, delete-orphan")
    fields = relationship("ExtractedField", back_populates="document", cascade="all, delete-orphan")
    validations = relationship("ValidationResult", back_populates="document", cascade="all, delete-orphan")
    review_task = relationship("ReviewTask", back_populates="document", uselist=False, cascade="all, delete-orphan")
    corrections = relationship("Correction", back_populates="document", cascade="all, delete-orphan")
    audit_logs = relationship("AuditLog", back_populates="document", cascade="all, delete-orphan")


class DocumentPage(Base):
    __tablename__ = "document_pages"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    page_number = Column(Integer, nullable=False, default=1)
    original_image_path = Column(String(512), nullable=False)
    preprocessed_image_path = Column(String(512), nullable=True)
    width = Column(Integer, nullable=False, default=0)
    height = Column(Integer, nullable=False, default=0)
    blur_score = Column(Float, nullable=True)
    is_blurry = Column(Boolean, default=False)
    quality_status = Column(String(32), default="unknown")
    skew_angle = Column(Float, default=0.0)
    raw_ocr_text = Column(Text, nullable=True)
    original_ocr_text = Column(Text, nullable=True)
    preprocessed_ocr_text = Column(Text, nullable=True)
    selected_preprocessing = Column(String(64), nullable=True)
    detected_language = Column(String(32), nullable=True)
    ocr_diagnostics_json = Column(Text, nullable=True)
    ocr_mean_confidence = Column(Float, nullable=True)

    document = relationship("Document", back_populates="pages")


class ExtractedField(Base):
    __tablename__ = "extracted_fields"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    field_name = Column(String(64), nullable=False)
    original_value = Column(Text, nullable=True)
    current_value = Column(Text, nullable=True)
    confidence = Column(Float, nullable=True)  # None when unavailable — never fabricated
    validation_status = Column(String(32), nullable=False, default="missing")
    validation_message = Column(Text, nullable=True)
    is_flagged = Column(Boolean, default=False)
    flag_reason = Column(Text, nullable=True)
    page_number = Column(Integer, nullable=True)
    # Normalized [0..1] bounding box coordinates from real OCR boxes (None if unavailable)
    bbox_x = Column(Float, nullable=True)
    bbox_y = Column(Float, nullable=True)
    bbox_w = Column(Float, nullable=True)
    bbox_h = Column(Float, nullable=True)
    is_corrected = Column(Boolean, default=False)
    corrected_by_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    corrected_at = Column(DateTime(timezone=True), nullable=True)

    document = relationship("Document", back_populates="fields")
    corrected_by = relationship("User", foreign_keys=[corrected_by_id])


class ValidationResult(Base):
    __tablename__ = "validation_results"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    rule_code = Column(String(64), nullable=False)
    rule_category = Column(String(32), nullable=False)
    field_name = Column(String(64), nullable=True)
    passed = Column(Boolean, nullable=False, default=False)
    severity = Column(String(16), nullable=False, default="info")
    message = Column(Text, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    document = relationship("Document", back_populates="validations")


class ReviewTask(Base):
    __tablename__ = "review_tasks"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    priority = Column(String(16), nullable=False, default="Medium")
    flagged_fields = Column(String(255), nullable=False, default="")
    review_reason = Column(Text, nullable=False)
    review_category = Column(String(64), nullable=False, default="low_confidence")
    status = Column(String(32), nullable=False, default="pending")
    assigned_reviewer_id = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)

    document = relationship("Document", back_populates="review_task")
    assigned_reviewer = relationship("User", foreign_keys=[assigned_reviewer_id])


class Correction(Base):
    __tablename__ = "corrections"

    id = Column(Integer, primary_key=True, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    field_name = Column(String(64), nullable=False)
    previous_value = Column(Text, nullable=True)
    updated_value = Column(Text, nullable=True)
    correction_reason = Column(Text, nullable=False)
    action_type = Column(String(32), nullable=False, default="edit")
    reviewer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    document = relationship("Document", back_populates="corrections")
    reviewer = relationship("User", foreign_keys=[reviewer_id])


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, index=True)
    audit_id = Column(String(32), unique=True, nullable=False, index=True)
    document_id = Column(Integer, ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True)
    field_name = Column(String(64), nullable=True)
    previous_value = Column(Text, nullable=True)
    updated_value = Column(Text, nullable=True)
    reviewer_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    reviewer_name = Column(String(120), nullable=False)
    reviewer_role = Column(String(32), nullable=False)
    action_performed = Column(String(64), nullable=False)
    correction_reason = Column(Text, nullable=True)
    timestamp = Column(DateTime(timezone=True), default=utcnow, index=True)

    document = relationship("Document", back_populates="audit_logs")
    reviewer = relationship("User", foreign_keys=[reviewer_id])


class AppSetting(Base):
    __tablename__ = "app_settings"

    key = Column(String(64), primary_key=True)
    value = Column(String(256), nullable=False)
    description = Column(Text, nullable=True)
    updated_by = Column(String(64), default="system")
    updated_at = Column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
