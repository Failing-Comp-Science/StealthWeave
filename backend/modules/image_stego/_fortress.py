"""Fortress BA-QIM: block-average dithered QIM with Watson-style Δ tiers.

Each payload bit is written onto r>=15 key-seeded 8x8 luma blocks. Extract is
majority vote. Output is a JPEG (the facade runs a post-embed GCM/RS check).

ponytail: Watson 0.3/0.6 multipliers sit under JPEG's DC step at WhatsApp-sim
QF 65, so Δ is floored at scaled_luma_table(65)[0,0] (~12). Variance-tier edges
can still flip after JPEG; r=15 is the safety net. Upgrade: snap the QIM lattice
to the file DQT DC step. AES-GCM+RS+r=15 needs ~1024² covers — 512² cannot hold
the 58-byte crypto header.
"""
from __future__ import annotations

from typing import Optional

import numpy as np

from ..capacity.dct_embedder import _rgb_to_ycbcr, _ycbcr_to_rgb
from ..capacity.presets import scaled_luma_table
from ..crypto_utils import SteganoCrypto
from ._stdm import jpeg_roundtrip

_BLOCK = 8
REPEAT = 15
MAX_ITERS = 8
_WATSON_MULT = np.array([0.3, 0.6, 1.0, 1.5], dtype=np.float64)
_WATSON_BASE = 12.0
# log-ish spatial-variance edges for 8-bit 8x8 blocks (JPEG-stable enough)
_VAR_EDGES = (8.0, 50.0, 400.0)


def logical_carrier_count(h: int, w: int) -> int:
    return ((h // _BLOCK) * (w // _BLOCK)) // REPEAT


def embed_fortress(
    rgb: np.ndarray, bits: np.ndarray, key: str, quality: int
) -> np.ndarray:
    bits = np.asarray(bits, dtype=np.uint8).ravel()
    y, cb, cr = _rgb_to_ycbcr(rgb)
    nby, nbx = y.shape[0] // _BLOCK, y.shape[1] // _BLOCK
    n_blocks = nby * nbx
    n_logical = n_blocks // REPEAT
    if bits.size > n_logical:
        raise ValueError(
            f"fortress: need {bits.size} logical bits, cover has {n_logical}"
        )
    order, frac = _setup(key, n_blocks)
    extra = np.zeros(bits.size, dtype=np.int32)
    last = rgb
    for _ in range(MAX_ITERS):
        y_new = _apply(y, bits, order, frac, extra)
        out = _ycbcr_to_rgb(y_new, cb, cr)
        decoded = jpeg_roundtrip(out, quality)
        got = extract_fortress(decoded, key, n_bits=bits.size)
        mismatch = got != bits
        if not mismatch.any():
            return out
        extra[mismatch] = np.minimum(extra[mismatch] + 1, 4)
        last = out
    return last


def extract_fortress(
    rgb: np.ndarray, key: str, n_bits: Optional[int] = None
) -> np.ndarray:
    y = _rgb_to_ycbcr(rgb)[0]
    nby, nbx = y.shape[0] // _BLOCK, y.shape[1] // _BLOCK
    n_blocks = nby * nbx
    n_logical = n_blocks // REPEAT
    order, frac = _setup(key, n_blocks)
    means, deltas = _block_stats(y, nby, nbx)
    means_f = means.ravel()
    deltas_f = deltas.ravel()
    dither = frac * deltas_f
    votes = np.zeros(n_logical, dtype=np.int32)
    for i in range(n_logical):
        idx = order[i * REPEAT : (i + 1) * REPEAT]
        p = means_f[idx]
        dlt = deltas_f[idx]
        dth = dither[idx]
        bits = _qim_extract(p, dlt, dth)
        votes[i] = int(bits.sum() * 2 >= REPEAT)
    out = votes.astype(np.uint8)
    if n_bits is not None:
        return out[:n_bits]
    return out


def _setup(key: str, n_blocks: int):
    rng = np.random.RandomState(SteganoCrypto.generate_prng_seed(key) & 0xFFFFFFFF)
    order = rng.permutation(n_blocks)
    frac = rng.rand(n_blocks)
    return order, frac


def _apply(
    y: np.ndarray,
    bits: np.ndarray,
    order: np.ndarray,
    frac: np.ndarray,
    extra: np.ndarray,
) -> np.ndarray:
    nby, nbx = y.shape[0] // _BLOCK, y.shape[1] // _BLOCK
    means, deltas = _block_stats(y, nby, nbx)
    means_f = means.ravel().copy()
    deltas_f = deltas.ravel()
    dither = frac * deltas_f
    n = bits.size
    for i in range(n):
        idx = order[i * REPEAT : (i + 1) * REPEAT]
        p = means_f[idx]
        dlt = deltas_f[idx]
        dth = dither[idx]
        target = _qim_embed(p, np.full(REPEAT, bits[i], dtype=np.uint8), dlt, dth, extra[i])
        means_f[idx] = target
    shift = (means_f.reshape(nby, nbx) - means)
    y_new = y.copy()
    crop = y_new[: nby * _BLOCK, : nbx * _BLOCK]
    shift_map = np.repeat(np.repeat(shift, _BLOCK, axis=0), _BLOCK, axis=1)
    y_new[: nby * _BLOCK, : nbx * _BLOCK] = np.clip(crop + shift_map, 0.0, 255.0)
    return y_new


def _block_stats(y: np.ndarray, nby: int, nbx: int):
    blocks = (
        y[: nby * _BLOCK, : nbx * _BLOCK]
        .reshape(nby, _BLOCK, nbx, _BLOCK)
        .astype(np.float64)
    )
    means = blocks.mean(axis=(1, 3))
    var = blocks.var(axis=(1, 3))
    deltas = _watson_delta(var)
    return means, deltas


def _watson_delta(var: np.ndarray) -> np.ndarray:
    tier = np.zeros(var.shape, dtype=np.int32)
    tier[var >= _VAR_EDGES[0]] = 1
    tier[var >= _VAR_EDGES[1]] = 2
    tier[var >= _VAR_EDGES[2]] = 3
    dc_floor = float(scaled_luma_table(65)[0, 0])
    return np.maximum(_WATSON_BASE * _WATSON_MULT[tier], dc_floor)


def _qim_embed(p, bit, delta, dither, extra) -> np.ndarray:
    bit_f = np.asarray(bit, dtype=np.float64)
    extra_f = np.float64(extra)
    offset = dither + bit_f * (delta * 0.5)
    p_q = delta * np.round((p - offset) / delta) + offset
    offset_o = dither + (1.0 - bit_f) * (delta * 0.5)
    p_o = delta * np.round((p - offset_o) / delta) + offset_o
    direction = np.sign(p_q - p_o)
    direction = np.where(direction == 0.0, 1.0, direction)
    return p_q + direction * extra_f * delta


def _qim_extract(p, delta, dither) -> np.ndarray:
    p0 = delta * np.round((p - dither) / delta) + dither
    p1 = delta * np.round((p - dither - delta * 0.5) / delta) + dither + delta * 0.5
    return (np.abs(p - p1) < np.abs(p - p0)).astype(np.uint8)
