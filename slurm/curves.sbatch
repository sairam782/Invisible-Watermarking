#!/bin/bash
#SBATCH --job-name=dpqim-curves
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=1
#SBATCH --mem=8G
#SBATCH --time=04:00:00
# Account, partition, QoS, array range, output paths and DATASET/NSHARDS come
# from slurm/submit_all.sh. Array index i -> fold i / NSHARDS, shard i % NSHARDS.
set -euo pipefail
source "$REPO_DIR/slurm/config.sh"
load_env
FOLD=$(( SLURM_ARRAY_TASK_ID / NSHARDS ))
SHARD=$(( SLURM_ARRAY_TASK_ID % NSHARDS ))
OUT="$RESULTS_DIR/$DATASET"
PART="$OUT/curves_uv${UV}_p${PAYLOAD}/fold${FOLD}_shard${SHARD}of${NSHARDS}.json"
if [[ -s "$PART" ]]; then echo "already done: $PART"; exit 0; fi
srun python -m experiments.eval_v4 curves $(corpus_args "$DATASET") ${MAX_SOURCES:+--max-sources $MAX_SOURCES} \
     --out "$OUT" --uv ${UV:0:1} ${UV:1:1} --payload "$PAYLOAD" --fold "$FOLD" --shard "$SHARD" --nshards "$NSHARDS"
