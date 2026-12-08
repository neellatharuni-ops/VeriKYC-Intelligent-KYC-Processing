"""Synthetic Demo Data load and reset endpoints."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..models import User
from ..services.demo_service import load_demo_dataset, reset_demo_dataset

router = APIRouter(prefix="/api/demo", tags=["Demo Data"])


@router.post("/load")
def load_demo(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return load_demo_dataset(db, current_user)


@router.post("/reset")
def reset_demo(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return reset_demo_dataset(db)
