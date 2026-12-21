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
if [[ "$WULVER_ACCOUNT" == FILL_IN* ]]; then
  mapfile -t accts < <(sacctmgr -n -P show assoc user="${USER:-$(whoami)}" format=account | sort -u | sed '/^$/d')
  if [[ ${#accts[@]} -eq 1 ]]; then
    WULVER_ACCOUNT="${accts[0]}"
    echo "export WULVER_ACCOUNT=\"$WULVER_ACCOUNT\"" >> "$REPO_DIR/slurm/local_env.sh"
    echo "Using Slurm account $WULVER_ACCOUNT"
  else
    echo "Found ${#accts[@]} Slurm accounts (${accts[*]:-none}); set WULVER_ACCOUNT=<one of them>" >&2; exit 1
  fi
fi
mkdir -p "$LOG_DIR"
U="${USER:-$(whoami)}"
if [[ -z "${FORCE:-}" ]] && command -v squeue >/dev/null \
   && squeue -h -u "$U" -o "%j" 2>/dev/null | grep -q -- "-$DATASET\$"; then
  echo "Jobs for $DATASET are already queued or running (squeue -u $U); not submitting again." >&2
  echo "Set FORCE=1 to submit anyway." >&2
  exit 0
fi
COMMON=(--account="$WULVER_ACCOUNT" --partition="$WULVER_PARTITION" --qos="$WULVER_QOS" --parsable)
MAIL_FAIL=(); MAIL_DONE=()
if [[ -n "$MAIL_USER" ]]; then
  MAIL_FAIL=(--mail-type=FAIL --mail-user="$MAIL_USER")
  MAIL_DONE=(--mail-type=END,FAIL --mail-user="$MAIL_USER")
fi
ENVV="ALL,MAIL_USER=$MAIL_USER,REPO_DIR=$REPO_DIR,DATASET=$DATASET,NSHARDS=$NSHARDS,PAYLOAD=64,MAX_SOURCES=${MAX_SOURCES:-}"
UVS="33"; [[ -n "${ABLATION:-}" ]] && UVS="33 22 43"
deps=()
if [[ -z "${SKIP_CURVES:-}" ]]; then
  for uv in $UVS; do
    jid=$(sbatch "${COMMON[@]}" "${MAIL_FAIL[@]}" --job-name="dpqim-curves$uv-$DATASET" --array=0-$(( 5 * NSHARDS - 1 )) \
          --output="$LOG_DIR/curves_${DATASET}_uv${uv}_%A_%a.out" \
          --export="$ENVV,UV=$uv" "$REPO_DIR/slurm/curves.sbatch")
    echo "curves uv=$uv: job $jid"; deps+=("$jid")
  done
fi
if [[ -z "${SKIP_DETECT:-}" ]]; then
  jid=$(sbatch "${COMMON[@]}" "${MAIL_FAIL[@]}" --job-name="dpqim-detect-$DATASET" --array=0-29 --output="$LOG_DIR/detect_${DATASET}_%A_%a.out" \
        --export="$ENVV" "$REPO_DIR/slurm/detect.sbatch")
  echo "detect: job $jid"; deps+=("$jid")
fi
if [[ -n "${LEARNED:-}" ]]; then
  jid=$(sbatch "${COMMON[@]}" "${MAIL_FAIL[@]}" --job-name="dpqim-learned-$DATASET" --array=0-4 --output="$LOG_DIR/learned_${DATASET}_%A_%a.out" \
        --export="$ENVV" "$REPO_DIR/slurm/learned.sbatch")
  echo "learned (RivaGAN): job $jid"; deps+=("$jid")
fi
dep=""; [[ ${#deps[@]} -gt 0 ]] && dep="--dependency=afterok:$(IFS=:; echo "${deps[*]}")"
jid=$(sbatch "${COMMON[@]}" "${MAIL_DONE[@]}" --job-name="dpqim-final-$DATASET" $dep --output="$LOG_DIR/final_${DATASET}_%j.out" \
      --export="$ENVV,UV_LIST=$UVS" "$REPO_DIR/slurm/finalize.sbatch")
echo "finalize: job $jid (runs after the arrays succeed)"
echo "Watch with: squeue -u ${USER:-$(whoami)} ; logs in $LOG_DIR"
