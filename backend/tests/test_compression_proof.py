"""Tests for the standalone compression-proof image-stego module.

Covers are 512x512 sine-gradient synthetics (1024x1024 for fortress: AES-GCM
+ RS + r=15 cannot fit in 512²). No mozjpeg, no live social uploads.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import numpy as np
import pytest
from PIL import Image

from modules.image_stego._stdm import stdm_project_embed, stdm_project_extract
from modules.image_stego.compression_proof_stego import CompressionProofSteganography

KEY = "test-key-compression-proof"
SECRET = b"short passphrase"
CAPACITY_KEYS = {
    "mode",
    "capacity_bytes",
    "raw_bytes",
    "bits_per_channel",
    "estimated_survival_rate",
}


def _sine_gradient(size: int = 512) -> np.ndarray:
    yy, xx = np.mgrid[0:size, 0:size]
    r = 128 + 90 * np.sin(xx / 12.0) + 30 * np.sin((xx + yy) / 40.0)
    g = 128 + 80 * np.cos(yy / 10.0) + 25 * np.cos((xx - yy) / 55.0)
    b = 128 + 70 * np.sin((xx + 2 * yy) / 18.0)
    return np.clip(np.stack([r, g, b], axis=-1), 0, 255).astype(np.uint8)


def _write_png(path, size=512):
    Image.fromarray(_sine_gradient(size)).save(path, format="PNG")
    return path


def _whatsapp_sim(src, dst):
    img = Image.open(src).convert("RGB")
    w, h = img.size
    if max(w, h) > 1600:
        img.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
    img.save(dst, format="JPEG", quality=65)


def test_stdm_projection_parity_roundtrip():
    rng = np.random.RandomState(0)
    x = rng.randn(8)
    u = rng.randn(8)
    u /= np.linalg.norm(u)
    delta, dither = 20.0, 3.1
    for bit in (0, 1):
        y = stdm_project_embed(x, bit, u, delta, dither)
        assert stdm_project_extract(y, u, delta, dither) == bit


def test_get_capacity_keys(tmp_path):
    cover = _write_png(tmp_path / "c.png")
    for mode in ("lossless", "dct_robust", "fortress"):
        cap = CompressionProofSteganography(mode=mode, encryption_key=KEY).get_capacity(
            str(cover)
        )
        assert CAPACITY_KEYS.issubset(cap.keys())
        assert cap["mode"] == mode
        assert cap["raw_bytes"] == 512 * 512 * 3 * 2 // 8


def test_lossless_roundtrip_2bit_quality(tmp_path):
    cover = str(_write_png(tmp_path / "c.png"))
    out = str(tmp_path / "stego.png")
    s = CompressionProofSteganography(
        mode="lossless", encryption_key=KEY, bits_per_channel=2
    )
    result = s.embed(cover, SECRET, out)
    assert result["psnr"] > 40
    assert result["ssim"] > 0.95
    assert s.extract(out)["payload"] == SECRET


def test_lossless_roundtrip_4bit(tmp_path):
    cover = str(_write_png(tmp_path / "c.png"))
    out = str(tmp_path / "stego.png")
    s = CompressionProofSteganography(
        mode="lossless", encryption_key=KEY, bits_per_channel=4
    )
    result = s.embed(cover, SECRET, out)
    assert result["psnr"] > 40
    assert result["ssim"] > 0.95
    assert s.extract(out)["payload"] == SECRET


def test_dct_robust_roundtrip(tmp_path):
    cover = str(_write_png(tmp_path / "c.png"))
    out = str(tmp_path / "stego.jpg")
    s = CompressionProofSteganography(
        mode="dct_robust", encryption_key=KEY, armor="standard", jpeg_quality=75
    )
    s.embed(cover, SECRET, out)
    assert s.extract(out)["payload"] == SECRET


def test_dct_recompress_85_to_75(tmp_path):
    cover = str(_write_png(tmp_path / "c.png"))
    out = str(tmp_path / "stego.jpg")
    recompressed = str(tmp_path / "q75.jpg")
    s = CompressionProofSteganography(
        mode="dct_robust", encryption_key=KEY, armor="standard", jpeg_quality=85
    )
    s.embed(cover, SECRET, out)
    Image.open(out).convert("RGB").save(recompressed, format="JPEG", quality=75)
    assert s.extract(recompressed)["payload"] == SECRET


def test_fortress_whatsapp_sim(tmp_path):
    cover = str(_write_png(tmp_path / "c.png", size=1024))
    out = str(tmp_path / "stego.jpg")
    wa = str(tmp_path / "wa.jpg")
    s = CompressionProofSteganography(
        mode="fortress", encryption_key=KEY, jpeg_quality=75
    )
    s.embed(cover, SECRET, out)
    assert s.extract(out)["payload"] == SECRET
    _whatsapp_sim(out, wa)
    assert s.extract(wa)["payload"] == SECRET


def test_wrong_key_fails(tmp_path):
    cover = str(_write_png(tmp_path / "c.png"))
    out = str(tmp_path / "stego.png")
    s = CompressionProofSteganography(mode="lossless", encryption_key=KEY)
    s.embed(cover, SECRET, out)
    bad = CompressionProofSteganography(mode="lossless", encryption_key="not-the-key")
    with pytest.raises(ValueError):
        bad.extract(out)


def test_oversize_payload_raises(tmp_path):
    cover = str(_write_png(tmp_path / "c.png"))
    s = CompressionProofSteganography(mode="lossless", encryption_key=KEY)
    cap = s.get_capacity(cover)["capacity_bytes"]
    with pytest.raises(ValueError, match="too large"):
        s.embed(cover, b"x" * (cap + 1), str(tmp_path / "out.png"))
