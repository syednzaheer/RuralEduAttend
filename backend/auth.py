"""
Login for all three roles (student, teacher, govt) - same JWT + PBKDF2
pattern as the tourist safety project, since it's a solid, well-tested
approach and there's no reason to reinvent it. PBKDF2-HMAC-SHA256
instead of bcrypt/passlib to keep the dependency list short - it's
stdlib-only (hashlib) and still a solid choice at 200k iterations.
"""
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta

from jose import JWTError, jwt

SECRET_KEY = os.environ.get("JWT_SECRET_KEY", "dev-only-secret-do-not-use-in-prod")
ALGORITHM = "HS256"
TOKEN_HOURS = 12


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000)
    return f"{salt}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    salt, _, expected_hex = stored.partition("$")
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000)
    return hmac.compare_digest(digest.hex(), expected_hex)


def issue_token(user_id: str, role: str, name: str) -> str:
    now = datetime.utcnow()
    payload = {
        "sub": user_id,
        "role": role,
        "name": name,
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(hours=TOKEN_HOURS)).timestamp()),
    }
    return jwt.encode(payload, SECRET_KEY, algorithm=ALGORITHM)


def verify_token(token: str) -> dict | None:
    try:
        return jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
    except JWTError:
        return None
