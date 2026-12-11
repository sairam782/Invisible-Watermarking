# Distribution-Preserving QIM

Code, data records and manuscript for

> **Distribution-Preserving QIM: Histogram Detectability and Robustness
> Trade-offs in Invisible Watermarking**
> Abhishek Sairam Gaduputi, Department of Data Science, New Jersey Institute of Technology

- Paper (PDF): [`submission/Gaduputi_DP-QIM_preprint.pdf`](submission/Gaduputi_DP-QIM_preprint.pdf)
- LaTeX source: [`paper/`](paper/) (packaged: [`submission/arxiv_source.zip`](submission/arxiv_source.zip))
- One-page summary: [`paper/handout.pdf`](paper/handout.pdf)
- Preprint link: *to be added once posted*

## Summary

Quantization index modulation (QIM) writes DCT coefficients onto a lattice,
leaving a histogram fingerprint. DP-QIM instead replaces a mismatched carrier
with a natural sample from the target quantile cell. On 43 crops from 14
deduplicated photographs, with the baseline at the same DCT position and
interpolated to matched PSNR:

| Payload | DP-QIM learned-detector AUC | QIM learned-detector AUC | DP / QIM test PSNR |
|---|---|---|---|
| 64 bits | 0.65 [0.63, 0.76] | 0.95 [0.91, 1.00] | 53.36 / 53.66 dB |
| 256 bits | 0.84 [0.79, 0.92] | 1.00 [1.00, 1.00] | 46.94 / 47.12 dB |
| 1,024 bits | 0.96 [0.91, 1.00] | 1.00 [1.00, 1.00] | 40.96 / 41.07 dB |

AUC 0.5 means chance; higher means easier detection. DP-QIM is less
detectable than QIM at low payload, but it is detectable. AUC is a
crop-weighted mean of within-fold AUCs; intervals are source-bootstrap
percentiles conditional on the fixed split and fitted models.

Bit-accuracy difference from matched QIM at 64 bits, position (3,3):
+34.8 pp under blur, +33.4 pp under 0.5x downscaling, +20.8 pp under 0.5x
contrast; -15.8 pp under JPEG 90, -28.6 pp under JPEG 70, -14.1 pp under
additive noise, and -2.7 / -7.0 pp under a simplified histogram-jitter
stress test (not the published UnMarker attack).

## Reproduce

Python 3.12 with the pinned environment:

```bash
pip install -r requirements-v3.txt      # or requirements.txt for unpinned versions
pytest -q
python -m experiments.eval_v2 curves --uv 3 3
python -m experiments.eval_v2 curves --uv 2 2
python -m experiments.eval_v2 curves --uv 4 3
python -m experiments.detect_v3
python -m experiments.tables_v2
python -m experiments.figures_v2
```

Results are written to `results/v3/` (raw per-image records, per-example
detector scores, fold and crop-hash audit, dependency versions). The `_v2`
module names are historical; they read and write v3 data. Existing result
files are protected from overwrite, so move `results/v3/` aside before a full
rerun. Source images come from scikit-image and Matplotlib; missing inputs
raise an error rather than silently shrinking the dataset.

## Scaled study for ICICT 2027 (v4, in progress)

A second, anonymized manuscript in [`paper_icict/`](paper_icict/) extends the
study to Kodak, DIV2K and (optionally) BOSSbase. It adds three things: a
gain-invariant baseline, rational dither modulation
([`src/rdm_watermark.py`](src/rdm_watermark.py)); a co-occurrence detector
([`src/steganalysis.py`](src/steganalysis.py)); and a pretrained RivaGAN
learned watermark ([`src/rivagan_baseline.py`](src/rivagan_baseline.py)).
The large runs are Slurm array jobs for NJIT Wulver; see
[`slurm/README.md`](slurm/README.md). Small runs work on a laptop:

```bash
pip install -r requirements-v4.txt && pytest -q
for f in 0 1 2 3 4; do python -m experiments.eval_v4 curves --out results/v4/builtin --fold $f; done
python -m experiments.eval_v4 merge  --out results/v4/builtin
python -m experiments.eval_v4 report --out results/v4/builtin
for p in 64 256 1024; do for m in 1 2; do for f in 0 1 2 3 4; do
  python -m experiments.detect_v4 part --out results/v4/builtin --payload $p --margin $m --fold $f; done; done; done
python -m experiments.detect_v4 merge --out results/v4/builtin
python -m experiments.icict_tables --results results/v4/builtin --tag builtin --dataset builtin
```

`results/v4/builtin/` already holds these development results on the 43
crops. They reproduce the v3 numbers exactly. They also show that RDM, at
matched fidelity, matches or exceeds DP-QIM's robustness, which is why the
ICICT manuscript is framed as a comparison with gain-invariant codes.

## Layout

```
src/            watermarking methods, attacks, metrics, evaluation protocol
experiments/    scripts that produce results/v3 and the paper's tables and figures
tests/          pytest suite
paper/          LaTeX manuscript, generated tables and figures, handout
results/v3/     results reported in the paper
results/v4/     scaled (v4) results; builtin/ = 43-crop development run
paper_icict/    anonymized ICICT 2027 manuscript (numbers generated from results/v4)
slurm/          NJIT Wulver job scripts for the v4 runs
tools/          anonymous review copy exporter
results/v2/     earlier records, kept for transparency (superseded)
submission/     files for preprint submission
```

## Limitations

One small dataset, one fixed split and selection seed, histogram-based
detectors, and no gain-invariant QIM or learned-watermark baselines. Exact
hashes do not detect near-duplicate subjects. See the paper's Limitations
section.

## History

Earlier internal versions of this evaluation contained errors (a duplicate
photo across folds, detector-fitting leakage, and two overstated
propositions). They were fixed before release; [CORRECTIONS.md](CORRECTIONS.md)
and [FINDINGS.md](FINDINGS.md) document what changed and why.

## Citation

See [CITATION.cff](CITATION.cff), or cite the preprint once it is posted.

## License

Code is released under the [MIT License](LICENSE). The paper is licensed
separately by the preprint server under the license chosen at submission.
