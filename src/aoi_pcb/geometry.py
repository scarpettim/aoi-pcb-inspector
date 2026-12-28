"""Grayscale Otsu thresholding and Minimum-Area Bounding Box auto-deskew.

This module implements the deterministic geometric rectification stage of the
AOI PCB inspection pipeline:

1. Global Otsu thresholding on the raw grayscale acquisition to separate the
   light PCB card from the matte black sled background.
2. 4-connected component isolation to reject isolated specular reflections
   while merging card regions split by dark copper tracks.
3. Minimum-Area Bounding Box (MABB) orientation estimation on contour pixels
   over ``[-45, +45)`` degrees with coarse ``1.0 deg`` and fine ``0.25 deg``
   search.
4. High-resolution bicubic grayscale rotation, guard-margin cropping, and
   box-filtered rescaling to a normalized square canvas.

Author
------
Michele Scarpetti <scarpettim@gmail.com>
"""

from __future__ import annotations

import logging
import math
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

__author__ = "Michele Scarpetti"
__email__ = "scarpettim@gmail.com"

logger = logging.getLogger(__name__)


def _otsu_level(gray: np.ndarray) -> int:
    """Compute the global Otsu binarization threshold for an 8-bit grayscale image.

    Maximizes the between-class variance over the 256-bin intensity histogram
    according to Otsu's method (1979).

    Parameters
    ----------
    gray : numpy.ndarray
        Input 2D (or N-D) ``uint8`` grayscale array with values in ``[0, 255]``.

    Returns
    -------
    int
        Optimal threshold level in ``[0, 255]`` maximizing between-class
        variance. Returns ``128`` if the input array is empty.

    Examples
    --------
    >>> import numpy as np
    >>> from aoi_pcb.geometry import _otsu_level
    >>> img = np.hstack([np.full((16, 16), 30, dtype=np.uint8),
    ...                  np.full((16, 16), 220, dtype=np.uint8)])
    >>> 30 <= _otsu_level(img) < 220
    True
    """
    arr = np.asarray(gray, dtype=np.uint8)
    hist = np.bincount(arr.ravel(), minlength=256).astype(np.float64)
    total = float(hist.sum())
    if total == 0.0:
        return 128

    bins = np.arange(256, dtype=np.float64)
    w0 = np.cumsum(hist)
    w1 = total - w0
    s_tot = float((hist * bins).sum())
    s0 = np.cumsum(hist * bins)

    valid = (w0 > 0.0) & (w1 > 0.0)
    var = np.zeros(256, dtype=np.float64)
    var[valid] = (
        w0[valid]
        * w1[valid]
        * (s0[valid] / w0[valid] - (s_tot - s0[valid]) / w1[valid]) ** 2
    )
    return int(np.argmax(var))


def _flood_fill_component(
    mask_bool: np.ndarray,
    visited: np.ndarray,
    y0: int,
    x0: int,
) -> tuple[int, tuple[int, int, int, int], list[tuple[int, int]]]:
    """Extract a single 4-connected foreground component and its bounding box."""
    h, w = mask_bool.shape
    stack = [(y0, x0)]
    visited[y0, x0] = True
    pxs: list[tuple[int, int]] = []
    min_x = max_x = x0
    min_y = max_y = y0

    while stack:
        cy, cx = stack.pop()
        pxs.append((cy, cx))
        min_x = min(min_x, cx)
        max_x = max(max_x, cx)
        min_y = min(min_y, cy)
        max_y = max(max_y, cy)
        for ny, nx in ((cy - 1, cx), (cy + 1, cx), (cy, cx - 1), (cy, cx + 1)):
            if 0 <= ny < h and 0 <= nx < w and mask_bool[ny, nx] and not visited[ny, nx]:
                visited[ny, nx] = True
                stack.append((ny, nx))

    return len(pxs), (min_x, min_y, max_x, max_y), pxs


def _boxes_near(
    box: tuple[int, int, int, int],
    ref_box: tuple[int, int, int, int],
    pad: int,
) -> bool:
    """Return ``True`` if ``box`` overlaps ``ref_box`` expanded by ``pad`` pixels."""
    bx0, by0, bx1, by1 = box
    lx0, ly0, lx1, ly1 = ref_box
    return bx1 >= lx0 - pad and bx0 <= lx1 + pad and by1 >= ly0 - pad and by0 <= ly1 + pad


def _largest_card_mask(white: np.ndarray) -> np.ndarray:
    """Isolate the main bright PCB card mask while discarding background glare.

    Performs iterative 4-connected component labeling on the binary foreground
    mask, retains the largest connected component, and merges secondary bright
    fragments that lie within a local bounding-box margin (e.g., card sub-areas
    separated by a dark copper trace crossing the sample).

    Parameters
    ----------
    white : numpy.ndarray
        Boolean 2D array of shape ``(H, W)`` where ``True`` denotes bright
        foreground pixels.

    Returns
    -------
    numpy.ndarray
        Boolean 2D mask of shape ``(H, W)`` containing only the primary PCB
        card region.

    Examples
    --------
    >>> import numpy as np
    >>> from aoi_pcb.geometry import _largest_card_mask
    >>> mask = np.zeros((40, 40), dtype=bool)
    >>> mask[10:30, 10:30] = True
    >>> mask[0:2, 0:2] = True  # stray glare
    >>> clean = _largest_card_mask(mask)
    >>> bool(clean[1, 1]), bool(clean[20, 20])
    (False, True)
    """
    mask_bool = np.asarray(white, dtype=bool)
    h, w = mask_bool.shape
    visited = np.zeros((h, w), dtype=bool)
    comps: list[tuple[int, tuple[int, int, int, int], list[tuple[int, int]]]] = []

    ys, xs = np.where(mask_bool)
    for y0, x0 in zip(ys.tolist(), xs.tolist(), strict=True):
        if not visited[y0, x0]:
            comps.append(_flood_fill_component(mask_bool, visited, y0, x0))

    if not comps:
        return np.zeros((h, w), dtype=bool)

    comps.sort(key=lambda c: c[0], reverse=True)
    _, main_box, main_px = comps[0]
    card = np.zeros((h, w), dtype=bool)
    for py, px in main_px:
        card[py, px] = True

    pad = max(8, w // 20)
    min_sub = max(25, (w * h) // 1500)
    for area, box, pxs in comps[1:]:
        if area >= min_sub and _boxes_near(box, main_box, pad):
            for py, px in pxs:
                card[py, px] = True
    return card


def _min_area_angle(card_mask: np.ndarray) -> tuple[float, float, float]:
    """Estimate the deskew angle in ``[-45, +45)`` degrees via MABB search.

    Extracts the 4-connected boundary pixels of ``card_mask`` and searches for
    the rotation angle that minimizes the axis-aligned bounding-box area:
    first on a 1.0 degree coarse grid over ``[-45, +45)``, then refined on a
    0.25 degree local grid around the coarse optimum.

    Parameters
    ----------
    card_mask : numpy.ndarray
        Boolean 2D array of shape ``(H, W)`` representing the isolated PCB card.

    Returns
    -------
    tuple of (float, float, float)
        ``(best_deg, cx, cy)`` where ``best_deg`` is the counter-clockwise
        corrective rotation angle in degrees (compatible with
        :meth:`PIL.Image.Image.rotate`), and ``(cx, cy)`` is the contour
        centroid in pixel coordinates.

    Examples
    --------
    >>> import numpy as np
    >>> from aoi_pcb.geometry import _min_area_angle
    >>> mask = np.zeros((100, 100), dtype=bool)
    >>> mask[25:75, 25:75] = True
    >>> angle, cx, cy = _min_area_angle(mask)
    >>> abs(angle) < 1.0
    True
    """
    mask_bool = np.asarray(card_mask, dtype=bool)
    pad = np.pad(mask_bool, 1, mode="constant", constant_values=False)
    edge = mask_bool & ~(pad[:-2, 1:-1] & pad[2:, 1:-1] & pad[1:-1, :-2] & pad[1:-1, 2:])
    ys, xs = np.where(edge)
    if len(xs) < 20:
        return 0.0, mask_bool.shape[1] / 2.0, mask_bool.shape[0] / 2.0

    cx, cy = float(xs.mean()), float(ys.mean())
    dx = xs.astype(np.float32) - cx
    dy = ys.astype(np.float32) - cy

    def area_at(deg: float) -> float:
        rad = math.radians(deg)
        c, s = math.cos(rad), math.sin(rad)
        rx = dx * c + dy * s
        ry = -dx * s + dy * c
        return float((rx.max() - rx.min()) * (ry.max() - ry.min()))

    best_deg = min((float(d) for d in range(-45, 45)), key=area_at)
    best_deg = min((best_deg + k * 0.25 for k in range(-4, 5)), key=area_at)
    return best_deg, cx, cy


def _rotate_grayscale_and_mask(
    arr: np.ndarray,
    card: np.ndarray,
    angle_deg: float,
    cx: float,
    cy: float,
) -> tuple[Image.Image, np.ndarray]:
    """Rotate the grayscale frame (bicubic) and card mask (nearest) when needed."""
    if angle_deg == 0.0:
        return Image.fromarray(arr, mode="L"), card
    bg_fill = int(np.median(np.concatenate([arr[0, :], arr[-1, :], arr[:, 0], arr[:, -1]])))
    gray_rot = Image.fromarray(arr, mode="L").rotate(
        angle_deg, resample=Image.Resampling.BICUBIC, center=(cx, cy), fillcolor=bg_fill
    )
    card_rot = (
        np.array(
            Image.fromarray(card.astype(np.uint8) * 255, mode="L").rotate(
                angle_deg, resample=Image.Resampling.NEAREST, center=(cx, cy), fillcolor=0
            ),
            dtype=np.uint8,
        )
        > 127
    )
    return gray_rot, card_rot


def _save_optional_png(img: Image.Image, out_path: Path | None) -> None:
    """Persist ``img`` to ``out_path`` if a destination path was provided."""
    if out_path is not None:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        img.save(out_path)


def rectify_pcb_grayscale(
    gray: np.ndarray,
    out_rect_png: Path | None = None,
    target_px: int = 100,
    guard_ratio: float = 0.02,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Deskew, crop, and rescale a grayscale PCB acquisition to 1:1 CNN scale.

    When the image border is already predominantly bright (e.g., an offline
    DeepPCB image without a black sled background), deskew and cropping are
    bypassed and the image is directly normalized to ``target_px``.

    Parameters
    ----------
    gray : numpy.ndarray
        Input 2D ``uint8`` grayscale image of shape ``(H, W)``.
    out_rect_png : pathlib.Path or None, optional
        If provided, writes the rectified grayscale PNG to this path.
    target_px : int, optional
        Output square side length in pixels (default ``100``). If ``<= 0``,
        no resizing is applied in border-bright bypass mode.
    guard_ratio : float, optional
        Fractional guard margin trimmed from each side of the detected card
        bounding box to discard physical cut shadows (default ``0.02``).

    Returns
    -------
    tuple of (numpy.ndarray, dict)
        ``(rectified_gray, meta)`` where ``rectified_gray`` is the ``uint8``
        rectified image array and ``meta`` contains ``"angle"`` (float),
        ``"raw_side"`` (int), and ``"out_side"`` (int).

    Raises
    ------
    ValueError
        If ``gray`` is not a 2D array or ``guard_ratio`` is outside ``[0, 0.45)``.
    RuntimeError
        If no PCB card is detected against the dark background or if the
        detected region is too small (``< 32 px`` per axis) after rotation.

    Examples
    --------
    >>> import numpy as np
    >>> from aoi_pcb.geometry import rectify_pcb_grayscale
    >>> frame = np.full((160, 200), 20, dtype=np.uint8)
    >>> frame[30:130, 50:150] = 230
    >>> rect, meta = rectify_pcb_grayscale(frame, out_rect_png=None, target_px=100)
    >>> rect.shape, abs(meta["angle"]) < 1.0
    ((100, 100), True)
    """
    arr = np.asarray(gray, dtype=np.uint8)
    if arr.ndim != 2:
        raise ValueError(f"Expected 2D grayscale image, got shape {arr.shape}.")
    if not (0.0 <= guard_ratio < 0.45):
        raise ValueError(f"guard_ratio must be in [0.0, 0.45), got {guard_ratio}.")

    h, w = arr.shape
    white = arr > _otsu_level(arr)

    border_w = np.concatenate([white[0, :], white[-1, :], white[:, 0], white[:, -1]])
    if float(border_w.mean()) > 0.25:
        rect = Image.fromarray(arr, mode="L")
        if target_px > 0 and (w != target_px or h != target_px):
            rect = rect.resize((target_px, target_px), Image.Resampling.BOX)
        _save_optional_png(rect, out_rect_png)
        meta: dict[str, Any] = {"angle": 0.0, "raw_side": min(w, h), "out_side": rect.width}
        logger.info(
            "Bright-border bypass: skipping deskew/crop | scale %d px -> %dx%d px",
            meta["raw_side"],
            rect.width,
            rect.height,
        )
        return np.array(rect, dtype=np.uint8), meta

    card = _largest_card_mask(white)
    if int(card.sum()) < 400:
        raise RuntimeError("PCB card not detected against the dark sled background.")

    angle_deg, cx, cy = _min_area_angle(card)
    if abs(angle_deg) < 0.75:
        angle_deg = 0.0
    gray_rot, card_rot = _rotate_grayscale_and_mask(arr, card, angle_deg, cx, cy)

    col_c = card_rot.sum(axis=0)
    row_c = card_rot.sum(axis=1)
    cols = np.where(col_c >= max(10, int(col_c.max() * 0.35)))[0]
    rows = np.where(row_c >= max(10, int(row_c.max() * 0.35)))[0]
    if len(cols) < 32 or len(rows) < 32:
        raise RuntimeError("Detected PCB card area is too small after geometric rectification.")

    x0, x1 = int(cols[0]), int(cols[-1]) + 1
    y0, y1 = int(rows[0]), int(rows[-1]) + 1
    raw_side = int(round(0.5 * ((x1 - x0) + (y1 - y0))))

    gx = int(round((x1 - x0) * guard_ratio))
    gy = int(round((y1 - y0) * guard_ratio))
    cropped = gray_rot.crop((x0 + gx, y0 + gy, x1 - gx, y1 - gy))

    out_side = target_px if target_px > 0 else cropped.width
    rect = cropped.resize((out_side, out_side), Image.Resampling.BOX)
    _save_optional_png(rect, out_rect_png)

    meta = {"angle": angle_deg, "raw_side": raw_side, "out_side": out_side}
    logger.info(
        "PCB rectification -> deskew=%+.2f deg | scale %d px -> %dx%d px",
        angle_deg,
        raw_side,
        out_side,
        out_side,
    )
    return np.array(rect, dtype=np.uint8), meta


# Public aliases for convenience and external API clarity
otsu_level = _otsu_level
largest_card_mask = _largest_card_mask
min_area_angle = _min_area_angle
