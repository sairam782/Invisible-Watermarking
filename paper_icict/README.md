# ICICT 2027 manuscript (anonymized, double-blind)

`main.tex` is the double-blind version for ICICT 2027 (6 pages including
references, double-column IEEE conference format). The TechRxiv preprint in
`../paper/` and `../submission/` is left unchanged.

## Build

```bash
cd paper_icict
pdflatex main && bibtex main && pdflatex main && pdflatex main
```

## Where the numbers come from

No number is typed into `main.tex`. `\def\restag{...}` near the top picks a
results folder, and `generated/<tag>/` holds what
`python -m experiments.icict_tables` wrote from `results/v4/<tag>/`:

| file | content |
|---|---|
| `numbers.tex` | every number used in the text, as macros |
| `detect.tex`, `robustness.tex`, `learned.tex` | Tables I to III |
| `fig_hist.pdf`, `fig_curves.pdf` | Figures 1 and 2 |

`generated/builtin` is the 43-crop development run. While `\restag` is
`builtin`, a red DRAFT box is printed under the abstract. After the Wulver
runs, set `\restag{div2k}` (or `kodak`), rebuild, and work through
[`CLAIMS.md`](CLAIMS.md). Sentences that state a direction ("better",
"tied") were written against the development numbers.

## Before submitting by hand

1. Replace `\codeurl` with the anonymous mirror link (see
   `../tools/make_anonymous_copy.sh`).
2. Confirm the page limit and template on the ICICT 2027 call for papers. This
   draft assumes the IEEE conference template; the call page could not be
   opened from the authoring environment.
3. Do not cite the TechRxiv preprint as your own work in the anonymous
   version. Check the conference's policy on posted preprints.
4. Check that the PDF has no author metadata: `pdfinfo main.pdf`.
5. The acknowledgment discloses AI assistance without naming anyone. Keep it
   (IEEE asks for disclosure); add funding or HPC acknowledgments only in the
   camera-ready version, because they would identify you.
