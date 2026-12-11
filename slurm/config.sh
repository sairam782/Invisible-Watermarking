# Wulver settings shared by every script in slurm/. Edit the FILL_IN values once.
#
# How to find them on Wulver (run on the login node after `ssh <ucid>@wulver.njit.edu`):
#   sacctmgr show assoc user=$USER format=account,partition,qos%40   # your account(s) and QoS
#   sinfo -s                                                         # partition names
#   module spider Python                                             # available Python modules
#   quota_info  (or ask hpc@njit.edu)                                # where large data may live
# Wulver allocations are normally held by a faculty PI; the account below is
# usually the PI's UCID. Check https://hpc.njit.edu for the current rules.

# Values detected by setup_env.sh / submit_all.sh are kept here (not committed).
_here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck disable=SC1091
[[ -f "$_here/local_env.sh" ]] && source "$_here/local_env.sh"
# Make `module` available in non-interactive shells (Lmod / environment modules).
init_modules() {
  type module >/dev/null 2>&1 && return 0
  local f
  for f in /etc/profile.d/z00_lmod.sh /etc/profile.d/lmod.sh /etc/profile.d/modules.sh \
           /usr/share/lmod/lmod/init/bash "${LMOD_PKG:-/nonexistent}/init/bash"; do
    # shellcheck disable=SC1090
    [[ -f "$f" ]] && source "$f" >/dev/null 2>&1 && type module >/dev/null 2>&1 && return 0
  done
  return 1
}
init_modules || true

export WULVER_ACCOUNT="${WULVER_ACCOUNT:-FILL_IN_ACCOUNT}"     # e.g. the sponsoring PI's UCID
export WULVER_PARTITION="${WULVER_PARTITION:-general}"           # CPU partition; verify with sinfo
export WULVER_QOS="${WULVER_QOS:-standard}"                # "standard" bills the allocation; "low" may be free but preemptible
export PY_MODULE="${PY_MODULE:-FILL_IN_PYTHON_MODULE}"    # e.g. the newest Python 3.11/3.12 shown by `module spider Python`

# Paths. Keep data and results out of $HOME if your home quota is small.
export REPO_DIR="${REPO_DIR:-$HOME/invisible-watermarking}"
export DATA_DIR="${DATA_DIR:-$HOME/dpqim_data}"          # Kodak ~15 MB, DIV2K ~3.7 GB, BOSSbase ~1.5 GB (zipped)
export RESULTS_DIR="${RESULTS_DIR:-$REPO_DIR/results/v4}"
export VENV_DIR="${VENV_DIR:-$HOME/venvs/dpqim}"
export LOG_DIR="${LOG_DIR:-$REPO_DIR/slurm/logs}"
export MAIL_USER="${MAIL_USER:-}"                         # set to get Slurm emails (job end / failure)

load_env() {
    module purge >/dev/null 2>&1 || true
    # PY_MODULE is unquoted on purpose: it may list several modules, e.g. "foss/2024a Python/3.12.3"
    if [[ -n "$PY_MODULE" && "$PY_MODULE" != FILL_IN* ]]; then module load $PY_MODULE; fi
    # shellcheck disable=SC1091
    source "$VENV_DIR/bin/activate"
    export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1   # one core per task
    export PYTHONPATH="$REPO_DIR${PYTHONPATH:+:$PYTHONPATH}"
    cd "$REPO_DIR"
}

dataset_root() {   # dataset name -> folder passed to --data-root
    case "$1" in
        builtin) echo "" ;;
        kodak) echo "$DATA_DIR/kodak" ;;
        div2k) echo "$DATA_DIR/div2k" ;;
        bossbase) echo "$DATA_DIR/bossbase/BOSSbase_1.01" ;;
        *) echo "$DATA_DIR/$1" ;;
    esac
}

corpus_args() {    # dataset name -> --dataset/--data-root flags
    local root; root="$(dataset_root "$1")"
    if [[ -z "$root" ]]; then echo "--dataset builtin"; return; fi
    case "$1" in kodak|div2k|bossbase) echo "--dataset $1 --data-root $root" ;;
                 *) echo "--dataset folder --data-root $root" ;; esac
}
