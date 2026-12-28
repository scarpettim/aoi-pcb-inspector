"""Visual side-by-side inspection report generator (``annotated.png``).

Composes a diagnostic RGB image displaying:

- Left panel: rectified grayscale OV7675 acquisition normalized to 1:1 CNN scale.
- Right panel: binarized Otsu mask overlaid with green circular defect markers,
  predicted defect labels, and Softmax confidence scores.
- Top status banner: green ``PASS`` when zero defects are detected, red
  ``SCARTO`` otherwise, along with deskew angle and rescaling telemetry.

Author
------
Michele Scarpetti <scarpettim@gmail.com>
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

__author__ = "Michele Scarpetti"
__email__ = "scarpettim@gmail.com"

logger = logging.getLogger(__name__)


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load a crisp TrueType font if available, falling back to PIL default.

    Parameters
    ----------
    size : int
        Requested font size in points.

    Returns
    -------
    PIL.ImageFont.FreeTypeFont or PIL.ImageFont.ImageFont
        Loaded font handle suitable for :class:`PIL.ImageDraw.ImageDraw`.
    """
    candidates = (
        "/System/Library/Fonts/Menlo.ttc",
        "/System/Library/Fonts/Helvetica.ttc",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    )
    for fp in candidates:
        if Path(fp).is_file():
            try:
                return ImageFont.truetype(fp, size)
            except OSError:
                continue
    return ImageFont.load_default()


def render_report_image(
    rect_gray: np.ndarray,
    mask_bin: np.ndarray,
    dets: list[dict[str, Any]],
    meta: dict[str, Any],
) -> Image.Image:
    """Render the side-by-side diagnostic inspection canvas as a PIL Image.

    Parameters
    ----------
    rect_gray : numpy.ndarray
        Rectified 2D ``uint8`` grayscale PCB image.
    mask_bin : numpy.ndarray
        Binarized 2D ``uint8`` PCB mask matching ``rect_gray`` dimensions.
    dets : list of dict
        Validated, NMS-filtered detections containing ``"cx"``, ``"cy"``,
        ``"label"``, and ``"conf"``.
    meta : dict
        Rectification metadata containing ``"angle"``, ``"raw_side"``, and
        ``"out_side"``.

    Returns
    -------
    PIL.Image.Image
        Rendered RGB diagnostic banner and side-by-side comparison image.
    """
    h, w = mask_bin.shape
    zoom = max(3, int(round(360 / max(w, h))))
    pw, ph = w * zoom, h * zoom
    gap, banner_h, cap_h = 12, 40, 24

    left = (
        Image.fromarray(np.asarray(rect_gray, dtype=np.uint8), mode="L")
        .convert("RGB")
        .resize((pw, ph), Image.Resampling.NEAREST)
    )
    right = (
        Image.fromarray(np.asarray(mask_bin, dtype=np.uint8), mode="L")
        .convert("RGB")
        .resize((pw, ph), Image.Resampling.NEAREST)
    )

    canvas = Image.new("RGB", (pw * 2 + gap, banner_h + cap_h + ph), (15, 23, 42))
    canvas.paste(left, (0, banner_h + cap_h))
    canvas.paste(right, (pw + gap, banner_h + cap_h))
    draw = ImageDraw.Draw(canvas)

    f_ban, f_cap, f_lbl = load_font(15), load_font(12), load_font(13)
    is_pass = len(dets) == 0
    banner_color = (22, 130, 62) if is_pass else (185, 35, 35)
    draw.rectangle([0, 0, canvas.width, banner_h], fill=banner_color)

    verdict = (
        "PASS (0 defects)"
        if is_pass
        else f"SCARTO ({len(dets)} defect{'s' if len(dets) != 1 else ''})"
    )
    angle = float(meta.get("angle", 0.0))
    raw_side = int(meta.get("raw_side", w))
    out_side = int(meta.get("out_side", w))
    draw.text(
        (12, 11),
        f"AOI PCB v0.4: {verdict} | deskew {angle:+.1f} deg | scale {raw_side}->{out_side} px",
        fill=(255, 255, 255),
        font=f_ban,
    )
    draw.text(
        (8, banner_h + 5),
        "1. OV7675 Acquisition (rectified 1:1)",
        fill=(148, 163, 184),
        font=f_cap,
    )
    draw.text(
        (pw + gap + 8, banner_h + 5),
        "2. Otsu Mask + Micro-CNN INT8",
        fill=(148, 163, 184),
        font=f_cap,
    )

    r_px = int(14 * zoom)
    ox, oy = pw + gap, banner_h + cap_h
    for det in dets:
        cx = ox + int(det["cx"] * zoom)
        cy = oy + int(det["cy"] * zoom)
        draw.ellipse([cx - r_px, cy - r_px, cx + r_px, cy + r_px], outline=(0, 230, 80), width=3)
        txt = f"{det['label']} {det['conf']:.2f}"
        bb = draw.textbbox((0, 0), txt, font=f_lbl)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        lx = max(ox + 4, min(cx - tw // 2, canvas.width - tw - 6))
        ly = cy - r_px - th - 6 if (cy - r_px - th - 6) >= oy + 2 else cy + r_px + 4
        draw.rectangle([lx - 3, ly - 2, lx + tw + 4, ly + th + 3], fill=(15, 23, 42))
        draw.text((lx, ly), txt, fill=(74, 222, 128), font=f_lbl)

    return canvas


def save_report(
    rect_gray: np.ndarray,
    mask_bin: np.ndarray,
    dets: list[dict[str, Any]],
    meta: dict[str, Any],
    out_path: Path,
) -> Path:
    """Render and save the annotated side-by-side inspection PNG report.

    Parameters
    ----------
    rect_gray : numpy.ndarray
        Rectified 2D ``uint8`` grayscale image.
    mask_bin : numpy.ndarray
        Binarized 2D ``uint8`` PCB mask.
    dets : list of dict
        Final defect detection records.
    meta : dict
        Rectification metadata dictionary.
    out_path : pathlib.Path
        Destination PNG file path.

    Returns
    -------
    pathlib.Path
        Path to the written PNG file.
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas = render_report_image(rect_gray, mask_bin, dets, meta)
    canvas.save(out_path)
    logger.info("Annotated report saved -> %s", out_path)
    return out_path
