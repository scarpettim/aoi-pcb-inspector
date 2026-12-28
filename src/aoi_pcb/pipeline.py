"""End-to-end logging-based AOI PCB inspection pipeline orchestrator.

Coordinates frame acquisition (Arduino OV7675 over USB-serial or local offline
image), grayscale MABB geometric rectification, headless ImageJ Otsu
preprocessing (or pure-Python Otsu fallback), INT8 Micro-CNN inference with
hysteresis consensus and NMS, side-by-side report generation, and hardware LED
verdict signaling.

Author
------
Michele Scarpetti <scarpettim@gmail.com>
"""

from __future__ import annotations

import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from aoi_pcb.geometry import rectify_pcb_grayscale
from aoi_pcb.imagej_bridge import binarize_otsu_python, find_imagej_cmd, run_imagej
from aoi_pcb.inference import detect_defects, find_model_path, load_interpreter
from aoi_pcb.reporting import save_report
from aoi_pcb.serial_client import AOISerialClient

__author__ = "Michele Scarpetti"
__email__ = "scarpettim@gmail.com"

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class InspectionConfig:
    """Configuration parameters for a single AOI PCB inspection run.

    Parameters
    ----------
    output_dir : pathlib.Path
        Directory where intermediate captures and ``annotated.png`` are written.
    port : str or None
        Optional Arduino serial port path (auto-detected when ``None``).
    ij_jar : pathlib.Path or None
        Optional explicit path to ImageJ ``ij.jar``.
    model_path : pathlib.Path or None
        Optional path to ``pcb_micro_cnn_large_int8.tflite``.
    image_path : pathlib.Path or None
        Offline input image path; when set, serial acquisition is skipped.
    polarity : str
        Copper track contrast polarity (``"dark_tracks"`` or ``"light_tracks"``).
    target_px : int
        Normalized PCB side length in pixels for 1:1 CNN scale (default ``100``).
    guard_ratio : float
        Fractional guard margin trimmed from each side of the detected card.
    stride : int
        Sliding-window stride in pixels (default ``4``).
    high_th : float
        Direct acceptance Softmax threshold (default ``0.92``).
    low_th : float
        Spatial consensus Softmax threshold (default ``0.75``).
    nms_dist : float
        Euclidean NMS suppression radius in pixels (default ``18.0``).
    use_imagej : bool
        If ``True`` (default), invokes ImageJ headless; if ``False``, uses the
        pure-Python Otsu fallback.
    open_report : bool
        If ``True``, opens ``annotated.png`` with the OS viewer upon completion.
    """

    output_dir: Path = Path("output")
    port: str | None = None
    ij_jar: Path | None = None
    model_path: Path | None = None
    image_path: Path | None = None
    polarity: str = "dark_tracks"
    target_px: int = 100
    guard_ratio: float = 0.02
    stride: int = 4
    high_th: float = 0.92
    low_th: float = 0.75
    nms_dist: float = 18.0
    use_imagej: bool = True
    open_report: bool = False


@dataclass(slots=True)
class InspectionResult:
    """Structured output returned by :func:`run_inspection`.

    Attributes
    ----------
    is_pass : bool
        ``True`` if zero defects were detected, ``False`` otherwise.
    detections : list of dict
        Validated, NMS-filtered defect detections.
    patches_evaluated : int
        Number of active 32x32 patches evaluated by the INT8 interpreter.
    inference_seconds : float
        Wall-clock inference duration in seconds.
    rectification_meta : dict
        Deskew angle and rescaling metadata returned by geometry rectification.
    report_path : pathlib.Path
        Path to the generated side-by-side ``annotated.png`` report.
    """

    is_pass: bool
    detections: list[dict[str, Any]]
    patches_evaluated: int
    inference_seconds: float
    rectification_meta: dict[str, Any]
    report_path: Path


def configure_logging(verbose: bool = False) -> logging.Logger:
    """Configure structured logging for the ``aoi_pcb`` package.

    Parameters
    ----------
    verbose : bool, optional
        Enable ``DEBUG`` level logging when ``True`` (default ``INFO``).

    Returns
    -------
    logging.Logger
        Root logger configured for ``aoi_pcb``.
    """
    level = logging.DEBUG if verbose else logging.INFO
    pkg_logger = logging.getLogger("aoi_pcb")
    pkg_logger.setLevel(level)
    if not pkg_logger.handlers:
        handler = logging.StreamHandler()
        formatter = logging.Formatter(
            fmt="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
            datefmt="%H:%M:%S",
        )
        handler.setFormatter(formatter)
        pkg_logger.addHandler(handler)
    else:
        for handler in pkg_logger.handlers:
            handler.setLevel(level)
    return pkg_logger


def run_inspection(
    config: InspectionConfig,
    serial_client: AOISerialClient | None = None,
    interpreter: Any | None = None,
) -> InspectionResult:
    """Execute the full four-stage AOI PCB inspection pipeline.

    Parameters
    ----------
    config : InspectionConfig
        Pipeline execution configuration.
    serial_client : AOISerialClient or None, optional
        Pre-connected serial client (useful for tests or multi-sample sessions).
        Ignored when ``config.image_path`` is specified.
    interpreter : Any or None, optional
        Pre-loaded LiteRT/TFLite interpreter instance. Loaded automatically
        from ``config.model_path`` when ``None``.

    Returns
    -------
    InspectionResult
        Structured inspection verdict, detections, telemetry, and report path.
    """
    config.output_dir.mkdir(parents=True, exist_ok=True)
    out_raw = config.output_dir / "capture.png"
    out_rect = config.output_dir / "pcb_rectified.png"
    out_mask = config.output_dir / "mask.png"
    out_ann = config.output_dir / "annotated.png"

    interp = (
        interpreter
        if interpreter is not None
        else load_interpreter(find_model_path(config.model_path))
    )
    ij_cmd = find_imagej_cmd(config.ij_jar) if config.use_imagej else None

    owned_client: AOISerialClient | None = None
    active_client = serial_client

    try:
        # Stage 1: Frame acquisition (offline image or Arduino OV7675)
        if config.image_path is not None:
            gray = np.array(Image.open(config.image_path).convert("L"), dtype=np.uint8)
            Image.fromarray(gray, mode="L").save(out_raw)
            logger.info(
                "[1/4] Loaded local image (%dx%d) -> %s",
                gray.shape[1],
                gray.shape[0],
                config.image_path,
            )
        else:
            if active_client is None:
                owned_client = AOISerialClient.open(port_name=config.port)
                active_client = owned_client
            active_client.handshake()
            gray = active_client.capture(out_png=out_raw)

        # Stage 2: Grayscale geometric rectification (Otsu + MABB auto-deskew)
        rect_gray, meta = rectify_pcb_grayscale(
            gray=gray,
            out_rect_png=out_rect,
            target_px=config.target_px,
            guard_ratio=config.guard_ratio,
        )

        # Stage 3: Deterministic Otsu binarization (ImageJ headless or Python fallback)
        if config.use_imagej and ij_cmd is not None:
            mask_bin = run_imagej(
                ij_cmd=ij_cmd,
                in_png=out_rect,
                out_mask=out_mask,
                polarity=config.polarity,
            )
        else:
            mask_bin = binarize_otsu_python(
                rect_gray=rect_gray,
                polarity=config.polarity,
                out_mask=out_mask,
            )

        # Stage 4: INT8 Micro-CNN inference + hysteresis consensus + NMS
        dets, n_eval, dt = detect_defects(
            interp=interp,
            mask_bin=mask_bin,
            stride=config.stride,
            high_th=config.high_th,
            low_th=config.low_th,
            nms_dist=config.nms_dist,
        )
        for idx, det in enumerate(dets, start=1):
            logger.info(
                "      #%d: %-10s | conf=%.2f | pos=(%d, %d)",
                idx,
                det["label"],
                det["conf"],
                det["cx"],
                det["cy"],
            )

        save_report(rect_gray, mask_bin, dets, meta, out_ann)
        is_pass = len(dets) == 0

        if active_client is not None:
            active_client.set_led(is_pass)

        if config.open_report:
            subprocess.run(["open", str(out_ann)], check=False)

        return InspectionResult(
            is_pass=is_pass,
            detections=dets,
            patches_evaluated=n_eval,
            inference_seconds=dt,
            rectification_meta=meta,
            report_path=out_ann,
        )
    finally:
        if owned_client is not None:
            owned_client.close()
