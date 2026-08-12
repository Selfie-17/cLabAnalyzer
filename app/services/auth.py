from typing import Optional, Dict, Any
from passlib.context import CryptContext
from itsdangerous import URLSafeTimedSerializer, BadSignature, SignatureExpired
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.config.settings import settings
from app.models.domain import User

# Crypt context for secure password hashing
pwd_context = CryptContext(schemes=["pbkdf2_sha256", "bcrypt"], deprecated="auto")

# Session serializer
serializer = URLSafeTimedSerializer(settings.SECRET_KEY, salt="c-lab-auth-session")


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def create_session_token(user_id: str, email: str, role: str) -> str:
    data = {"user_id": user_id, "email": email, "role": role}
    return serializer.dumps(data)


def verify_session_token(token: str, max_age: int = 86400) -> Optional[Dict[str, Any]]:
    try:
        data = serializer.loads(token, max_age=max_age)
        return data
    except (BadSignature, SignatureExpired):
        return None


def authenticate_user(db: Session, email: str, password: str) -> Optional[User]:
    stmt = select(User).where(User.email == email, User.is_active == True)
    user = db.scalar(stmt)
    if not user:
        return None
    if not verify_password(password, user.password_hash):
        return None
    return user
