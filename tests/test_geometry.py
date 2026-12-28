"""Unit and property-based tests for :mod:`aoi_pcb.geometry`.

Covers:
- Global Otsu thresholding on bimodal synthetic distributions (unit + Hypothesis).
- 4-connected PCB card isolation and glare rejection.
- Rotational invariance of MABB angle estimation and grayscale auto-deskew.
- Bright-border bypass mode, guard-margin cropping, and input error handling.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from PIL import Image

from aoi_pcb.geometry import (
    _largest_card_mask,
    _min_area_angle,
    _otsu_level,
    rectify_pcb_grayscale,
)


def _make_rotated_card_frame(
    angle_deg: float,
    frame_size: tuple[int, int] = (240, 320),
    card_side: int = 120,
    bg_val: int = 20,
    card_val: int = 230,
) -> np.ndarray:
    """Create a synthetic grayscale frame containing a rotated bright PCB card."""
    h, w = frame_size
    base = np.full((h, w), bg_val, dtype=np.uint8)
    cy, cx = h // 2, w // 2
    half = card_side // 2
    base[cy - half : cy + half, cx - half : cx + half] = card_val
    # Add realistic dark copper tracks inside the card so it is not purely solid
    base[cy - half + 18 : cy - half + 23, cx - half + 12 : cx + half - 12] = 35
    base[cy + 10 : cy + 15, cx - half + 15 : cx + half - 15] = 35
    img = Image.fromarray(base, mode="L").rotate(
        angle_deg, resample=Image.Resampling.BICUBIC, center=(cx, cy), fillcolor=bg_val
    )
    return np.array(img, dtype=np.uint8)


# ------------------------------------------------------------------------------
# Otsu thresholding tests
# ------------------------------------------------------------------------------
def test_otsu_level_empty_array_returns_midpoint() -> None:
    """Empty input gracefully returns the midpoint threshold 128."""
    assert _otsu_level(np.array([], dtype=np.uint8)) == 128


def test_otsu_level_bimodal_exact_separation() -> None:
    """On a clean two-level image, Otsu returns a threshold separating the modes."""
    left = np.full((32, 32), 40, dtype=np.uint8)
    right = np.full((32, 32), 210, dtype=np.uint8)
    img = np.hstack([left, right])
    th = _otsu_level(img)
    assert 40 <= th < 210


@given(
    low=st.integers(min_value=0, max_value=110),
    gap=st.integers(min_value=20, max_value=140),
    frac_cols=st.integers(min_value=4, max_value=28),
)
@settings(max_examples=40)
def test_otsu_level_hypothesis_bimodal_property(low: int, gap: int, frac_cols: int) -> None:
    """Property test: Otsu always splits any two-mode synthetic histogram."""
    high = min(255, low + gap)
    img = np.empty((32, 32), dtype=np.uint8)
    img[:, :frac_cols] = low
    img[:, frac_cols:] = high
    th = _otsu_level(img)
    assert low <= th < high


# ------------------------------------------------------------------------------
# Connected-component card isolation tests
# ------------------------------------------------------------------------------
def test_largest_card_mask_rejects_glare_and_merges_split_card() -> None:
    """Retains main card + adjacent track-split slab while removing distant glare."""
    white = np.zeros((100, 120), dtype=bool)
    # Main card region split horizontally by a dark 3-px copper track
    white[20:50, 30:90] = True
    white[53:80, 30:90] = True
    # Small stray specular glare in far corner
    white[2:5, 2:5] = True

    card = _largest_card_mask(white)
    assert card[35, 60]
    assert card[65, 60]  # merged across the dark track
    assert not card[3, 3]  # stray glare discarded


def test_largest_card_mask_empty_input() -> None:
    """All-False mask returns an all-False array of identical shape."""
    empty = np.zeros((30, 40), dtype=bool)
    out = _largest_card_mask(empty)
    assert out.shape == (30, 40)
    assert not out.any()


# ------------------------------------------------------------------------------
# Rotational invariance & grayscale rectification tests
# ------------------------------------------------------------------------------
@pytest.mark.parametrize("applied_deg", [-24.0, -14.0, -6.0, 0.0, 7.5, 16.0, 28.0])
def test_min_area_angle_recovers_known_rotation(applied_deg: float) -> None:
    """MABB recovers the corrective angle opposite to the applied rotation."""
    frame = _make_rotated_card_frame(applied_deg)
    th = _otsu_level(frame)
    card = _largest_card_mask(frame >= th)
    est_deg, _, _ = _min_area_angle(card)
    # PIL rotate(+applied_deg) CCW requires corrective rotation (-applied_deg)
    expected_correction = -applied_deg
    assert abs(est_deg - expected_correction) <= 1.5


@given(applied_deg=st.floats(min_value=-35.0, max_value=35.0, allow_nan=False, allow_infinity=False))
@settings(max_examples=20, deadline=None)
def test_rectify_pcb_rotation_invariance_hypothesis(applied_deg: float) -> None:
    """Property test: any rotated synthetic card is deskewed within 1.75 deg."""
    frame = _make_rotated_card_frame(applied_deg)
    rect, meta = rectify_pcb_grayscale(frame, out_rect_png=None, target_px=100, guard_ratio=0.02)

    assert rect.shape == (100, 100)
    assert rect.dtype == np.uint8
    expected = 0.0 if abs(applied_deg) < 0.75 else -applied_deg
    assert abs(meta["angle"] - expected) <= 1.75
    # Verify interior retains bright substrate and dark tracks (not all background)
    assert 0.50 < float((rect > 128).mean()) < 0.99


def test_rectify_saves_png_and_handles_bright_border_bypass(tmp_path: Path) -> None:
    """Bright-border images (like DeepPCB offline samples) skip crop and resize cleanly."""
    bright = np.full((160, 160), 240, dtype=np.uint8)
    bright[60:68, 20:140] = 20
    out_png = tmp_path / "rect.png"

    rect, meta = rectify_pcb_grayscale(bright, out_rect_png=out_png, target_px=100)
    assert out_png.is_file()
    assert rect.shape == (100, 100)
    assert meta["angle"] == 0.0
    assert meta["raw_side"] == 160
    assert meta["out_side"] == 100


def test_rectify_validation_errors() -> None:
    """Invalid dimensions, bad guard_ratio, and dark frames raise expected errors."""
    with pytest.raises(ValueError, match="2D grayscale"):
        rectify_pcb_grayscale(np.zeros((10, 10, 3), dtype=np.uint8))

    with pytest.raises(ValueError, match="guard_ratio"):
        rectify_pcb_grayscale(np.zeros((64, 64), dtype=np.uint8), guard_ratio=0.5)

    # All-dark frame with tiny 5x5 bright speck (< 400 px card area)
    dark = np.full((120, 160), 10, dtype=np.uint8)
    dark[50:55, 50:55] = 240
    with pytest.raises(RuntimeError, match="PCB card not detected"):
        rectify_pcb_grayscale(dark)
