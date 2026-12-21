"""Build paper_icict/generated/placeholder: the final layout with every result
replaced by a yellow "??" box (\\PH in main.tex) and blank figure frames.

Use it to proof the submission layout before the large-corpus numbers exist:
  python -m experiments.icict_placeholder        # then \\def\\restag{placeholder}
Table structure is copied from generated/builtin, so run icict_tables for the
builtin results first.
"""
from __future__ import annotations

import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
matplotlib.rcParams["pdf.fonttype"] = 42
import matplotlib.pyplot as plt

REPO = Path(__file__).resolve().parent.parent
SRC = REPO / "paper_icict" / "generated" / "builtin"
OUT = REPO / "paper_icict" / "generated" / "placeholder"
KEEP = {"HaveLearned": "1", "ProvisionalTag": "placeholder"}


def numbers():
    out = []
    for line in (SRC / "numbers.tex").read_text().splitlines():
        m = re.match(r"\\newcommand\{\\(\w+)\}\{.*\}$", line)
        if not m:
            out.append(line)
            continue
        name = m.group(1)
        val = KEEP.get(name, r"\PH{}")
        out.append(f"\\newcommand{{\\{name}}}{{{val}}}")
    (OUT / "numbers.tex").write_text("\n".join(out) + "\n")


def _split_cells(row):
    """Split a tabular row on & that are not inside braces."""
    cells, depth, cur = [], 0, ""
    for ch in row:
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
        if ch == "&" and depth == 0:
            cells.append(cur)
            cur = ""
        else:
            cur += ch
    cells.append(cur)
    return cells


def table(name, ci_cols=False):
    lines = (SRC / name).read_text().splitlines()
    out, body = [], False
    for line in lines:
        if line.startswith(r"\midrule"):
            body = True
            out.append(line)
            continue
        if line.startswith(r"\bottomrule"):
            body = False
        if body and line.rstrip().endswith(r"\\"):
            cells = _split_cells(line.rstrip()[:-2])
            new = [cells[0].strip()]
            for c in cells[1:]:
                new.append("" if (ci_cols and r"\scriptsize" in c) else r"\PH{}")
            out.append(" & ".join(new) + r" \\")
        else:
            out.append(line)
    (OUT / name).write_text("\n".join(out) + "\n")


def figure(name, size, text):
    fig = plt.figure(figsize=size)
    ax = fig.add_axes([0.01, 0.02, 0.98, 0.96])
    ax.set_xticks([])
    ax.set_yticks([])
    for s in ax.spines.values():
        s.set_linestyle("--")
        s.set_color("#888888")
    ax.text(0.5, 0.5, text, ha="center", va="center", fontsize=11, color="#555555")
    fig.savefig(OUT / name)
    plt.close(fig)


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    numbers()
    table("detect.tex")
    table("robustness.tex", ci_cols=True)
    if (SRC / "learned.tex").exists():
        table("learned.tex")
    figure("fig_hist.pdf", (10, 2.3), "Figure 1: carrier histograms (generated from the final results)")
    figure("fig_curves.pdf", (10, 4.6), "Figure 2: bit accuracy vs. PSNR curves (generated from the final results)")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
