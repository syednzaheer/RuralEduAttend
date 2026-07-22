"""
Reports pulled from real attendance rows, not the hardcoded 5-school
array the original mockup shipped. Meal eligibility is derived directly
from today's attendance status rather than tracked separately - a
student present today is meal-eligible today, there's no independent
state to drift out of sync.
"""
import csv
import io
from datetime import date

from fastapi import APIRouter, Depends, Response

from database import get_conn
from deps import require_role

router = APIRouter(prefix="/api/reports", tags=["reports"])


@router.get("/class/{class_id}")
def class_attendance_today(class_id: int, on: str | None = None, teacher=Depends(require_role("teacher", "govt"))):
    target_date = on or date.today().isoformat()
    with get_conn() as conn:
        rows = conn.execute(
            """SELECT u.id, u.name, a.status, a.method, a.marked_at
               FROM users u
               LEFT JOIN attendance a ON a.student_id = u.id AND a.date = ?
               WHERE u.class_id = ? AND u.role = 'student'
               ORDER BY u.name""",
            (target_date, class_id),
        ).fetchall()
    return [
        {**dict(r), "status": r["status"] or "absent"}  # no row yet = not marked = absent
        for r in rows
    ]


@router.get("/class/{class_id}/csv")
def class_attendance_csv(class_id: int, on: str | None = None, teacher=Depends(require_role("teacher", "govt"))):
    target_date = on or date.today().isoformat()
    data = class_attendance_today(class_id, on, teacher)

    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Student ID", "Name", "Status", "Method", "Meal Eligible"])
    for row in data:
        writer.writerow([
            row["id"], row["name"], row["status"], row["method"] or "-",
            "Yes" if row["status"] == "present" else "No",
        ])

    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=attendance_{class_id}_{target_date}.csv"},
    )


@router.get("/govt/summary")
def govt_summary(govt=Depends(require_role("govt"))):
    """Aggregated by school - what the govt dashboard actually needs:
    attendance rate and meal-eligible count per school, today."""
    today = date.today().isoformat()
    with get_conn() as conn:
        schools = conn.execute("SELECT * FROM schools").fetchall()
        result = []
        for school in schools:
            students = conn.execute(
                "SELECT id FROM users WHERE school_id = ? AND role = 'student'", (school["id"],)
            ).fetchall()
            student_ids = [s["id"] for s in students]
            total = len(student_ids)

            if total == 0:
                present = 0
            else:
                placeholders = ",".join("?" * len(student_ids))
                present = conn.execute(
                    f"""SELECT COUNT(*) as c FROM attendance
                        WHERE date = ? AND status = 'present' AND student_id IN ({placeholders})""",
                    (today, *student_ids),
                ).fetchone()["c"]

            result.append({
                "school_id": school["id"],
                "name": school["name"],
                "district": school["district"],
                "total_students": total,
                "present_today": present,
                "attendance_rate": round(present / total * 100, 1) if total else None,
                "meal_eligible_today": present,  # present == eligible, see module docstring
            })
    return result


@router.get("/govt/summary/csv")
def govt_summary_csv(govt=Depends(require_role("govt"))):
    data = govt_summary(govt)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["School", "District", "Total Students", "Present Today", "Attendance Rate %", "Meal-Eligible Today"])
    for row in data:
        writer.writerow([
            row["name"], row["district"], row["total_students"], row["present_today"],
            row["attendance_rate"] if row["attendance_rate"] is not None else "-",
            row["meal_eligible_today"],
        ])
    return Response(
        content=buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename=district_summary_{date.today().isoformat()}.csv"},
    )
