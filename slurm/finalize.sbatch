#!/bin/bash
#SBATCH --job-name=dpqim-final
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=16G
#SBATCH --time=02:00:00
# Runs after the array jobs: merge parts, bootstrap reports, paper tables.
set -euo pipefail
source "$REPO_DIR/slurm/config.sh"
load_env
OUT="$RESULTS_DIR/$DATASET"
for uv in $UV_LIST; do
  u=${uv:0:1}; v=${uv:1:1}
  if [[ -d "$OUT/curves_uv${uv}_p${PAYLOAD}" ]]; then
    [[ -s "$OUT/curves_uv${uv}_p${PAYLOAD}.json" ]] || python -m experiments.eval_v4 merge --out "$OUT" --uv $u $v --payload "$PAYLOAD"
    python -m experiments.eval_v4 report --out "$OUT" --uv $u $v --payload "$PAYLOAD"
  fi
done
if [[ -d "$OUT/detect_parts" && ! -s "$OUT/detect.json" ]]; then
  python -m experiments.detect_v4 merge --out "$OUT"
fi
if [[ -d "$OUT/learned_parts" && ! -s "$OUT/learned_wm.json" ]]; then
  python -m experiments.learned_wm merge --out "$OUT"
fi
python -m experiments.icict_tables --results "$OUT" --tag "$DATASET" $(corpus_args "$DATASET") \
       ${MAX_SOURCES:+--max-sources $MAX_SOURCES}

# Email a short summary if a mailer exists on the node (Slurm also sends its own END mail).
if [[ -n "${MAIL_USER:-}" ]] && command -v mail >/dev/null; then
  { echo "DP-QIM v4 results for $DATASET are in $OUT"; echo;
    head -n 30 "$OUT/curves_uv33_p64.md" 2>/dev/null; echo; cat "$OUT/detect.md" 2>/dev/null;
    echo; cat "$OUT/learned_wm.md" 2>/dev/null; } | mail -s "DP-QIM $DATASET runs finished" "$MAIL_USER" || true
fi
