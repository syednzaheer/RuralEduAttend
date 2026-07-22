"""
Face enrollment: a teacher captures a handful of photos of a student
(different angles/expressions help LBPH generalize a bit better) and
the backend detects+crops the face from each before handing them to
the recognizer. Teacher-gated since a student shouldn't be able to
enroll as anyone else.
"""
from fastapi import APIRouter, Depends, HTTPException, UploadFile

from database import get_conn
from deps import require_role
from models import EnrollmentResult
from vision import face_engine

router = APIRouter(prefix="/api/enroll", tags=["enrollment"])


@router.post("/{student_id}", response_model=EnrollmentResult)
async def enroll_student_face(
    student_id: str,
    photos: list[UploadFile],
    officer=Depends(require_role("teacher")),
):
    if len(photos) < 3:
        raise HTTPException(400, "Enroll with at least 3 photos for reasonable accuracy")

    with get_conn() as conn:
        student = conn.execute(
            "SELECT * FROM users WHERE id = ? AND role = 'student'", (student_id,)
        ).fetchone()
        if student is None:
            raise HTTPException(404, "Student not found")

    crops = []
    skipped = 0
    for photo in photos:
        image_bytes = await photo.read()
        crop = face_engine.detect_face(image_bytes)
        if crop is None:
            skipped += 1
            continue
        crops.append(crop)

    if not crops:
        raise HTTPException(
            400,
            f"No face detected in any of the {len(photos)} photo(s) - check lighting "
            f"and make sure the face fills a reasonable portion of the frame",
        )

    total = face_engine.enroll_face(student_id, crops)

    with get_conn() as conn:
        conn.execute("UPDATE users SET face_enrolled = 1 WHERE id = ?", (student_id,))

    return EnrollmentResult(
        student_id=student_id,
        samples_captured=len(crops),
        total_samples=total,
    )
