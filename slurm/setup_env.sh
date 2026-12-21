#!/bin/bash
# One-time environment setup. Run on the Wulver LOGIN node (needs internet):
#   cd ~/invisible-watermarking && bash slurm/setup_env.sh
# Python is chosen in this order, and the choice is saved in slurm/local_env.sh:
#   1. PY_MODULE if you set it;
#   2. the newest Python 3.10-3.13 module, with its Lmod prerequisite if any;
#   3. a few generic module names;
#   4. a standalone Python 3.12 fetched by `uv` into the venv (no modules needed).
set -uo pipefail
source "$(dirname "$0")/config.sh"
pyok() { python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' 2>/dev/null; }
mpurge() { module purge >/dev/null 2>&1 || true; }
USE_UV=""
if [[ "$PY_MODULE" == FILL_IN* ]]; then
  found="NONE"
  if type module >/dev/null 2>&1; then
    cands=()
    vers=$(module -t spider Python 2>&1 | grep -oE '^Python/3\.1[0-3][^ ]*' | sort -Vru)
    for v in $vers; do
      cands+=("$v")
      pre=$(module spider "$v" 2>&1 | awk '/any one of the lines below/{f=1; next} f && NF {print; exit}' \
            | sed -e 's/^ *//' -e 's/ *$//')
      [[ -n "$pre" ]] && cands+=("$pre $v")
    done
    cands+=("Python" "foss Python" "GCCcore Python" "Miniforge3" "Anaconda3")
    for cand in "${cands[@]}"; do
      mpurge
      if module load $cand >/dev/null 2>&1 && pyok; then found="$cand"; break; fi
      echo "  tried module(s) '$cand': no Python >= 3.10"
    done
  else
    echo "  no 'module' command in this shell"
  fi
  mpurge
  if [[ "$found" == NONE ]]; then
    echo "No suitable Python module; installing a standalone Python 3.12 with uv."
    UV="$(command -v uv || echo "$HOME/.local/bin/uv")"
    if [[ ! -x "$UV" ]]; then
      python3 -m pip install --user -q uv || curl -LsSf https://astral.sh/uv/install.sh | sh
    fi
    UV="$(command -v uv || echo "$HOME/.local/bin/uv")"
    [[ -x "$UV" ]] || { echo "Could not install uv. Run 'module spider Python' and send the output." >&2; exit 1; }
    "$UV" venv --seed --python 3.12 "$VENV_DIR" || { echo "uv could not create the venv" >&2; exit 1; }
    USE_UV=1
    found=""
  fi
  PY_MODULE="$found"
  echo "export PY_MODULE=\"$PY_MODULE\"" >> "$REPO_DIR/slurm/local_env.sh"
fi
set -e
mpurge
[[ -n "$PY_MODULE" && "$PY_MODULE" != FILL_IN* ]] && module load $PY_MODULE
[[ -n "$USE_UV" ]] || python3 -m venv "$VENV_DIR"
source "$VENV_DIR/bin/activate"
echo "Python: module '${PY_MODULE:-none}' -> $(python --version) at $(command -v python)"
python -m pip install -q --upgrade pip
python -m pip install -q -r "$REPO_DIR/requirements-v4.txt"
python -m pip install -q --no-deps invisible-watermark onnxruntime || echo "RivaGAN extras not installed (optional)"
cd "$REPO_DIR"
python -m pytest -q
python -m pip freeze > "$REPO_DIR/slurm/pip_freeze_cluster.txt"
touch "$VENV_DIR/.dpqim_ready"
echo "Environment ready at $VENV_DIR"
