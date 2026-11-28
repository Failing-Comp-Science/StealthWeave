"""Standalone academic compression-proof image stego (not the live API).

Modes:
  lossless    — texture-ordered multi-bit LSB, saved as PNG
  dct_robust  — STDM on mid-band AC groups + RS/interleave/Armor, saved as JPEG
  fortress    — BA-QIM on 8x8 luma means + Watson Δ tiers + r>=15, saved as JPEG

Crypto order (matches the rest of this repo):
  payload → CRC-32 → AES-GCM → [RS(255,223) → interleave → repeat] → embed
Extract reverses; RS runs before decrypt. Lossless skips RS (PNG is bit-exact).

Do not wrap LSBEmbedder.embed() — it would encrypt twice.
"""
from __future__ import annotations

import struct
import zlib
from pathlib import Path
from typing import Any, Dict, Optional

import numpy as np
from PIL import Image
from scipy.ndimage import sobel

from ..base import FLAG_ECC, FLAG_ENCRYPTED, PayloadHeader
from ..capacity._channel import FRAMING_BITS, LENGTH_COPIES, channel_decode, channel_encode
from ..container import AES_GCM_OVERHEAD, rs_encoded_len
from ..crypto_utils import SteganoCrypto
from ..metrics import bpp, psnr, ssim

from . import _fortress, _stdm

MODES = ("lossless", "dct_robust", "fortress")
ARMOR_REPEAT = {"lite": 1, "standard": 2, "max": 4}
INTERLEAVE_DEPTH = 32

_SURVIVAL = {
    "lossless": 1.0,
    "dct_robust": {"lite": 0.70, "standard": 0.85, "max": 0.95},
    "fortress": 0.92,
}


class CompressionProofSteganography:
    """Path-based facade. Extract is blind (`original_path` is ignored)."""

    def __init__(
        self,
        mode: str = "dct_robust",
        encryption_key: Optional[str] = None,
        bits_per_channel: int = 2,
        armor: str = "standard",
        jpeg_quality: int = 75,
    ):
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        if not 1 <= int(bits_per_channel) <= 4:
            raise ValueError("bits_per_channel must be 1-4")
        if armor not in ARMOR_REPEAT:
            raise ValueError("armor must be lite|standard|max")
        self.mode = mode
        self.encryption_key = "" if encryption_key is None else str(encryption_key)
        self.bits_per_channel = int(bits_per_channel)
        self.armor = armor
        self.jpeg_quality = int(jpeg_quality)

    def embed(self, cover_path: str, payload: bytes, output_path: str) -> Dict[str, Any]:
        if not isinstance(payload, (bytes, bytearray)):
            raise TypeError("payload must be bytes")
        payload = bytes(payload)
        cover = _load_rgb(cover_path)
        cap = self._capacity_for(cover)
        if len(payload) > cap["capacity_bytes"]:
            raise ValueError(
                f"Payload too large: need {len(payload)} bytes, "
                f"capacity {cap['capacity_bytes']} bytes"
            )

        if self.mode == "lossless":
            stego = self._embed_lossless(cover, payload)
            _save_png(stego, output_path)
            stego_out = _load_rgb(output_path)
        else:
            h, w = cover.shape[:2]
            n_slots = (
                _stdm.carrier_count(h, w)
                if self.mode == "dct_robust"
                else _fortress.logical_carrier_count(h, w)
            )
            bits = self._channel_protect(self._pack_payload(payload, ecc=True), n_slots)
            if self.mode == "dct_robust":
                stego = _stdm.embed_stdm(
                    cover, bits, self.encryption_key, self.jpeg_quality
                )
            else:
                stego = _fortress.embed_fortress(
                    cover, bits, self.encryption_key, self.jpeg_quality
                )
            _save_jpeg(stego, output_path, self.jpeg_quality)
            recovered = self.extract(output_path)
            if recovered["payload"] != payload:
                raise ValueError(
                    "post-embed JPEG extract failed (cover unsound for this payload/QF)"
                )
            stego_out = _load_rgb(output_path)

        out: Dict[str, Any] = {
            "output_path": str(output_path),
            "mode": self.mode,
            "payload_bytes": len(payload),
            "capacity_bytes": cap["capacity_bytes"],
            "psnr": float(psnr(cover, stego_out)),
            "ssim": float(ssim(cover, stego_out)),
            "bpp": float(bpp(len(payload) * 8, cover.shape[0] * cover.shape[1])),
            "estimated_survival_rate": cap["estimated_survival_rate"],
        }
        if self.mode == "lossless":
            out["chi_square"] = _chi_square_report(stego_out)
        return out

    def extract(self, stego_path: str, original_path: Optional[str] = None) -> Dict[str, Any]:
        del original_path  # blind
        stego = _load_rgb(stego_path)
        if self.mode == "lossless":
            payload = self._extract_lossless(stego)
        else:
            if self.mode == "dct_robust":
                bits = _stdm.extract_stdm(stego, self.encryption_key, self.jpeg_quality)
            else:
                bits = _fortress.extract_fortress(stego, self.encryption_key)
            blob = self._channel_recover(bits)
            payload = self._unpack_payload(blob)
        return {"payload": payload}

    def get_capacity(self, image_path: str) -> Dict[str, Any]:
        return self._capacity_for(_load_rgb(image_path))

    # ------------------------------------------------------------------
    # Capacity
    # ------------------------------------------------------------------

    def _capacity_for(self, rgb: np.ndarray) -> Dict[str, Any]:
        h, w = rgb.shape[:2]
        raw = h * w * 3 * self.bits_per_channel // 8
        if self.mode == "lossless":
            usable = max(0, raw - PayloadHeader.SIZE - AES_GCM_OVERHEAD)
            survival = _SURVIVAL["lossless"]
            carriers = h * w * 3
        elif self.mode == "dct_robust":
            carriers = _stdm.carrier_count(h, w)
            usable = _max_payload_bytes(carriers // self._repeat())
            survival = _SURVIVAL["dct_robust"][self.armor]
        else:
            carriers = _fortress.logical_carrier_count(h, w)
            usable = _max_payload_bytes(carriers)
            survival = _SURVIVAL["fortress"]
        return {
            "mode": self.mode,
            "width": w,
            "height": h,
            "capacity_bytes": usable,
            "raw_bytes": raw,
            "bits_per_channel": self.bits_per_channel,
            "armor": self.armor,
            "jpeg_quality": self.jpeg_quality,
            "carrier_slots": carriers,
            "estimated_survival_rate": survival,
            "channels": 3,
            "note": (
                "raw_bytes is RGB (H*W*3*bpc/8); grayscale-sized figures in some "
                "papers are ~1/3 of this"
            ),
        }

    def _repeat(self) -> int:
        return ARMOR_REPEAT[self.armor]

    # ------------------------------------------------------------------
    # Payload + channel (RS / interleave / Armor)
    # ------------------------------------------------------------------

    def _pack_payload(self, payload: bytes, ecc: bool) -> bytes:
        encrypted = SteganoCrypto.encrypt_payload(payload, self.encryption_key)
        crc = zlib.crc32(payload) & 0xFFFFFFFF
        flags = FLAG_ENCRYPTED | (FLAG_ECC if ecc else 0)
        header = PayloadHeader(length=len(encrypted), flags=flags, crc32=crc)
        return header.pack() + encrypted

    def _unpack_payload(self, blob: bytes) -> bytes:
        if len(blob) < PayloadHeader.SIZE:
            raise ValueError("Recovered blob too short for header")
        header = PayloadHeader.unpack(blob[: PayloadHeader.SIZE])
        encrypted = blob[PayloadHeader.SIZE : PayloadHeader.SIZE + header.length]
        if len(encrypted) != header.length:
            raise ValueError("Recovered ciphertext shorter than header length")
        plaintext = SteganoCrypto.decrypt_payload(encrypted, self.encryption_key)
        if (zlib.crc32(plaintext) & 0xFFFFFFFF) != header.crc32:
            raise ValueError("CRC mismatch - wrong key or corrupted data")
        return plaintext

    def _channel_protect(self, blob: bytes, n_slots: int) -> np.ndarray:
        bits = _frame_channel(blob)
        r = self._repeat() if self.mode == "dct_robust" else 1
        if r == 1:
            if bits.size > n_slots:
                raise ValueError("channel bitstream exceeds carriers")
            return bits.astype(np.uint8, copy=False)
        n_logical = n_slots // r
        if bits.size > n_logical:
            raise ValueError("channel bitstream exceeds armored capacity")
        padded = np.zeros(n_logical, dtype=np.uint8)
        padded[: bits.size] = bits
        return np.tile(padded, r)

    def _channel_recover(self, bits: np.ndarray) -> bytes:
        bits = np.asarray(bits, dtype=np.uint8).ravel()
        r = self._repeat() if self.mode == "dct_robust" else 1
        if r > 1:
            n_logical = bits.size // r
            if n_logical == 0:
                raise ValueError("Not enough carrier bits")
            copies = bits[: n_logical * r].reshape(r, n_logical)
            ssum = copies.sum(axis=0)
            voted = (ssum * 2 > r).astype(np.uint8)
            ties = ssum * 2 == r
            voted[ties] = copies[0, ties]
            bits = voted
        return _deframe_channel(bits)

    # ------------------------------------------------------------------
    # Lossless: texture-ordered LSB (1-4 bpc)
    # ------------------------------------------------------------------

    def _embed_lossless(self, cover: np.ndarray, payload: bytes) -> np.ndarray:
        blob = self._pack_payload(payload, ecc=False)
        bpc = self.bits_per_channel
        bits = np.unpackbits(np.frombuffer(blob, dtype=np.uint8))
        n_values = (len(bits) + bpc - 1) // bpc
        cost = _texture_cost_map(cover, bpc)
        order = np.argsort(cost.reshape(-1), kind="stable")
        if n_values > order.size:
            raise ValueError("Payload exceeds texture-LSB capacity")
        pad = n_values * bpc - len(bits)
        if pad:
            bits = np.concatenate([bits, np.zeros(pad, dtype=np.uint8)])
        grouped = bits.reshape(n_values, bpc)
        weights = (1 << np.arange(bpc)).astype(np.uint16)
        new_low = (grouped.astype(np.uint16) * weights).sum(axis=1).astype(np.uint8)
        clear_mask = np.uint8((0xFF << bpc) & 0xFF)
        stego = cover.reshape(-1).astype(np.uint8).copy()
        idx = order[:n_values]
        stego[idx] = (stego[idx] & clear_mask) | new_low
        return stego.reshape(cover.shape)

    def _extract_lossless(self, stego: np.ndarray) -> bytes:
        bpc = self.bits_per_channel
        cost = _texture_cost_map(stego, bpc)
        order = np.argsort(cost.reshape(-1), kind="stable")
        flat = stego.reshape(-1).astype(np.uint8)

        def read_bytes(n_bytes: int) -> bytes:
            n_bits = n_bytes * 8
            n_values = (n_bits + bpc - 1) // bpc
            if n_values > order.size:
                raise ValueError("Not enough cover data to read requested bytes")
            vals = flat[order[:n_values]].astype(np.uint16)
            extracted = ((vals[:, None] >> np.arange(bpc)) & 1).astype(np.uint8)
            return bytes(np.packbits(extracted.reshape(-1)[:n_bits]))

        header_bytes = read_bytes(PayloadHeader.SIZE)
        header = PayloadHeader.unpack(header_bytes)
        full = read_bytes(PayloadHeader.SIZE + header.length)
        return self._unpack_payload(full)


def _texture_cost_map(image: np.ndarray, bpc: int) -> np.ndarray:
    """WOW-style cost = 1/(Sobel mag + eps), computed on bpc-cleared pixels.

    ponytail: Sobel stand-in for wavelet WOW; same order on cover and stego
    because embedding only touches the cleared LSBs. Upgrade: directional
    wavelet residuals (Holub & Fridrich UNIWARD).
    """
    clear = np.uint8((0xFF << bpc) & 0xFF)
    masked = image.astype(np.uint8) & clear
    h, w, c = masked.shape
    cost = np.empty((h, w, c), dtype=np.float32)
    for ch in range(c):
        channel = masked[:, :, ch].astype(np.float32)
        gx = sobel(channel, axis=1, mode="reflect")
        gy = sobel(channel, axis=0, mode="reflect")
        mag = np.sqrt(gx * gx + gy * gy)
        cost[:, :, ch] = 1.0 / (mag + 1e-4)
    return cost


def _chi_square_report(image: np.ndarray) -> Dict[str, Any]:
    """Optional chi-square *report*. Do not treat Westfeld p as a p<0.05 SLA."""
    from ..steganalysis.attacks import ChiSquareAttack

    return ChiSquareAttack.detect(image)


def _frame_channel(blob: bytes) -> np.ndarray:
    """128-bit 4-copy length prefix + depth-32 interleaved RS body."""
    coded = channel_encode(blob)
    coded_bits = np.unpackbits(np.frombuffer(coded, dtype=np.uint8))
    interleaved = _interleave_bits(coded_bits, INTERLEAVE_DEPTH)
    length_bits = np.unpackbits(
        np.frombuffer(struct.pack("<I", len(coded)), dtype=np.uint8)
    )
    framing = np.zeros(FRAMING_BITS, dtype=np.uint8)
    for i in range(FRAMING_BITS):
        framing[i] = length_bits[i // LENGTH_COPIES]
    return np.concatenate([framing, interleaved])


def _deframe_channel(bits: np.ndarray) -> bytes:
    if bits.size < FRAMING_BITS:
        raise ValueError("bitstream too short for length prefix")
    copies = bits[:FRAMING_BITS].reshape(FRAMING_BITS // LENGTH_COPIES, LENGTH_COPIES)
    agrees = copies.sum(axis=1)
    if (agrees == LENGTH_COPIES // 2).any():
        raise ValueError("undecidable channel length prefix")
    voted = (agrees > LENGTH_COPIES // 2).astype(np.uint8)
    length = struct.unpack("<I", np.packbits(voted).tobytes())[0]
    if length <= 0 or length > 16_000_000:
        raise ValueError("implausible coded length")
    n_interleaved = (
        (length * 8 + INTERLEAVE_DEPTH - 1) // INTERLEAVE_DEPTH
    ) * INTERLEAVE_DEPTH
    body = bits[FRAMING_BITS:]
    if body.size < n_interleaved:
        raise ValueError("truncated RS body")
    deint = _deinterleave_bits(body[:n_interleaved], INTERLEAVE_DEPTH)
    coded = np.packbits(deint[: length * 8]).tobytes()
    if len(coded) < length:
        coded = coded + b"\x00" * (length - len(coded))
    return channel_decode(coded[:length])


def _interleave_bits(bits: np.ndarray, depth: int) -> np.ndarray:
    pad = (-int(bits.size)) % depth
    if pad:
        bits = np.concatenate([bits, np.zeros(pad, dtype=np.uint8)])
    rows = bits.size // depth
    return bits.reshape(rows, depth).T.reshape(-1)


def _deinterleave_bits(bits: np.ndarray, depth: int) -> np.ndarray:
    rows = bits.size // depth
    return bits.reshape(depth, rows).T.reshape(-1)


def _max_payload_bytes(budget_bits: int) -> int:
    if budget_bits < FRAMING_BITS + 8:
        return 0
    lo, hi = 0, max(0, budget_bits // 8)
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if _framed_bits_for_payload(mid) <= budget_bits:
            lo = mid
        else:
            hi = mid - 1
    if _framed_bits_for_payload(lo) > budget_bits:
        return 0
    return lo


def _framed_bits_for_payload(n: int) -> int:
    blob = PayloadHeader.SIZE + AES_GCM_OVERHEAD + n
    coded_bits = rs_encoded_len(blob) * 8
    interleaved = (
        (coded_bits + INTERLEAVE_DEPTH - 1) // INTERLEAVE_DEPTH
    ) * INTERLEAVE_DEPTH
    return FRAMING_BITS + interleaved


def _load_rgb(path: str) -> np.ndarray:
    img = Image.open(path).convert("RGB")
    return np.asarray(img, dtype=np.uint8)


def _save_png(rgb: np.ndarray, path: str) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(rgb).save(path, format="PNG", compress_level=0)


def _save_jpeg(rgb: np.ndarray, path: str, quality: int) -> None:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    img = Image.fromarray(np.clip(np.round(rgb), 0, 255).astype(np.uint8))
    img.save(
        path,
        format="JPEG",
        quality=int(quality),
        subsampling=0,
        qtables=_stdm.pillow_qtables(quality),
    )
