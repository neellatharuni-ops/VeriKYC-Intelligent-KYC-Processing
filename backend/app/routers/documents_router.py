"""Document upload, processing, listing, detail, reveal, and export endpoints."""
import csv
import io
import json
from pathlib import Path
import time
from typing import List, Optional
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, UploadFile, File, Form, status
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from sqlalchemy.orm import Session

from ..auth import (
    ROLE_KYC_EXECUTIVE,
    ROLE_SENIOR_CHECKER,
    decode_access_token,
    get_current_user,
    require_roles,
)
from ..config import ALLOWED_EXTENSIONS, MAX_FILE_SIZE_MB, UPLOAD_DIR
from ..database import get_db
from ..models import AppSetting, Document, DocumentPage, User
from ..schemas import ProcessDocumentRequest
from ..services.audit_service import record_audit_event
from ..services.masking import mask_field_value
from ..services.pipeline import process_document_pipeline
from ..services.serializers import (
    build_structured_json,
    serialize_document_detail,
    serialize_document_summary,
)

router = APIRouter(prefix="/api/documents", tags=["Documents"])


def _generate_doc_id(db: Session) -> str:
    base = 1001 + db.query(Document).count()
    candidate = f"KYC-{base}"
    while db.query(Document).filter(Document.document_id == candidate).first():
        base += 1
        candidate = f"KYC-{base}"
    return candidate


def _get_max_upload_bytes(db: Session) -> int:
    row = db.query(AppSetting).filter(AppSetting.key == "max_file_size_mb").first()
    try:
        mb = int(row.value) if row else MAX_FILE_SIZE_MB
    except ValueError:
        mb = MAX_FILE_SIZE_MB
    return max(1, mb) * 1024 * 1024


def _extract_bearer(request: Request) -> str:
    auth = request.headers.get("Authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


@router.post("/upload")
async def upload_documents(
    files: List[UploadFile] = File(...),
    application_id: Optional[str] = Form(default=None),
    manual_document_type: Optional[str] = Form(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not files:
        raise HTTPException(status_code=400, detail="No files provided for upload.")

    max_bytes = _get_max_upload_bytes(db)
    uploaded_docs = []
    errors = []

    for upload_file in files:
        t0 = time.perf_counter()
        filename = Path(upload_file.filename or "document").name
        ext = Path(filename).suffix.lower().lstrip(".")
        if ext not in ALLOWED_EXTENSIONS:
            errors.append(
                {
                    "filename": filename,
                    "error": f"Unsupported file type '.{ext}'. Allowed: PDF, JPG, JPEG, PNG.",
                }
            )
            continue

        content = await upload_file.read()
        if not content:
            errors.append({"filename": filename, "error": "Uploaded file is empty (0 bytes)."})
            continue

        if len(content) > max_bytes:
            errors.append(
                {
                    "filename": filename,
                    "error": f"File exceeds maximum allowed size ({max_bytes // (1024 * 1024)} MB).",
                }
            )
            continue

        doc_id = _generate_doc_id(db)
        safe_name = f"{doc_id}_{uuid.uuid4().hex[:8]}.{ext}"
        dest_path = UPLOAD_DIR / safe_name
        dest_path.write_bytes(content)

        doc = Document(
            document_id=doc_id,
            application_id=(application_id.strip() if application_id else None) or None,
            original_filename=filename,
            stored_path=str(dest_path),
            file_type=ext,
            file_size_bytes=len(content),
            document_type=manual_document_type.strip() if manual_document_type else "Unclassified",
            classification_manual_override=bool(manual_document_type and manual_document_type.strip()),
            processing_status="uploaded",
            validation_status="PENDING",
            is_demo=False,
            uploaded_by_id=current_user.id,
            upload_duration_ms=round((time.perf_counter() - t0) * 1000.0, 2),
        )
        db.add(doc)
        db.flush()

        record_audit_event(
            db,
            document_db_id=doc.id,
            user=current_user,
            action_performed="DOCUMENT_UPLOADED",
            updated_value=filename,
            correction_reason="Uploaded for KYC processing.",
        )
        db.commit()
        db.refresh(doc)
        uploaded_docs.append(serialize_document_summary(doc))

    if not uploaded_docs and errors:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=errors[0]["error"],
        )

    return {"uploaded": uploaded_docs, "errors": errors}


@router.post("/{document_id}/process")
def process_document(
    document_id: str,
    payload: Optional[ProcessDocumentRequest] = None,
    request: Request = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc = db.query(Document).filter(Document.document_id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document '{document_id}' not found.")

    manual_type = payload.manual_document_type if payload else None
    app_id = payload.application_id if payload else None
    processed = process_document_pipeline(
        db,
        doc,
        current_user,
        manual_document_type=manual_type,
        application_id=app_id,
    )
    token = _extract_bearer(request) if request else ""
    return serialize_document_detail(processed, mask_sensitive=True, token=token)


@router.get("")
def list_documents(
    search: Optional[str] = None,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    category: Optional[str] = None,
    demo_only: Optional[bool] = None,
    sort_by: str = "uploaded_at",
    sort_dir: str = "desc",
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(Document)
    if search:
        term = f"%{search.strip()}%"
        q = q.filter(
            (Document.document_id.ilike(term))
            | (Document.original_filename.ilike(term))
            | (Document.document_type.ilike(term))
            | (Document.application_id.ilike(term))
        )
    if status_filter and status_filter.lower() != "all":
        q = q.filter(Document.validation_status == status_filter)
    if category and category.lower() != "all":
        q = q.filter(Document.document_type == category)
    if demo_only is True:
        q = q.filter(Document.is_demo == True)  # noqa: E712
    elif demo_only is False:
        q = q.filter(Document.is_demo == False)  # noqa: E712

    sort_col = getattr(Document, sort_by, Document.uploaded_at)
    q = q.order_by(sort_col.desc() if sort_dir.lower() == "desc" else sort_col.asc())

    total = q.count()
    items = q.offset((page - 1) * page_size).limit(page_size).all()

    return {
        "items": [serialize_document_summary(d) for d in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/export/csv")
def export_documents_csv(
    mask: bool = True,
    status_filter: Optional[str] = Query(default=None, alias="status"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not mask and current_user.role != ROLE_SENIOR_CHECKER:
        raise HTTPException(
            status_code=403,
            detail="Only Senior KYC Checker can export unmasked identity numbers.",
        )

    q = db.query(Document).order_by(Document.uploaded_at.desc())
    if status_filter and status_filter.lower() != "all":
        q = q.filter(Document.validation_status == status_filter)
    docs = q.all()

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "Document ID",
            "Application ID",
            "Document Type",
            "Full Name",
            "Date of Birth",
            "Document Date",
            "ID Number",
            "Address",
            "Validation Status",
            "Processing Status",
            "Is Demo",
            "Uploaded At",
            "Processed At",
        ]
    )

    for d in docs:
        by_name = {f.field_name: f.current_value for f in d.fields}
        writer.writerow(
            [
                d.document_id,
                d.application_id or "",
                d.document_type,
                by_name.get("full_name") or "",
                by_name.get("date_of_birth") or "",
                by_name.get("document_date") or "",
                mask_field_value("id_number", by_name.get("id_number"), mask_sensitive=mask) or "",
                by_name.get("address") or "",
                d.validation_status,
                d.processing_status,
                "DEMO DATA" if d.is_demo else "REAL",
                d.uploaded_at.isoformat() if d.uploaded_at else "",
                d.processed_at.isoformat() if d.processed_at else "",
            ]
        )

    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="verikyc_documents_export.csv"'},
    )


@router.get("/{document_id}")
def get_document_detail(
    document_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc = db.query(Document).filter(Document.document_id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document '{document_id}' not found.")
    token = _extract_bearer(request)
    return serialize_document_detail(doc, mask_sensitive=True, token=token)


@router.post("/{document_id}/reveal")
def reveal_sensitive_fields(
    document_id: str,
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    doc = db.query(Document).filter(Document.document_id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document '{document_id}' not found.")

    record_audit_event(
        db,
        document_db_id=doc.id,
        user=current_user,
        action_performed="SENSITIVE_ID_REVEALED",
        field_name="id_number",
        correction_reason="Controlled UI reveal requested by authenticated staff.",
    )
    db.commit()
    token = _extract_bearer(request)
    return serialize_document_detail(doc, mask_sensitive=False, token=token)


@router.get("/{document_id}/pages/{page_number}/image")
def get_document_page_image(
    document_id: str,
    page_number: int,
    variant: str = "original",
    token: Optional[str] = None,
    request: Request = None,
    db: Session = Depends(get_db),
):
    # Accept Bearer header OR ?token= for <img> tags
    bearer = _extract_bearer(request) if request else ""
    tok = bearer or (token or "")
    if not tok:
        raise HTTPException(status_code=401, detail="Authentication token required to view document page.")
    payload = decode_access_token(tok)
    user = db.query(User).filter(User.id == payload.get("sub")).first()
    if not user:
        raise HTTPException(status_code=401, detail="Invalid session.")

    doc = db.query(Document).filter(Document.document_id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail="Document not found.")

    page = (
        db.query(DocumentPage)
        .filter(DocumentPage.document_id == doc.id, DocumentPage.page_number == page_number)
        .first()
    )
    if not page:
        raise HTTPException(status_code=404, detail="Page image not found.")

    img_path = (
        Path(page.preprocessed_image_path)
        if variant == "preprocessed" and page.preprocessed_image_path
        else Path(page.original_image_path)
    )
    if not img_path.exists():
        raise HTTPException(status_code=404, detail="Rendered page image file missing on disk.")

    return FileResponse(str(img_path), media_type="image/png")


@router.get("/{document_id}/export/json")
def export_document_json(
    document_id: str,
    mask: bool = True,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    if not mask and current_user.role != ROLE_SENIOR_CHECKER:
        raise HTTPException(
            status_code=403,
            detail="Only Senior KYC Checker can export unmasked identity numbers.",
        )

    doc = db.query(Document).filter(Document.document_id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document '{document_id}' not found.")

    payload = build_structured_json(doc, mask_sensitive=mask)
    return JSONResponse(
        content=payload,
        headers={
            "Content-Disposition": f'attachment; filename="{doc.document_id}_structured.json"'
        },
    )


@router.delete("/{document_id}")
def delete_document(
    document_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles([ROLE_SENIOR_CHECKER])),
):
    doc = db.query(Document).filter(Document.document_id == document_id).first()
    if not doc:
        raise HTTPException(status_code=404, detail=f"Document '{document_id}' not found.")

    stored = Path(doc.stored_path)
    if stored.exists() and not doc.is_demo:
        stored.unlink(missing_ok=True)
    db.delete(doc)
    db.commit()
    return {"status": "deleted", "document_id": document_id}
