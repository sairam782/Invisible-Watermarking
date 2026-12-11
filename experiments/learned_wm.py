"""Optional learned-watermark baseline (RivaGAN, 32 bits, fixed strength).

For each source-grouped fold: robustness of RivaGAN on the test crops under
the same attacks as ``eval_v4`` (attacker reference fitted on training
sources), and detectability with the same three detectors as ``detect_v4``
(classifiers trained on training sources). For reference, DP-QIM (margin 2)
is run at 32 bits on the same crops. RivaGAN's strength is fixed by the
network, so it is reported at its own PSNR, not PSNR-matched.

  python -m experiments.learned_wm part  --dataset kodak --data-root D --out R --fold 0
  python -m experiments.learned_wm merge --out R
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
from experiments.eval_v2 import _attacker_reference, _evaluate
from experiments.eval_v4 import METRICS, N_FOLDS, PSNR_CAP, add_corpus_args, load_corpus
from src import rivagan_baseline as riva
from src.attacks import AttackSuite
from src.dp_qim_watermark import DPQIMConfig
from src.dp_qim_watermark import decode as dp_decode
from src.dp_qim_watermark import encode as dp_encode
from src.natural_cdf import fit_natural_cdfs
from src.protocol import block_dct, bootstrap_ci, source_folds
from src.steganalysis import cooc_features, hist_features

UV = (3, 3)
BITS = riva.PAYLOAD_BITS


def run_part(args):
    out = Path(args.out) / "learned_parts"
    path = out / f"fold{args.fold}.json"
    if path.exists():
        raise FileExistsError(f"{path} exists")
    if not riva.available():
        raise SystemExit("RivaGAN weights/onnxruntime missing: pip install --no-deps invisible-watermark onnxruntime")
    t0 = time.time()
    crops, audit = load_corpus(args)
    train, test = list(source_folds(crops, k=N_FOLDS))[args.fold]
    coeffs = np.concatenate([block_dct(c.image) for c in train])
    ref_all = _attacker_reference(train)
    cdfs = fit_natural_cdfs(coeffs, m=1, safety_margin=2.0, positions=(UV,))
    methods = {"rivagan": (riva.encode, riva.decode, riva.RivaGANConfig()),
               "dp": (dp_encode, dp_decode, DPQIMConfig(seed=1337, payload_bits=BITS, uv=UV, cdfs=cdfs))}
    suite = AttackSuite.default()
    records, scores = [], []
    feats = {"learned": lambda im: hist_features(im, UV), "cooc": lambda im: cooc_features(im, UV)}
    cover_tr = {d: np.array([f(c.image) for c in train]) for d, f in feats.items()}
    cover_te = {d: np.array([f(c.image) for c in test]) for d, f in feats.items()}
    for tag, (enc, dec, cfg) in methods.items():
        for crop in test:
            r = _evaluate(tag, 0, enc, dec, cfg, crop, suite, ref_all, BITS)
            r["psnr"] = min(r["psnr"], PSNR_CAP)
            records.append(r)
        st_tr = {c.name: enc(c.image, _bits(c.name, BITS), cfg) for c in train}
        st_te = {c.name: enc(c.image, _bits(c.name, BITS), cfg) for c in test}
        for det, f in feats.items():
            X = np.vstack([cover_tr[det], np.array([f(st_tr[c.name]) for c in train])])
            y = np.r_[np.zeros(len(train)), np.ones(len(train))]
            clf = make_pipeline(StandardScaler(), LogisticRegression(C=0.1, max_iter=5000)).fit(X, y)
            s0 = clf.decision_function(cover_te[det])
            s1 = clf.decision_function(np.array([f(st_te[c.name]) for c in test]))
            for c, a, b in zip(test, s0, s1):
                scores += [dict(method=tag, detector=det, source=c.source, label=0, score=float(a)),
                           dict(method=tag, detector=det, source=c.source, label=1, score=float(b))]
        ref = coeffs[:, UV[0], UV[1]]
        for c in test:
            scores += [dict(method=tag, detector="peak", source=c.source, label=0, score=_peak_score(c.image, ref)),
                       dict(method=tag, detector="peak", source=c.source, label=1,
                            score=_peak_score(st_te[c.name], ref))]
    for s in scores:
        s["fold"] = args.fold
    out.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"fold": args.fold, "corpus": audit, "seconds": time.time() - t0,
                                "records": records, "scores": scores}))
    print(f"wrote {path} in {time.time() - t0:.0f}s")


def merge(args):
    out = Path(args.out)
    parts = [out / "learned_parts" / f"fold{f}.json" for f in range(N_FOLDS)]
    missing = [p.name for p in parts if not p.exists()]
    if missing:
        raise ValueError(f"missing parts {missing}")
    bodies = [json.loads(p.read_text()) for p in parts]
    records = [r for b in bodies for r in b["records"]]
    scores = [s for b in bodies for s in b["scores"]]
    summary = {}
    for tag in ("rivagan", "dp"):
        rs = [r for r in records if r["method"] == tag]
        row = {"n_crops": len(rs)}
        for m in ["psnr"] + METRICS:
            per = {}
            for r in rs:
                per.setdefault(r["source"], []).append(r[m])
            row[m] = bootstrap_ci(per, n_boot=args.n_boot)
        for det in ("learned", "cooc", "peak"):
            row[f"auc_{det}"] = auc_with_ci([s for s in scores if s["method"] == tag and s["detector"] == det],
                                            n_boot=args.n_boot)
        summary[tag] = row
    (out / "learned_wm.json").write_text(json.dumps(summary, indent=1))
    lines = ["# Learned watermark baseline (32 bits)", "", "| metric | RivaGAN | DP-QIM (32 bits, margin 2) |",
             "|---|---|---|"]
    for k in ["psnr"] + METRICS + ["auc_learned", "auc_cooc", "auc_peak"]:
        a, b = summary["rivagan"][k], summary["dp"][k]
        lines.append(f"| {k} | {a[0]:.3f} [{a[1]:.3f}, {a[2]:.3f}] | {b[0]:.3f} [{b[1]:.3f}, {b[2]:.3f}] |")
    (out / "learned_wm.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["part", "merge"])
    add_corpus_args(ap)
    ap.add_argument("--out", required=True)
    ap.add_argument("--fold", type=int, default=0)
    ap.add_argument("--n-boot", type=int, default=2000)
    args = ap.parse_args()
    {"part": run_part, "merge": merge}[args.cmd](args)


if __name__ == "__main__":
    main()
