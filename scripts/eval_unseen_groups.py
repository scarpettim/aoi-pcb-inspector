#!/usr/bin/env python3
"""Evaluate ``pcb_micro_cnn_large_int8.tflite`` on all 500 DeepPCB unseen boards.

Compares sliding-window defect detection metrics across:

- All 500 boards in ``split_pcb/unseen_test/`` (plus 500 healthy templates),
- Shared families (7 circuit groups also represented in ``trainval.txt``),
- Completely novel families (4 circuit groups never seen in training, val, or HNM:
  ``group12000``, ``group12100``, ``group12300``, ``group90100``).

Uses :mod:`aoi_pcb.inference` directly so benchmark and runtime inference share
the exact same quantization, scanning, and NMS implementation.

Author
------
Michele Scarpetti <scarpettim@gmail.com>
"""

from __future__ import annotations

import argparse
import collections
import csv
import logging
import math
import re
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from aoi_pcb.inference import (
    CLASS_NAMES,
    apply_nms,
    find_model_path,
    load_interpreter,
    scan_raw,
)

__author__ = "Michele Scarpetti"
__email__ = "scarpettim@gmail.com"

logger = logging.getLogger(__name__)


def prepare_half_scale(img_path: Path) -> np.ndarray:
    """Downscale a 640x640 DeepPCB board to 320x320 using BOX filter and binarize.

    Parameters
    ----------
    img_path : pathlib.Path
        Path to a DeepPCB grayscale JPEG image.

    Returns
    -------
    numpy.ndarray
        2D ``uint8`` binary mask with values strictly in ``{0, 255}``.
    """
    img = Image.open(img_path).convert("L")
    w, h = img.size
    half = img.resize((w // 2, h // 2), Image.Resampling.BOX)
    arr = np.array(half, dtype=np.uint8)
    return np.where(arr > 127, 255, 0).astype(np.uint8)


def read_gts(ann_path: Path) -> list[tuple[float, float, int]]:
    """Read DeepPCB ground-truth defect centers scaled to half-resolution (320x320).

    Parameters
    ----------
    ann_path : pathlib.Path
        Path to a DeepPCB annotation ``.txt`` file.

    Returns
    -------
    list of (float, float, int)
        List of ``(cx_half, cy_half, class_id)`` tuples.
    """
    gts: list[tuple[float, float, int]] = []
    for line in ann_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        nums = [int(v) for v in re.split(r"[,\s]+", line.strip()) if v]
        if len(nums) >= 5 and 1 <= nums[4] <= 6:
            x1, y1, x2, y2, cls_id = nums[:5]
            gts.append(((x1 + x2) / 4.0, (y1 + y2) / 4.0, cls_id))
    return gts


def evaluate_bucket(
    records: list[dict[str, Any]],
    conf_thresh: float,
    nms_dist: float = 18.0,
    match_dist: float = 22.0,
) -> dict[str, Any]:
    """Compute Precision, Recall, F1, FP/healthy board, and per-class recall.

    Parameters
    ----------
    records : list of dict
        Pre-scanned board records with keys ``"raw_def"``, ``"raw_ok"``, and ``"gts"``.
    conf_thresh : float
        Softmax confidence threshold applied prior to NMS.
    nms_dist : float, optional
        Euclidean NMS radius in pixels (default ``18.0``).
    match_dist : float, optional
        Maximum center-to-center distance in pixels for a true-positive match
        (default ``22.0``).

    Returns
    -------
    dict
        Aggregated evaluation metrics dictionary.
    """
    tp = fp = fn = ok_fp = ok_n = 0
    cls_tp: collections.Counter[int] = collections.Counter()
    cls_tot: collections.Counter[int] = collections.Counter()

    for rec in records:
        dets = apply_nms(rec["raw_def"], nms_dist=nms_dist, conf_thresh=conf_thresh)
        gts = rec["gts"]
        matched: set[int] = set()
        for _, _, gc in gts:
            cls_tot[gc] += 1
        for det in dets:
            hit = None
            for idx_g, (gx, gy, gc) in enumerate(gts):
                if (
                    idx_g not in matched
                    and det["cls"] == gc
                    and math.hypot(det["cx"] - gx, det["cy"] - gy) <= match_dist
                ):
                    hit = idx_g
                    break
            if hit is not None:
                matched.add(hit)
                tp += 1
                cls_tp[det["cls"]] += 1
            else:
                fp += 1
        fn += len(gts) - len(matched)
        if rec["raw_ok"] is not None:
            ok_fp += len(apply_nms(rec["raw_ok"], nms_dist=nms_dist, conf_thresh=conf_thresh))
            ok_n += 1

    prec = tp / (tp + fp + 1e-9)
    rec_val = tp / (tp + fn + 1e-9)
    f1 = 2.0 * prec * rec_val / (prec + rec_val + 1e-9)
    return {
        "n_img": len(records),
        "prec": prec,
        "rec": rec_val,
        "f1": f1,
        "fp_healthy": ok_fp / max(1, ok_n),
        "cls_tp": cls_tp,
        "cls_tot": cls_tot,
    }


def _resolve_board_paths(unseen_dir: Path, img_id: str, grp: str) -> tuple[Path, Path, Path]:
    """Resolve test image, template image, and annotation paths for a DeepPCB board."""
    test_p = unseen_dir / "test_images" / f"{img_id}_test.jpg"
    temp_p = unseen_dir / "template_images" / f"{img_id}_temp.jpg"
    ann_p = unseen_dir / "labels" / f"{img_id}.txt"
    if not test_p.is_file():
        test_p = unseen_dir / "test_images" / f"{grp}_{img_id}_test.jpg"
        temp_p = unseen_dir / "template_images" / f"{grp}_{img_id}_temp.jpg"
        ann_p = unseen_dir / "labels" / f"{grp}_{img_id}.txt"
    return test_p, temp_p, ann_p


def _scan_unseen_boards(
    test_rows: list[dict[str, str]],
    unseen_dir: Path,
    train_per_group: collections.Counter[str],
    interp: Any,
    stride: int,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Scan all unseen test boards and split records into shared vs novel families."""
    t0 = time.perf_counter()
    shared_recs: list[dict[str, Any]] = []
    novel_recs: list[dict[str, Any]] = []

    for idx, row in enumerate(test_rows, start=1):
        img_id, grp = row["id"], row["group"]
        test_p, temp_p, ann_p = _resolve_board_paths(unseen_dir, img_id, grp)
        if not test_p.is_file() or not ann_p.is_file():
            continue

        raw_def, _ = scan_raw(
            prepare_half_scale(test_p),
            interp,
            stride=stride,
            min_conf=0.70,
            min_ratio=0.002,
            max_ratio=0.998,
        )
        raw_ok = (
            scan_raw(
                prepare_half_scale(temp_p),
                interp,
                stride=stride,
                min_conf=0.70,
                min_ratio=0.002,
                max_ratio=0.998,
            )[0]
            if temp_p.is_file()
            else None
        )
        rec = {
            "id": img_id,
            "group": grp,
            "raw_def": raw_def,
            "raw_ok": raw_ok,
            "gts": read_gts(ann_p),
        }
        (novel_recs if train_per_group[grp] == 0 else shared_recs).append(rec)

        if idx % 50 == 0 or idx == len(test_rows):
            logger.info("Progress: %d/%d boards (%.1fs)", idx, len(test_rows), time.perf_counter() - t0)

    return shared_recs, novel_recs


def _format_class_recall(metrics: dict[str, Any] | None, cls_id: int) -> str:
    """Format ``tp/tot (pct%)`` recall string for a single defect class."""
    if metrics is None:
        return "-"
    tp = metrics["cls_tp"][cls_id]
    tot = metrics["cls_tot"][cls_id]
    return f"{tp:3d}/{tot:3d} ({100.0 * tp / max(1, tot):5.1f}%)"


def _log_benchmark_tables(
    shared_recs: list[dict[str, Any]], novel_recs: list[dict[str, Any]]
) -> None:
    """Log overall and per-class benchmark metrics at thresholds 0.80 and 0.90."""
    all_recs = shared_recs + novel_recs
    buckets = (
        ("All (unseen_test)", all_recs),
        ("Shared families (7)", shared_recs),
        ("Novel families (4)", novel_recs),
    )
    for th in (0.80, 0.90):
        logger.info("=== SLIDING WINDOW RESULTS (threshold=%.2f, ratio 0.002/0.998) ===", th)
        logger.info("%-26s | %4s | %6s | %6s | %6s | %7s", "Subset", "Img", "Prec", "Recall", "F1", "FP/ok")
        for label, recs in buckets:
            if not recs:
                continue
            m = evaluate_bucket(recs, th)
            logger.info(
                "%-26s | %4d | %5.1f%% | %5.1f%% | %5.1f%% | %7.2f",
                label,
                m["n_img"],
                m["prec"] * 100.0,
                m["rec"] * 100.0,
                m["f1"] * 100.0,
                m["fp_healthy"],
            )

    m_sh = evaluate_bucket(shared_recs, 0.90) if shared_recs else None
    m_nv = evaluate_bucket(novel_recs, 0.90) if novel_recs else None
    logger.info("=== PER-CLASS RECALL AT THRESHOLD 0.90 (Shared vs Novel) ===")
    for c in range(1, 7):
        logger.info(
            "%-12s | %18s | %18s",
            CLASS_NAMES[c],
            _format_class_recall(m_sh, c),
            _format_class_recall(m_nv, c),
        )


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point for the DeepPCB unseen-groups sliding-window benchmark."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s")
    ap = argparse.ArgumentParser(
        description="Benchmark Micro-CNN Large INT8 on all 500 DeepPCB unseen_test boards."
    )
    ap.add_argument("--split-dir", type=Path, default=Path("split_pcb"))
    ap.add_argument("--model", type=Path, default=None)
    ap.add_argument("--stride", type=int, default=8)
    ap.add_argument("--limit", type=int, default=0, help="0 = evaluate all 500 test boards.")
    args = ap.parse_args(argv)

    summary_path = args.split_dir / "split_summary.csv"
    if not summary_path.is_file():
        raise FileNotFoundError(f"Missing {summary_path}. Run scripts/fetch_deeppcb.py first.")

    with summary_path.open(encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    train_per_group = collections.Counter(r["group"] for r in rows if r["set"] == "used_in_training")
    test_rows = [r for r in rows if r["set"] == "unseen_test"]
    if args.limit > 0:
        test_rows = test_rows[: args.limit]

    model_path = find_model_path(args.model)
    interp = load_interpreter(model_path)
    logger.info(
        "Model: %s | Test boards: %d | stride=%d | ratio filter: 0.002/0.998",
        model_path.name,
        len(test_rows),
        args.stride,
    )

    shared_recs, novel_recs = _scan_unseen_boards(
        test_rows, args.split_dir / "unseen_test", train_per_group, interp, args.stride
    )
    _log_benchmark_tables(shared_recs, novel_recs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
