"""AOI PCB Inspector package.

Compact template-free Automated Optical Inspection (AOI) pipeline for bare
Printed Circuit Boards combining grayscale geometric rectification, headless
ImageJ Otsu binarization, INT8 Micro-CNN defect detection, Arduino OV7675
serial acquisition, and PP-UM2 analog front-end Design Rule Check (DRC).

Author
------
Michele Scarpetti <scarpettim@gmail.com>
"""

from __future__ import annotations

from aoi_pcb.geometry import (
    _largest_card_mask,
    _min_area_angle,
    _otsu_level,
    rectify_pcb_grayscale,
)
from aoi_pcb.imagej_bridge import binarize_otsu_python, find_imagej_cmd, run_imagej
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
from aoi_pcb.pipeline import InspectionConfig, InspectionResult, configure_logging, run_inspection
from aoi_pcb.reporting import render_report_image, save_report
from aoi_pcb.serial_client import (
    BAUD_RATE,
    AOISerialClient,
    SerialPortProtocol,
    find_arduino_port,
)

__author__ = "Michele Scarpetti"
__email__ = "scarpettim@gmail.com"
__license__ = "GPL-3.0-or-later"
__version__ = "0.4.0"

__all__ = [
    "AOISerialClient",
    "BAUD_RATE",
    "CLASS_NAMES",
    "InspectionConfig",
    "InspectionResult",
    "PATCH_SIZE",
    "SerialPortProtocol",
    "__author__",
    "__email__",
    "__license__",
    "__version__",
    "_largest_card_mask",
    "_min_area_angle",
    "_otsu_level",
    "apply_nms",
    "binarize_otsu_python",
    "configure_logging",
    "detect_defects",
    "filter_spatial_consensus",
    "find_arduino_port",
    "find_imagej_cmd",
    "find_model_path",
    "load_interpreter",
    "predict_patch_int8",
    "rectify_pcb_grayscale",
    "render_report_image",
    "run_imagej",
    "run_inspection",
    "save_report",
    "scan_raw",
]
