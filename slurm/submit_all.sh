#!/bin/bash
# Submit the whole pipeline for one corpus, with job dependencies.
#   bash slurm/submit_all.sh kodak            # 24 photos: 1 shard per fold
#   bash slurm/submit_all.sh div2k 8          # 900 photos: 8 shards per fold
#   bash slurm/submit_all.sh bossbase 16      # 10,000 photos (optional)
# Optional env: MAX_SOURCES=200 (seeded subset, for a quick first pass),
#               ABLATION=1 (also run uv=(2,2) and (4,3) robustness curves),
#               LEARNED=1 (also run the RivaGAN baseline; see slurm/learned.sbatch),
#               SKIP_DETECT=1, SKIP_CURVES=1.
set -euo pipefail
source "$(dirname "$0")/config.sh"
DATASET="${1:?dataset name}"; NSHARDS="${2:-1}"
if [[ "$WULVER_ACCOUNT" == FILL_IN* ]]; then echo "Set WULVER_ACCOUNT in slurm/config.sh" >&2; exit 1; fi
mkdir -p "$LOG_DIR"
COMMON=(--account="$WULVER_ACCOUNT" --partition="$WULVER_PARTITION" --qos="$WULVER_QOS" --parsable)
ENVV="ALL,REPO_DIR=$REPO_DIR,DATASET=$DATASET,NSHARDS=$NSHARDS,PAYLOAD=64,MAX_SOURCES=${MAX_SOURCES:-}"
UVS="33"; [[ -n "${ABLATION:-}" ]] && UVS="33 22 43"
deps=()
if [[ -z "${SKIP_CURVES:-}" ]]; then
  for uv in $UVS; do
    jid=$(sbatch "${COMMON[@]}" --array=0-$(( 5 * NSHARDS - 1 )) \
          --output="$LOG_DIR/curves_${DATASET}_uv${uv}_%A_%a.out" \
          --export="$ENVV,UV=$uv" "$REPO_DIR/slurm/curves.sbatch")
    echo "curves uv=$uv: job $jid"; deps+=("$jid")
  done
fi
if [[ -z "${SKIP_DETECT:-}" ]]; then
  jid=$(sbatch "${COMMON[@]}" --array=0-29 --output="$LOG_DIR/detect_${DATASET}_%A_%a.out" \
        --export="$ENVV" "$REPO_DIR/slurm/detect.sbatch")
  echo "detect: job $jid"; deps+=("$jid")
fi
if [[ -n "${LEARNED:-}" ]]; then
  jid=$(sbatch "${COMMON[@]}" --array=0-4 --output="$LOG_DIR/learned_${DATASET}_%A_%a.out" \
        --export="$ENVV" "$REPO_DIR/slurm/learned.sbatch")
  echo "learned (RivaGAN): job $jid"; deps+=("$jid")
fi
dep=""; [[ ${#deps[@]} -gt 0 ]] && dep="--dependency=afterok:$(IFS=:; echo "${deps[*]}")"
jid=$(sbatch "${COMMON[@]}" $dep --output="$LOG_DIR/final_${DATASET}_%j.out" \
      --export="$ENVV,UV_LIST=$UVS" "$REPO_DIR/slurm/finalize.sbatch")
echo "finalize: job $jid (runs after the arrays succeed)"
echo "Watch with: squeue -u ${USER:-$(whoami)} ; logs in $LOG_DIR"
