"""Demo authentication and role-based access control (RBAC) for VeriKYC.

NOTE: Clearly labeled as non-production demo authentication for hackathon prototype use.
"""
import base64
import hashlib
import hmac
import json
import secrets
import time
from typing import Iterable, Optional

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import SECRET_KEY
from .database import get_db
from .models import User

ROLE_KYC_EXECUTIVE = "kyc_executive"
ROLE_SENIOR_CHECKER = "senior_checker"

ROLE_LABELS = {
    ROLE_KYC_EXECUTIVE: "KYC Operations Executive",
    ROLE_SENIOR_CHECKER: "Senior KYC Checker",
}

bearer_scheme = HTTPBearer(auto_error=False)


def hash_password(password: str, salt: Optional[str] = None) -> str:
    salt_val = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 100_000)
    return f"{salt_val}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt_val, expected_hex = stored_hash.split("$", 1)
    except ValueError:
        return False
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_val.encode("utf-8"), 100_000)
    return hmac.compare_digest(dk.hex(), expected_hex)


def create_access_token(user: User, expires_in_seconds: int = 86400) -> str:
    payload = {
        "sub": user.id,
        "username": user.username,
        "role": user.role,
        "exp": int(time.time()) + expires_in_seconds,
    }
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    b64_payload = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    sig = hmac.new(SECRET_KEY.encode("utf-8"), b64_payload.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64_payload}.{sig}"


def decode_access_token(token: str) -> dict:
    try:
        b64_payload, sig = token.split(".", 1)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token format.",
        ) from exc

    expected_sig = hmac.new(
        SECRET_KEY.encode("utf-8"), b64_payload.encode("ascii"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(sig, expected_sig):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token signature.",
        )

    padding = "=" * (-len(b64_payload) % 4)
    try:
        payload = json.loads(base64.urlsafe_b64decode(b64_payload + padding).decode("utf-8"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Malformed authentication token payload.",
        ) from exc

    if payload.get("exp", 0) < int(time.time()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please sign in again.",
        )
    return payload


def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in.",
        )
    payload = decode_access_token(credentials.credentials)
    user = db.query(User).filter(User.id == payload.get("sub")).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User account not found.",
        )
    return user


def require_roles(allowed_roles: Iterable[str]):
    allowed = set(allowed_roles)

    def _dependency(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed:
            allowed_names = ", ".join(ROLE_LABELS.get(r, r) for r in sorted(allowed))
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Access denied for role '{ROLE_LABELS.get(current_user.role, current_user.role)}'. Required role: {allowed_names}.",
            )
        return current_user

    return _dependency


def seed_demo_users(db: Session) -> None:
    """Create demo hackathon accounts if they do not exist."""
    demo_accounts = [
        {
            "username": "exec",
            "email": "exec@verikyc.demo",
            "full_name": "Priya Sharma",
            "role": ROLE_KYC_EXECUTIVE,
            "password": "DemoExec@2026",
            "branch_name": "Kurnool Main Branch",
        },
        {
            "username": "checker",
            "email": "checker@verikyc.demo",
            "full_name": "Rajeshwari Rao",
            "role": ROLE_SENIOR_CHECKER,
            "password": "DemoChecker@2026",
            "branch_name": "Regional Compliance Hub",
        },
    ]
    for acc in demo_accounts:
        existing = db.query(User).filter(User.username == acc["username"]).first()
        if not existing:
            db.add(
                User(
                    username=acc["username"],
                    email=acc["email"],
                    full_name=acc["full_name"],
                    role=acc["role"],
                    password_hash=hash_password(acc["password"]),
                    branch_name=acc["branch_name"],
                    is_demo=True,
                )
            )
    db.commit()
