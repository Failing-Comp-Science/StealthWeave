"""
Tests for structured error codes, the exact pre-embed fit check, failure
isolation (no shared state across requests).

These lock in the runtime-reliability guarantees:
  * every stego failure returns a stable ``code`` (ErrorResponse.code),
  * a capacity-exceeded payload is rejected BEFORE any output is produced,
  * a failed image request cannot poison a subsequent image request
    (the backend is stateless).
"""
import io
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app

client = TestClient(app)


# --------------------------------------------------------------------------
# Fixtures
# --------------------------------------------------------------------------

def _png(w=96, h=96, seed=3):
    rng = np.random.default_rng(seed)
    arr = rng.integers(0, 256, (h, w, 3), dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="PNG")
    return buf.getvalue()


def _jpeg(w=128, h=128, seed=4, q=90):
    rng = np.random.default_rng(seed)
    arr = rng.integers(0, 256, (h, w, 3), dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(arr).save(buf, format="JPEG", quality=q)
    return buf.getvalue()


def test_app_import_does_not_eagerly_load_cv2():
    """The collision guard: importing the app must NOT import cv2.

    Checked in a CLEAN subprocess because other tests in this process legitimately
    use cv2 as a fixture to synthesize MP4s (which would pollute a same-process
    ``sys.modules`` check). The app does not import OpenCV.
    """
    import subprocess

    backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    code = (
        "import sys; import app.main; "
        "print('cv2' in sys.modules)"
    )
    out = subprocess.run(
        [sys.executable, "-c", code],
        cwd=backend_dir, capture_output=True, text=True,
    )
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip().endswith("False"), out.stdout
    # And no dual-libavdevice objc collision warning on import.
    assert "implemented in both" not in out.stderr


def test_liveness_contract_unchanged():
    r = client.get("/api/healthz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


# --------------------------------------------------------------------------
# Structured error codes
# --------------------------------------------------------------------------

def test_image_capacity_exceeded_has_code():
    # A small noisy JPEG cannot hold a large message.
    jpeg = _jpeg(64, 64)
    r = client.post(
        "/api/stego/image/encode",
        data={"payload_type": "TEXT_MESSAGE", "preset": "standard",
              "message": "A" * 4000, "compress": "false"},
        files={"cover": ("cover.jpg", jpeg, "image/jpeg")},
    )
    assert r.status_code == 400
    assert r.json()["code"] == "IMAGE_CAPACITY_EXCEEDED"


def test_unsupported_cover_type_code():
    r = client.post(
        "/api/stego/capacity", params={"payload_type": "TEXT_MESSAGE"},
        files={"cover": ("notes.pdf", b"%PDF-1.4", "application/pdf")},
    )
    assert r.status_code == 400
    assert r.json()["code"] == "COVER_TYPE_UNSUPPORTED"


def test_empty_cover_code():
    r = client.post(
        "/api/stego/image/encode",
        data={"payload_type": "TEXT_MESSAGE", "message": "hi"},
        files={"cover": ("cover.png", b"", "image/png")},
    )
    assert r.status_code == 400
    assert r.json()["code"] == "IMAGE_FILE_EMPTY"


def test_missing_message_code():
    r = client.post(
        "/api/stego/image/encode",
        data={"payload_type": "TEXT_MESSAGE", "message": ""},
        files={"cover": ("cover.png", _png(), "image/png")},
    )
    assert r.status_code == 400
    assert r.json()["code"] == "PAYLOAD_MISSING"


def test_unsupported_image_format_code():
    r = client.post(
        "/api/stego/image/encode",
        data={"payload_type": "TEXT_MESSAGE", "message": "hi"},
        files={"cover": ("cover.gif", b"GIF89a\x00", "image/gif")},
    )
    assert r.status_code == 400
    # GIF is neither PNG/BMP nor JPEG -> IMAGE_FORMAT_UNSUPPORTED (or decode fail).
    assert r.json()["code"] in {"IMAGE_FORMAT_UNSUPPORTED", "IMAGE_DECODE_FAILED"}


def test_bad_preset_code():
    r = client.post(
        "/api/stego/image/encode",
        data={"payload_type": "TEXT_MESSAGE", "message": "hi", "preset": "nope"},
        files={"cover": ("cover.jpg", _jpeg(), "image/jpeg")},
    )
    assert r.status_code == 400
    assert r.json()["code"] == "PRESET_INVALID"


def test_failed_image_then_png_succeeds():
    r_fail = client.post(
        "/api/stego/image/encode",
        data={"payload_type": "TEXT_MESSAGE", "message": "A" * 4000, "preset": "heavy"},
        files={"cover": ("cover.jpg", _jpeg(64, 64), "image/jpeg")},
    )
    assert r_fail.status_code == 400
    r_png = client.post(
        "/api/stego/image/encode",
        data={"payload_type": "TEXT_MESSAGE", "message": "hello", "password": "pw"},
        files={"cover": ("after.png", _png(), "image/png")},
    )
    assert r_png.status_code == 200, r_png.text
    assert r_png.headers["content-type"].startswith("image/png")
