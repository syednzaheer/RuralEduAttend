"""
FastAPI dependencies for requiring a logged-in user, optionally of a
specific role. Split out from auth.py so routers importing this don't
need to also pull in JWT-signing internals.
"""
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from auth import verify_token

_bearer = HTTPBearer(auto_error=False)


def get_current_user(creds: HTTPAuthorizationCredentials | None = Depends(_bearer)) -> dict:
    if creds is None:
        raise HTTPException(401, "Missing Authorization header")
    payload = verify_token(creds.credentials)
    if payload is None:
        raise HTTPException(401, "Invalid or expired session")
    return payload


def require_role(*roles: str):
    """Usage: Depends(require_role('teacher', 'govt'))"""
    def _check(user: dict = Depends(get_current_user)) -> dict:
        if user["role"] not in roles:
            raise HTTPException(403, f"This action requires role: {' or '.join(roles)}")
        return user
    return _check
