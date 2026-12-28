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

__author__ = "Michele Scarpetti"
__email__ = "scarpettim@gmail.com"
__license__ = "GPL-3.0-or-later"
__version__ = "0.4.0"

__all__ = [
    "__author__",
    "__email__",
    "__license__",
    "__version__",
]
