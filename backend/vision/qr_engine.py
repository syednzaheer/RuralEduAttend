"""
QR handling for classroom check-in. Generation via the `qrcode` package,
decoding via OpenCV's built-in QRCodeDetector - both bundled, no external
service, no network call at scan time (which matters for the same
low-connectivity reason as everything else in this system).

A teacher generates one QR code per class per day (encodes class_id +
date), displays it on a screen or printout, and students scan it with
their phone camera to check themselves in. This is the fallback path
for schools where face recognition hardware/lighting isn't reliable -
a phone camera and a printed piece of paper is about as low-infrastructure
as this problem statement's "minimal infrastructure" requirement gets.
"""
import base64
import io
import json

import cv2
import numpy as np
import qrcode
from PIL import Image

_decoder = cv2.QRCodeDetector()


def generate_class_qr(class_id: int, date_str: str) -> str:
    """Returns a base64 PNG of a QR code encoding {class_id, date}."""
    payload = json.dumps({"class_id": class_id, "date": date_str})
    img = qrcode.make(payload)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return base64.b64encode(buf.getvalue()).decode()


def decode_qr(image_bytes: bytes) -> dict | None:
    """Decodes a QR code from a photo/frame. Returns the decoded
    {class_id, date} dict, or None if no QR code was found or it
    didn't contain valid JSON (e.g. someone scanned an unrelated QR
    code by mistake)."""
    img = Image.open(io.BytesIO(image_bytes)).convert("RGB")
    arr = np.array(img)
    bgr = cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)

    data, points, _ = _decoder.detectAndDecode(bgr)
    if not data:
        return None

    try:
        payload = json.loads(data)
    except json.JSONDecodeError:
        return None

    if "class_id" not in payload or "date" not in payload:
        return None

    return payload
