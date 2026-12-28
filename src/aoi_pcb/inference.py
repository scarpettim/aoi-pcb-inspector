"""LiteRT/TFLite INT8 sliding-window inference, hysteresis consensus, and NMS.

This module implements the neural defect-detection stage of the AOI PCB
pipeline using the quantized ``Micro-CNN Large INT8`` model:

- Automatic interpreter loading with fallback across ``ai-edge-litert``,
  ``tflite-runtime``, and ``tensorflow.lite``.
- Sliding-window scanning over 32x32 binary patches with white-pixel activity
  filtering to skip blank or solid-copper regions.
- Hysteresis spatial consensus filtering to suppress isolated single-window
  false positives while preserving true defect sensitivity.
- Euclidean Non-Maximum Suppression (NMS) to merge overlapping detections
  belonging to the same physical defect.

Author
------
Michele Scarpetti <scarpettim@gmail.com>
"""

from __future__ import annotations

import logging
import math
import time
from pathlib import Path
from typing import Any

import numpy as np

__author__ = "Michele Scarpetti"
__email__ = "scarpettim@gmail.com"

logger = logging.getLogger(__name__)

PATCH_SIZE: int = 32
DEFAULT_MODEL_NAME: str = "pcb_micro_cnn_large_int8.tflite"
CLASS_NAMES: tuple[str, ...] = (
    "ok",
    "open",
    "short",
    "mousebite",
    "spur",
    "copper",
    "pin-hole",
)


def _repo_root() -> Path:
    """Return the repository root inferred from the installed package location."""
    return Path(__file__).resolve().parents[2]


def find_model_path(user_model: str | Path | None = None) -> Path:
    """Locate the quantized ``pcb_micro_cnn_large_int8.tflite`` model file.

    Parameters
    ----------
    user_model : str or pathlib.Path or None, optional
        Explicit path provided by the caller. When ``None``, searches standard
        repository and working-directory model paths.

    Returns
    -------
    pathlib.Path
        Resolved path to an existing ``.tflite`` model file.

    Raises
    ------
    FileNotFoundError
        If no matching ``.tflite`` model file is found.

    Examples
    --------
    >>> from aoi_pcb.inference import find_model_path
    >>> path = find_model_path()  # doctest: +SKIP
    >>> path.suffix
    '.tflite'
    """
    if user_model is not None:
        candidate = Path(user_model).expanduser()
        if candidate.is_file():
            return candidate
        raise FileNotFoundError(f"Model file not found: {candidate}")

    root = _repo_root()
    cwd = Path.cwd()
    candidates = [
        root / "hardware" / "models" / DEFAULT_MODEL_NAME,
        root / "models" / DEFAULT_MODEL_NAME,
        root / DEFAULT_MODEL_NAME,
        cwd / "hardware" / "models" / DEFAULT_MODEL_NAME,
        cwd / "models" / DEFAULT_MODEL_NAME,
        cwd / DEFAULT_MODEL_NAME,
    ]
    for path in candidates:
        if path.is_file():
            return path
    raise FileNotFoundError(
        f"Quantized model '{DEFAULT_MODEL_NAME}' not found. "
        "Pass an explicit path with --model."
    )


def load_interpreter(model_path: str | Path) -> Any:
    """Load and allocate a LiteRT / TFLite interpreter for an INT8 model.

    Tries ``ai_edge_litert.interpreter.Interpreter`` first, falling back to
    ``tflite_runtime.interpreter.Interpreter`` and ``tensorflow.lite.Interpreter``.

    Parameters
    ----------
    model_path : str or pathlib.Path
        Path to the ``.tflite`` model flatbuffer.

    Returns
    -------
    Any
        Allocated TFLite/LiteRT interpreter instance ready for ``invoke()``.

    Raises
    ------
    FileNotFoundError
        If ``model_path`` does not exist on disk.
    ImportError
        If no compatible LiteRT / TFLite runtime package is installed.
    """
    path = Path(model_path)
    if not path.is_file():
        raise FileNotFoundError(f"TFLite model not found: {path}")

    interpreter_cls: Any
    try:
        from ai_edge_litert.interpreter import Interpreter as interpreter_cls
    except ImportError:
        try:
            from tflite_runtime.interpreter import Interpreter as interpreter_cls
        except ImportError:
            import tensorflow as tf

            interpreter_cls = tf.lite.Interpreter

    interp = interpreter_cls(model_path=str(path))
    interp.allocate_tensors()
    logger.debug("Loaded TFLite/LiteRT interpreter from %s", path)
    return interp


def predict_patch_int8(
    patch_u8: np.ndarray,
    interp: Any,
    in_det: dict[str, Any],
    out_det: dict[str, Any],
) -> np.ndarray:
    """Run full-integer INT8 inference on a single ``32x32`` grayscale/binary patch.

    Quantizes the ``[0, 255]`` input patch using the interpreter's input
    ``(scale, zero_point)`` parameters, invokes the network, and dequantizes
    the INT8 Softmax output into float32 class probabilities.

    Parameters
    ----------
    patch_u8 : numpy.ndarray
        2D ``uint8`` array of shape ``(32, 32)``.
    interp : Any
        Allocated LiteRT/TFLite interpreter.
    in_det : dict
        Input tensor descriptor from ``interp.get_input_details()[0]``.
    out_det : dict
        Output tensor descriptor from ``interp.get_output_details()[0]``.

    Returns
    -------
    numpy.ndarray
        1D ``float32`` probability vector of length ``7`` corresponding to
        :data:`CLASS_NAMES`.

    Raises
    ------
    ValueError
        If ``patch_u8`` does not have shape ``(PATCH_SIZE, PATCH_SIZE)``.
    """
    arr = np.asarray(patch_u8, dtype=np.uint8)
    if arr.shape != (PATCH_SIZE, PATCH_SIZE):
        raise ValueError(
            f"Expected patch shape ({PATCH_SIZE}, {PATCH_SIZE}), got {arr.shape}."
        )
    in_s, in_z = in_det["quantization"]
    out_s, out_z = out_det["quantization"]

    x_f = (arr.astype(np.float32) / 255.0)[..., np.newaxis]
    x_q = np.round(x_f / in_s + in_z).clip(-128, 127).astype(np.int8)[np.newaxis, ...]
    interp.set_tensor(in_det["index"], x_q)
    interp.invoke()
    out_q = interp.get_tensor(out_det["index"])[0]
    probs: np.ndarray = (out_q.astype(np.float32) - out_z) * out_s
    return probs


def scan_raw(
    mask_bin: np.ndarray,
    interp: Any,
    stride: int = 4,
    min_conf: float = 0.65,
    min_ratio: float = 0.005,
    max_ratio: float = 0.995,
) -> tuple[list[dict[str, Any]], int]:
    """Scan a binary PCB mask with a sliding window and collect raw candidates.

    Windows whose normalized white-pixel fraction ``ratio = mean / 255`` falls
    outside ``(min_ratio, max_ratio)`` are skipped without invoking the model.

    Parameters
    ----------
    mask_bin : numpy.ndarray
        2D ``uint8`` binary image (``0`` = copper track, ``255`` = substrate).
    interp : Any
        Allocated LiteRT/TFLite interpreter.
    stride : int, optional
        Sliding-window step size in pixels (default ``4``).
    min_conf : float, optional
        Minimum Softmax confidence required to emit a non-``ok`` candidate
        (default ``0.65``).
    min_ratio : float, optional
        Lower white-pixel ratio exclusion threshold (default ``0.005``).
    max_ratio : float, optional
        Upper white-pixel ratio exclusion threshold (default ``0.995``).

    Returns
    -------
    tuple of (list of dict, int)
        ``(candidates, n_eval)`` where each candidate dictionary contains keys
        ``"cx"``, ``"cy"``, ``"cls"``, ``"label"``, and ``"conf"``, and
        ``n_eval`` is the number of patches evaluated by the neural network.

    Raises
    ------
    ValueError
        If ``mask_bin`` is not 2D, ``stride <= 0``, or ``min_ratio >= max_ratio``.
    """
    arr = np.asarray(mask_bin, dtype=np.uint8)
    if arr.ndim != 2:
        raise ValueError(f"Expected 2D binary mask, got shape {arr.shape}.")
    if stride <= 0:
        raise ValueError(f"stride must be positive, got {stride}.")
    if not (0.0 <= min_ratio < max_ratio <= 1.0):
        raise ValueError(
            f"Expected 0 <= min_ratio < max_ratio <= 1, got ({min_ratio}, {max_ratio})."
        )

    in_det = interp.get_input_details()[0]
    out_det = interp.get_output_details()[0]
    h, w = arr.shape

    candidates: list[dict[str, Any]] = []
    n_eval = 0

    for y in range(0, h - PATCH_SIZE + 1, stride):
        for x in range(0, w - PATCH_SIZE + 1, stride):
            patch = arr[y : y + PATCH_SIZE, x : x + PATCH_SIZE]
            ratio = float(patch.mean()) / 255.0
            if ratio <= min_ratio or ratio >= max_ratio:
                continue
            n_eval += 1
            probs = predict_patch_int8(patch, interp, in_det, out_det)
            cls_id = int(np.argmax(probs))
            conf = float(probs[cls_id])
            if cls_id != 0 and conf >= min_conf:
                candidates.append(
                    {
                        "cx": x + PATCH_SIZE // 2,
                        "cy": y + PATCH_SIZE // 2,
                        "cls": cls_id,
                        "label": CLASS_NAMES[cls_id],
                        "conf": conf,
                    }
                )

    return candidates, n_eval


def filter_spatial_consensus(
    cands: list[dict[str, Any]],
    stride: int,
    high_th: float = 0.92,
    low_th: float = 0.75,
    support_radius_factor: float = 2.2,
) -> list[dict[str, Any]]:
    """Validate raw defect candidates using hysteresis spatial consensus.

    A candidate is accepted if either:

    - Its confidence satisfies ``conf >= high_th`` (direct acceptance), or
    - Its confidence satisfies ``conf >= low_th`` and at least one distinct
      neighboring candidate of the **same** class lies within Euclidean
      distance ``support_radius_factor * stride``.

    Parameters
    ----------
    cands : list of dict
        Candidate dictionaries produced by :func:`scan_raw`.
    stride : int
        Sliding-window stride in pixels used during scanning.
    high_th : float, optional
        High confidence threshold for direct acceptance (default ``0.92``).
    low_th : float, optional
        Lower confidence threshold requiring spatial neighbor support
        (default ``0.75``).
    support_radius_factor : float, optional
        Multiplier applied to ``stride`` to compute the neighbor search radius
        (default ``2.2``).

    Returns
    -------
    list of dict
        Validated defect candidates preserving original dictionary entries.

    Examples
    --------
    >>> from aoi_pcb.inference import filter_spatial_consensus
    >>> cands = [
    ...     {"cx": 20, "cy": 20, "cls": 1, "label": "open", "conf": 0.80},
    ...     {"cx": 24, "cy": 20, "cls": 1, "label": "open", "conf": 0.68},
    ... ]
    >>> len(filter_spatial_consensus(cands, stride=4, high_th=0.92, low_th=0.75))
    1
    """
    support_r = float(stride) * support_radius_factor
    validated: list[dict[str, Any]] = []
    for i, det in enumerate(cands):
        if det["conf"] >= high_th:
            validated.append(det)
        elif det["conf"] >= low_th:
            has_neighbor = any(
                i != j
                and other["cls"] == det["cls"]
                and math.hypot(det["cx"] - other["cx"], det["cy"] - other["cy"]) <= support_r
                for j, other in enumerate(cands)
            )
            if has_neighbor:
                validated.append(det)
    return validated


def apply_nms(
    detections: list[dict[str, Any]],
    nms_dist: float = 18.0,
    conf_thresh: float | None = None,
) -> list[dict[str, Any]]:
    """Apply greedy Euclidean Non-Maximum Suppression (NMS) to detections.

    Sorts detections by descending confidence and suppresses any lower-scoring
    detection whose center lies within ``<= nms_dist`` pixels of an already
    retained detection.

    Parameters
    ----------
    detections : list of dict
        Detection dictionaries containing ``"cx"``, ``"cy"``, and ``"conf"``.
    nms_dist : float, optional
        Suppression radius in pixels (default ``18.0``).
    conf_thresh : float or None, optional
        Optional minimum confidence filter applied before sorting.

    Returns
    -------
    list of dict
        Retained detections ordered by descending confidence.

    Examples
    --------
    >>> from aoi_pcb.inference import apply_nms
    >>> dets = [
    ...     {"cx": 50, "cy": 50, "cls": 1, "conf": 0.96},
    ...     {"cx": 54, "cy": 52, "cls": 1, "conf": 0.88},
    ...     {"cx": 90, "cy": 90, "cls": 2, "conf": 0.91},
    ... ]
    >>> [d["cx"] for d in apply_nms(dets, nms_dist=18.0)]
    [50, 90]
    """
    pool = (
        [d for d in detections if d["conf"] >= conf_thresh]
        if conf_thresh is not None
        else list(detections)
    )
    pool.sort(key=lambda d: d["conf"], reverse=True)
    kept: list[dict[str, Any]] = []
    for det in pool:
        if all(math.hypot(det["cx"] - k["cx"], det["cy"] - k["cy"]) > nms_dist for k in kept):
            kept.append(det)
    return kept


def detect_defects(
    interp: Any,
    mask_bin: np.ndarray,
    stride: int = 4,
    high_th: float = 0.92,
    low_th: float = 0.75,
    nms_dist: float = 18.0,
    min_conf: float = 0.65,
    min_ratio: float = 0.005,
    max_ratio: float = 0.995,
) -> tuple[list[dict[str, Any]], int, float]:
    """Run full INT8 sliding-window defect detection with consensus and NMS.

    Combines :func:`scan_raw`, :func:`filter_spatial_consensus`, and
    :func:`apply_nms` while timing total execution duration.

    Parameters
    ----------
    interp : Any
        Allocated LiteRT/TFLite interpreter.
    mask_bin : numpy.ndarray
        2D ``uint8`` binary PCB mask (``0`` = copper, ``255`` = substrate).
    stride : int, optional
        Sliding-window stride in pixels (default ``4``).
    high_th : float, optional
        Direct acceptance confidence threshold (default ``0.92``).
    low_th : float, optional
        Hysteresis consensus confidence threshold (default ``0.75``).
    nms_dist : float, optional
        Euclidean NMS suppression radius in pixels (default ``18.0``).
    min_conf : float, optional
        Minimum raw candidate confidence (default ``0.65``).
    min_ratio : float, optional
        Lower white-pixel ratio cutoff (default ``0.005``).
    max_ratio : float, optional
        Upper white-pixel ratio cutoff (default ``0.995``).

    Returns
    -------
    tuple of (list of dict, int, float)
        ``(kept_detections, n_eval, elapsed_seconds)``.
    """
    t0 = time.perf_counter()
    cands, n_eval = scan_raw(
        mask_bin=mask_bin,
        interp=interp,
        stride=stride,
        min_conf=min_conf,
        min_ratio=min_ratio,
        max_ratio=max_ratio,
    )
    validated = filter_spatial_consensus(
        cands=cands,
        stride=stride,
        high_th=high_th,
        low_th=low_th,
    )
    kept = apply_nms(validated, nms_dist=nms_dist)
    elapsed = time.perf_counter() - t0
    logger.info(
        "Micro-CNN INT8 -> %d patches in %.1f ms | %d defects detected",
        n_eval,
        elapsed * 1000.0,
        len(kept),
    )
    return kept, n_eval, elapsed
