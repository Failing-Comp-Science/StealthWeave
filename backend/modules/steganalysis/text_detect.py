"""Zero-width text detector.

The link embedder writes U+200B, U+200C, U+200D, and U+FEFF. A real payload
carries the 14-byte header, which is 56 of those characters (2 bits each).
A stray invisible character is ignored.
"""
from __future__ import annotations

from modules.link_stego.link_stego import ZWC_CHARS
from modules.steganalysis.report import DetectorReport

# One payload byte is 4 characters. 8 ignores a copy-paste accident and still
# catches a header fragment. A full header is 56.
_MIN_RUN = 8

_ALPHABET = frozenset(ZWC_CHARS)


def detect_zero_width(text: str) -> DetectorReport:
    count = sum(1 for ch in text if ch in _ALPHABET)
    limitations = [
        "Counts U+200B, U+200C, U+200D, and U+FEFF.",
        "Fewer than 8 of those characters is treated as a stray mark, not a payload.",
        "This is the alphabet, not proof of a specific hidden message.",
    ]
    return DetectorReport(
        id="zero_width",
        decision="suspicious" if count >= _MIN_RUN else "clean",
        score=float(count),
        mode="link_zero_width",
        limitations=limitations,
        estimates={"zwc_count": count},
    )
