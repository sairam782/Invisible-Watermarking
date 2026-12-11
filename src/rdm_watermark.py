"""Rational Dither Modulation (RDM): a gain-invariant QIM baseline.

Perez-Gonzalez, Mosquera, Barni and Abrardo (IEEE TSP 2005). Each carrier is
quantised after dividing by a gain estimate computed from the PREVIOUS L
carriers of the keyed sequence:

    g_k = max( ( (1/L) * sum_{j=k-L}^{k-1} |y_j|^p )^(1/p), g_min )
    y_k = g_k * Q_{b_k}( x_k / g_k )                  (dither-modulation QIM)

The decoder computes the same statistic on the RECEIVED samples z_j, so a
valumetric scaling z = s*y (s > 0) cancels exactly, z_k / g'_k = y_k / g_k,
whenever the floor g_min is inactive. This is the property DP-QIM gets from
a zero cell boundary, obtained here with a lattice code instead.

Implementation choices (documented because RDM leaves them open):
  * carriers are one DCT coefficient (default (3,3), the DP-QIM position) of
    interior 8x8 luminance blocks, visited in the same keyed order as DP-QIM;
  * the first L carriers of the keyed order are unmodified PILOTS that seed the
    gain window, so the first payload bit is already gain-invariant; the
    capacity is therefore (#interior blocks - L) bits;
  * the window holds watermarked values at the encoder and received values at
    the decoder (the standard feedback form of RDM).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .dct_watermark import _dct2, _idct2, _qim_decode, _qim_embed
from .dp_qim_watermark import _block_order
from .utils import block_view, crop_to, pad_to_multiple, rgb_to_ycbcr, unblock, ycbcr_to_rgb

BLOCK = 8


@dataclass(frozen=True)
class RDMConfig:
    delta: float = 1.0          # QIM step in units of the gain estimate
    window: int = 32            # L, number of previous carriers in the gain window
    p: float = 1.0              # L_p norm of the window
    g_min: float = 0.5          # gain floor; avoids dividing by ~0 in flat regions
    seed: int = 1337
    payload_bits: int = 64
    uv: tuple[int, int] = (3, 3)

    def __post_init__(self):
        if self.delta <= 0 or self.window < 1 or self.p <= 0 or self.g_min <= 0:
            raise ValueError("delta, window, p and g_min must be positive")


def _gain(window: np.ndarray, p: float, g_min: float) -> float:
    g = float(np.mean(np.abs(window) ** p) ** (1.0 / p))
    return max(g, g_min)


def rdm_embed_sequence(x: np.ndarray, bits: np.ndarray, cfg: RDMConfig) -> np.ndarray:
    """x: (L + N,) host carriers in keyed order (first L are pilots)."""
    L = cfg.window
    y = np.asarray(x, dtype=np.float64).copy()
    for k, b in enumerate(bits):
        i = L + k
        g = _gain(y[i - L:i], cfg.p, cfg.g_min)
        y[i] = g * float(_qim_embed(np.array([y[i] / g]), np.array([b]), cfg.delta)[0])
    return y


def rdm_decode_sequence(z: np.ndarray, n_bits: int, cfg: RDMConfig) -> np.ndarray:
    L = cfg.window
    z = np.asarray(z, dtype=np.float64)
    out = np.empty(n_bits, dtype=np.uint8)
    for k in range(n_bits):
        i = L + k
        g = _gain(z[i - L:i], cfg.p, cfg.g_min)
        out[k] = _qim_decode(np.array([z[i] / g]), cfg.delta)[0]
    return out


def _luma_blocks(rgb):
    ycc = rgb_to_ycbcr(rgb)
    y = ycc[..., 0]
    y_pad, orig_shape = pad_to_multiple(y, BLOCK)
    blocks = block_view(y_pad, BLOCK).astype(np.float32)
    return ycc, blocks, orig_shape


def encode(rgb: np.ndarray, bits: np.ndarray, cfg: RDMConfig | None = None) -> np.ndarray:
    cfg = cfg or RDMConfig()
    bits = np.asarray(bits, dtype=np.uint8) & 1
    if bits.size != cfg.payload_bits:
        raise ValueError(f"expected {cfg.payload_bits} bits, got {bits.size}")
    ycc, blocks, orig_shape = _luma_blocks(rgb)
    hb, wb = blocks.shape[:2]
    order = _block_order(hb, wb, orig_shape, cfg.window + cfg.payload_bits, cfg.seed)
    u, v = cfg.uv
    flat = _dct2(blocks).reshape(hb * wb, BLOCK, BLOCK)
    flat[order, u, v] = rdm_embed_sequence(flat[order, u, v], bits, cfg).astype(np.float32)
    y_wm = crop_to(unblock(_idct2(flat.reshape(hb, wb, BLOCK, BLOCK))), orig_shape)
    return ycbcr_to_rgb(np.stack([y_wm, ycc[..., 1], ycc[..., 2]], axis=-1))


def decode(rgb: np.ndarray, cfg: RDMConfig | None = None) -> np.ndarray:
    cfg = cfg or RDMConfig()
    _, blocks, orig_shape = _luma_blocks(rgb)
    hb, wb = blocks.shape[:2]
    order = _block_order(hb, wb, orig_shape, cfg.window + cfg.payload_bits, cfg.seed)
    u, v = cfg.uv
    flat = _dct2(blocks).reshape(hb * wb, BLOCK, BLOCK)
    return rdm_decode_sequence(flat[order, u, v], cfg.payload_bits, cfg)
