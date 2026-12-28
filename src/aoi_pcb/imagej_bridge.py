"""Headless ImageJ/Fiji subprocess bridge for deterministic Otsu preprocessing.

Invokes the repository macro ``macros/aoi_preprocess.ijm`` in ImageJ ``-batch``
mode on a rectified PCB grayscale image, verifying exit status and output file
integrity. Also provides a pure-Python Otsu fallback for environments without a
local ImageJ/Java installation.

Author
------
Michele Scarpetti <scarpettim@gmail.com>
"""

from __future__ import annotations

import logging
import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from aoi_pcb.geometry import _otsu_level

__author__ = "Michele Scarpetti"
__email__ = "scarpettim@gmail.com"

logger = logging.getLogger(__name__)

VALID_POLARITIES: tuple[str, ...] = ("dark_tracks", "light_tracks")


def _repo_root() -> Path:
    """Return the repository root inferred from the installed package location."""
    return Path(__file__).resolve().parents[2]


def default_macro_path() -> Path:
    """Resolve the default path to ``macros/aoi_preprocess.ijm``.

    Returns
    -------
    pathlib.Path
        Path to the ImageJ preprocessing macro.

    Raises
    ------
    FileNotFoundError
        If ``aoi_preprocess.ijm`` cannot be located.
    """
    candidates = [
        _repo_root() / "macros" / "aoi_preprocess.ijm",
        Path.cwd() / "macros" / "aoi_preprocess.ijm",
    ]
    for path in candidates:
        if path.is_file():
            return path
    raise FileNotFoundError("ImageJ macro 'macros/aoi_preprocess.ijm' not found.")


def find_imagej_cmd(user_jar: str | Path | None = None) -> list[str]:
    """Locate the Java executable and ``ij.jar`` needed for headless ImageJ.

    Parameters
    ----------
    user_jar : str or pathlib.Path or None, optional
        Explicit path to ``ij.jar``. When ``None``, searches standard macOS
        and Linux installation directories.

    Returns
    -------
    list of str
        Command prefix ``[java_bin, "-Xmx1024m", "-jar", ij_jar]``.

    Raises
    ------
    FileNotFoundError
        If either ``ij.jar`` or a Java runtime cannot be found.
    """
    candidates = (
        [Path(user_jar).expanduser()]
        if user_jar is not None
        else [
            Path("/Applications/ImageJ.app/Contents/Java/ij.jar"),
            Path("/Applications/ImageJ/ImageJ.app/Contents/Java/ij.jar"),
            Path("/Applications/Fiji.app/jars/ij-1.54f.jar"),
            Path.home() / "Applications" / "ImageJ.app" / "Contents" / "Java" / "ij.jar",
            Path("/usr/share/java/ij.jar"),
            Path("/usr/share/imagej/ij.jar"),
        ]
    )
    ij_jar = next((p for p in candidates if p.is_file()), None)
    if ij_jar is None:
        raise FileNotFoundError(
            "ImageJ (ij.jar) not found. Install ImageJ/Fiji or pass --ij-jar."
        )

    app_dir = ij_jar.parents[1] if ij_jar.parent.name == "Java" else ij_jar.parent
    bundled_java = [
        app_dir / "jre" / "bin" / "java",
        app_dir / "jre" / "Contents" / "Home" / "bin" / "java",
    ]
    java_bin = next((str(p) for p in bundled_java if p.is_file()), shutil.which("java"))
    if not java_bin:
        raise FileNotFoundError("Java runtime not found in PATH or ImageJ bundle.")

    return [java_bin, "-Xmx1024m", "-jar", str(ij_jar)]


def run_imagej(
    ij_cmd: list[str],
    in_png: Path,
    out_mask: Path,
    polarity: str = "dark_tracks",
    macro_path: Path | None = None,
    runner: Callable[..., Any] = subprocess.run,
) -> np.ndarray:
    """Execute ``aoi_preprocess.ijm`` headlessly via ImageJ ``-batch`` mode.

    Parameters
    ----------
    ij_cmd : list of str
        Java/ImageJ command prefix returned by :func:`find_imagej_cmd`.
    in_png : pathlib.Path
        Path to the rectified grayscale PCB input PNG.
    out_mask : pathlib.Path
        Destination path where ImageJ writes the binarized PNG mask.
    polarity : {"dark_tracks", "light_tracks"}, optional
        Copper track contrast polarity (default ``"dark_tracks"``).
    macro_path : pathlib.Path or None, optional
        Explicit path to ``aoi_preprocess.ijm``. Uses
        :func:`default_macro_path` when ``None``.
    runner : callable, optional
        Subprocess runner callable (default :func:`subprocess.run`), injectable
        for unit testing.

    Returns
    -------
    numpy.ndarray
        2D ``uint8`` binary mask with values strictly in ``{0, 255}``.

    Raises
    ------
    ValueError
        If ``polarity`` is not in :data:`VALID_POLARITIES`.
    RuntimeError
        If ImageJ exits with a non-zero status code or fails to create
        ``out_mask``.
    """
    if polarity not in VALID_POLARITIES:
        raise ValueError(f"Unsupported polarity '{polarity}'; expected one of {VALID_POLARITIES}.")

    macro = Path(macro_path) if macro_path is not None else default_macro_path()
    out_mask.parent.mkdir(parents=True, exist_ok=True)

    t0 = time.perf_counter()
    arg_str = f"{in_png};{out_mask};{polarity}"
    cmd = [*ij_cmd, "-batch", str(macro), arg_str]
    logger.debug("Running ImageJ headless command: %s", cmd)
    proc = runner(cmd, capture_output=True, text=True)

    if proc.returncode != 0 or not out_mask.is_file():
        raise RuntimeError(
            f"ImageJ preprocessing failed (rc={proc.returncode}):\n"
            f"STDERR: {proc.stderr}\nSTDOUT: {proc.stdout}"
        )

    mask_arr = np.array(Image.open(out_mask).convert("L"), dtype=np.uint8)
    mask_bin = np.where(mask_arr >= 128, 255, 0).astype(np.uint8)
    elapsed = time.perf_counter() - t0
    logger.info(
        "ImageJ Otsu (PCB ROI only) -> %.2fs | dark tracks: %.1f%%",
        elapsed,
        float((mask_bin == 0).mean()) * 100.0,
    )
    return mask_bin


def binarize_otsu_python(
    rect_gray: np.ndarray,
    polarity: str = "dark_tracks",
    out_mask: Path | None = None,
) -> np.ndarray:
    """Pure-Python contrast stretch and Otsu binarization fallback.

    Mirrors ``aoi_preprocess.ijm`` without invoking an external Java/ImageJ
    process: performs 0.5% linear contrast saturation followed by global Otsu
    thresholding.

    Parameters
    ----------
    rect_gray : numpy.ndarray
        2D ``uint8`` rectified grayscale PCB image.
    polarity : {"dark_tracks", "light_tracks"}, optional
        Copper track contrast polarity (default ``"dark_tracks"``).
    out_mask : pathlib.Path or None, optional
        Optional output path to persist the binary mask PNG.

    Returns
    -------
    numpy.ndarray
        2D ``uint8`` binary mask with values strictly in ``{0, 255}`` where
        ``0`` represents copper tracks and ``255`` represents substrate.

    Raises
    ------
    ValueError
        If ``polarity`` is invalid or ``rect_gray`` is not 2D.
    """
    if polarity not in VALID_POLARITIES:
        raise ValueError(f"Unsupported polarity '{polarity}'; expected one of {VALID_POLARITIES}.")
    arr = np.asarray(rect_gray, dtype=np.uint8)
    if arr.ndim != 2:
        raise ValueError(f"Expected 2D grayscale array, got shape {arr.shape}.")

    lo, hi = np.percentile(arr, [0.25, 99.75])
    if hi > lo:
        stretched = np.clip((arr.astype(np.float32) - lo) * (255.0 / (hi - lo)), 0, 255).astype(
            np.uint8
        )
    else:
        stretched = arr.copy()

    th = _otsu_level(stretched)
    if polarity == "light_tracks":
        mask_bin = np.where(stretched > th, 0, 255).astype(np.uint8)
    else:
        mask_bin = np.where(stretched > th, 255, 0).astype(np.uint8)

    if out_mask is not None:
        out_mask.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(mask_bin, mode="L").save(out_mask)

    logger.info(
        "Python Otsu fallback (th=%d) | dark tracks: %.1f%%",
        th,
        float((mask_bin == 0).mean()) * 100.0,
    )
    return mask_bin
