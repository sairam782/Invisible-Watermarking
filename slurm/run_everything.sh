#!/bin/bash
# Whole pipeline from a fresh clone, safe to run under nohup on the login node:
#   MAIL_USER=you@example.edu nohup bash slurm/run_everything.sh > slurm/run_everything.log 2>&1 &
# Sets up the environment (once), downloads Kodak and DIV2K, and queues both
# corpora. Kodak goes first; DIV2K follows once its 3.7 GB download finishes.
# Safe to re-run: finished setup, downloads and result parts are reused, and
# submit_all.sh refuses to queue a corpus whose jobs are still in the queue.
# ONLY=kodak skips DIV2K (fallback when time is short).
set -euo pipefail
cd "$(dirname "$0")/.."
source slurm/config.sh
[[ -f "$VENV_DIR/.dpqim_ready" ]] || bash slurm/setup_env.sh
bash slurm/fetch_data.sh kodak
LEARNED=1 bash slurm/submit_all.sh kodak 1
if [[ "${ONLY:-}" != kodak ]]; then
  bash slurm/fetch_data.sh div2k
  LEARNED=1 bash slurm/submit_all.sh div2k 8
fi
echo "All jobs queued at $(date). Check with: squeue -u ${USER:-$(whoami)}"
