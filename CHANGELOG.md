# Changelog

All notable changes to `aoi-pcb-inspector` are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.4.0] - 2026-12-28

### Added
- Installable `aoi_pcb` Python package (`pyproject.toml`, `setup.py`, `aoi-pcb` CLI entry point).
- Modular core modules with full type annotations, standard `logging`, and NumPy-style docstrings:
  - `aoi_pcb.geometry` (Otsu thresholding, connected-component card isolation, MABB auto-deskew)
  - `aoi_pcb.inference` (LiteRT/TFLite INT8 interpreter, sliding-window scan, hysteresis consensus, NMS)
  - `aoi_pcb.imagej_bridge` (headless ImageJ `-batch` runner + pure-Python Otsu fallback)
  - `aoi_pcb.serial_client` (decoupled `SerialPortProtocol` client for `PING`/`CAP`/`PRV`/`LED`)
  - `aoi_pcb.reporting`, `aoi_pcb.pipeline`, and `aoi_pcb.cli`
- Arduino Nano 33 BLE Sense `OV7675` direct-register DVP streaming firmware (`firmware/aoi_node/aoi_node.ino`).
- Headless ImageJ Otsu preprocessing macro (`macros/aoi_preprocess.ijm`).
- Quantized `Micro-CNN Large INT8` model (`70,888 B`), byte-verified TFLite Micro C header (`model_data_large.h`), Colab notebook, and standalone training script.
- DeepPCB downloader (`scripts/fetch_deeppcb.py`) and 500-board unseen-groups benchmark (`scripts/eval_unseen_groups.py`).
- Parametric 3D-printable rig `v11` generator, 5 support-free `.stl` files, and Three.js interactive preview.
- `PP-UM2 v4` analog IR circuit interactive viewer, automated topological/geometric Design Rule Check (`hardware/circuit_ir/drc.py`), and technical BOM (`hardware/circuit_ir/bom.md`).
- Printable `60 x 60 mm` 24-card test suite and ground-truth solution sheets.
- Offline `pytest` + `Hypothesis` test suite (46 tests covering geometry rotation invariance, inference, serial mocks, CLI branching, and real `PP-UM2 v4` DRC).
- GitHub Actions CI (`python-ci.yml`, `docs.yml`), Sphinx + ReadTheDocs configuration, LaTeX technical report sources, and comprehensive README.

### Fixed
- Strict Otsu Class-1 boundary (`arr > th`) in `rectify_pcb_grayscale` for clean separation on discrete bimodal frames.
- Registered dynamically loaded script modules in `sys.modules` before execution for Python 3.12+ `@dataclass` compatibility.
