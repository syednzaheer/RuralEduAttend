from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from database import init_db
from routers import auth, enroll, attendance, classes, reports

app = FastAPI(
    title="Rural School Attendance System",
    description="Face + QR + manual attendance, offline-tolerant, for SIH25012.",
    version="1.0.0",
)

# Wide open because frontend and backend are served same-origin here (see
# README) - tighten this if the frontend ever gets deployed separately.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

init_db()

app.include_router(auth.router)
app.include_router(enroll.router)
app.include_router(attendance.router)
app.include_router(classes.router)
app.include_router(reports.router)

FRONTEND_DIR = Path(__file__).parent.parent / "frontend"
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend")
