#!/bin/bash
#SBATCH --job-name=dpqim-detect
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=16G
#SBATCH --time=06:00:00
# Array index i in 0..29 -> payload (64,256,1024) x DP margin (1,2) x fold (0..4).
set -euo pipefail
source "$REPO_DIR/slurm/config.sh"
load_env
PAYLOADS=(64 256 1024); MARGINS=(1 2)
i=$SLURM_ARRAY_TASK_ID
FOLD=$(( i % 5 )); MARGIN=${MARGINS[$(( (i / 5) % 2 ))]}; PAYLOAD=${PAYLOADS[$(( i / 10 ))]}
OUT="$RESULTS_DIR/$DATASET"
if [[ -s "$OUT/detect_parts/p${PAYLOAD}_m${MARGIN}_fold${FOLD}.jsonl" ]]; then echo "already done"; exit 0; fi
srun python -m experiments.detect_v4 part $(corpus_args "$DATASET") ${MAX_SOURCES:+--max-sources $MAX_SOURCES} \
     --out "$OUT" --payload "$PAYLOAD" --margin "$MARGIN" --fold "$FOLD"
