"""Image corpora for the scaled (v4) evaluation.

The v3 protocol used 43 crops from 14 bundled photographs. This module adds
folder-backed corpora (Kodak, DIV2K, BOSSbase, or any directory of images)
while keeping every v3 guarantee:

  * crops are grouped by SOURCE photograph and every split is source-disjoint
    (``src.protocol.source_folds`` is reused unchanged);
  * identical source images are deduplicated by decoded-pixel hash, not name;
  * crop content is validated for duplicates before any split is formed.

Images are decoded one at a time and only the selected crops are kept, so a
900-image DIV2K run needs roughly ``n_sources * max_per_source * 192 KiB``
of memory (about 0.7 GB for DIV2K at 4 crops per source).

Expected on-disk layouts (``slurm/00_fetch_data.sbatch`` creates them):

  kodak     <root>/kodim01.png ... kodim24.png
  div2k     <root>/DIV2K_train_HR/*.png and/or <root>/DIV2K_valid_HR/*.png
  bossbase  <root>/*.pgm            (10,000 grayscale 512x512 photos)
  folder    <root>/**/*.{png,jpg,jpeg,ppm,pgm,tif,tiff,bmp}
"""
from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np

from .protocol import CROP, Crop, _to_rgb_uint8, real_crops, validate_crops

IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".ppm", ".pgm", ".tif", ".tiff", ".bmp")
DATASETS = ("builtin", "kodak", "div2k", "bossbase", "folder")


def _list_images(root: Path, recursive: bool = True) -> list[Path]:
    it = root.rglob("*") if recursive else root.glob("*")
    return sorted(p for p in it if p.is_file() and p.suffix.lower() in IMAGE_EXTS)


def dataset_files(dataset: str, root: str | Path) -> list[tuple[str, Path]]:
    """Return sorted (source_name, path) pairs for a folder-backed dataset."""
    root = Path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"{dataset}: data root {root} is not a directory")
    if dataset == "div2k":
        files = []
        for sub in ("DIV2K_train_HR", "DIV2K_valid_HR"):
            if (root / sub).is_dir():
                files += _list_images(root / sub, recursive=False)
        if not files:
            files = _list_images(root)
    elif dataset == "kodak":
        files = [p for p in _list_images(root) if p.stem.lower().startswith("kodim")]
    else:
        files = _list_images(root)
    if not files:
        raise FileNotFoundError(f"{dataset}: no images found under {root}")
    names = [f"{dataset}/{p.relative_to(root).with_suffix('').as_posix()}" for p in files]
    if len(set(names)) != len(names):
        raise ValueError(f"{dataset}: two files map to the same source name")
    return list(zip(names, files))


def _decode(path: Path) -> np.ndarray:
    from PIL import Image
    with Image.open(path) as im:
        im.load()
        if im.mode not in ("RGB", "L"):
            im = im.convert("RGB")
        return _to_rgb_uint8(np.asarray(im))


def _grid_crops(source: str, img: np.ndarray, size: int, max_per_source: int) -> list[Crop]:
    """Same evenly spaced, non-overlapping grid rule as protocol.real_crops."""
    h, w = img.shape[:2]
    ny, nx = h // size, w // size
    cells = [(i, j) for i in range(ny) for j in range(nx)]
    if not cells:
        return []
    pick = np.linspace(0, len(cells) - 1, num=min(max_per_source, len(cells)))
    out = []
    for k, c in enumerate(sorted({int(round(p)) for p in pick})):
        i, j = cells[c]
        out.append(Crop(source, k, np.ascontiguousarray(
            img[i * size:(i + 1) * size, j * size:(j + 1) * size])))
    return out


def corpus_crops(dataset: str, root: str | Path | None = None, size: int = CROP,
                 max_per_source: int = 4, max_sources: int | None = None,
                 subsample_seed: int = 0) -> tuple[list[Crop], dict]:
    """Load a corpus as source-grouped crops.

    Returns ``(crops, audit)`` where ``audit`` records the files used, any
    content-duplicate sources that were dropped, and sources too small to crop.
    ``max_sources`` takes a seeded random subset of sources (for smoke tests and
    for a quick first pass on a large corpus); ``None`` uses every source.
    """
    if dataset not in DATASETS:
        raise ValueError(f"unknown dataset {dataset!r}; choose from {DATASETS}")
    if dataset == "builtin":
        crops = real_crops(size=size, max_per_source=max_per_source)
        return crops, {"dataset": "builtin", "sources": len({c.source for c in crops}),
                       "aliases": {"cat": "chelsea"}, "too_small": []}
    if root is None:
        raise ValueError(f"{dataset} needs --data-root")
    files = dataset_files(dataset, root)
    if max_sources is not None and max_sources < len(files):
        rng = np.random.default_rng(subsample_seed)
        keep = sorted(rng.choice(len(files), size=max_sources, replace=False))
        files = [files[i] for i in keep]
    crops, seen, aliases, too_small = [], {}, {}, []
    for name, path in files:
        img = _decode(path)
        digest = hashlib.sha256(str(img.shape).encode() + img.tobytes()).hexdigest()
        if digest in seen:
            aliases[name] = seen[digest]
            continue
        seen[digest] = name
        got = _grid_crops(name, img, size, max_per_source)
        if not got:
            too_small.append(name)
        crops.extend(got)
    validate_crops(crops)
    audit = {"dataset": dataset, "root_name": Path(root).name, "files": len(files),
             "sources": len({c.source for c in crops}), "crops": len(crops),
             "aliases": aliases, "too_small": too_small,
             "crop_size": size, "max_per_source": max_per_source,
             "max_sources": max_sources, "subsample_seed": subsample_seed}
    return crops, audit
