#!/bin/bash
# One-time environment setup. Run on the Wulver LOGIN node (it needs PyPI access):
#   cd ~/invisible-watermarking && bash slurm/setup_env.sh
# If PY_MODULE is not set, tries common Lmod Python modules, then the system python3,
# and records the choice in slurm/local_env.sh for the batch jobs.
set -euo pipefail
source "$(dirname "$0")/config.sh"
pyok() { python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; }
if [[ "$PY_MODULE" == FILL_IN* ]]; then
  found=""
  for cand in "Python" "foss Python" "GCCcore Python" "GCC Python" "Miniforge3" "Anaconda3"; do
    module purge >/dev/null 2>&1 || true
    if module load $cand >/dev/null 2>&1 && pyok; then found="$cand"; break; fi
  done
  if [[ -z "$found" ]]; then
    module purge >/dev/null 2>&1 || true
    pyok || { echo "No Python >= 3.10 found. Run 'module spider Python' and set PY_MODULE." >&2; exit 1; }
    found=""   # system python3
  fi
  PY_MODULE="$found"
  echo "export PY_MODULE=\"$PY_MODULE\"" >> "$REPO_DIR/slurm/local_env.sh"
fi
module purge >/dev/null 2>&1 || true
[[ -n "$PY_MODULE" ]] && module load $PY_MODULE
echo "Python module: '${PY_MODULE:-system}' -> $(python3 --version)"
python3 -m venv "$VENV_DIR"
source "$VENV_DIR/bin/activate"
python -m pip install -q --upgrade pip
python -m pip install -q -r "$REPO_DIR/requirements-v4.txt"
python -m pip install -q --no-deps invisible-watermark onnxruntime || echo "RivaGAN extras not installed (optional)"
cd "$REPO_DIR"
python -m pytest -q
python -m pip freeze > "$REPO_DIR/slurm/pip_freeze_cluster.txt"
echo "Environment ready at $VENV_DIR"
