"""RivaGAN (Zhang et al., 2019) as an off-the-shelf LEARNED watermark baseline.

Uses the pretrained 32-bit encoder/decoder ONNX files shipped in the
``invisible-watermark`` package (MIT licence), run directly with onnxruntime.
We do not import ``imwatermark`` itself because it hard-imports torch for
three tensor reshapes; this module reproduces its pre/post-processing in
numpy, with one deliberate change: the stego frame is ROUNDED to uint8
instead of truncated, so a detector cannot key on a -0.5 grey-level bias
that is an artefact of the wrapper rather than of the watermark.

Install on the cluster with:  pip install --no-deps invisible-watermark onnxruntime
or point RIVAGAN_DIR at a folder holding rivagan_{encoder,decoder}.onnx.

Strength is fixed by the pretrained network, so RivaGAN is reported at its
own PSNR, not PSNR-matched.
"""
from __future__ import annotations

import importlib.util
import os
from dataclasses import dataclass
from pathlib import Path

import numpy as np

PAYLOAD_BITS = 32
_SESSIONS: dict[str, object] = {}


def model_dir() -> Path:
    env = os.environ.get("RIVAGAN_DIR")
    if env:
        return Path(env)
    spec = importlib.util.find_spec("imwatermark")   # locates files, does not import
    if spec is None or not spec.submodule_search_locations:
        raise ImportError("RivaGAN weights not found: pip install --no-deps invisible-watermark, "
                          "or set RIVAGAN_DIR")
    return Path(list(spec.submodule_search_locations)[0])


def available() -> bool:
    try:
        import onnxruntime  # noqa: F401
        d = model_dir()
        return (d / "rivagan_encoder.onnx").exists() and (d / "rivagan_decoder.onnx").exists()
    except ImportError:
        return False


def _session(kind: str):
    if kind not in _SESSIONS:
        import onnxruntime as ort
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = int(os.environ.get("OMP_NUM_THREADS", "1"))
        _SESSIONS[kind] = ort.InferenceSession(str(model_dir() / f"rivagan_{kind}.onnx"), opts,
                                               providers=["CPUExecutionProvider"])
    return _SESSIONS[kind]


def _to_frame(rgb: np.ndarray) -> np.ndarray:
    bgr = rgb[..., ::-1].astype(np.float32)          # the package feeds OpenCV BGR frames
    x = bgr / 127.5 - 1.0                            # (H, W, 3)
    return x.transpose(2, 0, 1)[None, :, None]       # (1, 3, 1, H, W)


@dataclass(frozen=True)
class RivaGANConfig:
    payload_bits: int = PAYLOAD_BITS
    threshold: float = 0.52                           # package default

    def __post_init__(self):
        if self.payload_bits != PAYLOAD_BITS:
            raise ValueError("the pretrained RivaGAN carries exactly 32 bits")


def encode(rgb: np.ndarray, bits: np.ndarray, cfg: RivaGANConfig | None = None) -> np.ndarray:
    cfg = cfg or RivaGANConfig()
    bits = np.asarray(bits, dtype=np.float32).reshape(1, PAYLOAD_BITS)
    out = _session("encoder").run(None, {"frame": _to_frame(rgb), "data": bits})[0]
    out = np.clip(out, -1.0, 1.0)[0, :, 0].transpose(1, 2, 0)   # (H, W, 3) BGR in [-1, 1]
    bgr = np.clip(np.round((out + 1.0) * 127.5), 0, 255).astype(np.uint8)
    return np.ascontiguousarray(bgr[..., ::-1])


def decode(rgb: np.ndarray, cfg: RivaGANConfig | None = None) -> np.ndarray:
    cfg = cfg or RivaGANConfig()
    prob = _session("decoder").run(None, {"frame": _to_frame(rgb)})[0][0]
    return (np.asarray(prob).reshape(-1) > cfg.threshold).astype(np.uint8)
