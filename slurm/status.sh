#!/bin/bash
# One-shot report of where the Wulver pipeline stands. Paste its output to Claude.
#   cd ~/invisible-watermarking && bash slurm/status.sh
cd "$(dirname "$0")/.."
source slurm/config.sh >/dev/null 2>&1 || true
U="${USER:-$(whoami)}"
echo "== git: $(git log --oneline -1)"
echo "== local_env.sh:"; cat slurm/local_env.sh 2>/dev/null || echo "  (none: setup never finished)"
echo "== venv: $VENV_DIR"; [[ -f "$VENV_DIR/.dpqim_ready" ]] && echo "  ready" || echo "  NOT ready (run_everything.sh will run setup_env.sh first; safe to repeat)"
echo "== run_everything.log (last 25 lines):"; tail -n 25 slurm/run_everything.log 2>/dev/null || echo "  (no log)"
echo "== background run_everything still running?"; pgrep -u "$U" -af run_everything.sh || echo "  no"
echo "== data:"; for d in kodak div2k/DIV2K_train_HR div2k/DIV2K_valid_HR; do
  [[ -d "$DATA_DIR/$d" ]] && echo "  $d: $(ls "$DATA_DIR/$d" | wc -l) files" || echo "  $d: missing"; done
echo "== queue:"; squeue -u "$U" -o "%.12i %.22j %.10T %.10M %.20R" 2>&1 | head -40
echo "== jobs in the last 14 days:"
sacct -u "$U" -S "$(date -d '14 days ago' +%F)" -X -o JobID%18,JobName%22,State%14,Elapsed,ExitCode 2>&1 | grep -i dpqim | tail -40
for ds in kodak div2k; do
  R="$RESULTS_DIR/$ds"; [[ -d "$R" ]] || { echo "== results/$ds: none"; continue; }
  echo "== results/$ds:"
  echo "  curve parts:  $(ls "$R"/curves_uv33_p64/*.json 2>/dev/null | wc -l)"
  echo "  detect parts: $(ls "$R"/detect_parts/*.jsonl 2>/dev/null | wc -l) / 30"
  echo "  learned parts: $(ls "$R"/learned_parts/*.json 2>/dev/null | wc -l) / 5"
  for f in curves_uv33_p64.md detect.md learned_wm.md; do [[ -s "$R/$f" ]] && echo "  $f: done"; done
done
echo "== failed task logs (last error lines):"
grep -l -i -E "error|traceback" slurm/logs/*.out 2>/dev/null | head -5 | while read -r f; do
  echo "--- $f"; grep -i -E -A3 "error|traceback" "$f" | tail -8; done
