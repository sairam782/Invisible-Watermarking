"""Scaled detectability evaluation (v4): any corpus, three embedders, three detectors.

Protocol (inherits v3, ``experiments/detect_v3.py``):
  * one source-grouped 5-fold outer split; every fitted component (DP-QIM CDF,
    baseline fidelity calibration, scaler, classifier, peak reference) sees
    the training sources of that fold only;
  * DCT-QIM and RDM step sizes are chosen on training crops to match DP-QIM's
    training PSNR (on a seeded subset of at most ``--calib-max`` crops);
  * AUC is the test-crop-weighted mean of within-fold AUCs; CIs come from a
    source bootstrap conditional on the fitted models and the fixed split.

Detectors: "learned" (v3 histogram + logistic regression), "cooc" (histogram
plus DCT co-occurrences + logistic regression, see ``src.steganalysis``) and
"peak" (training-free peak-to-reference ratio).

Each (payload, margin, fold) is one Slurm array task:
  python -m experiments.detect_v4 part  --dataset div2k --data-root D --out R \
         --payload 64 --margin 2 --fold 0
  python -m experiments.detect_v4 merge --out R
"""
from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from experiments.detect_v3 import _bits, _peak_score, auc_with_ci
from experiments.eval_v4 import N_FOLDS, RDM_WINDOW, add_corpus_args, load_corpus
from src.dct_watermark import DCTWatermarkConfig, encode as qim_encode
from src.dp_qim_watermark import DPQIMConfig, encode as dp_encode
from src.metrics import psnr
from src.natural_cdf import fit_natural_cdfs
from src.protocol import assert_disjoint, block_dct, source_folds
from src.rdm_watermark import RDMConfig, encode as rdm_encode
from src.steganalysis import cooc_features, hist_features

UV = (3, 3)
PAYLOADS = (64, 256, 1024)
DP_MARGINS = (1.0, 2.0)
QIM_DELTAS = tuple(range(4, 66, 2))
RDM_DELTAS = (1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 5.5, 6.0, 7.0, 8.0, 10.0, 12.0)
DETECTORS = ("learned", "cooc", "peak")
PSNR_CAP = 99.0


def _psnr(a, b):
    return min(psnr(a, b), PSNR_CAP)


def _encode(crops, fn, cfg, payload):
    return {c.name: fn(c.image, _bits(c.name, payload), cfg) for c in crops}


def _calibrate(calib, target, payload, make_cfg, steps, fn):
    best = None
    for s in steps:
        cfg = make_cfg(s)
        fid = float(np.mean([_psnr(c.image, fn(c.image, _bits(c.name, payload), cfg)) for c in calib]))
        if best is None or abs(fid - target) < best[0]:
            best = (abs(fid - target), cfg, fid)
    return best[1], best[2]


def _rdm_capacity_ok(crops, payload):
    h, w = crops[0].image.shape[:2]
    return (h // 8) * (w // 8) >= payload + RDM_WINDOW


def run_part(args):
    out = Path(args.out) / "detect_parts"
    stem = f"p{args.payload}_m{args.margin:g}_fold{args.fold}"
    if (out / f"{stem}.jsonl").exists():
        raise FileExistsError(f"{stem} exists; preserve completed parts")
    t0 = time.time()
    crops, audit = load_corpus(args)
    train, test = list(source_folds(crops, k=N_FOLDS))[args.fold]
    assert_disjoint(train, test)
    payload = args.payload
    coeffs = np.concatenate([block_dct(c.image) for c in train])
    cdfs = fit_natural_cdfs(coeffs, m=1, safety_margin=args.margin, positions=(UV,))
    ref = coeffs[:, UV[0], UV[1]]
    rng = np.random.default_rng(args.fold)
    calib = [train[i] for i in sorted(rng.choice(len(train), min(args.calib_max, len(train)),
                                                  replace=False))]
    dp_cfg = DPQIMConfig(seed=1337, payload_bits=payload, uv=UV, cdfs=cdfs)
    target = float(np.mean([_psnr(c.image, dp_encode(c.image, _bits(c.name, payload), dp_cfg))
                            for c in calib]))
    cfgs = {"dp": (dp_encode, dp_cfg)}
    fold_audit = {"fold": args.fold, "payload": payload, "margin": args.margin,
                  "cdf_boundary": float(cdfs[UV].edges[1]), "dp_calib_psnr": target,
                  "n_train": len(train), "n_test": len(test), "n_calib": len(calib)}
    q_cfg, q_fid = _calibrate(calib, target, payload,
                              lambda d: DCTWatermarkConfig(delta=d, seed=1337, payload_bits=payload, uv=UV),
                              QIM_DELTAS, qim_encode)
    cfgs["qim"] = (qim_encode, q_cfg)
    fold_audit.update(qim_delta=q_cfg.delta, qim_calib_psnr=q_fid)
    if _rdm_capacity_ok(crops, payload):
        r_cfg, r_fid = _calibrate(calib, target, payload,
                                  lambda d: RDMConfig(delta=d, window=RDM_WINDOW, seed=1337,
                                                      payload_bits=payload, uv=UV),
                                  RDM_DELTAS, rdm_encode)
        cfgs["rdm"] = (rdm_encode, r_cfg)
        fold_audit.update(rdm_delta=r_cfg.delta, rdm_calib_psnr=r_fid)

    feats = {"learned": lambda im: hist_features(im, UV), "cooc": lambda im: cooc_features(im, UV)}
    cover_tr = {d: np.array([f(c.image) for c in train]) for d, f in feats.items()}
    cover_te = {d: np.array([f(c.image) for c in test]) for d, f in feats.items()}
    scores = []
    for tag, (fn, cfg) in cfgs.items():
        st_tr, st_te = _encode(train, fn, cfg, payload), _encode(test, fn, cfg, payload)
        fold_audit[f"{tag}_test_psnr"] = float(np.mean([_psnr(c.image, st_te[c.name]) for c in test]))
        for det, f in feats.items():
            X = np.vstack([cover_tr[det], np.array([f(st_tr[c.name]) for c in train])])
            y = np.r_[np.zeros(len(train)), np.ones(len(train))]
            clf = make_pipeline(StandardScaler(), LogisticRegression(C=args.C, max_iter=5000))
            clf.fit(X, y)
            s0 = clf.decision_function(cover_te[det])
            s1 = clf.decision_function(np.array([f(st_te[c.name]) for c in test]))
            for c, a, b in zip(test, s0, s1):
                scores += [dict(method=tag, detector=det, source=c.source, crop=c.name, label=0, score=float(a)),
                           dict(method=tag, detector=det, source=c.source, crop=c.name, label=1, score=float(b))]
        for c in test:
            scores += [dict(method=tag, detector="peak", source=c.source, crop=c.name, label=0,
                            score=_peak_score(c.image, ref)),
                       dict(method=tag, detector="peak", source=c.source, crop=c.name, label=1,
                            score=_peak_score(st_te[c.name], ref))]
    for s in scores:
        s.update(payload=payload, margin=args.margin, fold=args.fold)
    fold_audit["seconds"] = time.time() - t0
    fold_audit["corpus"] = audit
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{stem}.audit.json").write_text(json.dumps(fold_audit, indent=1))
    (out / f"{stem}.jsonl").write_text("".join(json.dumps(s) + "\n" for s in scores))
    print(json.dumps({k: v for k, v in fold_audit.items() if k != "corpus"}), flush=True)


def merge(args):
    out = Path(args.out)
    if (out / "detect.json").exists():
        raise FileExistsError("detect.json exists")
    parts = out / "detect_parts"
    rows = []
    for payload in PAYLOADS:
        for margin in DP_MARGINS:
            stems = [parts / f"p{payload}_m{margin:g}_fold{f}" for f in range(N_FOLDS)]
            present = [s.with_suffix(".jsonl").exists() for s in stems]
            if not any(present):
                continue
            if not all(present):
                raise ValueError(f"incomplete folds for payload={payload} margin={margin}: {present}")
            scores = [json.loads(l) for s in stems for l in s.with_suffix(".jsonl").read_text().splitlines()]
            audits = [json.loads(Path(str(s) + ".audit.json").read_text()) for s in stems]
            row = {"payload": payload, "dp_margin": margin,
                   "n_test_crops": sum(a["n_test"] for a in audits),
                   "auc_aggregation": "test-crop-weighted within-fold AUC",
                   "ci_scope": "source bootstrap conditional on fitted models and fixed split"}
            for tag in ("dp", "qim", "rdm"):
                if not any(f"{tag}_test_psnr" in a for a in audits):
                    continue
                row[f"{tag}_psnr"] = float(np.average([a[f"{tag}_test_psnr"] for a in audits],
                                                      weights=[a["n_test"] for a in audits]))
                if tag != "dp":
                    row[f"{tag}_step"] = [a[f"{tag}_delta"] for a in audits]
                for det in DETECTORS:
                    sel = [r for r in scores if r["method"] == tag and r["detector"] == det]
                    v, lo, hi = auc_with_ci(sel, n_boot=args.n_boot)
                    row[f"{tag}_auc_{det}"], row[f"{tag}_auc_{det}_ci"] = v, [lo, hi]
            rows.append(row)
            print(json.dumps(row), flush=True)
    (out / "detect.json").write_text(json.dumps(rows, indent=2) + "\n")
    hdr = ["Bits", "Margin"] + [f"{t} PSNR" for t in ("DP", "QIM", "RDM")] + \
          [f"{t} {d}" for d in DETECTORS for t in ("DP", "QIM", "RDM")]
    lines = ["# v4 detectability (AUC; 0.5 = chance)", "", "| " + " | ".join(hdr) + " |",
             "|" + "---|" * len(hdr)]
    for r in rows:
        cells = [str(r["payload"]), f"{r['dp_margin']:g}"]
        cells += [f"{r[f'{t}_psnr']:.2f}" if f"{t}_psnr" in r else "n/a" for t in ("dp", "qim", "rdm")]
        cells += [f"{r[f'{t}_auc_{d}']:.3f}" if f"{t}_auc_{d}" in r else "n/a"
                  for d in DETECTORS for t in ("dp", "qim", "rdm")]
        lines.append("| " + " | ".join(cells) + " |")
    (out / "detect.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["part", "merge"])
    add_corpus_args(ap)
    ap.add_argument("--out", required=True)
    ap.add_argument("--payload", type=int, default=64, choices=PAYLOADS)
    ap.add_argument("--margin", type=float, default=2.0, choices=DP_MARGINS)
    ap.add_argument("--fold", type=int, default=0)
    ap.add_argument("--calib-max", type=int, default=256)
    ap.add_argument("--C", type=float, default=0.1)
    ap.add_argument("--n-boot", type=int, default=2000)
    args = ap.parse_args()
    {"part": run_part, "merge": merge}[args.cmd](args)


if __name__ == "__main__":
    main()
