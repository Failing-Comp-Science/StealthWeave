"""
Pydantic models for the stego API (request validation + OpenAPI schema).

Payload-type enum matches the HSTG v2 container (``modules.container.PayloadType``):
TEXT_MESSAGE, TEXT_FILE, IMAGE. Cover type is derived server-side from the
uploaded file.

Carrier presets (NEW in Stage 2) are the first-class axis governing carrier
capacity and transfer semantics, independent of payload compression.
"""
from __future__ import annotations

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field


class CoverType(str, Enum):
    IMAGE = "IMAGE"


class PayloadType(str, Enum):
    TEXT_MESSAGE = "TEXT_MESSAGE"
    TEXT_FILE = "TEXT_FILE"
    IMAGE = "IMAGE"


class CompressionPreset(str, Enum):
    """Channel-level compression presets exposed by the API.

    Mirrors ``modules.container.CompressionPreset`` (NO_COMPRESSION /
    CHAT_STANDARD / CHAT_HD). This is the PAYLOAD compression axis.
    """
    NO_COMPRESSION = "NO_COMPRESSION"
    CHAT_STANDARD = "CHAT_STANDARD"
    CHAT_HD = "CHAT_HD"


class CarrierPreset(str, Enum):
    """Carrier-level presets governing capacity and transfer semantics (Stage 2).

    Independent of payload compression. These are the first-class carrier presets:
    - CHAT_STANDARD: WhatsApp/Messenger default upload (survives aggressive re-encode)
    - CHAT_HD: WhatsApp/Messenger HD toggle (survives moderate re-encode)
    - LOSSLESS_HIGH_CAPACITY: Pendrive/LAN/disk transfer (direct extraction only)
    """
    CHAT_STANDARD = "chat_standard"
    CHAT_HD = "chat_hd"
    LOSSLESS_HIGH_CAPACITY = "lossless_high_capacity"


class PayloadCompression(str, Enum):
    """Payload compression mode (independent of carrier preset).

    NO_COMPRESSION: Raw payload -> RS-ECC -> AES-GCM (no DEFLATE)
    DEFLATE: Payload -> DEFLATE -> RS-ECC -> AES-GCM
    """
    NO_COMPRESSION = "NO_COMPRESSION"
    DEFLATE = "DEFLATE"


# Restricted cover/payload matrix enforced at the API layer.
#   IMAGE cover -> {TEXT_MESSAGE, TEXT_FILE, IMAGE}
ALLOWED_PAYLOADS = {
    CoverType.IMAGE: [PayloadType.TEXT_MESSAGE, PayloadType.TEXT_FILE, PayloadType.IMAGE],
}

KNOWN_PAYLOAD_TOKENS = {"TEXT_MESSAGE", "TEXT_FILE", "IMAGE"}


class PresetCapacity(BaseModel):
    """Capacity for one compression preset.

    Image presets populate ``target_quality_factor`` +
    ``max_bytes_text_message`` / ``max_bytes_text_file`` / ``max_bytes_image``.

    ``compression_preset`` / ``text_compression_factor`` echo the channel-level
    compression preset the capacity was computed under (e.g. NO_COMPRESSION =>
    factor 1.0).

    ``preset_id`` / ``preset_label`` (NEW) name the UNIFIED user-facing preset
    this row corresponds to (LOSSLESS / CHAT_STANDARD / CHAT_HD) —
    the single preset axis the frontend presents.
    """
    id: str
    name: str
    description: str
    technique: str
    expected_ber: float = Field(..., description="Modeled post-ECC BER at the preset target quality")
    survivability_description: str

    # Unified user-facing preset axis (NEW)
    preset_id: Optional[str] = None
    preset_label: Optional[str] = None

    # Channel-level compression context (per-call, echoed into every carrier)
    compression_preset: Optional[str] = None
    text_compression_factor: Optional[float] = None

    # Image-only
    target_quality_factor: Optional[int] = None
    max_bytes_text_message: Optional[int] = None
    max_bytes_text_file: Optional[int] = None

    # Image payload
    max_bytes_image: Optional[int] = None

    # Diagnostics (optional; useful for the evaluation harness)
    total_blocks: Optional[int] = None
    high_texture_blocks: Optional[int] = None
    usable_coeff_slots: Optional[int] = None
    width: Optional[int] = None
    height: Optional[int] = None

    # Itemized accounting breakdown (NEW in Stage 2)
    accounting: Optional[dict] = None


class CapacityResponse(BaseModel):
    cover_type: CoverType
    payload_type: PayloadType
    compression_preset: CompressionPreset
    #: Unified user-facing preset axis (LOSSLESS | CHAT_STANDARD |
    #: CHAT_HD); None when the request used a legacy compression_preset only.
    preset: Optional[str] = None
    allowed_payload_types: List[PayloadType]
    container_version: int
    presets: List[PresetCapacity]


class DecodeResponse(BaseModel):
    """Recovered payload from a stego image."""
    payload_type: PayloadType
    container_version: int
    original_filename: Optional[str] = None
    mime_type: Optional[str] = None
    message: Optional[str] = None
    payload_base64: Optional[str] = None
    compressed: Optional[bool] = None


class AnalyzeDetectorResult(BaseModel):
    """One classical steganalysis detector's output."""
    detected: bool
    stego_probability: Optional[float] = None
    chi2_stat: Optional[float] = None
    estimated_payload: Optional[float] = None
    prefix_detected: Optional[bool] = None


class SequentialWsCandidate(BaseModel):
    """One hypothesized prefix/window on the sequential-WS curve."""
    end: int
    raw_score: float
    adjusted_p_value: Optional[float] = None


class SequentialWsChannelScores(BaseModel):
    red: float
    green: float
    blue: float


class SequentialWsResult(BaseModel):
    """Sequential Weighted Stego (Ker) scan of an RGB raster prefix.

    ``decision`` is ``clean``, ``suspicious``, or ``inconclusive``.
    ``suspicious`` means statistically suspicious for sequential LSB
    replacement — not proof that hidden data exists. ``score`` is the
    maximum standardized WS statistic (z), not a probability.
    """
    detector: str = "sequential_ws"
    decision: str
    score: float
    p_value: Optional[float] = None
    estimated_change_rate: float
    estimated_payload_bits: Optional[int] = None
    estimated_prefix_samples: Optional[int] = None
    channel_scores: SequentialWsChannelScores
    candidate_curve: List[SequentialWsCandidate]
    runtime_ms: float
    limitations: List[str]
    implementation_version: str
    detected: bool


class HstgHeaderScan(BaseModel):
    """Sequential-LSB probe for this app's unencrypted v1 HSTG wrapper.

    ``found`` means the raster LSBs begin with a plausible HSTG v1 header
    (magic, version, encrypted flag, length that fits the cover). That is
    this encoder's framing, not a generic LSB proof. ``payload_bytes`` is
    the v1 LENGTH field (AES-GCM wrapper size).
    """
    found: bool
    bits_per_channel: Optional[int] = None
    payload_bytes: Optional[int] = None
    version: Optional[int] = None


class SuiteReport(BaseModel):
    """One detector in the suite that ran for this carrier."""
    id: str
    decision: str
    score: float
    mode: str
    limitations: List[str] = []
    placement: Optional[str] = None
    estimates: Optional[dict] = None


class SuspectedMode(BaseModel):
    """A mode the fusion is willing to name, with the detectors that accused it."""
    mode: str
    placement: Optional[str] = None
    evidence: List[str]
    estimates: Optional[dict] = None


class NotTestedMode(BaseModel):
    """A mode this carrier's suites cannot see. Absence is not clearance."""
    mode: str
    reason: str


class AnalyzeResponse(BaseModel):
    """Steganalysis for one carrier.

    ``verdict`` is ``likely_clean``, ``stego_suspected``, ``inconclusive``, or
    the spatial alias ``lsb_suspected`` (this app's HSTG header, sequential
    WS, or SPA and RS both at a rate of at least 0.15 on a lossless image).
    The named mode is ``suspected_modes``, not a new verdict word.
    Chi-square and primary sets are reported on lossless images and do not
    vote. JPEG files do not run the spatial suite. A flag is not proof of a
    specific hidden file, and ``not_tested`` lists modes that were not checked.
    """
    verdict: str
    media_kind: str
    suspected_modes: List[SuspectedMode] = []
    suites: List[SuiteReport] = []
    not_tested: List[NotTestedMode] = []
    chi_square: Optional[AnalyzeDetectorResult] = None
    sample_pairs: Optional[AnalyzeDetectorResult] = None
    rs_analysis: Optional[AnalyzeDetectorResult] = None
    primary_sets: Optional[AnalyzeDetectorResult] = None
    sequential_ws: Optional[SequentialWsResult] = None
    hstg_header: Optional[HstgHeaderScan] = None


class ErrorResponse(BaseModel):
    """Structured API error.

    ``code`` is a stable, machine-readable token (see :class:`StegoErrorCode`)
    the frontend can branch on; ``detail`` is the human-readable message.
    ``detail`` alone is kept for backward compatibility with older clients that
    only read ``detail`` (FastAPI's default 400 shape).
    """
    detail: str
    code: Optional[str] = None


class StegoErrorCode(str, Enum):
    """Stable error codes surfaced by the stego endpoints (task Phase 2C).

    Grouped by stage so the frontend can decide whether an error is a
    user-recoverable validation problem (bad file / too large) or an
    engine/environment failure.
    """
    # --- cover / input validation ---
    COVER_TYPE_UNSUPPORTED = "COVER_TYPE_UNSUPPORTED"
    PAYLOAD_TYPE_INVALID = "PAYLOAD_TYPE_INVALID"
    PAYLOAD_COMBO_INVALID = "PAYLOAD_COMBO_INVALID"
    PRESET_INVALID = "PRESET_INVALID"
    UPLOAD_EMPTY = "UPLOAD_EMPTY"
    UPLOAD_TOO_LARGE = "UPLOAD_TOO_LARGE"

    # --- payload assembly ---
    PAYLOAD_MISSING = "PAYLOAD_MISSING"
    PAYLOAD_TOO_LARGE = "PAYLOAD_TOO_LARGE"

    # --- image ---
    IMAGE_FILE_EMPTY = "IMAGE_FILE_EMPTY"
    IMAGE_FORMAT_UNSUPPORTED = "IMAGE_FORMAT_UNSUPPORTED"
    IMAGE_DECODE_FAILED = "IMAGE_DECODE_FAILED"
    IMAGE_CAPACITY_EXCEEDED = "IMAGE_CAPACITY_EXCEEDED"
    IMAGE_EMBED_FAILED = "IMAGE_EMBED_FAILED"
    IMAGE_NO_PAYLOAD_FOUND = "IMAGE_NO_PAYLOAD_FOUND"

    # --- decode / recovery ---
    DECODE_NO_PAYLOAD = "DECODE_NO_PAYLOAD"
    DECODE_RECOVERY_FAILED = "DECODE_RECOVERY_FAILED"

    # --- catch-all ---
    INTERNAL_ERROR = "INTERNAL_ERROR"
