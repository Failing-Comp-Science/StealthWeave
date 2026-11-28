#!/usr/bin/env python3
"""Benchmark the standalone compression-proof image-stego module.

Prints a markdown table of measured capacity / PSNR / SSIM / 85→75 survival /
WhatsApp-sim survival. Literature figures are cited paper numbers, not SLAs.

    python evaluation/benchmark_compression_proof.py

No mozjpeg, no live Facebook/Twitter/Signal uploads.
"""
from __future__ import annotations

import os
import sys
import tempfile
from typing import List

import numpy as np
from PIL import Image

_HERE = os.path.dirname(os.path.abspath(__file__))
_BACKEND = os.path.abspath(os.path.join(_HERE, "..", "backend"))
if _BACKEND not in sys.path:
    sys.path.insert(0, _BACKEND)

from modules.image_stego.compression_proof_stego import CompressionProofSteganography
from modules.metrics import psnr as psnr_metric
from modules.metrics import ssim as ssim_metric

KEY = "benchmark-key"
SECRET = b"short passphrase"

# Cited paper / tool numbers for the write-up — not pass/fail thresholds.
LITERATURE = [
    ("LSB (typical, low rate)", ">50 dB", ">0.99", "fails JPEG", "fails"),
    ("STDM / Chen–Wornell QIM", "~40 dB", ">0.95", "survives mid QF", "varies"),
    ("Phasm Armor (STDM+RS)", "n/a (app)", "n/a", "claimed recompress", "Armor, not Fortress"),
]


def _sine_gradient(size: int, phase: float = 0.0) -> np.ndarray:
    yy, xx = np.mgrid[0:size, 0:size]
    r = 128 + 90 * np.sin(xx / 12.0 + phase) + 30 * np.sin((xx + yy) / 40.0)
    g = 128 + 80 * np.cos(yy / 10.0 + phase) + 25 * np.cos((xx - yy) / 55.0)
    b = 128 + 70 * np.sin((xx + 2 * yy) / 18.0 + phase)
    return np.clip(np.stack([r, g, b], axis=-1), 0, 255).astype(np.uint8)


def _whatsapp_sim(src: str, dst: str) -> None:
    img = Image.open(src).convert("RGB")
    if max(img.size) > 1600:
        img.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
    img.save(dst, format="JPEG", quality=65)


def _row(mode: str, size: int, jpeg_quality: int = 75) -> dict:
    rgb = _sine_gradient(size)
    with tempfile.TemporaryDirectory() as td:
        cover = os.path.join(td, "cover.png")
        stego = os.path.join(td, "stego.png" if mode == "lossless" else "stego.jpg")
        Image.fromarray(rgb).save(cover, format="PNG")
        s = CompressionProofSteganography(
            mode=mode, encryption_key=KEY, armor="standard", jpeg_quality=jpeg_quality
        )
        cap = s.get_capacity(cover)
        try:
            metrics = s.embed(cover, SECRET, stego)
            ok = s.extract(stego)["payload"] == SECRET
        except Exception as exc:
            return {
                "mode": mode,
                "size": size,
                "capacity_bytes": cap["capacity_bytes"],
                "psnr": "fail",
                "ssim": "fail",
                "direct": "no",
                "recompress_85_75": "n/a",
                "whatsapp_sim": "n/a",
                "error": str(exc),
            }

        recompress = "n/a"
        whatsapp = "n/a"
        if mode == "dct_robust":
            s85 = CompressionProofSteganography(
                mode=mode, encryption_key=KEY, armor="standard", jpeg_quality=85
            )
            out85 = os.path.join(td, "q85.jpg")
            q75 = os.path.join(td, "q75.jpg")
            try:
                s85.embed(cover, SECRET, out85)
                Image.open(out85).convert("RGB").save(q75, format="JPEG", quality=75)
                recompress = "yes" if s85.extract(q75)["payload"] == SECRET else "no"
            except Exception:
                recompress = "no"
        if mode == "fortress":
            wa = os.path.join(td, "wa.jpg")
            try:
                _whatsapp_sim(stego, wa)
                whatsapp = "yes" if s.extract(wa)["payload"] == SECRET else "no"
            except Exception:
                whatsapp = "no"

        cover_arr = np.asarray(Image.open(cover).convert("RGB"))
        stego_arr = np.asarray(Image.open(stego).convert("RGB"))
        return {
            "mode": mode,
            "size": size,
            "capacity_bytes": cap["capacity_bytes"],
            "psnr": f"{metrics['psnr']:.2f}",
            "ssim": f"{metrics['ssim']:.4f}",
            "direct": "yes" if ok else "no",
            "recompress_85_75": recompress,
            "whatsapp_sim": whatsapp,
            "error": "",
            "psnr_check": psnr_metric(cover_arr, stego_arr),
            "ssim_check": ssim_metric(cover_arr, stego_arr),
        }


def main() -> None:
    rows: List[dict] = [
        _row("lossless", 512),
        _row("dct_robust", 512, jpeg_quality=85),
        _row("fortress", 1024),
    ]
    print("## Compression-proof module (measured)\n")
    print(
        "| mode | cover | capacity_B | PSNR | SSIM | direct | 85→75 | WhatsApp-sim |"
    )
    print("|---|---|---|---|---|---|---|---|")
    for r in rows:
        print(
            f"| {r['mode']} | {r['size']}² | {r['capacity_bytes']} | "
            f"{r['psnr']} | {r['ssim']} | {r['direct']} | "
            f"{r['recompress_85_75']} | {r['whatsapp_sim']} |"
        )
        if r.get("error"):
            print(f"  <!-- {r['error']} -->")
    print("\n## Literature (cited figures, not SLAs)\n")
    print("| source | PSNR | SSIM | JPEG recompress | social |")
    print("|---|---|---|---|---|")
    for src, psnr, ssim, jpeg, social in LITERATURE:
        print(f"| {src} | {psnr} | {ssim} | {jpeg} | {social} |")


if __name__ == "__main__":
    main()
