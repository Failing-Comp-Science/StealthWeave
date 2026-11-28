"""STDM (spread-transform dither modulation) JPEG engine.

One payload bit per 8x8 luma block: L=8 mid-band AC coefficients, key-seeded
unit spreading vector u, scalar DM on p = x·u.

ponytail: a per-coeff "quantization-bin margin > 0.7" mask is not extract-stable
after JPEG (decoded coeffs sit on bin centres, so the mask inflates). Fixed
zigzag-1..8 positions (drop DC and HF corner [6:,6:] by construction). Δ =
4.0 * max(q_k) from min(embed QF, 75) (2.5 lost the 85→75 length prefix);
extract uses the same scheme table, not the file DQT. Pillow JPEG ≠ scipy DCT
so a handful of extra-bin re-snaps (not a 100-iter loop) mop up residual
mismatches; leftover bit errors are RS's problem.
"""
from __future__ import annotations

import io
from typing import List, Optional, Tuple

import numpy as np
from PIL import Image

from ..capacity.dct_embedder import (
    _blockwise_dct2,
    _blockwise_idct2,
    _rgb_to_ycbcr,
    _ycbcr_to_rgb,
)
from ..capacity.presets import JPEG_CHROMA_Q, JPEG_LUMA_Q, scaled_luma_table
from ..crypto_utils import SteganoCrypto

_BLOCK = 8
STDM_L = 8
MAX_ITERS = 8
_DELTA_QF_FLOOR = 75


def zigzag_positions() -> List[Tuple[int, int]]:
    """JPEG zig-zag scan of an 8x8 block (DC first)."""
    order = []
    for s in range(15):
        if s % 2 == 0:
            i, j = min(s, 7), s - min(s, 7)
            while i >= 0 and j <= 7:
                order.append((i, j))
                i, j = i - 1, j + 1
        else:
            j, i = min(s, 7), s - min(s, 7)
            while j >= 0 and i <= 7:
                order.append((i, j))
                i, j = i + 1, j - 1
    return order


_ZIGZAG = zigzag_positions()
# First 8 AC: skip DC; none of these sit in the HF corner [6:, 6:].
STDM_POS = tuple(_ZIGZAG[1 : 1 + STDM_L])


def carrier_count(h: int, w: int) -> int:
    return (h // _BLOCK) * (w // _BLOCK)


def stdm_project_embed(
    x: np.ndarray,
    bit: int,
    u: np.ndarray,
    delta: float,
    dither: float = 0.0,
    extra: int = 0,
) -> np.ndarray:
    """Snap p = x·u onto the bit's QIM lattice and add (p'−p) u."""
    x = np.asarray(x, dtype=np.float64).ravel()
    u = np.asarray(u, dtype=np.float64).ravel()
    p = float(np.dot(x, u))
    p2 = float(
        _qim_embed(
            np.array([p]),
            np.array([bit], dtype=np.uint8),
            delta,
            np.array([dither]),
            np.array([extra]),
        )[0]
    )
    return x + (p2 - p) * u


def stdm_project_extract(
    y: np.ndarray, u: np.ndarray, delta: float, dither: float = 0.0
) -> int:
    y = np.asarray(y, dtype=np.float64).ravel()
    u = np.asarray(u, dtype=np.float64).ravel()
    p = float(np.dot(y, u))
    return int(_qim_extract(np.array([p]), delta, np.array([dither]))[0])


def embed_stdm(
    rgb: np.ndarray, bits: np.ndarray, key: str, quality: int
) -> np.ndarray:
    bits = np.asarray(bits, dtype=np.uint8).ravel()
    y, cb, cr = _rgb_to_ycbcr(rgb)
    coeffs0 = _blockwise_dct2(y)
    nby, _, nbx, _ = coeffs0.shape
    n_blocks = nby * nbx
    if bits.size > n_blocks:
        raise ValueError(
            f"STDM: need {bits.size} carrier blocks, cover has {n_blocks}"
        )
    u, order, dither, delta, pos = _setup(key, quality, n_blocks)
    extra = np.zeros(bits.size, dtype=np.int32)
    best, best_n = rgb, bits.size + 1
    for _ in range(MAX_ITERS):
        coeffs = coeffs0.copy()
        _apply(coeffs, bits, u, order, dither, delta, extra, pos)
        y_new = y.copy()
        y_new[: nby * _BLOCK, : nbx * _BLOCK] = np.clip(
            _blockwise_idct2(coeffs), 0.0, 255.0
        )
        out = _ycbcr_to_rgb(y_new, cb, cr)
        decoded = jpeg_roundtrip(out, quality)
        got = extract_stdm(decoded, key, quality, n_bits=bits.size)
        mismatch = got != bits
        n_bad = int(mismatch.sum())
        if n_bad < best_n:
            best, best_n = out, n_bad
        if n_bad == 0:
            return out
        extra[mismatch] = np.minimum(extra[mismatch] + 1, 3)
    return best


def extract_stdm(
    rgb: np.ndarray,
    key: str,
    quality: int,
    n_bits: Optional[int] = None,
) -> np.ndarray:
    y = _rgb_to_ycbcr(rgb)[0]
    coeffs = _blockwise_dct2(y)
    nby, _, nbx, _ = coeffs.shape
    n_blocks = nby * nbx
    u, order, dither, delta, pos = _setup(key, quality, n_blocks)
    x = _gather(coeffs, pos).reshape(n_blocks, STDM_L)[order]
    with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
        p = x @ u
    bits = _qim_extract(p, delta, dither[order])
    if n_bits is not None:
        return bits[:n_bits]
    return bits


def _setup(key: str, quality: int, n_blocks: int):
    rng = np.random.RandomState(SteganoCrypto.generate_prng_seed(key) & 0xFFFFFFFF)
    raw = rng.randn(STDM_L)
    nrm = np.linalg.norm(raw)
    u = raw / nrm if nrm > 0 else np.ones(STDM_L) / np.sqrt(STDM_L)
    order = rng.permutation(n_blocks)
    delta = _delta(quality)
    dither = rng.rand(n_blocks) * delta
    return u, order, dither, delta, STDM_POS


def _delta(quality: int) -> float:
    # ponytail: scheme Δ from min(QF,75); 4.0*max(q_k) not 2.5 — 2.5 lost the
    # 85→75 length prefix. Upgrade: side-informed STDM vs the known JPEG table.
    qf = min(int(quality), _DELTA_QF_FLOOR) if int(quality) > _DELTA_QF_FLOOR else int(quality)
    table = scaled_luma_table(qf)
    q_k = np.array([table[u, v] for u, v in STDM_POS], dtype=np.float64)
    return 4.0 * float(q_k.max())


def _apply(coeffs, bits, u, order, dither, delta, extra, pos):
    nby = coeffs.shape[0]
    nbx = coeffs.shape[2]
    n_blocks = nby * nbx
    n = bits.size
    x_all = _gather(coeffs, pos).reshape(n_blocks, STDM_L)
    idx = order[:n]
    x = x_all[idx]
    with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
        p = x @ u
    p2 = _qim_embed(p, bits, delta, dither[idx], extra)
    x_all[idx] = np.clip(x + np.outer(p2 - p, u), -2048.0, 2048.0)
    _scatter(coeffs, pos, x_all.reshape(nby, nbx, STDM_L))


def _gather(coeffs: np.ndarray, pos) -> np.ndarray:
    return np.stack([coeffs[:, u, :, v] for u, v in pos], axis=-1)


def _scatter(coeffs: np.ndarray, pos, x_new: np.ndarray) -> None:
    for i, (u, v) in enumerate(pos):
        coeffs[:, u, :, v] = x_new[:, :, i]


def _qim_embed(
    p: np.ndarray,
    bit: np.ndarray,
    delta: float,
    dither: np.ndarray,
    extra: np.ndarray,
) -> np.ndarray:
    bit_f = bit.astype(np.float64)
    extra_f = np.asarray(extra, dtype=np.float64)
    offset = dither + bit_f * (delta * 0.5)
    p_q = delta * np.round((p - offset) / delta) + offset
    offset_o = dither + (1.0 - bit_f) * (delta * 0.5)
    p_o = delta * np.round((p - offset_o) / delta) + offset_o
    direction = np.sign(p_q - p_o)
    direction = np.where(direction == 0.0, 1.0, direction)
    return p_q + direction * extra_f * delta


def _qim_extract(p: np.ndarray, delta: float, dither: np.ndarray) -> np.ndarray:
    p0 = delta * np.round((p - dither) / delta) + dither
    p1 = delta * np.round((p - dither - delta * 0.5) / delta) + dither + delta * 0.5
    return (np.abs(p - p1) < np.abs(p - p0)).astype(np.uint8)


def _ijg_scale(base: np.ndarray, quality: int) -> np.ndarray:
    q = max(1, min(100, int(quality)))
    scale = 5000.0 / q if q < 50 else 200.0 - 2.0 * q
    return np.clip(np.floor((base * scale + 50.0) / 100.0), 1, 255).astype(np.int32)


def pillow_qtables(quality: int):
    luma = _ijg_scale(JPEG_LUMA_Q, quality)
    chroma = _ijg_scale(JPEG_CHROMA_Q, quality)
    return [
        [int(luma[u, v]) for u, v in _ZIGZAG],
        [int(chroma[u, v]) for u, v in _ZIGZAG],
    ]


def jpeg_roundtrip(rgb: np.ndarray, quality: int) -> np.ndarray:
    img = Image.fromarray(np.clip(np.round(rgb), 0, 255).astype(np.uint8))
    buf = io.BytesIO()
    img.save(
        buf,
        format="JPEG",
        quality=int(quality),
        subsampling=0,
        qtables=pillow_qtables(quality),
    )
    buf.seek(0)
    return np.asarray(Image.open(buf).convert("RGB"), dtype=np.uint8)
