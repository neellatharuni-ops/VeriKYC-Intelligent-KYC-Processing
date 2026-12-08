"""Authentication router (clearly labeled non-production demo auth)."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..auth import (
    ROLE_LABELS,
    create_access_token,
    get_current_user,
    verify_password,
)
from ..database import get_db
from ..models import User
from ..schemas import DemoLoginRequest, LoginRequest, LoginResponse, UserOut

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def _to_user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        username=user.username,
        email=user.email,
        full_name=user.full_name,
        role=user.role,
        role_label=ROLE_LABELS.get(user.role, user.role),
        branch_name=user.branch_name,
        is_demo=bool(user.is_demo),
    )


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    ident = payload.identifier.strip().lower()
    user = (
        db.query(User)
        .filter(or_(User.username == ident, User.email == ident))
        .first()
    )
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username/email or password.",
        )
    token = create_access_token(user)
    return LoginResponse(access_token=token, user=_to_user_out(user))


@router.post("/demo-login", response_model=LoginResponse)
def demo_login(payload: DemoLoginRequest, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.role == payload.role, User.is_demo == True).first()  # noqa: E712
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Demo user account not found.",
        )
    token = create_access_token(user)
    return LoginResponse(access_token=token, user=_to_user_out(user))


@router.get("/me", response_model=UserOut)
def get_me(current_user: User = Depends(get_current_user)):
    return _to_user_out(current_user)
