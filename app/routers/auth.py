import re
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.db import get_db
from app.models import User
from app.schemas import LoginRequest, RegisterRequest, TokenResponse
from app.security import (
    create_access_token,
    enforce_rate_limit,
    get_current_user,
    hash_password,
    validate_password_strength,
    verify_password,
)
from app.services.audit import log_audit

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])
_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, request: Request, db: Session = Depends(get_db)):
    client_ip = request.client.host if request.client else "unknown"
    enforce_rate_limit(f"register:{client_ip}", max_requests=10, window_sec=60)

    email = payload.email.strip().lower()
    if not _EMAIL_RE.match(email):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid email format")
    validate_password_strength(payload.password)

    if db.query(User).filter(User.email == email).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Account already exists")

    # Self-registration always starts on 'editor' role and 'free' subscription tier
    user = User(
        email=email,
        password_hash=hash_password(payload.password),
        role="editor",
        plan_tier="free",
        monthly_quota=50,
        requests_used=0,
    )
    db.add(user)
    db.flush()
    token = create_access_token(user_id=user.id, role=user.role)
    log_audit(db, actor_id=user.id, action="auth.register", details={"plan_tier": user.plan_tier, "ip": client_ip})
    db.commit()
    return TokenResponse(
        access_token=token,
        role=user.role,
        user_id=user.id,
        plan_tier=user.plan_tier,
        monthly_quota=user.monthly_quota,
        requests_used=user.requests_used,
    )


@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, request: Request, db: Session = Depends(get_db)):
    client_ip = request.client.host if request.client else "unknown"
    email = payload.email.strip().lower()
    enforce_rate_limit(f"login:{client_ip}:{email}", max_requests=10, window_sec=60)

    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        log_audit(db, actor_id=None, action="auth.login_failed", details={"email": email, "ip": client_ip})
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )
    token = create_access_token(user_id=user.id, role=user.role)
    log_audit(db, actor_id=user.id, action="auth.login", details={"role": user.role, "plan_tier": user.plan_tier})
    db.commit()
    return TokenResponse(
        access_token=token,
        role=user.role,
        user_id=user.id,
        plan_tier=user.plan_tier,
        monthly_quota=user.monthly_quota,
        requests_used=user.requests_used,
    )


@router.get("/me")
def me(current_user: User = Depends(get_current_user)):
    return {
        "user_id": current_user.id,
        "email": current_user.email,
        "role": current_user.role,
        "plan_tier": current_user.plan_tier,
        "monthly_quota": current_user.monthly_quota,
        "requests_used": current_user.requests_used,
    }
