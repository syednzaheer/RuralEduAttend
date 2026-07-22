"""
Three ways to mark attendance, all landing in the same `attendance`
table so reports don't care which method was used:

- Face: teacher runs this from a classroom device, one student at a
  time steps in front of the camera.
- QR: a student, logged into their own account, scans the classroom's
  daily QR code with their own phone - proves both identity (they're
  logged in) and presence (they're in the room to see the code).
- Manual: teacher's fallback when the camera isn't reliable that day -
  lighting, a broken webcam, whatever. This is what "minimal
  infrastructure" ultimately falls back to when even a phone camera
  isn't workable, and it should never be blocked by the other two
  methods failing.
"""
from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, UploadFile

from database import get_conn
from deps import get_current_user, require_role
from models import FaceAttendanceResult, ManualAttendanceIn, QRAttendanceResult
from vision import face_engine, qr_engine

router = APIRouter(prefix="/api/attendance", tags=["attendance"])


def _mark_present(conn, student_id: str, class_id: int, method: str,
                   match_confidence: float | None = None, marked_by: str | None = None) -> None:
    today = date.today().isoformat()
    now = datetime.utcnow().isoformat()
    # INSERT OR REPLACE keeps this idempotent - scanning twice in one day
    # (or a teacher correcting a face-recognition miss with a manual
    # override) just updates the same row instead of erroring.
    conn.execute(
        """INSERT INTO attendance (student_id, class_id, date, status, method, match_confidence, marked_by, marked_at)
           VALUES (?, ?, ?, 'present', ?, ?, ?, ?)
           ON CONFLICT(student_id, date) DO UPDATE SET
             status='present', method=excluded.method, match_confidence=excluded.match_confidence,
             marked_by=excluded.marked_by, marked_at=excluded.marked_at""",
        (student_id, class_id, today, method, match_confidence, marked_by, now),
    )


@router.post("/mark-face", response_model=FaceAttendanceResult)
async def mark_attendance_face(
    class_id: int,
    photo: UploadFile,
    teacher=Depends(require_role("teacher")),
):
    image_bytes = await photo.read()
    crop = face_engine.detect_face(image_bytes)
    if crop is None:
        return FaceAttendanceResult(matched=False, reason="No face detected in the frame")

    student_id, distance = face_engine.recognize_face(crop)
    if student_id is None:
        return FaceAttendanceResult(
            matched=False, confidence_distance=distance,
            reason="No enrolled student matched closely enough - try manual entry or re-enroll",
        )

    with get_conn() as conn:
        student = conn.execute(
            "SELECT * FROM users WHERE id = ?", (student_id,)
        ).fetchone()
        if student is None or student["class_id"] != class_id:
            return FaceAttendanceResult(
                matched=False, confidence_distance=distance,
                reason="Matched a student, but not one enrolled in this class",
            )

        _mark_present(conn, student_id, class_id, "face", match_confidence=distance, marked_by=teacher["sub"])

    return FaceAttendanceResult(
        matched=True, student_id=student_id, student_name=student["name"], confidence_distance=distance,
    )


@router.post("/mark-qr", response_model=QRAttendanceResult)
async def mark_attendance_qr(
    photo: UploadFile,
    student=Depends(require_role("student")),
):
    image_bytes = await photo.read()
    payload = qr_engine.decode_qr(image_bytes)
    if payload is None:
        return QRAttendanceResult(matched=False, reason="No QR code detected in the frame")

    scanned_class_id = payload["class_id"]
    scanned_date = payload["date"]
    today = date.today().isoformat()

    if scanned_date != today:
        return QRAttendanceResult(matched=False, reason="This QR code is not for today - ask your teacher to refresh it")

    with get_conn() as conn:
        this_student = conn.execute(
            "SELECT * FROM users WHERE id = ?", (student["sub"],)
        ).fetchone()
        if this_student["class_id"] != scanned_class_id:
            return QRAttendanceResult(matched=False, reason="This QR code is for a different class than the one you're enrolled in")

        _mark_present(conn, student["sub"], scanned_class_id, "qr")

    return QRAttendanceResult(matched=True, class_id=scanned_class_id)


@router.post("/manual")
def mark_attendance_manual(payload: ManualAttendanceIn, teacher=Depends(require_role("teacher"))):
    now = datetime.utcnow().isoformat()
    with get_conn() as conn:
        for entry in payload.entries:
            conn.execute(
                """INSERT INTO attendance (student_id, class_id, date, status, method, marked_by, marked_at)
                   VALUES (?, ?, ?, ?, 'manual', ?, ?)
                   ON CONFLICT(student_id, date) DO UPDATE SET
                     status=excluded.status, method='manual', marked_by=excluded.marked_by, marked_at=excluded.marked_at""",
                (entry.student_id, payload.class_id, payload.date, entry.status, teacher["sub"], now),
            )
    return {"status": "saved", "count": len(payload.entries)}


@router.get("/student/{student_id}")
def student_attendance_history(student_id: str, user=Depends(get_current_user)):
    # Students can only see their own record; teachers/govt can look up anyone
    if user["role"] == "student" and user["sub"] != student_id:
        raise HTTPException(403, "You can only view your own attendance")

    with get_conn() as conn:
        rows = conn.execute(
            "SELECT date, status, method FROM attendance WHERE student_id = ? ORDER BY date DESC",
            (student_id,),
        ).fetchall()
    return [dict(r) for r in rows]
