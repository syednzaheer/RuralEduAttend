from datetime import date

from fastapi import APIRouter, Depends, HTTPException

from database import get_conn
from deps import get_current_user, require_role
from vision.qr_engine import generate_class_qr

router = APIRouter(prefix="/api/classes", tags=["classes"])


@router.get("/{class_id}/qr")
def todays_qr(class_id: int, teacher=Depends(require_role("teacher"))):
    """A fresh QR per request, dated to today - yesterday's printed/displayed
    code stops working automatically instead of needing manual expiry."""
    b64 = generate_class_qr(class_id, date.today().isoformat())
    return {"class_id": class_id, "date": date.today().isoformat(), "qr_png_base64": b64}


@router.get("/{class_id}/roster")
def class_roster(class_id: int, user=Depends(get_current_user)):
    if user["role"] == "student":
        raise HTTPException(403, "Students can't view the full class roster")

    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, name, face_enrolled FROM users WHERE class_id = ? AND role = 'student' ORDER BY name",
            (class_id,),
        ).fetchall()
    return [dict(r) for r in rows]
