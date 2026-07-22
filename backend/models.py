from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    user_id: str
    password: str


class LoginResponse(BaseModel):
    token: str
    user_id: str
    role: str
    name: str


class ManualAttendanceEntry(BaseModel):
    student_id: str
    status: str = Field(..., pattern="^(present|absent)$")


class ManualAttendanceIn(BaseModel):
    class_id: int
    date: str  # YYYY-MM-DD
    entries: list[ManualAttendanceEntry]


class EnrollmentResult(BaseModel):
    student_id: str
    samples_captured: int
    total_samples: int


class FaceAttendanceResult(BaseModel):
    matched: bool
    student_id: str | None = None
    student_name: str | None = None
    confidence_distance: float | None = None
    reason: str | None = None  # set when matched=False, explains why


class QRAttendanceResult(BaseModel):
    matched: bool
    class_id: int | None = None
    reason: str | None = None
