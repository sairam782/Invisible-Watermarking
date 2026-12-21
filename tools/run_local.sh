#!/bin/bash
# Run the whole Kodak study on one machine (laptop, workstation or a Wulver
# interactive session), without Slurm. Fallback if the cluster queue is slow.
#   bash tools/run_local.sh            # Kodak, all CPU cores
#   JOBS=4 bash tools/run_local.sh
# Takes about 30-60 min on a 4-8 core laptop (about 10 without RivaGAN: NO_RIVA=1).
set -euo pipefail
cd "$(dirname "$0")/.."
DS=kodak
DATA="${DATA_DIR:-$PWD/data_local}/kodak"
OUT="results/v4/kodak"
JOBS="${JOBS:-$(getconf _NPROCESSORS_ONLN 2>/dev/null || sysctl -n hw.ncpu 2>/dev/null || echo 4)}"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 PYTHONPATH="$PWD"

if [[ ! -x .venv/bin/python ]]; then
  python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || { echo "Need Python >= 3.10" >&2; exit 1; }
  python3 -m venv .venv
  .venv/bin/pip install -q --upgrade pip
  .venv/bin/pip install -q -r requirements-v4.txt
  .venv/bin/pip install -q --no-deps invisible-watermark onnxruntime || true
fi
PY="$PWD/.venv/bin/python"
"$PY" -m pytest -q

mkdir -p "$DATA"
for i in $(seq -w 1 24); do
  f="$DATA/kodim$i.png"
  [[ -s "$f" ]] || curl -fsSL --retry 3 -o "$f" "http://r0k.us/graphics/kodak/kodak/kodim$i.png"
done
echo "Kodak images: $(ls "$DATA" | wc -l)"
C=(--dataset kodak --data-root "$DATA")

cmds=""
for f in 0 1 2 3 4; do
  [[ -s "$OUT/curves_uv33_p64/fold${f}_shard0of1.json" ]] || \
    cmds+="$PY -m experiments.eval_v4 curves ${C[*]} --out $OUT --fold $f"$'\n'
  for p in 64 256 1024; do for m in 1 2; do
    [[ -s "$OUT/detect_parts/p${p}_m${m}_fold${f}.jsonl" ]] || \
      cmds+="$PY -m experiments.detect_v4 part ${C[*]} --out $OUT --payload $p --margin $m --fold $f"$'\n'
  done; done
  if [[ -z "${NO_RIVA:-}" ]] && "$PY" -c 'from src.rivagan_baseline import available; import sys; sys.exit(not available())'; then
    [[ -s "$OUT/learned_parts/fold$f.json" ]] || \
      cmds+="$PY -m experiments.learned_wm part ${C[*]} --out $OUT --fold $f"$'\n'
  fi
done
echo "Running $(printf '%s' "$cmds" | grep -c .) parts on $JOBS cores..."
printf '%s' "$cmds" | sed '/^$/d' | xargs -P "$JOBS" -I{} sh -c '{} > /dev/null 2>> results_local_errors.log || echo "FAILED: {}"'

[[ -s "$OUT/curves_uv33_p64.json" ]] || "$PY" -m experiments.eval_v4 merge --out "$OUT"
"$PY" -m experiments.eval_v4 report --out "$OUT" > /dev/null
[[ -s "$OUT/detect.json" ]] || "$PY" -m experiments.detect_v4 merge --out "$OUT" > /dev/null
if [[ -d "$OUT/learned_parts" && ! -s "$OUT/learned_wm.json" ]]; then
  "$PY" -m experiments.learned_wm merge --out "$OUT" > /dev/null || true
fi
"$PY" -m experiments.icict_tables --results "$OUT" --tag kodak "${C[@]}"
echo
echo "Done. Results: $OUT/*.md   Paper inputs: paper_icict/generated/kodak/"
echo "Next: git add results/v4/kodak paper_icict/generated/kodak && git commit -m 'Kodak results' && git push"
