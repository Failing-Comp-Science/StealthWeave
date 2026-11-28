"""Carrier sniff and the analyze dispatcher.

Lossless images keep the existing LSB scores. JPEG files run the DCT frame
check instead of SPA/RS on decoded pixels. Text gets the zero-width count.
"""
from __future__ import annotations

import io
from typing import Optional

import numpy as np
from PIL import Image

from modules.steganalysis.attacks import (
    ChiSquareAttack,
    PrimarySets,
    RSAnalysis,
    SamplePairAnalysis,
)
from modules.steganalysis.hstg_header import scan_sequential_hstg_header
from modules.steganalysis.qim_lattice import detect_jpeg_qim
from modules.steganalysis.report import DetectorReport, fuse
from modules.steganalysis.sequential_ws import SequentialWS
from modules.steganalysis.text_detect import detect_zero_width

_TEXT_EXT = (".txt", ".md", ".markdown", ".html", ".htm", ".json", ".csv", ".log")
# SPA and RS must both estimate at least this rate before they vote.
_QUANT_RATE = 0.15
_UNSUPPORTED = "Unsupported file. Upload an image, or paste text."


class AnalysisError(ValueError):
    """A file or string the analyzer cannot read. The API maps this to 400."""


def sniff_media(data: bytes, filename: str = "", content_type: str = "") -> str:
    """Return lossless_image, jpeg, or text."""
    name = (filename or "").lower()
    ctype = (content_type or "").lower()
    if ctype.startswith("video/") or ctype.startswith("audio/"):
        raise AnalysisError(_UNSUPPORTED)
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n" or data[:2] == b"BM":
        return "lossless_image"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "lossless_image"
    if data[:4] == b"RIFF" and len(data) >= 12 and data[8:12] == b"WEBP":
        return "lossless_image"
    if data[:4] == b"RIFF" and len(data) >= 12 and data[8:12] == b"WAVE":
        raise AnalysisError(_UNSUPPORTED)
    if len(data) >= 8 and (data[4:8] == b"ftyp" or data[:4] == b"\x1a\x45\xdf\xa3"):
        raise AnalysisError(_UNSUPPORTED)
    if name.endswith(".wav"):
        raise AnalysisError(_UNSUPPORTED)
    if ctype.startswith("text/") or name.endswith(_TEXT_EXT):
        return "text"
    if ctype.startswith("image/") or name.endswith((".png", ".bmp", ".gif", ".webp", ".jpg", ".jpeg")):
        return "lossless_image"
    raise AnalysisError(_UNSUPPORTED)


def _decode_rgb(data: bytes) -> np.ndarray:
    try:
        with Image.open(io.BytesIO(data)) as img:
            return np.asarray(img.convert("RGB"))
    except Exception as exc:  # noqa: BLE001
        raise AnalysisError(f"Could not decode image: {exc}") from exc


def _spatial_reports(rgb: np.ndarray) -> tuple[list[DetectorReport], dict]:
    """Existing LSB detectors. Voting matches the previous image verdict."""
    chi = ChiSquareAttack.detect(rgb)
    spa = SamplePairAnalysis.detect(rgb)
    rs = RSAnalysis.detect(rgb)
    primary = PrimarySets.detect(rgb)
    ws = SequentialWS.detect(rgb, mode="prefix")
    hstg = scan_sequential_hstg_header(rgb)

    chi_detected = bool(chi.get("detected"))
    spa_detected = bool(spa.get("detected"))
    rs_detected = bool(rs.get("detected"))
    primary_detected = bool(primary.get("detected"))
    ws_detected = bool(ws.detected)
    hstg_found = bool(hstg.get("found"))
    spa_rate = float(spa.get("estimated_payload", 0.0))
    rs_rate = float(rs.get("estimated_payload", 0.0))
    quantitative_agree = spa_rate >= _QUANT_RATE and rs_rate >= _QUANT_RATE

    header_estimates = {}
    if hstg.get("bits_per_channel") is not None:
        header_estimates["bits_per_channel"] = int(hstg["bits_per_channel"])
    if hstg.get("payload_bytes") is not None:
        header_estimates["payload_bytes"] = int(hstg["payload_bytes"])

    reports = [
        DetectorReport(
            id="chi_square",
            decision="suspicious" if chi_detected else "clean",
            score=float(chi.get("stego_probability", 0.0)),
            mode="spatial_lsb",
            limitations=["Chi-square is reported and does not vote."],
            votes=False,
        ),
        DetectorReport(
            id="sample_pairs",
            decision="suspicious" if spa_detected else "clean",
            score=spa_rate,
            mode="spatial_lsb",
            limitations=["Sample pairs vote only together with RS, at a rate of at least 0.15."],
            votes=False,
        ),
        DetectorReport(
            id="rs_analysis",
            decision="suspicious" if rs_detected else "clean",
            score=rs_rate,
            mode="spatial_lsb",
            limitations=["RS votes only together with sample pairs, at a rate of at least 0.15."],
            votes=False,
        ),
        DetectorReport(
            id="primary_sets",
            decision="suspicious" if primary_detected else "clean",
            score=float(primary.get("estimated_payload", 0.0)),
            mode="spatial_lsb",
            limitations=["Primary sets are reported and do not vote."],
            votes=False,
        ),
        DetectorReport(
            id="sequential_ws",
            decision="suspicious" if ws_detected else "clean",
            score=float(ws.score),
            mode="spatial_lsb",
            limitations=list(ws.limitations[:2]) or ["Sequential Weighted Stego targets a raster-prefix LSB replacement."],
            placement="raster prefix" if ws_detected else None,
            estimates={"change_rate": float(ws.estimated_change_rate)} if ws_detected else None,
        ),
        DetectorReport(
            id="hstg_header",
            decision="suspicious" if hstg_found else "clean",
            score=1.0 if hstg_found else 0.0,
            mode="spatial_lsb",
            limitations=["The HSTG scan matches this app's unencrypted v1 header at the start of the raster."],
            placement="raster prefix" if hstg_found else None,
            estimates=header_estimates or None,
        ),
    ]

    # Prefix WS and the header miss random-order LSB. SPA and RS still vote,
    # and the existing window scan is the placement evidence.
    if not hstg_found and not ws_detected and quantitative_agree:
        window = SequentialWS.detect(rgb, mode="window")
        reports.append(
            DetectorReport(
                id="sequential_ws_window",
                decision="suspicious" if window.detected else "clean",
                score=float(window.score),
                mode="spatial_lsb",
                limitations=["Window scan for a contiguous LSB run that does not start at the raster origin."],
                votes=bool(window.detected),
                placement="not a raster prefix" if window.detected else None,
            )
        )
        reports.append(
            DetectorReport(
                id="spa_rs",
                decision="suspicious",
                score=min(spa_rate, rs_rate),
                mode="spatial_lsb",
                limitations=["Sample pairs and RS both estimate a rate of at least 0.15, and the prefix scan is clean."],
                placement="not a raster prefix",
                estimates={"spa_rate": spa_rate, "rs_rate": rs_rate},
            )
        )

    legacy = {
        "chi_square": {
            "detected": chi_detected,
            "stego_probability": float(chi.get("stego_probability", 0.0)),
            "chi2_stat": float(chi.get("chi2_stat", 0.0)),
            "prefix_detected": bool(chi.get("prefix_detected")),
        },
        "sample_pairs": {
            "detected": spa_detected,
            "estimated_payload": spa_rate,
        },
        "rs_analysis": {
            "detected": rs_detected,
            "estimated_payload": rs_rate,
        },
        "primary_sets": {
            "detected": primary_detected,
            "estimated_payload": float(primary.get("estimated_payload", 0.0)),
        },
        "sequential_ws": ws.as_api_dict(),
        "hstg_header": {
            "found": hstg_found,
            "bits_per_channel": hstg.get("bits_per_channel"),
            "payload_bytes": hstg.get("payload_bytes"),
            "version": hstg.get("version"),
        },
    }
    return reports, legacy


def _read_text_bytes(data: bytes) -> str:
    for encoding in ("utf-8", "utf-8-sig", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    raise AnalysisError("Could not read that file as text.")


def analyze_bytes(
    data: Optional[bytes] = None,
    *,
    filename: str = "",
    content_type: str = "",
    text: Optional[str] = None,
) -> dict:
    """Run the suite for this carrier and return an AnalyzeResponse payload."""
    if data:
        kind = sniff_media(data, filename, content_type)
    elif text is not None:
        kind = "text"
    else:
        raise AnalysisError(_UNSUPPORTED)

    legacy = {}
    if kind == "lossless_image":
        reports, legacy = _spatial_reports(_decode_rgb(data))
    elif kind == "jpeg":
        try:
            reports = [detect_jpeg_qim(data)]
        except ValueError as exc:
            raise AnalysisError(str(exc)) from exc
    elif kind == "text":
        body = text if text is not None and data is None else _read_text_bytes(data)
        reports = [detect_zero_width(body if body is not None else "")]
    else:
        raise AnalysisError("Unsupported file.")

    payload = fuse(reports, kind)
    payload.update(legacy)
    return payload
