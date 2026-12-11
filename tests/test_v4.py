"""Tests for the scaled (v4) pipeline: corpora, RDM, co-occurrence features, sharding."""
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from experiments.eval_v2 import _contrast
from experiments.eval_v4 import matched_gain_fast, shard_of
from src.corpus import corpus_crops, dataset_files
from src.protocol import source_folds
from src.rdm_watermark import RDMConfig, decode, encode, rdm_decode_sequence, rdm_embed_sequence
from src.steganalysis import cooc_features, hist_features

REPO = Path(__file__).resolve().parent.parent


def _textured(seed, h=256, w=256):
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    base = 128 + 50 * np.sin(xx / (20 + seed)) + 30 * np.cos(yy / 25.0)
    y = np.clip(base + rng.normal(0, 14, (h, w)), 0, 255)
    return np.stack([y, np.roll(y, 3, 0), np.roll(y, 3, 1)], -1).astype(np.uint8)


@pytest.fixture
def image_dir(tmp_path):
    for i in range(6):
        Image.fromarray(_textured(i, 300, 520)).save(tmp_path / f"kodim{i + 1:02d}.png")
    Image.fromarray(_textured(0, 300, 520)).save(tmp_path / "kodim99.png")   # duplicate content
    Image.fromarray(_textured(7, 100, 100)).save(tmp_path / "kodim50.png")   # too small to crop
    return tmp_path


def test_folder_corpus_dedups_by_content_and_groups_by_source(image_dir):
    crops, audit = corpus_crops("kodak", image_dir, size=256, max_per_source=4)
    assert audit["aliases"] == {"kodak/kodim99": "kodak/kodim01"}
    assert audit["too_small"] == ["kodak/kodim50"]
    assert {c.source for c in crops} == {f"kodak/kodim{i:02d}" for i in range(1, 7)}
    assert all(c.image.shape == (256, 256, 3) for c in crops)
    for train, test in source_folds(crops):
        assert not {c.source for c in train} & {c.source for c in test}


def test_div2k_layout_and_subsampling(tmp_path):
    for sub, n in (("DIV2K_train_HR", 4), ("DIV2K_valid_HR", 2)):
        (tmp_path / sub).mkdir()
        for i in range(n):
            Image.fromarray(_textured(10 * n + i, 260, 260)).save(tmp_path / sub / f"{i:04d}.png")
    assert len(dataset_files("div2k", tmp_path)) == 6
    crops, audit = corpus_crops("div2k", tmp_path, max_sources=3)
    assert audit["files"] == 3 and len({c.source for c in crops}) == 3


def test_rdm_roundtrip_and_exact_gain_invariance_in_coefficient_domain():
    rng = np.random.default_rng(0)
    cfg = RDMConfig(delta=1.0, window=16, payload_bits=200)
    x = rng.laplace(0, 6, cfg.window + cfg.payload_bits)
    bits = rng.integers(0, 2, cfg.payload_bits)
    y = rdm_embed_sequence(x, bits, cfg)
    assert np.array_equal(rdm_decode_sequence(y, cfg.payload_bits, cfg), bits)
    for s in (0.3, 0.5, 1.7, 4.0):   # any positive scaling, not just small ones
        assert np.array_equal(rdm_decode_sequence(s * y, cfg.payload_bits, cfg), bits)
    assert np.array_equal(y[:cfg.window], x[:cfg.window])   # pilots untouched


def test_rdm_image_roundtrip_and_contrast():
    img = _textured(3)
    cfg = RDMConfig(delta=4.0, payload_bits=64)
    bits = np.random.default_rng(1).integers(0, 2, 64).astype(np.uint8)
    wm = encode(img, bits, cfg)
    assert np.mean(decode(wm, cfg) == bits) >= 0.95
    assert np.mean(decode(_contrast(0.5)(wm), cfg) == bits) >= 0.9


def test_rdm_capacity_counts_pilots():
    with pytest.raises(ValueError, match="capacity"):
        encode(_textured(1, 64, 64), np.zeros(40, np.uint8), RDMConfig(payload_bits=40, window=32))


def test_cooc_features_shape_and_normalisation():
    f = cooc_features(_textured(2))
    assert f.shape == (97 + 6 * 121,)
    h = hist_features(_textured(2))
    assert np.allclose(f[:97], h)
    assert np.allclose(f[97:].reshape(6, 121).sum(1), 1.0)


def _fake_records():
    recs = []
    for s in range(6):
        for k in range(2):
            crop = f"s{s}#{k}"
            recs.append(dict(method="DP-QIM", param=2.0, source=f"s{s}", crop=crop, psnr=50 + s % 2, m=0.8))
            for d, (p, v) in enumerate(((40, 0.9), (50, 0.6), (60, 0.5))):
                recs.append(dict(method="RDM", param=d, source=f"s{s}", crop=crop, psnr=p + k, m=v))
    return recs


def test_matched_gain_fast_mean_and_pooled():
    g = matched_gain_fast(_fake_records(), 2.0, "m", baseline="RDM", n_boot=50)
    assert g["dp_psnr"] == pytest.approx(50.5)
    assert g["gain"] == pytest.approx(0.8 - 0.6 + 0.0)   # baseline mean PSNR 50.5 -> 0.6 at 50.5
    gp = matched_gain_fast(_fake_records(), 2.0, "m", baseline="RDM", n_boot=50, fidelity="pooled")
    assert gp["dp_psnr"] < g["dp_psnr"]


def test_shards_partition_test_sources(image_dir):
    crops, _ = corpus_crops("kodak", image_dir)
    _, test = next(iter(source_folds(crops, k=2)))
    parts = [shard_of(test, i, 3) for i in range(3)]
    names = sorted(c.name for p in parts for c in p)
    assert names == sorted(c.name for c in test)
    assert not set.intersection(*[{c.source for c in p} for p in parts])


def test_sharded_curves_merge_end_to_end(image_dir, tmp_path):
    out = tmp_path / "res"
    base = [sys.executable, "-m", "experiments.eval_v4"]
    corpus = ["--dataset", "kodak", "--data-root", str(image_dir), "--max-per-source", "1"]
    # 6 sources / 5 folds; two shards per fold; DP-QIM + RDM only, to keep it fast
    for f in range(5):
        for s in range(2):
            subprocess.run(base + ["curves", *corpus, "--out", str(out), "--fold", str(f),
                                   "--shard", str(s), "--nshards", "2", "--methods", "DP-QIM"],
                           check=True, cwd=REPO, capture_output=True)
    with pytest.raises(subprocess.CalledProcessError):   # parts are never overwritten
        subprocess.run(base + ["curves", *corpus, "--out", str(out), "--fold", "0", "--shard", "0",
                               "--nshards", "2", "--methods", "DP-QIM"],
                       check=True, cwd=REPO, capture_output=True)
    subprocess.run(base + ["merge", "--out", str(out)], check=True, cwd=REPO, capture_output=True)
    data = json.loads((out / "curves_uv33_p64.json").read_text())
    assert len({r["crop"] for r in data["records"]}) == 6


def test_rivagan_wrapper_roundtrip_when_weights_available():
    from src import rivagan_baseline as riva
    if not riva.available():
        pytest.skip("RivaGAN weights / onnxruntime not installed")
    img = _textured(4)
    bits = np.random.default_rng(0).integers(0, 2, 32).astype(np.uint8)
    wm = riva.encode(img, bits)
    assert wm.dtype == np.uint8 and wm.shape == img.shape
    assert np.mean(riva.decode(wm) == bits) >= 0.85
