"""Shared steganalysis report and fusion.

A detector may only accuse the mode it was built for. Framing evidence can
accuse that mode alone. Chi-square and primary sets stay visible and do not
vote. Modes this carrier cannot see are listed under ``not_tested`` instead of
being called clean.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


@dataclass
class DetectorReport:
    """One detector run. ``votes`` is false for scores that must not accuse."""

    id: str
    decision: str  # clean | suspicious | inconclusive | not_applicable
    score: float
    mode: str
    limitations: List[str] = field(default_factory=list)
    votes: bool = True
    #: When True, an inconclusive decision blocks a clean verdict.
    blocks_clean: bool = False
    placement: Optional[str] = None
    estimates: Optional[dict] = None

    def as_dict(self) -> dict:
        out = {
            "id": self.id,
            "decision": self.decision,
            "score": float(self.score),
            "mode": self.mode,
            "limitations": list(self.limitations),
        }
        if self.placement:
            out["placement"] = self.placement
        if self.estimates:
            out["estimates"] = self.estimates
        return out


# Modes a classical detector in this change cannot honestly see.
_ALWAYS_UNTESTED = (
    (
        "adaptive_lsb",
        "Adaptive LSB placement is built to evade these classical tests.",
    ),
    (
        "fortress_ba_qim",
        "BA-QIM fortress is not tested.",
    ),
    (
        "stdm",
        "JPEG STDM is not tested.",
    ),
)

_SKIP = {
    "spatial_lsb": "Spatial LSB tests apply to a lossless image.",
    "jpeg_dct_qim": "JPEG DCT-QIM tests apply to a JPEG file.",
}

APPLICABLE = {
    "lossless_image": {"spatial_lsb"},
    "jpeg": {"jpeg_dct_qim"},
    "text": {"link_zero_width"},
}


def not_tested(media_kind: str) -> List[dict]:
    """Modes this carrier's suites do not cover, plus the always-blind ones."""
    seen = APPLICABLE.get(media_kind, set())
    rows = [
        {"mode": mode, "reason": reason}
        for mode, reason in _SKIP.items()
        if mode not in seen
    ]
    rows.extend({"mode": mode, "reason": reason} for mode, reason in _ALWAYS_UNTESTED)
    return rows


def fuse(reports: List[DetectorReport], media_kind: str) -> Dict:
    """Turn detector reports into a verdict and a list of suspected modes.

    ``lsb_suspected`` is the spatial-LSB alias of ``stego_suspected`` so
    existing clients keep reading the image result.
    """
    accused: Dict[str, dict] = {}
    inconclusive = False
    for report in reports:
        if report.decision == "inconclusive" and report.blocks_clean:
            inconclusive = True
        if not report.votes or report.decision != "suspicious":
            continue
        bucket = accused.setdefault(
            report.mode,
            {"evidence": [], "placement": None, "estimates": {}},
        )
        bucket["evidence"].append(report.id)
        if report.placement and not bucket["placement"]:
            bucket["placement"] = report.placement
        if report.estimates:
            bucket["estimates"].update(report.estimates)

    suspected = [
        {
            "mode": mode,
            "placement": info["placement"],
            "evidence": info["evidence"],
            "estimates": info["estimates"] or None,
        }
        for mode, info in accused.items()
    ]
    if any(row["mode"] == "spatial_lsb" for row in suspected):
        verdict = "lsb_suspected"
    elif suspected:
        verdict = "stego_suspected"
    elif inconclusive:
        verdict = "inconclusive"
    else:
        verdict = "likely_clean"
    return {
        "verdict": verdict,
        "media_kind": media_kind,
        "suspected_modes": suspected,
        "suites": [report.as_dict() for report in reports],
        "not_tested": not_tested(media_kind),
    }
