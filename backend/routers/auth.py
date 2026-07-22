from fastapi import APIRouter, HTTPException

from auth import issue_token, verify_password
from database import get_conn
from models import LoginRequest, LoginResponse

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest):
    with get_conn() as conn:
        user = conn.execute(
            "SELECT * FROM users WHERE id = ?", (payload.user_id,)
        ).fetchone()

    # Same message either way regardless of whether the ID exists - don't
    # give a caller a free way to enumerate valid IDs.
    if user is None or not verify_password(payload.password, user["password_hash"]):
        raise HTTPException(401, "Invalid ID or password")

    token = issue_token(user["id"], user["role"], user["name"])
    return LoginResponse(token=token, user_id=user["id"], role=user["role"], name=user["name"])
