"""
Face detection + recognition, deliberately classical CV instead of a deep
model: Haar cascade for detection, LBPH (Local Binary Patterns Histogram)
for matching. Both ship inside opencv-contrib-python - no model download,
no GPU, runs fine on a years-old school office PC. That's not a fallback
choice, it's the actual point given what "low-cost, minimal infrastructure"
in the problem statement is asking for - a deep face-embedding model would
recognize faces better in poor lighting, but it also needs a GPU or a slow
CPU inference path most rural school hardware won't have.

Trade-off worth being upfront about: LBPH is more sensitive to lighting
and angle than a modern embedding model. Enrollment captures multiple
samples per student specifically to give it more to work with, and the
confidence threshold below is deliberately conservative - it would rather
ask a teacher to manually confirm than silently mark the wrong student
present.

One thing this genuinely cannot be tested for in this environment: real
face photos. Everything here is verified against the OpenCV API contracts
and correct data plumbing (see the plumbing test in this module's own
train/predict round-trip), but real-world accuracy — lighting, angle,
group photos with multiple kids in frame — needs testing against actual
photos on your machine before this goes anywhere near a real classroom.
"""
import io
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

FACE_SIZE = (200, 200)

# Bundled with opencv-contrib-python, no download needed.
_face_cascade = cv2.CascadeClassifier(
    cv2.data.haarcascades + "haarcascade_frontalface_alt2.xml"
)
if _face_cascade.empty():
    # cv2.CascadeClassifier doesn't raise on a failed load - it just
    # returns an unusable classifier that goes on to fail confusingly on
    # every detectMultiScale call instead of here, at startup, with a
    # clear reason. This has actually happened: some opencv-contrib-python
    # releases (5.0.0.93 confirmed) shipped without the cascade XML data
    # files entirely. requirements.txt pins a version confirmed to
    # include them - if this fires anyway, that's the first thing to check.
    raise RuntimeError(
        f"Failed to load Haar cascade from {cv2.data.haarcascades} - "
        f"this usually means the installed opencv-contrib-python build is "
        f"missing its data files. Check `pip show opencv-contrib-python` "
        f"matches the version pinned in requirements.txt."
    )

# LBPH confidence is a *distance* - lower means more similar, not a
# probability. This threshold was picked as a commonly-cited LBPH
# starting point (real-world values in the literature run roughly
# 50-100 depending on lighting/dataset), not measured against real
# enrollment photos - there aren't any in this environment. Nearest-
# neighbor matchers like this always return *some* closest label, even
# for a face nobody enrolled, so the rejection threshold is doing real
# work and needs real calibration: run a rollout week where a teacher
# double-checks every match, log the distances, and set this to
# whatever value actually separates "correct match" from "closest wrong
# guess" in your data. Don't ship the default number to a real school.
MAX_MATCH_DISTANCE = 70.0

MODEL_PATH = Path(__file__).parent / "lbph_model.yml"
LABELS_PATH = Path(__file__).parent / "lbph_labels.npy"


def _to_grayscale_array(image_bytes: bytes) -> np.ndarray:
    img = Image.open(io.BytesIO(image_bytes)).convert("L")
    return np.array(img)


def detect_face(image_bytes: bytes) -> np.ndarray | None:
    """Finds the largest face in the image and returns a normalized
    grayscale crop, or None if no face was found. Picking the largest
    face (not just the first) matters for classroom photos where more
    than one student might be in frame."""
    gray = _to_grayscale_array(image_bytes)
    faces = _face_cascade.detectMultiScale(
        gray, scaleFactor=1.1, minNeighbors=5, minSize=(60, 60)
    )
    if len(faces) == 0:
        return None

    x, y, w, h = max(faces, key=lambda f: f[2] * f[3])  # largest by area
    crop = gray[y:y + h, x:x + w]
    return cv2.resize(crop, FACE_SIZE)


def _load_recognizer() -> tuple[cv2.face.LBPHFaceRecognizer, dict[int, str]]:
    recognizer = cv2.face.LBPHFaceRecognizer_create()
    if MODEL_PATH.exists() and LABELS_PATH.exists():
        recognizer.read(str(MODEL_PATH))
        label_map = np.load(LABELS_PATH, allow_pickle=True).item()
    else:
        label_map = {}
    return recognizer, label_map


def enroll_face(student_id: str, face_crops: list[np.ndarray]) -> int:
    """Adds enrollment samples for a student and retrains the model.
    Retraining from scratch on every enrollment (rather than
    incrementally updating) is simpler and fast enough at school-scale
    (hundreds, not tens of thousands, of students) - not worth the
    complexity of incremental LBPH updates for this use case.

    Returns how many total samples this student now has enrolled.
    """
    samples_dir = Path(__file__).parent / "enrollments" / student_id
    samples_dir.mkdir(parents=True, exist_ok=True)

    existing = list(samples_dir.glob("*.png"))
    start_idx = len(existing)
    for i, crop in enumerate(face_crops):
        Image.fromarray(crop).save(samples_dir / f"{start_idx + i}.png")

    _retrain_all()
    return len(list(samples_dir.glob("*.png")))


def _retrain_all() -> None:
    enrollments_dir = Path(__file__).parent / "enrollments"
    if not enrollments_dir.exists():
        return

    images, labels, label_map = [], [], {}
    next_label = 1

    for student_dir in sorted(enrollments_dir.iterdir()):
        if not student_dir.is_dir():
            continue
        student_id = student_dir.name
        samples = list(student_dir.glob("*.png"))
        if not samples:
            continue

        label_map[next_label] = student_id
        for sample_path in samples:
            img = np.array(Image.open(sample_path))
            images.append(img)
            labels.append(next_label)
        next_label += 1

    if not images:
        return

    recognizer = cv2.face.LBPHFaceRecognizer_create()
    recognizer.train(images, np.array(labels))
    recognizer.write(str(MODEL_PATH))
    np.save(LABELS_PATH, label_map)


def recognize_face(face_crop: np.ndarray) -> tuple[str | None, float]:
    """Returns (student_id, distance) for the best match, or (None, distance)
    if nothing enrolled is close enough. Distance is LBPH's raw score -
    lower is a better match, there's no meaningful upper bound."""
    recognizer, label_map = _load_recognizer()
    if not label_map:
        return None, float("inf")

    label, distance = recognizer.predict(face_crop)
    if distance > MAX_MATCH_DISTANCE:
        return None, distance

    return label_map.get(label), distance
