"""Feature extractors for the histogram-detectability experiments.

Three detectors, from weakest to strongest assumption about the attacker:

  * ``hist_features``: 97-bin unit-width histogram of the embedding
    coefficient (the v3 learned detector).
  * ``cooc_features``: the histogram plus inter-block (horizontal, vertical)
    and intra-block (four frequency neighbours) co-occurrences of quantised
    block-DCT coefficients at the embedding position. This follows the
    construction of JPEG rich models (Kodovsky and Fridrich, 2012) but is a
    small, position-targeted subset of them, NOT the full JRM or SRM; it is
    reported as "co-occurrence detector" throughout.
  * the training-free peak statistic lives in ``experiments.detect_v3``.

All features are computed on 8x8 luminance blocks of block-aligned crops.
"""
from __future__ import annotations

import numpy as np

from .protocol import _dct2
from .utils import block_view, rgb_to_ycbcr

HIST_BINS = np.arange(-48.5, 49.5, 1.0)


def block_dct_grid(img: np.ndarray) -> np.ndarray:
    """(hb, wb, 8, 8) luminance block DCT of a block-aligned RGB image."""
    y = rgb_to_ycbcr(img)[..., 0]
    return _dct2(block_view(y, 8).astype(np.float32))


def hist_features(img: np.ndarray, uv=(3, 3), grid: np.ndarray | None = None) -> np.ndarray:
    g = block_dct_grid(img) if grid is None else grid
    c = g[:, :, uv[0], uv[1]].ravel()
    return np.histogram(np.clip(c, -48, 48), bins=HIST_BINS)[0] / c.size


def _cooc(a: np.ndarray, b: np.ndarray, T: int) -> np.ndarray:
    k = 2 * T + 1
    return np.bincount((a * k + b).ravel(), minlength=k * k) / a.size


def cooc_features(img: np.ndarray, uv=(3, 3), q: float = 2.0, T: int = 5) -> np.ndarray:
    g = block_dct_grid(img)
    u, v = uv
    x = (np.clip(np.round(g / q), -T, T) + T).astype(np.int64)
    a = x[:, :, u, v]
    pairs = [(a[:, :-1], a[:, 1:]), (a[:-1, :], a[1:, :])]
    for du, dv in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        uu, vv = u + du, v + dv
        if 0 <= uu < 8 and 0 <= vv < 8 and (uu, vv) != (0, 0):
            pairs.append((a, x[:, :, uu, vv]))
    return np.concatenate([hist_features(img, uv, grid=g)] + [_cooc(p, r, T) for p, r in pairs])
