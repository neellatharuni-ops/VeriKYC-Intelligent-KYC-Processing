"""Pydantic request and response schemas for VeriKYC API."""
from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class UserOut(BaseModel):
    id: int
    username: str
    email: str
    full_name: str
    role: str
    role_label: str
    branch_name: str
    is_demo: bool


class LoginRequest(BaseModel):
    identifier: str = Field(..., min_length=1, description="Email or username")
    password: str = Field(..., min_length=1)


class DemoLoginRequest(BaseModel):
    role: str = Field(..., pattern="^(kyc_executive|senior_checker)$")


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    auth_notice: str = "NON-PRODUCTION DEMO AUTHENTICATION"
    user: UserOut


class BBoxOut(BaseModel):
    x: float
    y: float
    w: float
    h: float


class ExtractedFieldOut(BaseModel):
    id: int
    field_name: str
    original_value: Optional[str] = None
    current_value: Optional[str] = None
    display_value: Optional[str] = None
    is_masked: bool = False
    confidence: Optional[float] = None
    validation_status: str
    validation_message: Optional[str] = None
    is_flagged: bool
    flag_reason: Optional[str] = None
    page_number: Optional[int] = None
    bbox: Optional[BBoxOut] = None
    is_corrected: bool
    corrected_at: Optional[datetime] = None


class DocumentPageOut(BaseModel):
    id: int
    page_number: int
    image_url: str
    preprocessed_image_url: Optional[str] = None
    width: int
    height: int
    blur_score: Optional[float] = None
    is_blurry: bool
    quality_status: str
    skew_angle: float
    raw_ocr_text: Optional[str] = None
    ocr_mean_confidence: Optional[float] = None


class ValidationResultOut(BaseModel):
    id: int
    rule_code: str
    rule_category: str
    field_name: Optional[str] = None
    passed: bool
    severity: str
    message: str
    created_at: datetime


class CorrectionOut(BaseModel):
    id: int
    field_name: str
    previous_value: Optional[str] = None
    updated_value: Optional[str] = None
    correction_reason: str
    action_type: str
    reviewer_name: str
    created_at: datetime


class DocumentSummaryOut(BaseModel):
    id: int
    document_id: str
    application_id: Optional[str] = None
    original_filename: str
    file_type: str
    file_size_bytes: int
    document_type: str
    predicted_document_type: Optional[str] = None
    classification_confidence: Optional[float] = None
    requires_manual_classification: bool
    processing_status: str
    validation_status: str
    extraction_method: Optional[str] = None
    page_count: int
    is_demo: bool
    demo_case_label: Optional[str] = None
    uploaded_by_name: Optional[str] = None
    assigned_reviewer_name: Optional[str] = None
    upload_duration_ms: Optional[float] = None
    ocr_duration_ms: Optional[float] = None
    validation_duration_ms: Optional[float] = None
    total_duration_ms: Optional[float] = None
    error_message: Optional[str] = None
    uploaded_at: datetime
    processed_at: Optional[datetime] = None


class DocumentDetailOut(DocumentSummaryOut):
    pages: List[DocumentPageOut] = []
    fields: List[ExtractedFieldOut] = []
    validations: List[ValidationResultOut] = []
    corrections: List[CorrectionOut] = []
    structured_json: Dict[str, Any] = {}


class ProcessDocumentRequest(BaseModel):
    manual_document_type: Optional[str] = None
    application_id: Optional[str] = None


class ReviewTaskOut(BaseModel):
    id: int
    document_id: str
    application_id: Optional[str] = None
    document_type: str
    upload_date: datetime
    flagged_fields: List[str]
    review_reason: str
    review_category: str
    priority: str
    assigned_reviewer: Optional[str] = None
    review_status: str
    validation_status: str
    is_demo: bool
    demo_case_label: Optional[str] = None


class CorrectionRequest(BaseModel):
    field_name: str = Field(..., min_length=1)
    updated_value: Optional[str] = None
    correction_reason: str = Field(..., min_length=3, max_length=500)
    action_type: str = Field(default="edit", pattern="^(confirm|edit)$")


class DecisionRequest(BaseModel):
    reason: Optional[str] = Field(default=None, max_length=500)


class AuditLogOut(BaseModel):
    id: int
    audit_id: str
    document_id: str
    field_name: Optional[str] = None
    previous_value: Optional[str] = None
    updated_value: Optional[str] = None
    reviewer: str
    reviewer_role: str
    action_performed: str
    correction_reason: Optional[str] = None
    timestamp: datetime


class SettingItemOut(BaseModel):
    key: str
    value: str
    description: Optional[str] = None
    updated_by: str
    updated_at: datetime


class SettingsUpdateRequest(BaseModel):
    settings: Dict[str, str]
