"""Generate every number, table and figure of the ICICT manuscript from results.

  python -m experiments.icict_tables --results results/v4/div2k --tag div2k \
         [--dataset div2k --data-root DATA/div2k]   # corpus only needed for Fig. 1

Writes paper_icict/generated/<tag>/{numbers.tex, detect.tex, robustness.tex,
learned.tex, fig_curves.pdf, fig_hist.pdf}. The manuscript selects a tag with
\\def\\restag{...}; no number in the manuscript text is typed by hand.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
matplotlib.rcParams["pdf.fonttype"] = 42
matplotlib.rcParams["ps.fonttype"] = 42
import matplotlib.pyplot as plt
import numpy as np

REPO = Path(__file__).resolve().parent.parent
MAIN_MARGIN = 2.0
ATTACKS = [("identity", "None", "none"),
           ("jpeg_q90", "JPEG $Q{=}90$", "jpegA"),
           ("jpeg_q70", "JPEG $Q{=}70$", "jpegB"),
           ("gauss_noise_.03", "Noise $\\sigma{=}0.03$", "noise"),
           ("gauss_blur_1.0", "Blur $r{=}1$", "blur"),
           ("resize_0.5", "Downscale $0.5\\times$", "down"),
           ("contrast_0.5", "Contrast $\\times0.5$", "contrA"),
           ("contrast_0.8", "Contrast $\\times0.8$", "contrB"),
           ("unmarker_t2.0_j0.5", "Jitter $\\tau{=}2,j{=}0.5$", "jitA"),
           ("unmarker_t1.5_j1.0", "Jitter $\\tau{=}1.5,j{=}1$", "jitB")]
PAY = {64: "A", 256: "B", 1024: "C"}
DATASET_NAMES = {"builtin": "bundled photographs", "kodak": "Kodak", "div2k": "DIV2K",
                 "bossbase": "BOSSbase", "folder": "custom"}
DATA_SENTENCES = {
    "builtin": "the real photographs distributed with scikit-image and Matplotlib "
               "(synthetic images excluded; \\texttt{cat} is an alias of \\texttt{chelsea} and is dropped)",
    "kodak": "the Kodak suite~\\cite{Kodak} ($768{\\times}512$ photographs)",
    "div2k": "the DIV2K training and validation sets~\\cite{Agustsson2017div2k} (2K-resolution photographs)",
    "bossbase": "BOSSbase~\\cite{Bas2011boss} (grayscale $512{\\times}512$ photographs)",
}
COL = {"DP-QIM": "#C0392B", "DCT-QIM": "#555555", "RDM": "#2471A3", "RivaGAN": "#7D3C98"}


def _sgn(x):
    return f"{100 * x:+.1f}".replace("+", "{+}").replace("-", "$-$")


def _gain_cells(g):
    if g is None:
        return "n/a & "
    txt = _sgn(g["gain"])
    if g["lo"] > 0 or g["hi"] < 0:
        txt = f"\\textbf{{{txt}}}"
    return f"{txt} & {{\\scriptsize[{_sgn(g['lo'])}, {_sgn(g['hi'])}]}}"


class Macros:
    def __init__(self):
        self.lines = []

    def __call__(self, name, value):
        self.lines.append(f"\\newcommand{{\\{name}}}{{{value}}}")


def robustness(summary, mac, out):
    gains = summary["gains"]
    cols = [("DCT-QIM", "mean"), ("RDM", "mean"), ("RDM", "pooled")]
    lines = [r"\begin{tabular}{lc" + "rl" * len(cols) + "}", r"\toprule",
             r" & DP-QIM & \multicolumn{2}{c}{vs.\ DCT-QIM} & \multicolumn{2}{c}{vs.\ RDM} "
             r"& \multicolumn{2}{c}{vs.\ RDM} \\",
             r"Attack & acc. & \multicolumn{2}{c}{(mean PSNR)} & \multicolumn{2}{c}{(mean PSNR)} "
             r"& \multicolumn{2}{c}{(pooled PSNR)} \\", r"\midrule"]
    for key, label, short in ATTACKS:
        row = [label]
        dp_val = None
        for base, fid in cols:
            block = gains.get(f"{base}@{MAIN_MARGIN}@{fid}")
            g = block[key] if block else None
            if g is not None:
                dp_val = g["dp_value"]
                tag = {"DCT-QIM": "Q", "RDM": "R"}[base] + ("p" if fid == "pooled" else "")
                mac(f"g{tag}{short}", _sgn(g["gain"]))
                mac(f"g{tag}{short}ci", f"[{_sgn(g['lo'])}, {_sgn(g['hi'])}]")
            row.append(_gain_cells(g))
        mac(f"acc{short}", f"{dp_val:.3f}")
        lines.append(f"{row[0]} & {dp_val:.3f} & " + " & ".join(row[1:]) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    (out / "robustness.tex").write_text("\n".join(lines) + "\n")
    cur = summary["curves"]
    dp = cur["DP-QIM"][str(MAIN_MARGIN)] if str(MAIN_MARGIN) in cur["DP-QIM"] else cur["DP-QIM"][MAIN_MARGIN]
    mac("dpPSNR", f"{dp['psnr']:.1f}")
    mac("dpPSNRpooled", f"{dp['psnr_pooled']:.1f}")
    mac("dpPSNRmin", f"{dp['psnr_min']:.1f}")
    # RDM operating point at DP's mean PSNR: its pooled and worst-crop PSNR
    r = cur["RDM"]
    ps = np.array([v["psnr"] for v in r.values()])
    o = np.argsort(ps)
    for k in ("psnr_pooled", "psnr_min"):
        vals = np.array([v[k] for v in r.values()])
        mac({"psnr_pooled": "rdmPSNRpooledAtMean", "psnr_min": "rdmPSNRminAtMean"}[k],
            f"{np.interp(dp['psnr'], ps[o], vals[o]):.1f}")


def detect(rows, mac, out):
    tags = (("dp", "DP"), ("qim", "QIM"), ("rdm", "RDM"))
    dets = (("learned", "Histogram LR"), ("cooc", "Co-occurrence LR"), ("peak", "Peak statistic"))
    rows = [r for r in rows if r["dp_margin"] == MAIN_MARGIN]
    lines = [r"\begin{tabular}{rccc" + "ccc" * len(dets) + "}", r"\toprule",
             r" & \multicolumn{3}{c}{PSNR (dB)} & " +
             " & ".join(f"\\multicolumn{{3}}{{c}}{{{d}}}" for _, d in dets) + r" \\",
             "Bits & " + " & ".join(t for _, t in tags) + " & " +
             " & ".join(" & ".join(t for _, t in tags) for _ in dets) + r" \\", r"\midrule"]
    for r in rows:
        p = PAY[r["payload"]]
        cells = [str(r["payload"])]
        cells += [f"{r[f'{t}_psnr']:.1f}" if f"{t}_psnr" in r else "n/a" for t, _ in tags]
        for d, _ in dets:
            for t, T in tags:
                k = f"{t}_auc_{d}"
                if k in r:
                    cells.append(f"{r[k]:.2f}")
                    mac(f"auc{T}{d}{p}", f"{r[k]:.2f}")
                    mac(f"auc{T}{d}{p}ci", f"[{r[k + '_ci'][0]:.2f}, {r[k + '_ci'][1]:.2f}]")
                else:
                    cells.append("n/a")
        for t, T in tags:
            if f"{t}_psnr" in r:
                mac(f"psnr{T}{p}", f"{r[f'{t}_psnr']:.1f}")
        lines.append(" & ".join(cells) + r" \\")
    lines += [r"\bottomrule", r"\end{tabular}"]
    (out / "detect.tex").write_text("\n".join(lines) + "\n")


def learned(summary, mac, out):
    lines = [r"\begin{tabular}{lcc}", r"\toprule", r" & RivaGAN & DP-QIM \\", r"\midrule"]
    keys = [("psnr", "PSNR (dB)", "psnr")] + [(k, l, s) for k, l, s in ATTACKS if k != "contrast_0.8"] + \
           [("auc_learned", "AUC, histogram LR", "aucL"), ("auc_cooc", "AUC, co-occurrence LR", "aucC"),
            ("auc_peak", "AUC, peak statistic", "aucP")]
    for k, label, short in keys:
        a, b = summary["rivagan"][k], summary["dp"][k]
        fmt = "{:.1f}" if k == "psnr" else "{:.2f}"
        lines.append(f"{label} & {fmt.format(a[0])} & {fmt.format(b[0])} \\\\")
        mac(f"riva{short}", fmt.format(a[0]))
        mac(f"rivadp{short}", fmt.format(b[0]))
    lines += [r"\bottomrule", r"\end{tabular}"]
    (out / "learned.tex").write_text("\n".join(lines) + "\n")


def fig_curves(path, out):
    recs = json.loads(path.read_text())["records"]
    panels = [("gauss_blur_1.0", "Blur r=1"), ("resize_0.5", "Downscale 0.5x"),
              ("contrast_0.5", "Contrast x0.5"), ("jpeg_q70", "JPEG Q70"),
              ("gauss_noise_.03", "Noise $\\sigma$=.03"), ("unmarker_t1.5_j1.0", "Histogram jitter")]
    fig, axes = plt.subplots(2, 3, figsize=(10, 4.6), sharey=True)
    for ax, (metric, title) in zip(axes.flat, panels):
        for method, mk in (("DCT-QIM", "s"), ("RDM", "^"), ("DP-QIM", "o")):
            params = sorted({r["param"] for r in recs if r["method"] == method})
            xs = [np.mean([r["psnr"] for r in recs if r["method"] == method and r["param"] == p]) for p in params]
            ys = [np.mean([r[metric] for r in recs if r["method"] == method and r["param"] == p]) for p in params]
            if method == "DP-QIM":
                ax.scatter(xs, ys, marker=mk, s=18, color=COL[method], zorder=3, label="DP-QIM ($\\epsilon$ sweep)")
            else:
                o = np.argsort(xs)
                ax.plot(np.array(xs)[o], np.array(ys)[o], marker=mk, ms=3.5, color=COL[method],
                        label=f"{method} ($\\Delta$ sweep)")
        ax.set_title(title, fontsize=9)
        ax.axhline(0.5, color="black", lw=0.5, ls="--", alpha=0.4)
        ax.set_xlim(35, 75)
        ax.set_ylim(0.4, 1.02)
        ax.grid(alpha=0.25)
        ax.tick_params(labelsize=7)
    for ax in axes[1]:
        ax.set_xlabel("mean PSNR of watermarked crops (dB)", fontsize=8)
    for ax in axes[:, 0]:
        ax.set_ylabel("bit accuracy", fontsize=8)
    h, l = axes[0, 0].get_legend_handles_labels()
    fig.legend(h, l, loc="upper center", ncol=3, fontsize=8, frameon=False)
    plt.tight_layout(rect=(0, 0, 1, 0.94))
    fig.savefig(out / "fig_curves.pdf", bbox_inches="tight")
    fig.savefig(out / "fig_curves.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def fig_hist(args, results, out, payload=256, max_crops=200):
    """Cover / QIM / RDM / DP-QIM histograms at the detection operating point."""
    from experiments.detect_v3 import _bits
    from experiments.eval_v4 import N_FOLDS, RDM_WINDOW, load_corpus
    from src.dct_watermark import DCTWatermarkConfig, encode as qim_encode
    from src.dp_qim_watermark import DPQIMConfig, encode as dp_encode
    from src.natural_cdf import fit_natural_cdfs
    from src.protocol import block_dct, source_folds
    from src.rdm_watermark import RDMConfig, encode as rdm_encode
    crops, _ = load_corpus(args)
    uv = (3, 3)
    per_fold = max(1, max_crops // N_FOLDS)
    data = {"Cover": [], "DCT-QIM": [], "RDM": [], "DP-QIM": []}
    psnrs = {k: [] for k in data}
    from src.metrics import psnr
    for f, (train, test) in enumerate(source_folds(crops, k=N_FOLDS)):
        audit = json.loads((results / "detect_parts" / f"p{payload}_m{MAIN_MARGIN:g}_fold{f}.audit.json").read_text())
        coeffs = np.concatenate([block_dct(c.image) for c in train])
        cdfs = fit_natural_cdfs(coeffs, m=1, safety_margin=MAIN_MARGIN, positions=(uv,))
        cfgs = {"DP-QIM": (dp_encode, DPQIMConfig(seed=1337, payload_bits=payload, uv=uv, cdfs=cdfs)),
                "DCT-QIM": (qim_encode, DCTWatermarkConfig(delta=audit["qim_delta"], seed=1337,
                                                           payload_bits=payload, uv=uv))}
        if "rdm_delta" in audit:
            cfgs["RDM"] = (rdm_encode, RDMConfig(delta=audit["rdm_delta"], window=RDM_WINDOW, seed=1337,
                                                 payload_bits=payload, uv=uv))
        rng = np.random.default_rng(f)
        sel = [test[i] for i in sorted(rng.choice(len(test), min(per_fold, len(test)), replace=False))]
        for c in sel:
            data["Cover"].append(block_dct(c.image)[:, uv[0], uv[1]])
            for k, (fn, cfg) in cfgs.items():
                wm = fn(c.image, _bits(c.name, payload), cfg)
                data[k].append(block_dct(wm)[:, uv[0], uv[1]])
                psnrs[k].append(min(psnr(c.image, wm), 99.0))
    bins = np.arange(-40.5, 41.5, 1.0)
    fig, axes = plt.subplots(1, 4, figsize=(10, 2.3), sharey=True)
    colors = {"Cover": "#2E86C1", **COL}
    for ax, k in zip(axes, data):
        if not data[k]:
            ax.set_axis_off()
            continue
        x = np.concatenate(data[k])
        ax.hist(np.clip(x, -40, 40), bins=bins, density=True, color=colors[k])
        ttl = k if k == "Cover" else f"{k} ({np.mean(psnrs[k]):.1f} dB)"
        ax.set_title(ttl, fontsize=9)
        ax.set_yscale("log")
        ax.set_xlabel("DCT(3,3) coefficient", fontsize=8)
        ax.tick_params(labelsize=7)
    axes[0].set_ylabel("density (log)", fontsize=8)
    plt.tight_layout()
    fig.savefig(out / "fig_hist.pdf", bbox_inches="tight")
    fig.savefig(out / "fig_hist.png", dpi=150, bbox_inches="tight")
    plt.close(fig)


def main():
    from experiments.eval_v4 import add_corpus_args
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", required=True)
    ap.add_argument("--tag", required=True)
    add_corpus_args(ap)
    ap.add_argument("--no-hist", action="store_true")
    args = ap.parse_args()
    res = Path(args.results)
    out = REPO / "paper_icict" / "generated" / args.tag
    out.mkdir(parents=True, exist_ok=True)
    mac = Macros()
    summ_path = res / "curves_uv33_p64_summary.json"
    summary = json.loads(summ_path.read_text())
    corpus = summary["corpus"]
    mac("DataName", DATASET_NAMES.get(corpus["dataset"], corpus["dataset"]))
    mac("NCrops", f"{summary['n_crops']:,}".replace(",", "{,}"))
    mac("NSources", f"{summary['n_sources']:,}".replace(",", "{,}"))
    mac("ProvisionalTag", args.tag)
    mac("DataSentence", DATA_SENTENCES.get(corpus["dataset"], "the photographs in a custom folder"))
    robustness(summary, mac, out)
    fig_curves(res / "curves_uv33_p64.json", out)
    if (res / "detect.json").exists():
        detect(json.loads((res / "detect.json").read_text()), mac, out)
        if not args.no_hist:
            fig_hist(args, res, out)
    if (res / "learned_wm.json").exists():
        learned(json.loads((res / "learned_wm.json").read_text()), mac, out)
        mac("HaveLearned", "1")
    else:
        mac("HaveLearned", "0")
    (out / "numbers.tex").write_text("% generated by experiments/icict_tables.py; do not edit\n" +
                                     "\n".join(mac.lines) + "\n")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
