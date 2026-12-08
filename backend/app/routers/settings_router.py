"""Application Settings endpoints with RBAC protection on critical settings."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..auth import ROLE_SENIOR_CHECKER, get_current_user, require_roles
from ..config import (
    DEFAULT_BLUR_THRESHOLD,
    DEFAULT_CONFIDENCE_THRESHOLD,
    MAX_FILE_SIZE_MB,
    OCR_LANG,
    SUPPORTED_CATEGORIES,
)
from ..database import get_db
from ..models import AppSetting, User
from ..schemas import SettingsUpdateRequest

router = APIRouter(prefix="/api/settings", tags=["Settings"])

DEFAULT_SETTINGS = {
    "confidence_threshold": (
        str(DEFAULT_CONFIDENCE_THRESHOLD),
        "Minimum OCR field confidence (%) before routing to human review.",
    ),
    "blur_threshold": (
        str(DEFAULT_BLUR_THRESHOLD),
        "Minimum Laplacian sharpness variance before flagging scan as blurry.",
    ),
    "max_file_size_mb": (
        str(MAX_FILE_SIZE_MB),
        "Maximum allowed upload size per document in megabytes.",
    ),
    "mask_exports_by_default": (
        "true",
        "Mask sensitive ID numbers in JSON and CSV exports by default.",
    ),
    "ocr_lang": (
        OCR_LANG,
        "Configured Tesseract OCR language pack (e.g., eng or eng+tel when Telugu traineddata is installed).",
    ),
}


def seed_default_settings(db: Session) -> None:
    for key, (val, desc) in DEFAULT_SETTINGS.items():
        if not db.query(AppSetting).filter(AppSetting.key == key).first():
            db.add(AppSetting(key=key, value=val, description=desc, updated_by="system"))
    db.commit()


@router.get("")
def get_settings(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    rows = db.query(AppSetting).all()
    return {
        "items": [
            {
                "key": r.key,
                "value": r.value,
                "description": r.description,
                "updated_by": r.updated_by,
                "updated_at": r.updated_at,
            }
            for r in rows
        ],
        "supported_categories": SUPPORTED_CATEGORIES,
        "can_edit_critical": current_user.role == ROLE_SENIOR_CHECKER,
    }


@router.put("")
def update_settings(
    payload: SettingsUpdateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_roles([ROLE_SENIOR_CHECKER])),
):
    for key, val in payload.settings.items():
        row = db.query(AppSetting).filter(AppSetting.key == key).first()
        if row:
            row.value = str(val).strip()
            row.updated_by = current_user.full_name
    db.commit()
    return {"status": "updated", "updated_keys": list(payload.settings.keys())}
