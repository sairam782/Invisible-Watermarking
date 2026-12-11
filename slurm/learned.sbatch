#!/bin/bash
#SBATCH --job-name=dpqim-learned
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=2
#SBATCH --mem=16G
#SBATCH --time=12:00:00
# Optional RivaGAN baseline. Array index = fold (0..4). Needs, once on the login node:
#   source $VENV_DIR/bin/activate && pip install --no-deps invisible-watermark onnxruntime
set -euo pipefail
source "$REPO_DIR/slurm/config.sh"
load_env
export OMP_NUM_THREADS=2
OUT="$RESULTS_DIR/$DATASET"
if [[ -s "$OUT/learned_parts/fold${SLURM_ARRAY_TASK_ID}.json" ]]; then echo "already done"; exit 0; fi
srun python -m experiments.learned_wm part $(corpus_args "$DATASET") ${MAX_SOURCES:+--max-sources $MAX_SOURCES} \
     --out "$OUT" --fold "$SLURM_ARRAY_TASK_ID"
