import re
import time
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
from passlib.context import CryptContext
from sqlalchemy.orm import Session

from app.config import settings
from app.db import get_db
from app.models import AuditEvent, Document, User

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/api/v1/auth/login")

# In-memory sliding-window rate limiter (auth brute-force + API abuse protection)
_RATE_BUCKETS: dict[str, list[float]] = defaultdict(list)

# Patterns explicitly disallowed in prompts/instructions (Phase 9 security hardening)
MALICIOUS_PROMPT_PATTERNS = [
    re.compile(r"\brm\s+-rf\b", re.IGNORECASE),
    re.compile(r"/etc/passwd", re.IGNORECASE),
    re.compile(r"/etc/shadow", re.IGNORECASE),
    re.compile(r"\b(run|execute|call)\s+(a\s+)?macro\b", re.IGNORECASE),
    re.compile(r"\b(os\.system|subprocess|eval|exec|powershell|cmd\.exe|bash\s+-c)\b", re.IGNORECASE),
    re.compile(r"\b(read|cat|dump)\s+(private\s+path|/root/|c:\\windows)\b", re.IGNORECASE),
    re.compile(r"vnd\.sun\.star\.script:", re.IGNORECASE),
]

DANGEROUS_FORMULA_PATTERNS = [
    re.compile(r"^\s*=\s*(WEBSERVICE|DDE|SHELL|CALL|REGISTER\.ID)\b", re.IGNORECASE),
]


def enforce_rate_limit(key: str, max_requests: int = 30, window_sec: int = 60) -> None:
    now = time.time()
    bucket = _RATE_BUCKETS[key]
    _RATE_BUCKETS[key] = [t for t in bucket if now - t < window_sec]
    if len(_RATE_BUCKETS[key]) >= max_requests:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Please wait before retrying.",
        )
    _RATE_BUCKETS[key].append(now)


def validate_password_strength(password: str) -> None:
    if (
        len(password) < 10
        or not re.search(r"[A-Z]", password)
        or not re.search(r"[a-z]", password)
        or not re.search(r"\d", password)
        or not re.search(r"[^A-Za-z0-9]", password)
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Password must be at least 10 characters with uppercase, lowercase, digit, and symbol.",
        )


def check_and_consume_quota(user: User, db: Session) -> None:
    if user.requests_used >= user.monthly_quota:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=f"Monthly quota ({user.monthly_quota}) reached for '{user.plan_tier}' plan. Upgrade plan to continue.",
        )
    user.requests_used += 1
    db.flush()


def validate_safe_uno_value(value: str) -> None:
    for pat in DANGEROUS_FORMULA_PATTERNS:
        if pat.search(value or ""):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Dangerous spreadsheet formula blocked by security policy.",
            )


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def create_access_token(user_id: str, role: str, expires_delta: timedelta | None = None) -> str:
    expire = datetime.now(timezone.utc) + (
        expires_delta if expires_delta is not None else timedelta(minutes=settings.JWT_EXPIRE_MINUTES)
    )
    payload = {"sub": user_id, "role": role, "exp": expire}
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def get_current_user(
    token: str = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> User:
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        user_id: str | None = payload.get("sub")
        if not user_id:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise credentials_exception
    return user


def require_role(*allowed_roles: str):
    def _checker(current_user: User = Depends(get_current_user)) -> User:
        if current_user.role not in allowed_roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Role '{current_user.role}' is not permitted for this action",
            )
        return current_user

    return _checker


def get_owned_document(doc_id: str, user: User, db: Session) -> Document:
    doc = db.query(Document).filter(Document.id == doc_id).first()
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
    if doc.owner_id != user.id and user.role != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Not authorized to access this document")
    return doc


def check_malicious_prompt(instruction: str, actor_id: str, document_id: str | None, db: Session) -> None:
    """Refuse dangerous shell, macro, or private-path prompts with HTTP 400 and write an audit event."""
    for pattern in MALICIOUS_PROMPT_PATTERNS:
        if pattern.search(instruction):
            db.add(
                AuditEvent(
                    actor_id=actor_id,
                    action="security.malicious_prompt_refused",
                    document_id=document_id,
                    details_json={"matched_pattern": pattern.pattern, "instruction_preview": instruction[:120]},
                )
            )
            db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Instruction refused by security policy: dangerous commands, private paths, or macros are not allowed.",
            )
