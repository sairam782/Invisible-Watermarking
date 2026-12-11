#!/bin/bash
# Whole pipeline from a fresh clone, safe to run under nohup on the login node:
#   MAIL_USER=you@example.edu nohup bash slurm/run_everything.sh > slurm/run_everything.log 2>&1 &
# Sets up the environment (once), downloads Kodak and DIV2K, and queues both
# corpora. Kodak goes first; DIV2K follows once its 3.7 GB download finishes.
set -euo pipefail
cd "$(dirname "$0")/.."
source slurm/config.sh
[[ -x "$VENV_DIR/bin/python" ]] || bash slurm/setup_env.sh
bash slurm/fetch_data.sh kodak
LEARNED=1 bash slurm/submit_all.sh kodak 1
bash slurm/fetch_data.sh div2k
LEARNED=1 bash slurm/submit_all.sh div2k 8
echo "All jobs queued at $(date). Check with: squeue -u ${USER:-$(whoami)}"
