"""Sphinx configuration for the ``aoi-pcb-inspector`` documentation."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "hardware" / "circuit_ir"))

project = "aoi-pcb-inspector"
copyright = "2026, Michele Scarpetti"  # pylint: disable=redefined-builtin
author = "Michele Scarpetti"
release = "0.4.0"
version = "0.4.0"

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",
    "sphinx.ext.mathjax",
    "sphinx.ext.viewcode",
]

# NumPy docstring standard (87948 course guidelines)
napoleon_google_docstring = False
napoleon_numpy_docstring = True
napoleon_include_init_with_doc = True
napoleon_use_ivar = True
napoleon_use_param = True
napoleon_use_rtype = True

autodoc_member_order = "bysource"
autodoc_default_options = {
    "members": True,
    "undoc-members": False,
    "show-inheritance": True,
}

templates_path = ["_templates"]
exclude_patterns = ["_build", "Thumbs.db", ".DS_Store"]

html_theme = "sphinx_rtd_theme"
html_static_path = ["_static"]

# Optional University of Bologna logo: place docs/_static/logo_unibo.png locally if desired.
_logo_file = Path(__file__).resolve().parent / "_static" / "logo_unibo.png"
if _logo_file.is_file():
    html_logo = "_static/logo_unibo.png"
