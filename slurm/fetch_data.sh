#!/bin/bash
# Download the corpora into $DATA_DIR and record SHA-256 sums.
# Run on the LOGIN node (compute nodes may have no internet):
#   bash slurm/fetch_data.sh kodak div2k          # bossbase is optional
set -euo pipefail
source "$(dirname "$0")/config.sh"
mkdir -p "$DATA_DIR"
cd "$DATA_DIR"
fetch() {   # fetch URL DEST: skip if DEST exists, download via a .part file otherwise
  local url="$1" dst="$2"
  [[ -s "$dst" ]] && return 0
  wget --tries=3 --continue -O "$dst.part" "$url" && mv "$dst.part" "$dst"
}

for ds in "$@"; do
  case "$ds" in
    kodak)   # Kodak Lossless True Color Image Suite, 24 PNGs (768x512)
      mkdir -p kodak
      for i in $(seq -w 1 24); do fetch "http://r0k.us/graphics/kodak/kodak/kodim$i.png" "kodak/kodim$i.png"; done ;;
    div2k)   # DIV2K high-resolution train (800) + validation (100) images
      mkdir -p div2k
      for part in DIV2K_train_HR DIV2K_valid_HR; do
        fetch "http://data.vision.ee.ethz.ch/cvl/DIV2K/$part.zip" "div2k/$part.zip"
        [[ -d "div2k/$part" ]] || unzip -q "div2k/$part.zip" -d div2k
      done ;;
    bossbase) # BOSSbase 1.01, 10,000 grayscale 512x512 PGMs (steganalysis benchmark). Verify the URL first.
      mkdir -p bossbase
      fetch "http://dde.binghamton.edu/download/ImageDB/BOSSbase_1.01.zip" "bossbase/BOSSbase_1.01.zip"
      [[ -d bossbase/BOSSbase_1.01 ]] || unzip -q bossbase/BOSSbase_1.01.zip -d bossbase ;;
    *) echo "unknown dataset $ds (kodak|div2k|bossbase)" >&2; exit 1 ;;
  esac
done
# Only folders that exist: `find` on a missing folder exits non-zero, which
# (with pipefail) used to end the script here, before the jobs were queued.
dirs=(); for d in kodak div2k bossbase; do [[ -d $d ]] && dirs+=("$d"); done
if [[ ${#dirs[@]} -gt 0 ]]; then
  find "${dirs[@]}" -maxdepth 1 -type f \( -name '*.png' -o -name '*.zip' \) \
    | sort | xargs -r sha256sum > "$DATA_DIR/SHA256SUMS.txt"
fi
echo "Counts:"; for d in kodak div2k/DIV2K_train_HR div2k/DIV2K_valid_HR bossbase/BOSSbase_1.01; do
  if [[ -d $d ]]; then echo "  $d: $(ls "$d" | wc -l) files"; fi; done
echo "Checksums in $DATA_DIR/SHA256SUMS.txt"
