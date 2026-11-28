"""JPEG detector for this app's DCT-QIM frame.

A prefix lattice gap also shows up on ordinary JPEGs (the scan keeps the
largest gap, and a photo is not stationary). The embedder writes a
self-describing HSTG frame, so a detection is that frame recovered by the
extractor. A gap without the frame is not a detection.
"""
from __future__ import annotations

import io
from typing import Optional

import numpy as np
from PIL import Image

from modules.base import MAGIC
from modules.capacity.dct_embedder import (
    _blockwise_dct2,
    _rgb_to_ycbcr,
    extract_payload,
)
from modules.steganalysis.report import DetectorReport

# Fewer eligible blocks than this cannot hold a framed payload.
_MIN_BLOCKS = 128


def _eligible_count(plane: np.ndarray, table: np.ndarray) -> int:
    """Eligible luma blocks: at least MIN_AC non-zero quantized AC coefficients."""
    from modules.capacity.dct_embedder import MIN_AC

    coeffs = _blockwise_dct2(plane)
    quant = np.round(coeffs / table[None, :, None, :])
    mag = np.abs(quant)
    mag[:, 0, :, 0] = 0.0
    count = np.count_nonzero(mag, axis=(1, 3))
    return int(np.count_nonzero(count.ravel() >= MIN_AC))


def _jpeg_report(
    decision: str,
    score: float,
    limitations: list,
    *,
    blocks_clean: bool = False,
    extra: Optional[str] = None,
    estimates: Optional[dict] = None,
) -> DetectorReport:
    notes = list(limitations)
    if extra:
        notes.append(extra)
    return DetectorReport(
        id="jpeg_qim_lattice",
        decision=decision,
        score=float(score),
        mode="jpeg_dct_qim",
        limitations=notes,
        blocks_clean=blocks_clean,
        estimates=estimates,
    )


def detect_jpeg_qim(jpeg: bytes) -> DetectorReport:
    """Recover this app's JPEG DCT-QIM frame, or report that it is absent.

    A tight prefix of block magnitudes is common in an ordinary JPEG, so that
    gap does not accuse. The embedder's frame does.
    """
    limitations = [
        "Recovers this app's JPEG DCT-QIM frame (HSTG).",
        "An ordinary JPEG can sit closer to a QIM step in one region than another. That gap is not a detection.",
        "A miss is not a clearance for other JPEG methods. A flag is not proof of a specific hidden file.",
    ]
    try:
        img = Image.open(io.BytesIO(jpeg))
        img.load()
        tables = getattr(img, "quantization", None) or {}
        if 0 not in tables:
            return _jpeg_report(
                "inconclusive", 0.0, limitations,
                blocks_clean=True,
                extra="This JPEG has no luma quantization table.",
            )
        rgb = np.asarray(img.convert("RGB"))
        y, _cb, _cr = _rgb_to_ycbcr(rgb)
        ty = np.array(tables[0], dtype=np.float64).reshape(8, 8)
    except Exception as exc:  # noqa: BLE001 - caller turns this into a 400
        raise ValueError(f"Could not read JPEG coefficients: {exc}") from exc

    if _eligible_count(y, ty) < _MIN_BLOCKS:
        return _jpeg_report(
            "inconclusive", 0.0, limitations,
            blocks_clean=True,
            extra="Fewer than 128 eligible luma blocks.",
        )
    blob = extract_payload(jpeg)
    if blob.startswith(MAGIC):
        return _jpeg_report(
            "suspicious", 1.0, limitations,
            estimates={"recovered_bytes": len(blob)},
        )
    return _jpeg_report("clean", 0.0, limitations)
