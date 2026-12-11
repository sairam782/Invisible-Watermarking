#!/bin/bash
# One-time environment setup. Run on the Wulver LOGIN node (it needs PyPI access):
#   cd ~/invisible-watermarking && bash slurm/setup_env.sh
set -euo pipefail
source "$(dirname "$0")/config.sh"
if [[ "$PY_MODULE" == FILL_IN* ]]; then
    echo "Set PY_MODULE in slurm/config.sh first (see 'module spider Python')." >&2; exit 1
fi
module purge >/dev/null 2>&1 || true
module load $PY_MODULE   # unquoted: may list several modules, e.g. "foss/2024a Python/3.12.3"
python3 --version
python3 -m venv "$VENV_DIR"
source "$VENV_DIR/bin/activate"
python -m pip install --upgrade pip
python -m pip install -r "$REPO_DIR/requirements-v4.txt"
cd "$REPO_DIR"
python -m pytest -q
python -m pip freeze > "$REPO_DIR/slurm/pip_freeze_cluster.txt"
echo "Environment ready at $VENV_DIR"
