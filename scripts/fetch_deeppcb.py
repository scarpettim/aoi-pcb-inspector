#!/usr/bin/env python3
"""Download the official DeepPCB dataset and build the reproducible train/test split.

Fetches ``https://github.com/tangsanli5201/DeepPCB`` into a local gitignored
directory (default: ``./DeepPCB``) and optionally materializes the official
image-level split (``./split_pcb/``):

- ``used_in_training/``: 1,000 boards from ``trainval.txt`` (train + val + HNM).
- ``unseen_test/``: 500 boards from ``test.txt`` (never seen during training).
- ``split_summary.csv`` and ``report.txt``.

Author
------
Michele Scarpetti <scarpettim@gmail.com>
"""

from __future__ import annotations

import argparse
import csv
import io
import logging
import re
import shutil
import subprocess
import urllib.request
import zipfile
from collections.abc import Sequence
from pathlib import Path
from typing import Any

__author__ = "Michele Scarpetti"
__email__ = "scarpettim@gmail.com"

logger = logging.getLogger(__name__)

DEEPPCB_GIT_URL: str = "https://github.com/tangsanli5201/DeepPCB.git"
DEEPPCB_ZIP_URL: str = "https://github.com/tangsanli5201/DeepPCB/archive/refs/heads/master.zip"
DEFECT_CLASSES: dict[int, str] = {
    1: "open",
    2: "short",
    3: "mousebite",
    4: "spur",
    5: "copper",
    6: "pin-hole",
}


def download_deeppcb(dest_dir: Path, method: str = "git") -> Path:
    """Download DeepPCB from GitHub and return the ``PCBData`` directory path.

    Parameters
    ----------
    dest_dir : pathlib.Path
        Destination directory where ``DeepPCB`` will be placed.
    method : {"git", "zip"}, optional
        Download strategy: shallow ``git clone --depth 1`` (default) or HTTP
        ZIP archive download.

    Returns
    -------
    pathlib.Path
        Path to ``<dest_dir>/PCBData``.

    Raises
    ------
    RuntimeError
        If the download fails or ``PCBData/test.txt`` is missing afterward.
    """
    pcb_data = dest_dir / "PCBData"
    if (pcb_data / "trainval.txt").is_file() and (pcb_data / "test.txt").is_file():
        logger.info("DeepPCB already present at %s", pcb_data)
        return pcb_data

    dest_dir.parent.mkdir(parents=True, exist_ok=True)
    git_bin = shutil.which("git")
    if method == "git" and git_bin is not None:
        logger.info("Cloning DeepPCB (shallow) into %s ...", dest_dir)
        proc = subprocess.run(
            [git_bin, "clone", "--depth", "1", DEEPPCB_GIT_URL, str(dest_dir)],
            capture_output=True,
            text=True,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"git clone failed:\n{proc.stderr}")
    else:
        if not DEEPPCB_ZIP_URL.startswith("https://"):
            raise ValueError(f"Refusing non-HTTPS archive URL: {DEEPPCB_ZIP_URL}")
        logger.info("Downloading DeepPCB ZIP archive from %s ...", DEEPPCB_ZIP_URL)
        with urllib.request.urlopen(DEEPPCB_ZIP_URL, timeout=60) as resp:  # nosec B310
            archive_bytes = resp.read()
        with zipfile.ZipFile(io.BytesIO(archive_bytes)) as zf:
            tmp_extract = dest_dir.parent / "_deeppcb_tmp_extract"
            if tmp_extract.exists():
                shutil.rmtree(tmp_extract)
            zf.extractall(tmp_extract)
            extracted_root = next(tmp_extract.iterdir())
            if dest_dir.exists():
                shutil.rmtree(dest_dir)
            shutil.move(str(extracted_root), str(dest_dir))
            shutil.rmtree(tmp_extract, ignore_errors=True)

    if not (pcb_data / "test.txt").is_file():
        raise RuntimeError(f"Downloaded repository is missing expected PCBData at {pcb_data}")
    return pcb_data


def _read_defect_counts(ann_path: Path) -> dict[int, int]:
    """Count ground-truth defect annotations per class ID (1..6)."""
    counts = {c: 0 for c in DEFECT_CLASSES}
    for line in ann_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        toks = [t for t in re.split(r"[,\s]+", line.strip()) if t]
        if len(toks) >= 5:
            try:
                cls_id = int(toks[4])
            except ValueError:
                continue
            if cls_id in counts:
                counts[cls_id] += 1
    return counts


def _parse_split_file(data_root: Path, list_path: Path, split_name: str) -> list[dict[str, Any]]:
    """Parse ``trainval.txt`` or ``test.txt`` into structured board records."""
    records: list[dict[str, Any]] = []
    for line in list_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        parts = line.strip().split()
        if len(parts) < 2:
            continue
        img_rel, ann_rel = parts[0], parts[1]
        test_img = data_root / img_rel
        if not test_img.is_file():
            test_img = data_root / img_rel.replace(".jpg", "_test.jpg")
        temp_img = Path(str(test_img).replace("_test.jpg", "_temp.jpg"))
        ann_file = data_root / ann_rel
        if not test_img.is_file() or not ann_file.is_file():
            continue
        group_name = Path(img_rel).parts[0] if Path(img_rel).parts else "unknown"
        records.append(
            {
                "id": ann_file.stem,
                "group": group_name,
                "set": split_name,
                "test_img": test_img,
                "temp_img": temp_img if temp_img.is_file() else None,
                "ann_file": ann_file,
                "counts": _read_defect_counts(ann_file),
            }
        )
    return records


def build_split(data_root: Path, out_dir: Path, overwrite: bool = False) -> Path:
    """Materialize ``used_in_training/``, ``unseen_test/``, and ``split_summary.csv``.

    Parameters
    ----------
    data_root : pathlib.Path
        Path to ``DeepPCB/PCBData``.
    out_dir : pathlib.Path
        Output directory (typically ``./split_pcb``).
    overwrite : bool, optional
        If ``True``, replaces existing split folders.

    Returns
    -------
    pathlib.Path
        Resolved ``out_dir`` path.
    """
    train_recs = _parse_split_file(data_root, data_root / "trainval.txt", "used_in_training")
    test_recs = _parse_split_file(data_root, data_root / "test.txt", "unseen_test")

    for sub in ("used_in_training", "unseen_test"):
        target = out_dir / sub
        if target.exists():
            if not overwrite:
                logger.info("Split directory already exists at %s (skipping; pass --overwrite).", target)
                return out_dir
            shutil.rmtree(target)

    for recs, sub in ((train_recs, "used_in_training"), (test_recs, "unseen_test")):
        d_test = out_dir / sub / "test_images"
        d_temp = out_dir / sub / "template_images"
        d_lab = out_dir / sub / "labels"
        for d in (d_test, d_temp, d_lab):
            d.mkdir(parents=True, exist_ok=True)
        seen: set[str] = set()
        for rec in recs:
            prefix = f"{rec['group']}_" if rec["id"] in seen else ""
            seen.add(rec["id"])
            shutil.copy2(rec["test_img"], d_test / f"{prefix}{rec['test_img'].name}")
            if rec["temp_img"] is not None:
                shutil.copy2(rec["temp_img"], d_temp / f"{prefix}{rec['temp_img'].name}")
            shutil.copy2(rec["ann_file"], d_lab / f"{prefix}{rec['ann_file'].name}")

    summary_csv = out_dir / "split_summary.csv"
    with summary_csv.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(["id", "group", "set"] + [DEFECT_CLASSES[c] for c in DEFECT_CLASSES])
        for rec in sorted(train_recs + test_recs, key=lambda x: (x["set"], x["id"])):
            writer.writerow(
                [rec["id"], rec["group"], rec["set"]] + [rec["counts"][c] for c in DEFECT_CLASSES]
            )

    logger.info(
        "Split ready in %s -> trainval=%d | unseen_test=%d",
        out_dir,
        len(train_recs),
        len(test_recs),
    )
    return out_dir


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for downloading and splitting DeepPCB."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s")
    ap = argparse.ArgumentParser(
        description="Fetch the official DeepPCB dataset and optionally create split_pcb/."
    )
    ap.add_argument("--dest", type=Path, default=Path("DeepPCB"), help="Target directory for DeepPCB.")
    ap.add_argument("--method", choices=["git", "zip"], default="git", help="Download method.")
    ap.add_argument("--split-out", type=Path, default=Path("split_pcb"), help="Destination for split_pcb/.")
    ap.add_argument("--skip-split", action="store_true", help="Only download DeepPCB without copying split_pcb/.")
    ap.add_argument("--overwrite", action="store_true", help="Overwrite existing split_pcb/ directories.")
    args = ap.parse_args(argv)

    pcb_data = download_deeppcb(args.dest, method=args.method)
    if not args.skip_split:
        build_split(pcb_data, args.split_out, overwrite=args.overwrite)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
