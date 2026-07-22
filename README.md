# RuralEduAttend — SIH25012

Prototype for Smart India Hackathon problem statement **SIH25012**: Automated Attendance
System for Rural Schools (Government of Punjab, Department of Higher Education).

The first version of this was three disconnected static HTML mockups — a login screen that
didn't check a password, a face-recognition scanner that was a progress bar on a timer, and
a marketing page nobody linked to. This is the rebuild: one connected app with a real
backend, real face recognition, and real QR decoding.

## What's real

- **Login** — real, for all three roles (teacher/student/govt). Passwords hashed with
  PBKDF2-HMAC-SHA256, sessions are signed JWTs.
- **Face recognition** — genuinely real, and genuinely tested: Haar cascade for face
  detection, LBPH (Local Binary Patterns Histogram) for matching, both bundled with
  `opencv-contrib-python`. This was a deliberate choice, not a fallback — it needs no GPU
  and no model download, which matters directly for the problem statement's "minimal
  infrastructure" requirement. The trade-off: LBPH is more sensitive to lighting and angle
  than a deep embedding model would be. See `backend/vision/face_engine.py`'s docstring for
  how the match threshold needs calibrating against real photos before real use — it's set
  to a literature-typical default here, not measured against real enrollment data, because
  none exists yet.
- **QR check-in** — real decode via OpenCV's `QRCodeDetector`, not the `jsQR` library the
  original mockup imported and then never actually called.
- **Offline queue** — attendance actions (face capture, QR scan, manual entries) that fail
  to reach the backend get queued in the browser and retried automatically once back
  online, or via a manual "Sync Now" button. This is the direct answer to rural
  connectivity being unreliable, not just a design note about it — see
  `frontend/js/offline-queue.js`.
- **Mid-day meal reporting** — meal eligibility is derived directly from today's attendance
  status rather than tracked as a separate field, so there's no second system that can
  drift out of sync with the first (the exact reporting-discrepancy problem the PS names).
- **Reports** — CSV export for both a single class (teacher) and a district-wide summary
  (govt), generated from real attendance rows, not the 5-school hardcoded array the
  original shipped.

## What's honestly not fully real yet

- **`opencv-contrib-python` is pinned to `4.10.0.84`, not a range — do not loosen this.**
  An unpinned `>=4.8` was found to resolve to `5.0.0.93` on a fresh install, which ships
  without the Haar cascade XML data files entirely - every face detection call 500s. This
  was caught by actually running a clean install, not just reading the code.
  `face_engine.py` also now fails loudly at import time if the cascade ever fails to load
  again, instead of failing confusingly per-request.
- **The LBPH match threshold isn't calibrated against real photos.** Detection (Haar
  cascade finding a face in a frame) is solid and was tested with real face-detection logic
  paths. *Matching* (LBPH telling two faces apart) was verified end-to-end with synthetic
  test patterns in this environment, which has no camera and no real face dataset to test
  against. Before this runs in an actual classroom: enroll real students, run a rollout
  week with a teacher double-checking every match, and tune `MAX_MATCH_DISTANCE` in
  `face_engine.py` against what you actually observe.
- **No liveness/anti-spoofing check.** Someone holding up a photo of another student would
  currently pass. Worth flagging as a known limitation in a Q&A rather than something to
  silently ignore — a full anti-spoofing pipeline is a genuinely separate, harder project.
- **RFID wasn't built.** The problem statement offers facial recognition *or* RFID; this
  build picked facial + QR. Worth saying that out loud rather than letting it look like an
  oversight.
- **CORS is wide open** (`allow_origins=["*"]`) since frontend and backend are served
  same-origin here — tighten this if they're ever deployed separately.

## Stack

- Backend: FastAPI, raw sqlite3, OpenCV (`opencv-contrib-python`) for both face recognition
  and QR decoding, `python-jose` for JWT
- Frontend: plain HTML/CSS/JS, no framework — camera access via `getUserMedia`, no external
  QR/face libraries needed since detection happens server-side

## Running it

```bash
cd backend
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
uvicorn main:app --reload --port 8000
```

Open `http://localhost:8000`. Demo accounts are created automatically on first run
(password `ChangeMe123!` for all, printed to the console) — change these before any real
deployment:

- Teacher: `TCH-001`
- Students: `STU-001`, `STU-002`, `STU-003`
- Govt: `GOV-001`

Optional env var:

```bash
export JWT_SECRET_KEY=something_long_and_random   # change before any real deployment
```

## Project structure

```
backend/
├── main.py                 # FastAPI app, mounts the frontend as static files
├── database.py              # sqlite schema + demo data seeding
├── auth.py                  # password hashing, JWT sessions
├── deps.py                  # role-based auth dependency (require_role)
├── models.py                # Pydantic request/response schemas
├── vision/
│   ├── face_engine.py       # Haar cascade detection + LBPH recognition/enrollment
│   └── qr_engine.py         # QR generation (qrcode) + decoding (cv2.QRCodeDetector)
├── routers/
│   ├── auth.py               # POST /api/auth/login
│   ├── enroll.py               # POST /api/enroll/{student_id}
│   ├── attendance.py            # mark-face, mark-qr, manual, student history
│   ├── classes.py                # daily QR code, class roster
│   └── reports.py                 # class + district reports, CSV export
└── requirements.txt
frontend/
├── index.html               # landing page (real ASER 2024 stats, cited)
├── login.html                # real login, all three roles
├── teacher.html                # face capture, enrollment, QR display, manual override, reports
├── student.html                  # QR check-in, own attendance history
├── govt.html                      # district summary, CSV export
└── js/offline-queue.js             # the offline-tolerant request queue
```

## Why classical CV instead of a deep learning model

Worth being able to explain this choice directly, since it's a deliberate trade-off, not a
shortcut: a modern face-embedding model (FaceNet, ArcFace, etc.) would handle poor lighting
and awkward angles noticeably better than LBPH. But it also typically wants a GPU or a slow
CPU fallback, plus a multi-hundred-megabyte model file to ship and keep updated. The problem
statement explicitly asks for something that "requires minimal infrastructure" — Haar
cascade + LBPH runs on a years-old office PC with no GPU and no download beyond
`opencv-contrib-python` itself. That's the actual point of the choice, and it's worth
stating plainly rather than letting it look like it just wasn't gotten to.
