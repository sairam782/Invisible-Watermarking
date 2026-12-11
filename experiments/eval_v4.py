"""Scaled robustness evaluation (v4): any corpus, three methods, Slurm-shardable.

Same protocol as v3 (``experiments/eval_v2.py``): source-grouped 5-fold split,
training-only CDF and attacker-reference fitting, PSNR-matched comparison by
interpolating each baseline's sweep, and a source-level bootstrap. New in v4:

  * corpora from ``src.corpus`` (builtin, kodak, div2k, bossbase, folder);
  * a gain-invariant baseline, Rational Dither Modulation (``src.rdm_watermark``);
  * work split into (fold, shard) parts so a Slurm array can run them in
    parallel; ``merge`` checks the parts are complete and disjoint;
  * a vectorised bootstrap so 2,000 resamples over ~900 sources stay cheap.

Fidelity is matched two ways: mean per-crop PSNR (the v3 rule) and pooled PSNR
(PSNR of the mean per-crop MSE). Content-adaptive embedders such as RDM leave
smooth crops almost untouched and distort textured ones heavily; mean PSNR
favours that, pooled PSNR does not. Per-crop PSNR is capped at 99 dB, which only matters when a weak embedding
rounds away entirely (identical output gives an infinite PSNR otherwise).

Usage (each part refuses to overwrite an existing file):
  python -m experiments.eval_v4 curves --dataset kodak --data-root DATA/kodak \
         --out results/v4/kodak --fold 0 --shard 0 --nshards 1
  python -m experiments.eval_v4 merge  --out results/v4/kodak
  python -m experiments.eval_v4 report --out results/v4/kodak
"""
from __future__ import annotations

import argparse
import hashlib
import json
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

from experiments.eval_v2 import DP_MARGINS, QIM_DELTAS, ROBUST, UNMARKER_SETTINGS, _attacker_reference, _evaluate
from src.attacks import AttackSuite
from src.corpus import DATASETS, corpus_crops
from src.dct_watermark import DCTWatermarkConfig
from src.dct_watermark import decode as qim_decode
from src.dct_watermark import encode as qim_encode
from src.dp_qim_watermark import DPQIMConfig
from src.dp_qim_watermark import decode as dp_decode
from src.dp_qim_watermark import encode as dp_encode
from src.natural_cdf import fit_natural_cdfs
from src.protocol import block_dct, provenance, source_folds
from src.rdm_watermark import RDMConfig
from src.rdm_watermark import decode as rdm_decode
from src.rdm_watermark import encode as rdm_encode

PSNR_CAP = 99.0
N_FOLDS = 5
# Normalised RDM steps. On the bundled photos these span ~71 dB down to ~35 dB,
# bracketing DP-QIM's operating points so the interpolation never clamps.
RDM_DELTAS = (2.0, 2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 5.5, 6.0, 7.0, 8.0, 10.0)
RDM_WINDOW = 32
BASELINES = ("DCT-QIM", "RDM")
METRICS = ["identity"] + list(ROBUST) + [f"unmarker_t{t}_j{j}" for t, j in UNMARKER_SETTINGS]


def _stem(uv, payload):
    return f"curves_uv{uv[0]}{uv[1]}_p{payload}"


def add_corpus_args(ap):
    ap.add_argument("--dataset", choices=DATASETS, default="builtin")
    ap.add_argument("--data-root", default=None)
    ap.add_argument("--max-sources", type=int, default=None,
                    help="seeded random subset of sources (smoke tests)")
    ap.add_argument("--max-per-source", type=int, default=4)
    ap.add_argument("--crop", type=int, default=256)


def load_corpus(args):
    return corpus_crops(args.dataset, args.data_root, size=args.crop,
                        max_per_source=args.max_per_source, max_sources=args.max_sources)


def shard_of(test, shard, nshards):
    sources = sorted({c.source for c in test})
    mine = {s for i, s in enumerate(sources) if i % nshards == shard}
    return [c for c in test if c.source in mine]


def run_part(args):
    uv, payload = tuple(args.uv), args.payload
    part_dir = Path(args.out) / _stem(uv, payload)
    path = part_dir / f"fold{args.fold}_shard{args.shard}of{args.nshards}.json"
    if path.exists():
        raise FileExistsError(f"{path} exists; preserve completed parts")
    crops, audit = load_corpus(args)
    prov = provenance(crops)
    prov_digest = hashlib.sha256(json.dumps(prov, sort_keys=True).encode()).hexdigest()
    folds = list(source_folds(crops, k=N_FOLDS))
    train, test = folds[args.fold]
    test = shard_of(test, args.shard, args.nshards)
    suite = AttackSuite.default()
    train_coeffs = np.concatenate([block_dct(c.image) for c in train])
    attacker_ref = _attacker_reference(train)
    methods = set(args.methods)
    records, t0 = [], time.time()

    def run(method, param, enc, dec, cfg):
        for crop in test:
            r = _evaluate(method, param, enc, dec, cfg, crop, suite, attacker_ref, payload)
            r["psnr"] = min(r["psnr"], PSNR_CAP)
            r["fold"] = args.fold
            records.append(r)

    if "DP-QIM" in methods:
        for sm in DP_MARGINS:
            cdfs = fit_natural_cdfs(train_coeffs, m=1, safety_margin=sm,
                                    max_pool_size=512, positions=(uv,))
            run("DP-QIM", sm, dp_encode, dp_decode,
                DPQIMConfig(seed=1337, payload_bits=payload, uv=uv, cdfs=cdfs))
    if "DCT-QIM" in methods:
        for d in QIM_DELTAS:
            run("DCT-QIM", d, qim_encode, qim_decode,
                DCTWatermarkConfig(delta=d, seed=1337, payload_bits=payload, uv=uv))
    if "RDM" in methods:
        for d in RDM_DELTAS:
            run("RDM", d, rdm_encode, rdm_decode,
                RDMConfig(delta=d, window=RDM_WINDOW, seed=1337, payload_bits=payload, uv=uv))
    part_dir.mkdir(parents=True, exist_ok=True)
    body = {"uv": list(uv), "payload": payload, "fold": args.fold, "shard": args.shard,
            "nshards": args.nshards, "methods": sorted(methods), "corpus": audit,
            "provenance_sha256": prov_digest,
            "test_sources": sorted({c.source for c in test}),
            "seconds": time.time() - t0, "records": records}
    if args.fold == 0 and args.shard == 0:
        body["provenance"] = prov
    path.write_text(json.dumps(body))
    print(f"wrote {path} ({len(records)} records, {time.time() - t0:.0f}s)", flush=True)


def merge(args):
    out = Path(args.out)
    uv, payload = tuple(args.uv), args.payload
    part_dir = out / _stem(uv, payload)
    merged = out / f"{_stem(uv, payload)}.json"
    if merged.exists():
        raise FileExistsError(f"{merged} exists")
    parts = sorted(part_dir.glob("fold*_shard*of*.json"))
    if not parts:
        raise FileNotFoundError(f"no parts in {part_dir}")
    bodies = [json.loads(p.read_text()) for p in parts]
    nshards = {b["nshards"] for b in bodies}
    digests = {b["provenance_sha256"] for b in bodies}
    if len(nshards) != 1 or len(digests) != 1:
        raise ValueError("parts come from different shardings or different corpora")
    n = nshards.pop()
    have = {(b["fold"], b["shard"]) for b in bodies}
    want = {(f, s) for f in range(N_FOLDS) for s in range(n)}
    if have != want:
        raise ValueError(f"missing parts: {sorted(want - have)}")
    records = [r for b in bodies for r in b["records"]]
    keys = [(r["crop"], r["method"], r["param"]) for r in records]
    if len(set(keys)) != len(keys):
        raise ValueError("duplicate (crop, method, param) records across parts")
    prov = next(b["provenance"] for b in bodies if "provenance" in b)
    merged.write_text(json.dumps({"uv": list(uv), "payload": payload, "corpus": bodies[0]["corpus"],
                                  "provenance": prov, "records": records}, indent=0))
    print(f"wrote {merged}: {len(records)} records, "
          f"{len({r['crop'] for r in records})} crops, {len({r['source'] for r in records})} sources")


# ------------------------------------------------------------- analysis

def _fid(r, fidelity):
    # "mean": mean of per-crop PSNR (v3). "pooled": per-crop MSE, averaged, then
    # converted to PSNR, which does not reward leaving some crops untouched.
    return r["psnr"] if fidelity == "mean" else 255.0 ** 2 / 10 ** (r["psnr"] / 10)


def _to_db(x, fidelity):
    return x if fidelity == "mean" else 10 * np.log10(255.0 ** 2 / x)


def _tables(records, metric, dp_param, baseline, fidelity="mean"):
    sources = sorted({r["source"] for r in records})
    sidx = {s: i for i, s in enumerate(sources)}
    bparams = sorted({r["param"] for r in records if r["method"] == baseline})
    cols = [("DP-QIM", dp_param)] + [(baseline, p) for p in bparams]
    cidx = {c: i for i, c in enumerate(cols)}
    n = np.zeros((len(sources), len(cols)))
    sp, sm = np.zeros_like(n), np.zeros_like(n)
    for r in records:
        j = cidx.get((r["method"], r["param"]))
        if j is None:
            continue
        i = sidx[r["source"]]
        n[i, j] += 1
        sp[i, j] += _fid(r, fidelity)
        sm[i, j] += r[metric]
    return sources, n, sp, sm


def matched_gain_fast(records, dp_param, metric, baseline="DCT-QIM", n_boot=2000, seed=0,
                      fidelity="mean"):
    """Vectorised equivalent of eval_v2.matched_gain with any baseline.

    Resamples sources with replacement (same RNG draws as v3) and recomputes
    crop-weighted means from per-source sums.
    """
    sources, n, sp, sm = _tables(records, metric, dp_param, baseline, fidelity)
    S = len(sources)

    def stat(w):
        cnt = w @ n
        if np.any(cnt == 0):
            raise ValueError("empty column")
        ps, val = _to_db((w @ sp) / cnt, fidelity), (w @ sm) / cnt
        bp, bv = ps[1:], val[1:]
        o = np.argsort(bp)
        if not (bp[o][0] <= ps[0] <= bp[o][-1]):
            raise ValueError("outside sweep")
        return val[0] - float(np.interp(ps[0], bp[o], bv[o])), ps[0], val[0]

    point, dp_psnr, dp_val = stat(np.ones(S))
    rng = np.random.default_rng(seed)
    boots, skipped = [], 0
    for _ in range(n_boot):
        w = np.bincount(rng.integers(0, S, S), minlength=S).astype(float)
        try:
            boots.append(stat(w)[0])
        except ValueError:
            skipped += 1
    lo, hi = np.quantile(boots, [0.025, 0.975])
    return {"gain": float(point), "lo": float(lo), "hi": float(hi), "skipped": skipped,
            "dp_psnr": float(dp_psnr), "dp_value": float(dp_val), "baseline": baseline,
            "fidelity": fidelity}


def curve_table(records, method):
    by = defaultdict(list)
    for r in records:
        if r["method"] == method:
            by[r["param"]].append(r)
    return {p: {"psnr": float(np.mean([r["psnr"] for r in rs])),
                "psnr_pooled": float(_to_db(np.mean([_fid(r, "pooled") for r in rs]), "pooled")),
                "psnr_min": float(np.min([r["psnr"] for r in rs])),
                **{m: float(np.mean([r[m] for r in rs])) for m in METRICS}}
            for p, rs in sorted(by.items())}


def report(args):
    path = Path(args.out) / f"{_stem(tuple(args.uv), args.payload)}.json"
    data = json.loads(path.read_text())
    recs = data["records"]
    summary = {"corpus": data["corpus"], "uv": data["uv"], "payload": data["payload"],
               "n_crops": len({r["crop"] for r in recs}),
               "n_sources": len({r["source"] for r in recs}),
               "curves": {m: curve_table(recs, m) for m in ("DP-QIM",) + BASELINES},
               "gains": {}}
    lines = [f"# v4 robustness at matched PSNR: {data['corpus']['dataset']}, uv={tuple(data['uv'])}, "
             f"payload={data['payload']}", "",
             f"{summary['n_crops']} test crops from {summary['n_sources']} sources, "
             f"{N_FOLDS} source-grouped folds. Gain = DP-QIM minus the baseline interpolated "
             "to DP-QIM's fidelity (mean or pooled PSNR); 95% CI from a source-level bootstrap (2000 resamples).", ""]
    for fidelity, col in (("mean", "psnr"), ("pooled", "psnr_pooled")):
        for baseline in BASELINES:
            if not summary["curves"][baseline]:
                continue
            bmin = min(v[col] for v in summary["curves"][baseline].values())
            bmax = max(v[col] for v in summary["curves"][baseline].values())
            for sm in DP_MARGINS:
                dp_ps = summary["curves"]["DP-QIM"][sm][col]
                key = f"{baseline}@{sm}@{fidelity}"
                if not (bmin + 1.0 <= dp_ps <= bmax - 1.0):
                    summary["gains"][key] = None
                    continue
                rows = {m: matched_gain_fast(recs, sm, m, baseline, n_boot=args.n_boot, fidelity=fidelity)
                        for m in METRICS}
                summary["gains"][key] = rows
                lines += [f"## DP-QIM margin {sm} ({dp_ps:.2f} dB, {fidelity} PSNR) vs matched {baseline}", "",
                          "| metric | DP-QIM | gain (pp) | 95% CI | skipped |", "|---|---|---|---|---|"]
                for m, g in rows.items():
                    sig = " *" if g["lo"] > 0 or g["hi"] < 0 else ""
                    lines.append(f"| {m} | {g['dp_value']:.3f} | {100*g['gain']:+.1f}{sig} | "
                                 f"[{100*g['lo']:+.1f}, {100*g['hi']:+.1f}] | {g['skipped']} |")
                lines.append("")
    for method in ("DP-QIM",) + BASELINES:
        cur = summary["curves"][method]
        if not cur:
            continue
        lines += [f"## {method} curve", "", "| param | PSNR | pooled | min | " + " | ".join(METRICS) + " |",
                  "|" + "---|" * (len(METRICS) + 4)]
        for p, row in cur.items():
            lines.append(f"| {p} | {row['psnr']:.2f} | {row['psnr_pooled']:.2f} | {row['psnr_min']:.2f} | " +
                         " | ".join(f"{row[m]:.3f}" for m in METRICS) + " |")
        lines.append("")
    (path.with_suffix(".md")).write_text("\n".join(lines) + "\n")
    (path.with_name(path.stem + "_summary.json")).write_text(json.dumps(summary, indent=1))
    print("\n".join(lines[:40]))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["curves", "merge", "report"])
    add_corpus_args(ap)
    ap.add_argument("--out", required=True)
    ap.add_argument("--uv", nargs=2, type=int, default=(3, 3))
    ap.add_argument("--payload", type=int, default=64)
    ap.add_argument("--fold", type=int, default=0)
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--nshards", type=int, default=1)
    ap.add_argument("--methods", nargs="+", default=["DP-QIM", "DCT-QIM", "RDM"],
                    choices=["DP-QIM", "DCT-QIM", "RDM"])
    ap.add_argument("--n-boot", type=int, default=2000)
    args = ap.parse_args()
    if not 0 <= args.fold < N_FOLDS or not 0 <= args.shard < args.nshards:
        ap.error("need 0 <= fold < 5 and 0 <= shard < nshards")
    {"curves": run_part, "merge": merge, "report": report}[args.cmd](args)


if __name__ == "__main__":
    main()
