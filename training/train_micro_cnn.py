#!/usr/bin/env python3
"""Reproducible two-stage training, Hard Negative Mining, and INT8 PTQ script.

Trains the ``Small``, ``Medium``, or ``Large`` Micro-CNN architecture on the
official DeepPCB ``trainval.txt`` / ``test.txt`` image-level split, performs
Stage 2 Hard Negative Mining exclusively on training-set healthy templates
(zero test leakage), applies Post-Training Full-Integer Quantization (INT8),
and exports both ``.tflite`` and a TFLite Micro C header (``model_data_*.h``).

Requires the optional ``training`` extra (``tensorflow``, ``opencv-python``,
``scikit-learn``) and a local copy of ``DeepPCB/PCBData`` obtained via
``scripts/fetch_deeppcb.py``.

Author
------
Michele Scarpetti <scarpettim@gmail.com>
"""

from __future__ import annotations

import argparse
import logging
import re
from pathlib import Path
from typing import Any

import numpy as np

__author__ = "Michele Scarpetti"
__email__ = "scarpettim@gmail.com"

logger = logging.getLogger(__name__)

CLASS_NAMES: tuple[str, ...] = (
    "ok",
    "open",
    "short",
    "mousebite",
    "spur",
    "copper",
    "pin-hole",
)
CROP_SIZE: int = 64
PATCH_SIZE: int = 32
DEFAULT_SEED: int = 42


def load_split_list(data_root: Path, txt_path: Path) -> list[tuple[Path, Path | None, Path]]:
    """Parse a DeepPCB split list (``trainval.txt`` or ``test.txt``)."""
    items: list[tuple[Path, Path | None, Path]] = []
    for line in txt_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        parts = line.strip().split()
        if len(parts) < 2:
            continue
        img_rel, ann_rel = parts[0], parts[1]
        test_path = data_root / img_rel
        if not test_path.exists():
            test_path = data_root / img_rel.replace(".jpg", "_test.jpg")
        temp_path = Path(str(test_path).replace("_test.jpg", "_temp.jpg"))
        ann_path = data_root / ann_rel
        if test_path.exists() and ann_path.exists():
            items.append((test_path, temp_path if temp_path.exists() else None, ann_path))
    return items


def extract_patch(
    img: np.ndarray,
    cx: int,
    cy: int,
    angle_deg: float = 0.0,
    bin_thresh: int = 127,
) -> np.ndarray:
    """Extract an artifact-free rotated 64x64 crop resized to 32x32 binary."""
    import cv2

    big = int(CROP_SIZE * 1.5)
    half_b = big // 2
    pad = half_b + 2
    img_pad = cv2.copyMakeBorder(img, pad, pad, pad, pad, cv2.BORDER_REPLICATE)
    pcx, pcy = int(cx) + pad, int(cy) + pad
    roi = img_pad[pcy - half_b : pcy + half_b, pcx - half_b : pcx + half_b]

    if abs(angle_deg) > 1e-3:
        rot_m = cv2.getRotationMatrix2D((half_b, half_b), angle_deg, 1.0)
        roi = cv2.warpAffine(
            roi, rot_m, (big, big), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE
        )

    start = (big - CROP_SIZE) // 2
    crop = roi[start : start + CROP_SIZE, start : start + CROP_SIZE]
    patch = cv2.resize(crop, (PATCH_SIZE, PATCH_SIZE), interpolation=cv2.INTER_AREA)
    _, patch = cv2.threshold(patch, int(bin_thresh), 255, cv2.THRESH_BINARY)
    return patch


def _parse_defect_boxes(ann_path: Path) -> list[tuple[int, int, int, int, int]]:
    """Read ground-truth defect bounding boxes ``(x1, y1, x2, y2, cls_id)``."""
    boxes: list[tuple[int, int, int, int, int]] = []
    for line in ann_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        nums = [int(v) for v in re.split(r"[,\s]+", line.strip()) if v]
        if len(nums) >= 5 and 1 <= nums[4] <= 6:
            boxes.append((nums[0], nums[1], nums[2], nums[3], nums[4]))
    return boxes


def _sample_aug_params(is_train: bool, rng: np.random.Generator) -> tuple[float, int]:
    """Sample rotation angle and binarization threshold for patch extraction."""
    angle = float(rng.uniform(0, 360)) if is_train else 0.0
    thresh = int(rng.integers(95, 160)) if is_train else 127
    return angle, thresh


def _sample_defect_patches(
    img: np.ndarray,
    boxes: list[tuple[int, int, int, int, int]],
    is_train: bool,
    defect_repeats: int,
    rng: np.random.Generator,
) -> tuple[list[np.ndarray], list[int]]:
    """Extract jittered defect patches from all annotated boxes on one board."""
    xs: list[np.ndarray] = []
    ys: list[int] = []
    reps = defect_repeats if is_train else 1
    max_jit = 12 if is_train else 8
    for x1, y1, x2, y2, cls_id in boxes:
        cx0, cy0 = (x1 + x2) // 2, (y1 + y2) // 2
        for _ in range(reps):
            cx = cx0 + int(rng.integers(-max_jit, max_jit + 1))
            cy = cy0 + int(rng.integers(-max_jit, max_jit + 1))
            angle, thresh = _sample_aug_params(is_train, rng)
            xs.append(extract_patch(img, cx, cy, angle_deg=angle, bin_thresh=thresh))
            ys.append(cls_id)
    return xs, ys


def _overlaps_any_box(
    cx: int,
    cy: int,
    boxes: list[tuple[int, int, int, int, int]],
    margin: int = 12,
) -> bool:
    """Return ``True`` if the 64x64 crop centered at ``(cx, cy)`` touches any defect."""
    x1, y1 = cx - CROP_SIZE // 2, cy - CROP_SIZE // 2
    x2, y2 = x1 + CROP_SIZE, y1 + CROP_SIZE
    return any(
        not (x2 < bx1 - margin or x1 > bx2 + margin or y2 < by1 - margin or y1 > by2 + margin)
        for bx1, by1, bx2, by2, _ in boxes
    )


def _sample_ok_patches(
    img: np.ndarray,
    boxes: list[tuple[int, int, int, int, int]],
    is_train: bool,
    ok_per_image: int,
    rng: np.random.Generator,
) -> list[np.ndarray]:
    """Sample up to ``ok_per_image`` defect-free patches with track content."""
    h, w = img.shape
    patches: list[np.ndarray] = []
    tries = 0
    while len(patches) < ok_per_image and tries < 120:
        tries += 1
        cx = int(rng.integers(CROP_SIZE // 2, w - CROP_SIZE // 2))
        cy = int(rng.integers(CROP_SIZE // 2, h - CROP_SIZE // 2))
        if _overlaps_any_box(cx, cy, boxes):
            continue
        angle, thresh = _sample_aug_params(is_train, rng)
        patch = extract_patch(img, cx, cy, angle_deg=angle, bin_thresh=thresh)
        if 0.03 < float(patch.mean()) / 255.0 < 0.97:
            patches.append(patch)
    return patches


def build_patch_dataset(
    items: list[tuple[Path, Path | None, Path]],
    is_train: bool = True,
    ok_per_image: int = 12,
    defect_repeats: int = 1,
    local_rng: np.random.Generator | None = None,
) -> tuple[np.ndarray, np.ndarray]:
    """Build normalized ``(N, 32, 32, 1)`` float32 patches and integer labels."""
    import cv2

    rng = local_rng if local_rng is not None else np.random.default_rng(DEFAULT_SEED)
    xs: list[np.ndarray] = []
    ys: list[int] = []

    for test_path, _, ann_path in items:
        img = cv2.imread(str(test_path), cv2.IMREAD_GRAYSCALE)
        if img is None:
            continue
        boxes = _parse_defect_boxes(ann_path)
        def_x, def_y = _sample_defect_patches(img, boxes, is_train, defect_repeats, rng)
        ok_x = _sample_ok_patches(img, boxes, is_train, ok_per_image, rng)
        xs.extend(def_x)
        ys.extend(def_y)
        xs.extend(ok_x)
        ys.extend([0] * len(ok_x))

    x_arr = (np.array(xs, dtype=np.float32) / 255.0)[..., np.newaxis]
    y_arr = np.array(ys, dtype=np.int32)
    return x_arr, y_arr


def build_model(arch: str) -> Any:
    """Build the Keras ``Small``, ``Medium``, or ``Large`` Micro-CNN model."""
    import tensorflow as tf

    layers_list: list[Any] = [tf.keras.layers.Input(shape=(PATCH_SIZE, PATCH_SIZE, 1))]
    if arch == "small":
        layers_list += [
            tf.keras.layers.Conv2D(8, (3, 3), padding="same", activation="relu"),
            tf.keras.layers.MaxPooling2D((2, 2)),
            tf.keras.layers.Conv2D(16, (3, 3), padding="same", activation="relu"),
            tf.keras.layers.MaxPooling2D((2, 2)),
            tf.keras.layers.Conv2D(32, (3, 3), padding="same", activation="relu"),
            tf.keras.layers.MaxPooling2D((2, 2)),
            tf.keras.layers.GlobalAveragePooling2D(),
            tf.keras.layers.Dropout(0.15),
        ]
    elif arch == "medium":
        layers_list += [
            tf.keras.layers.Conv2D(16, (3, 3), padding="same", activation="relu"),
            tf.keras.layers.MaxPooling2D((2, 2)),
            tf.keras.layers.Conv2D(32, (3, 3), padding="same", activation="relu"),
            tf.keras.layers.MaxPooling2D((2, 2)),
            tf.keras.layers.Conv2D(48, (3, 3), padding="same", activation="relu"),
            tf.keras.layers.MaxPooling2D((2, 2)),
            tf.keras.layers.GlobalAveragePooling2D(),
            tf.keras.layers.Dropout(0.20),
        ]
    elif arch == "large":
        layers_list += [
            tf.keras.layers.Conv2D(16, (3, 3), padding="same", activation="relu"),
            tf.keras.layers.MaxPooling2D((2, 2)),
            tf.keras.layers.Conv2D(32, (3, 3), padding="same", activation="relu"),
            tf.keras.layers.MaxPooling2D((2, 2)),
            tf.keras.layers.Conv2D(64, (3, 3), padding="same", activation="relu"),
            tf.keras.layers.Conv2D(64, (3, 3), padding="same", activation="relu"),
            tf.keras.layers.MaxPooling2D((2, 2)),
            tf.keras.layers.GlobalAveragePooling2D(),
            tf.keras.layers.Dropout(0.25),
        ]
    else:
        raise ValueError(f"Unsupported architecture '{arch}'; choose small, medium, or large.")

    layers_list.append(tf.keras.layers.Dense(len(CLASS_NAMES), activation="softmax"))
    return tf.keras.Sequential(layers_list, name=f"pcb_micro_cnn_{arch}")


def export_c_header(tflite_bytes: bytes, header_path: Path) -> None:
    """Serialize quantized ``.tflite`` bytes into a TFLite Micro C header."""
    lines = [
        "#pragma once",
        f"const unsigned int pcb_model_len = {len(tflite_bytes)};",
        "alignas(8) const unsigned char pcb_model_data[] = {",
    ]
    for offset in range(0, len(tflite_bytes), 16):
        chunk = tflite_bytes[offset : offset + 16]
        row = ", ".join(f"0x{b:02x}" for b in chunk)
        suffix = "," if offset + 16 < len(tflite_bytes) else ""
        lines.append(f"  {row}{suffix}")
    lines.append("};")
    header_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def train_and_export(data_root: Path, arch: str, out_dir: Path, seed: int = DEFAULT_SEED) -> None:
    """Run full 2-stage training with Hard Negative Mining and INT8 export."""
    import cv2
    import tensorflow as tf
    from sklearn.metrics import classification_report

    np.random.seed(seed)
    tf.random.set_seed(seed)
    rng = np.random.default_rng(seed)

    all_trainval = load_split_list(data_root, data_root / "trainval.txt")
    test_items = load_split_list(data_root, data_root / "test.txt")
    perm = rng.permutation(len(all_trainval))
    val_items = [all_trainval[i] for i in perm[:150]]
    train_items = [all_trainval[i] for i in perm[150:]]
    logger.info("Split -> train=%d | val=%d | test=%d", len(train_items), len(val_items), len(test_items))

    x_train, y_train = build_patch_dataset(train_items, True, 12, 2, np.random.default_rng(101))
    x_val, y_val = build_patch_dataset(val_items, False, 12, 1, np.random.default_rng(202))
    x_test, y_test = build_patch_dataset(test_items, False, 12, 1, np.random.default_rng(303))

    def augment_tf(x: Any, y: Any) -> tuple[Any, Any]:
        k = tf.random.uniform([], 0, 4, dtype=tf.int32)
        x = tf.image.rot90(x, k)
        x = tf.image.random_flip_left_right(x)
        x = tf.image.random_flip_up_down(x)
        return x, y

    def make_ds(x_data: np.ndarray, y_data: np.ndarray) -> Any:
        return (
            tf.data.Dataset.from_tensor_slices((x_data, y_data))
            .shuffle(len(x_data), seed=seed)
            .map(augment_tf, num_parallel_calls=tf.data.AUTOTUNE)
            .batch(64)
            .prefetch(tf.data.AUTOTUNE)
        )

    lr_map = {"small": 1.5e-3, "medium": 1.2e-3, "large": 1.0e-3}
    model = build_model(arch)
    model.compile(
        optimizer=tf.keras.optimizers.Adam(lr_map[arch]),
        loss="sparse_categorical_crossentropy",
        metrics=["accuracy"],
    )

    logger.info("Stage 1 training (%s, params=%d)...", arch, model.count_params())
    model.fit(
        make_ds(x_train, y_train),
        validation_data=(x_val, y_val),
        epochs=60,
        shuffle=False,
        callbacks=[
            tf.keras.callbacks.EarlyStopping(monitor="val_loss", patience=8, restore_best_weights=True),
            tf.keras.callbacks.ReduceLROnPlateau(monitor="val_loss", factor=0.5, patience=4, min_lr=1e-4),
        ],
    )

    # Stage 2: Hard Negative Mining strictly on training healthy templates
    logger.info("Stage 2 Hard Negative Mining on first 250 training templates...")
    hard_negs: list[np.ndarray] = []
    for _, temp_path, _ in train_items[:250]:
        if temp_path is None:
            continue
        img = cv2.imread(str(temp_path), cv2.IMREAD_GRAYSCALE)
        if img is None:
            continue
        h, w = img.shape
        half = cv2.resize(img, (w // 2, h // 2), interpolation=cv2.INTER_AREA)
        _, half = cv2.threshold(half, 127, 255, cv2.THRESH_BINARY)
        cand_patches: list[np.ndarray] = []
        for y in range(0, half.shape[0] - PATCH_SIZE + 1, 16):
            for x in range(0, half.shape[1] - PATCH_SIZE + 1, 16):
                p = half[y : y + PATCH_SIZE, x : x + PATCH_SIZE]
                r = float(p.mean()) / 255.0
                if 0.03 < r < 0.97:
                    cand_patches.append(p)
        if not cand_patches:
            continue
        batch = (np.array(cand_patches, dtype=np.float32) / 255.0)[..., np.newaxis]
        probs = model.predict(batch, batch_size=256, verbose=0)
        preds = np.argmax(probs, axis=1)
        confs = np.max(probs, axis=1)
        for idx in np.where((preds != 0) & (confs >= 0.45))[0]:
            hard_negs.append(batch[idx])

    if hard_negs:
        x_hnm = np.concatenate([x_train, np.array(hard_negs, dtype=np.float32)], axis=0)
        y_hnm = np.concatenate([y_train, np.zeros(len(hard_negs), dtype=np.int32)], axis=0)
        logger.info("Collected %d hard negatives -> fine-tuning on %d patches", len(hard_negs), len(x_hnm))
        model.compile(
            optimizer=tf.keras.optimizers.Adam(5e-4),
            loss="sparse_categorical_crossentropy",
            metrics=["accuracy"],
        )
        model.fit(
            make_ds(x_hnm, y_hnm),
            validation_data=(x_val, y_val),
            epochs=25,
            shuffle=False,
            callbacks=[
                tf.keras.callbacks.EarlyStopping(monitor="val_loss", patience=6, restore_best_weights=True),
                tf.keras.callbacks.ReduceLROnPlateau(monitor="val_loss", factor=0.5, patience=3, min_lr=5e-5),
            ],
        )
    else:
        x_hnm = x_train

    y_pred = np.argmax(model.predict(x_test, batch_size=256, verbose=0), axis=1)
    logger.info("\n%s", classification_report(y_test, y_pred, target_names=CLASS_NAMES, digits=3))

    rep_idx = rng.choice(len(x_hnm), size=min(500, len(x_hnm)), replace=False)

    def representative_dataset():
        for idx in rep_idx:
            yield [x_hnm[idx : idx + 1]]

    converter = tf.lite.TFLiteConverter.from_keras_model(model)
    converter.optimizations = [tf.lite.Optimize.DEFAULT]
    converter.representative_dataset = representative_dataset
    converter.target_spec.supported_ops = [tf.lite.OpsSet.TFLITE_BUILTINS_INT8]
    converter.inference_input_type = tf.int8
    converter.inference_output_type = tf.int8
    tflite_bytes = converter.convert()

    out_dir.mkdir(parents=True, exist_ok=True)
    tflite_path = out_dir / f"pcb_micro_cnn_{arch}_int8.tflite"
    header_path = out_dir / f"model_data_{arch}.h"
    tflite_path.write_bytes(tflite_bytes)
    export_c_header(tflite_bytes, header_path)
    logger.info("Saved %s (%d bytes) and %s", tflite_path, len(tflite_bytes), header_path)


def main() -> int:
    """CLI entry point for standalone Micro-CNN training."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s | %(levelname)-7s | %(message)s")
    ap = argparse.ArgumentParser(description="Train and quantize the AOI PCB Micro-CNN (INT8)")
    ap.add_argument("--data-root", type=Path, required=True, help="Path to DeepPCB/PCBData")
    ap.add_argument("--arch", choices=["small", "medium", "large"], default="large")
    ap.add_argument("--out-dir", type=Path, default=Path("hardware/models"))
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    args = ap.parse_args()
    train_and_export(args.data_root, args.arch, args.out_dir, args.seed)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
