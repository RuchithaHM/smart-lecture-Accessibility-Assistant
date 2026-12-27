"""Secure authentication, password hashing, session management, and password reset."""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from backend import models
from backend.database import get_db

SESSION_COOKIE_NAME = "slaa_session"
SESSION_DURATION_DAYS = 7
RESET_TOKEN_MINUTES = 30
PBKDF2_ITERATIONS = 120_000


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def normalize_email(email: str) -> str:
    return (email or "").strip().lower()


def validate_email_format(email: str) -> bool:
    return bool(re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", email or ""))


def validate_password_strength(password: str) -> str | None:
    if not password or len(password) < 8:
        return "Password must be at least 8 characters long."
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Password must include at least one letter and one number."
    return None


def hash_password(password: str) -> str:
    """Hash password with PBKDF2-HMAC-SHA256 and a unique random salt."""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ITERATIONS)
    return f"{salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time verification against salt$hex_digest format."""
    if not password or not stored_hash or "$" not in stored_hash:
        return False
    try:
        salt, expected_hex = stored_hash.split("$", 1)
        dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), PBKDF2_ITERATIONS)
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def create_session(db: Session, user_id: int) -> str:
    """Create a persistent DB session and return the raw bearer/cookie token."""
    raw_token = secrets.token_urlsafe(32)
    sess = models.UserSession(
        user_id=user_id,
        token_hash=hash_token(raw_token),
        expires_at=_utcnow() + timedelta(days=SESSION_DURATION_DAYS),
    )
    db.add(sess)
    db.commit()
    return raw_token


def delete_session(db: Session, raw_token: str | None) -> None:
    if not raw_token:
        return
    t_hash = hash_token(raw_token)
    db.query(models.UserSession).filter(models.UserSession.token_hash == t_hash).delete()
    db.commit()


def create_password_reset_token(db: Session, user_id: int) -> str:
    """Invalidate older unused tokens for this user and create a fresh reset token."""
    db.query(models.PasswordResetToken).filter(
        models.PasswordResetToken.user_id == user_id,
        models.PasswordResetToken.used == False,  # noqa: E712
    ).delete()
    raw_token = secrets.token_urlsafe(24)
    row = models.PasswordResetToken(
        user_id=user_id,
        token_hash=hash_token(raw_token),
        used=False,
        expires_at=_utcnow() + timedelta(minutes=RESET_TOKEN_MINUTES),
    )
    db.add(row)
    db.commit()
    return raw_token


def extract_token_from_request(request: Request) -> str | None:
    auth_header = request.headers.get("Authorization", "")
    if auth_header.lower().startswith("bearer "):
        return auth_header[7:].strip()
    cookie_token = request.cookies.get(SESSION_COOKIE_NAME)
    if cookie_token:
        return cookie_token.strip()
    return None


def get_current_user(request: Request, db: Session = Depends(get_db)) -> models.User:
    """FastAPI dependency that strictly authenticates every protected route."""
    raw_token = extract_token_from_request(request)
    if not raw_token:
        raise HTTPException(status_code=401, detail="Authentication required. Please log in.")

    t_hash = hash_token(raw_token)
    sess = db.query(models.UserSession).filter(models.UserSession.token_hash == t_hash).first()
    if not sess:
        raise HTTPException(status_code=401, detail="Invalid or expired session. Please log in again.")

    if _as_utc(sess.expires_at) < _utcnow():
        db.delete(sess)
        db.commit()
        raise HTTPException(status_code=401, detail="Session expired. Please log in again.")

    user = db.query(models.User).filter(models.User.id == sess.user_id).first()
    if not user:
        raise HTTPException(status_code=401, detail="Account not found.")
    return user


def serialize_user(user: models.User) -> dict:
    return {
        "id": user.id,
        "name": user.name,
        "email": user.email,
        "preferred_mode": user.preferred_mode,
        "dark_mode": bool(user.dark_mode),
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }
