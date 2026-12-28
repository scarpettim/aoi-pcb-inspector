"""Unit, oracle, property-based, and real INT8 model tests for :mod:`aoi_pcb.inference`.

Covers:
- Greedy Euclidean Non-Maximum Suppression (unit + Hypothesis spatial invariant).
- Hysteresis spatial consensus filtering (direct high-th, neighbor-supported
  low-th, class mismatch rejection, radius cutoff).
- Oracle tests verifying white/black ratio exclusion skips uniform windows.
- End-to-end tests against the real quantized ``pcb_micro_cnn_large_int8.tflite``
  flatbuffer and consistency with ``model_data_large.h``.
"""

from __future__ import annotations

import math
import re
from pathlib import Path

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aoi_pcb.inference import (
    CLASS_NAMES,
    PATCH_SIZE,
    apply_nms,
    detect_defects,
    filter_spatial_consensus,
    find_model_path,
    load_interpreter,
    predict_patch_int8,
    scan_raw,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = REPO_ROOT / "hardware" / "models" / "pcb_micro_cnn_large_int8.tflite"
HEADER_PATH = REPO_ROOT / "hardware" / "models" / "model_data_large.h"


class _CountingFakeInterpreter:
    """Minimal mock TFLite interpreter that counts invocations and emits fixed probs."""

    def __init__(self, probs: list[float]) -> None:
        self._probs = np.asarray(probs, dtype=np.float32)
        self.calls = 0

    def get_input_details(self) -> list[dict]:
        return [{"index": 0, "quantization": (1.0 / 255.0, -128)}]

    def get_output_details(self) -> list[dict]:
        return [{"index": 1, "quantization": (1.0 / 255.0, -128)}]

    def set_tensor(self, idx: int, value: np.ndarray) -> None:
        assert idx == 0
        assert value.shape == (1, PATCH_SIZE, PATCH_SIZE, 1)
        assert value.dtype == np.int8

    def invoke(self) -> None:
        self.calls += 1

    def get_tensor(self, idx: int) -> np.ndarray:
        assert idx == 1
        q = np.round(self._probs * 255.0 - 128.0).clip(-128, 127).astype(np.int8)
        return q[np.newaxis, ...]


# ------------------------------------------------------------------------------
# Non-Maximum Suppression tests
# ------------------------------------------------------------------------------
def test_apply_nms_merges_close_keeps_distant() -> None:
    """Higher-confidence detections suppress nearby neighbors while preserving distant ones."""
    dets = [
        {"cx": 20, "cy": 20, "cls": 1, "label": "open", "conf": 0.85},
        {"cx": 25, "cy": 22, "cls": 1, "label": "open", "conf": 0.96},
        {"cx": 60, "cy": 60, "cls": 2, "label": "short", "conf": 0.91},
        {"cx": 62, "cy": 58, "cls": 4, "label": "spur", "conf": 0.72},
    ]
    kept = apply_nms(dets, nms_dist=18.0)
    assert len(kept) == 2
    assert kept[0]["cx"] == 25 and kept[0]["conf"] == pytest.approx(0.96)
    assert kept[1]["cx"] == 60 and kept[1]["conf"] == pytest.approx(0.91)


def test_apply_nms_with_confidence_threshold() -> None:
    """Optional ``conf_thresh`` pre-filters low-scoring candidates before NMS."""
    dets = [
        {"cx": 10, "cy": 10, "cls": 1, "conf": 0.95},
        {"cx": 80, "cy": 80, "cls": 2, "conf": 0.70},
    ]
    kept = apply_nms(dets, nms_dist=18.0, conf_thresh=0.80)
    assert len(kept) == 1
    assert kept[0]["cls"] == 1


@given(
    coords=st.lists(
        st.tuples(
            st.integers(0, 200),
            st.integers(0, 200),
            st.floats(min_value=0.5, max_value=1.0, allow_nan=False, allow_infinity=False),
        ),
        min_size=0,
        max_size=25,
    ),
    nms_dist=st.floats(min_value=1.0, max_value=40.0, allow_nan=False, allow_infinity=False),
)
@settings(max_examples=40)
def test_apply_nms_hypothesis_spatial_separation(
    coords: list[tuple[int, int, float]], nms_dist: float
) -> None:
    """Property test: all retained detections are strictly > nms_dist apart and sorted."""
    dets = [{"cx": x, "cy": y, "cls": 1, "conf": c} for x, y, c in coords]
    kept = apply_nms(dets, nms_dist=nms_dist)

    for i in range(len(kept) - 1):
        assert kept[i]["conf"] >= kept[i + 1]["conf"]
    for i in range(len(kept)):
        for j in range(i + 1, len(kept)):
            dist = math.hypot(kept[i]["cx"] - kept[j]["cx"], kept[i]["cy"] - kept[j]["cy"])
            assert dist > nms_dist


# ------------------------------------------------------------------------------
# Hysteresis spatial consensus tests
# ------------------------------------------------------------------------------
def test_hysteresis_spatial_consensus_rules() -> None:
    """Validates direct high-th acceptance, neighbor-supported low-th, and rejections."""
    cands = [
        # 1. Direct acceptance >= 0.92 even when isolated
        {"cx": 10, "cy": 10, "cls": 1, "label": "open", "conf": 0.94},
        # 2. Supported low-th candidate (0.80) with same-class neighbor at distance 4 <= 8.8
        {"cx": 50, "cy": 50, "cls": 3, "label": "mousebite", "conf": 0.80},
        {"cx": 54, "cy": 50, "cls": 3, "label": "mousebite", "conf": 0.68},
        # 3. Unsupported low-th candidate (neighbor has DIFFERENT class)
        {"cx": 90, "cy": 90, "cls": 2, "label": "short", "conf": 0.82},
        {"cx": 94, "cy": 90, "cls": 4, "label": "spur", "conf": 0.70},
        # 4. Unsupported low-th candidate (same-class neighbor too far: 16 > 8.8)
        {"cx": 140, "cy": 140, "cls": 5, "label": "copper", "conf": 0.84},
        {"cx": 156, "cy": 140, "cls": 5, "label": "copper", "conf": 0.71},
    ]
    validated = filter_spatial_consensus(cands, stride=4, high_th=0.92, low_th=0.75)
    centers = {(d["cx"], d["cy"]) for d in validated}
    assert centers == {(10, 10), (50, 50)}


# ------------------------------------------------------------------------------
# Oracle tests for ratio exclusion in scan_raw
# ------------------------------------------------------------------------------
@pytest.mark.parametrize("fill_value", [0, 255])
def test_scan_raw_oracle_skips_uniform_masks(fill_value: int) -> None:
    """Oracle test: solid-black or solid-white masks trigger zero model invocations."""
    mask = np.full((64, 64), fill_value, dtype=np.uint8)
    fake_interp = _CountingFakeInterpreter([0.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0])
    cands, n_eval = scan_raw(mask, fake_interp, stride=8, min_ratio=0.005, max_ratio=0.995)
    assert n_eval == 0
    assert fake_interp.calls == 0
    assert cands == []


def test_scan_raw_oracle_evaluates_mixed_window_and_respects_ratio_bounds() -> None:
    """Oracle test: a 32x32 window with 1 white pixel (ratio=1/1024=0.00098) is skipped at 0.005."""
    mask = np.zeros((32, 32), dtype=np.uint8)
    mask[0, 0] = 255  # ratio = 0.000977 < 0.005
    fake_interp = _CountingFakeInterpreter([0.0, 0.0, 0.0, 0.0, 0.0, 1.0, 0.0])

    _, n_strict = scan_raw(mask, fake_interp, stride=4, min_ratio=0.005, max_ratio=0.995)
    assert n_strict == 0

    cands_relaxed, n_relaxed = scan_raw(mask, fake_interp, stride=4, min_ratio=0.0005, max_ratio=0.9995)
    assert n_relaxed == 1
    assert len(cands_relaxed) == 1
    assert cands_relaxed[0]["label"] == "copper"


# ------------------------------------------------------------------------------
# Real INT8 quantized Micro-CNN Large tests
# ------------------------------------------------------------------------------
def test_real_tflite_model_and_c_header_consistency() -> None:
    """The packaged INT8 .tflite flatbuffer matches the C header byte length and schema."""
    found = find_model_path()
    assert found.resolve() == MODEL_PATH.resolve()
    raw_bytes = found.read_bytes()
    assert len(raw_bytes) == 70888

    header_txt = HEADER_PATH.read_text(encoding="utf-8")
    m = re.search(r"pcb_model_len\s*=\s*(\d+);", header_txt)
    assert m is not None and int(m.group(1)) == len(raw_bytes)


def test_real_int8_model_inference_on_synthetic_patches() -> None:
    """Runs real LiteRT INT8 inference on synthetic binary patches and validates outputs."""
    interp = load_interpreter(MODEL_PATH)
    in_det = interp.get_input_details()[0]
    out_det = interp.get_output_details()[0]

    assert tuple(in_det["shape"]) == (1, PATCH_SIZE, PATCH_SIZE, 1)
    assert in_det["dtype"] == np.int8
    assert tuple(out_det["shape"]) == (1, len(CLASS_NAMES))
    assert out_det["dtype"] == np.int8

    # Synthetic healthy parallel vertical tracks patch
    tracks = np.full((PATCH_SIZE, PATCH_SIZE), 255, dtype=np.uint8)
    tracks[:, 4:10] = 0
    tracks[:, 20:26] = 0

    probs1 = predict_patch_int8(tracks, interp, in_det, out_det)
    probs2 = predict_patch_int8(tracks, interp, in_det, out_det)
    assert probs1.shape == (7,)
    assert np.all(probs1 >= -0.02) and np.all(probs1 <= 1.02)
    assert float(probs1.sum()) == pytest.approx(1.0, abs=0.05)
    assert np.allclose(probs1, probs2)

    # Full sliding-window detect_defects call on a 64x64 synthetic binary board
    board = np.full((64, 64), 255, dtype=np.uint8)
    board[:, 10:16] = 0
    board[:, 30:36] = 0
    board[:, 50:56] = 0
    dets, n_eval, dt = detect_defects(interp, board, stride=8)
    assert n_eval > 0
    assert dt >= 0.0
    assert isinstance(dets, list)
