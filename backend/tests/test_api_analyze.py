"""Tests for POST /api/stego/analyze (chi-square + SPA + RS steganalysis)."""
import io
import os
import random
import sys
from unittest.mock import patch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from app.main import app
from modules.image_stego import LSBEmbedder

client = TestClient(app)
URL = "/api/stego/analyze"


def _png_bytes(rgb: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, format="PNG")
    return buf.getvalue()


def _natural_image(seed=0, size=256):
    rng = np.random.RandomState(seed)
    x = np.linspace(0, 1, size)
    y = np.linspace(0, 1, size)
    xx, yy = np.meshgrid(x, y)
    base = 128 + 60 * np.sin(3 * xx) * np.cos(2 * yy)
    img = np.stack([base, base * 0.9, base * 1.1], axis=-1)
    img += rng.randn(size, size, 3) * 3
    return np.clip(img, 0, 255).astype(np.uint8)


def test_analyze_clean_image_schema():
    png = _png_bytes(_natural_image())
    r = client.post(URL, files={"cover": ("cover.png", png, "image/png")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["verdict"] in ("likely_clean", "lsb_suspected")
    assert "detected" in body["chi_square"]
    assert "stego_probability" in body["chi_square"]
    assert "chi2_stat" in body["chi_square"]
    assert "prefix_detected" in body["chi_square"]
    assert "detected" in body["sample_pairs"]
    assert "estimated_payload" in body["sample_pairs"]
    assert "detected" in body["rs_analysis"]
    assert "estimated_payload" in body["rs_analysis"]
    assert "detected" in body["primary_sets"]
    assert "estimated_payload" in body["primary_sets"]
    ws = body["sequential_ws"]
    assert ws["detector"] == "sequential_ws"
    assert ws["decision"] in ("clean", "suspicious", "inconclusive")
    assert "detected" in ws
    assert "candidate_curve" in ws
    assert "channel_scores" in ws
    header = body["hstg_header"]
    assert "found" in header
    assert header["found"] is False


def test_analyze_clean_natural_png_likely_clean():
    png = _png_bytes(_natural_image(seed=0))
    r = client.post(URL, files={"cover": ("cover.png", png, "image/png")})
    assert r.status_code == 200, r.text
    assert r.json()["verdict"] == "likely_clean"


def test_analyze_textured_cover_likely_clean():
    rng = np.random.RandomState(1)
    yy, xx = np.mgrid[0:256, 0:256]
    rch = 120 + 40 * np.sin(xx / 9.0) + rng.randn(256, 256) * 8
    gch = 90 + 50 * np.cos(yy / 7.0) + rng.randn(256, 256) * 8
    bch = 140 + 35 * np.sin((xx + yy) / 11.0) + rng.randn(256, 256) * 8
    img = np.clip(np.stack([rch, gch, bch], axis=-1), 0, 255).astype(np.uint8)
    r = client.post(URL, files={"cover": ("tex.png", _png_bytes(img), "image/png")})
    assert r.status_code == 200, r.text
    assert r.json()["verdict"] == "likely_clean"


def test_analyze_flat_cover_likely_clean():
    img = np.full((256, 256, 3), 128, dtype=np.uint8)
    r = client.post(URL, files={"cover": ("flat.png", _png_bytes(img), "image/png")})
    assert r.status_code == 200, r.text
    assert r.json()["verdict"] == "likely_clean"


def test_analyze_jpeg_too_few_blocks_is_inconclusive():
    # This quality-50 frame has fewer than 128 eligible luma blocks, so the
    # lattice test cannot separate a prefix from a tail.
    png = _natural_image(seed=2)
    buf = io.BytesIO()
    Image.fromarray(png).save(buf, format="JPEG", quality=50)
    r = client.post(
        URL, files={"cover": ("photo.jpg", buf.getvalue(), "image/jpeg")}
    )
    assert r.status_code == 200, r.text
    assert r.json()["verdict"] == "inconclusive"


def test_analyze_sequential_lsb_is_suspected():
    # Modest payload (not a stuffed image) — sequential LSB on a raster prefix.
    cover = _natural_image(seed=1)
    payload = os.urandom(2500)
    stego = LSBEmbedder(random_order=False, bits_per_channel=1).embed(
        cover, payload, "key"
    ).stego_media
    r = client.post(
        URL, files={"cover": ("stego.png", _png_bytes(stego), "image/png")}
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["verdict"] == "lsb_suspected"
    assert (
        body["hstg_header"]["found"]
        or body["sample_pairs"]["detected"]
        or body["rs_analysis"]["detected"]
        or body["primary_sets"]["detected"]
        or body["sequential_ws"]["detected"]
    )
    assert body["hstg_header"]["found"] is True
    assert body["hstg_header"]["bits_per_channel"] == 1


def test_analyze_short_text_message_is_suspected():
    """Typed-message size (~11 B) misses WS on texture; the HSTG header still votes."""
    from modules.container import CompressionPresetId, PayloadType, build_container

    rng = np.random.RandomState(1)
    yy, xx = np.mgrid[0:256, 0:256]
    rch = 120 + 40 * np.sin(xx / 9.0) + rng.randn(256, 256) * 8
    gch = 90 + 50 * np.cos(yy / 7.0) + rng.randn(256, 256) * 8
    bch = 140 + 35 * np.sin((xx + yy) / 11.0) + rng.randn(256, 256) * 8
    cover = np.clip(np.stack([rch, gch, bch], axis=-1), 0, 255).astype(np.uint8)
    container = build_container(
        b"test hidden",
        PayloadType.TEXT_MESSAGE,
        compression_preset=CompressionPresetId.LIGHT,
        compress=True,
        use_ecc=True,
    )
    stego = LSBEmbedder(random_order=False, bits_per_channel=1).embed(
        cover, container, ""
    ).stego_media
    r = client.post(
        URL, files={"cover": ("stego.png", _png_bytes(stego), "image/png")}
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["verdict"] == "lsb_suspected"
    assert body["hstg_header"]["found"] is True


def test_analyze_rejects_non_image():
    r = client.post(
        URL,
        files={"cover": ("notes.pdf", b"%PDF-1.4 fake", "application/pdf")},
    )
    assert r.status_code == 400


def _modes(body):
    return [row["mode"] for row in body["suspected_modes"]]


def _suite(body, suite_id):
    return next(row for row in body["suites"] if row["id"] == suite_id)


def test_analyze_names_spatial_lsb_and_lists_untested_modes():
    cover = _natural_image(seed=1)
    stego = LSBEmbedder(random_order=False, bits_per_channel=1).embed(
        cover, os.urandom(2500), "key"
    ).stego_media
    r = client.post(URL, files={"cover": ("stego.png", _png_bytes(stego), "image/png")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["media_kind"] == "lossless_image"
    assert body["verdict"] == "lsb_suspected"
    assert _modes(body) == ["spatial_lsb"]
    untested = {row["mode"] for row in body["not_tested"]}
    assert {"adaptive_lsb", "fortress_ba_qim", "stdm"} <= untested
    assert "link_url_permutation" not in untested
    assert "link_zero_width" not in untested
    assert "audio_time_lsb" not in untested
    assert "audio_block_qim" not in untested


def test_analyze_random_order_is_not_a_raster_prefix():
    rng = np.random.RandomState(1)
    size = 96
    yy, xx = np.mgrid[0:size, 0:size]
    channels = []
    for shift, scale in ((120, 40), (90, 50), (140, 35)):
        channels.append(shift + scale * np.sin((xx + yy) / 9.0) + rng.randn(size, size) * 2)
    cover = np.clip(np.stack(channels, axis=-1), 0, 255).astype(np.uint8)
    rnd = random.Random(2)
    with patch("os.urandom", lambda n: bytes(rnd.getrandbits(8) for _ in range(n))):
        stego = LSBEmbedder(random_order=True, bits_per_channel=1).embed(
            cover, b"x" * 2500, "k"
        ).stego_media
    r = client.post(URL, files={"cover": ("rand.png", _png_bytes(stego), "image/png")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["verdict"] == "lsb_suspected"
    assert body["suspected_modes"][0]["placement"] == "not a raster prefix"
    assert body["sequential_ws"]["detected"] is False


def test_analyze_jpeg_qim_flags_stego_not_its_cover():
    from modules.capacity.dct_embedder import encode_jpeg
    from modules.container import CompressionPresetId, PayloadType, build_container

    yy, xx = np.mgrid[0:384, 0:384]
    rgb = np.clip(np.stack([
        128 + 90 * np.sin(xx / 12.0) + 30 * np.sin((xx + yy) / 40.0),
        128 + 80 * np.cos(yy / 10.0) + 25 * np.cos((xx - yy) / 55.0),
        128 + 70 * np.sin((xx + 2 * yy) / 18.0),
    ], axis=-1), 0, 255).astype(np.uint8)
    cover_buf = io.BytesIO()
    Image.fromarray(rgb).save(cover_buf, format="JPEG", quality=95)
    cover = client.post(URL, files={"cover": ("cover.jpg", cover_buf.getvalue(), "image/jpeg")})
    assert cover.status_code == 200, cover.text
    assert cover.json()["verdict"] == "likely_clean"
    assert cover.json()["media_kind"] == "jpeg"
    assert "chi_square" not in {row["id"] for row in cover.json()["suites"]}

    container = build_container(
        b"legacy dct",
        PayloadType.TEXT_MESSAGE,
        compression_preset=CompressionPresetId.LIGHT,
        compress=False,
    )
    stego, _stats = encode_jpeg(rgb, container, quality_factor=95)
    r = client.post(URL, files={"cover": ("stego.jpg", stego, "image/jpeg")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["verdict"] == "stego_suspected"
    assert _modes(body) == ["jpeg_dct_qim"]
    assert _suite(body, "jpeg_qim_lattice")["decision"] == "suspicious"


def test_analyze_plain_jpeg_is_not_a_detection():
    # A noisy JPEG used to clear the old prefix-gap cut with nothing embedded.
    rng = np.random.RandomState(0)
    rgb = rng.randint(0, 256, (256, 256, 3), dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, format="JPEG", quality=85)
    r = client.post(URL, files={"cover": ("plain.jpg", buf.getvalue(), "image/jpeg")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["verdict"] == "likely_clean"
    assert _suite(body, "jpeg_qim_lattice")["decision"] == "clean"
    assert _modes(body) == []


def test_analyze_zero_width_does_not_run_image_detectors():
    from modules.link_stego.link_stego import ZeroWidthEmbedder

    plain = "https://example.com/path/to/a/long/resource " * 40
    clean = client.post(URL, data={"text": plain})
    assert clean.status_code == 200, clean.text
    assert clean.json()["verdict"] == "likely_clean"
    assert clean.json()["media_kind"] == "text"
    assert clean.json()["chi_square"] is None
    assert "sample_pairs" not in {row["id"] for row in clean.json()["suites"]}
    assert "link_url_permutation" not in {row["mode"] for row in clean.json()["not_tested"]}

    stego = ZeroWidthEmbedder().embed(plain, b"hi", "k").stego_media
    r = client.post(URL, data={"text": stego})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["verdict"] == "stego_suspected"
    assert _modes(body) == ["link_zero_width"]
    assert _suite(body, "zero_width")["decision"] == "suspicious"


def test_analyze_wav_is_rejected():
    r = client.post(URL, files={"cover": ("clip.wav", b"RIFF\x00\x00\x00\x00WAVE", "audio/wav")})
    assert r.status_code == 400, r.text
    assert "suites" not in r.json()


def test_analyze_tiny_jpeg_is_inconclusive():
    rgb = np.full((32, 32, 3), 140, dtype=np.uint8)
    buf = io.BytesIO()
    Image.fromarray(rgb).save(buf, format="JPEG", quality=50)
    r = client.post(URL, files={"cover": ("tiny.jpg", buf.getvalue(), "image/jpeg")})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["media_kind"] == "jpeg"
    assert body["verdict"] == "inconclusive"
    assert _suite(body, "jpeg_qim_lattice")["decision"] == "inconclusive"


def test_analyze_mp4_is_rejected():
    r = client.post(URL, files={"cover": ("clip.mp4", b"\x00\x00\x00\x18ftypmp42", "video/mp4")})
    assert r.status_code == 400, r.text
    assert "suites" not in r.json()
