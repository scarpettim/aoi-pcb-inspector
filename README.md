| **Authors** | **Project** | **Documentation** | **Build Status** | **Code Quality** | **Coverage** |
|:-----------:|:-----------:|:-----------------:|:----------------:|:----------------:|:------------:|
| [**Michele Scarpetti**](https://github.com/scarpettim) <br/> Applied Physics (UniBo) | **aoi-pcb-inspector** | [![Documentation Status](https://readthedocs.org/projects/aoi-pcb-inspector/badge/?version=latest)](https://aoi-pcb-inspector.readthedocs.io/en/latest/?badge=latest) <br/> [![Docs CI](https://github.com/scarpettim/aoi-pcb-inspector/actions/workflows/docs.yml/badge.svg)](https://github.com/scarpettim/aoi-pcb-inspector/actions/workflows/docs.yml) | [![Python CI](https://github.com/scarpettim/aoi-pcb-inspector/actions/workflows/python-ci.yml/badge.svg)](https://github.com/scarpettim/aoi-pcb-inspector/actions/workflows/python-ci.yml) | [![Codacy Badge](https://app.codacy.com/project/badge/Grade/135b55438745486c9b792f31fbc54b94)](https://app.codacy.com/gh/scarpettim/aoi-pcb-inspector/dashboard?utm_source=gh&utm_medium=referral&utm_content=&utm_campaign=Badge_grade) | [![Codacy Badge](https://app.codacy.com/project/badge/Coverage/135b55438745486c9b792f31fbc54b94)](https://app.codacy.com/gh/scarpettim/aoi-pcb-inspector/dashboard?utm_source=gh&utm_medium=referral&utm_content=&utm_campaign=Badge_coverage) |

[![GitHub pull-requests](https://img.shields.io/github/issues-pr/scarpettim/aoi-pcb-inspector.svg?style=plastic)](https://github.com/scarpettim/aoi-pcb-inspector/pulls)
[![GitHub issues](https://img.shields.io/github/issues/scarpettim/aoi-pcb-inspector.svg?style=plastic)](https://github.com/scarpettim/aoi-pcb-inspector/issues)
[![Python version](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-blue.svg)](https://www.python.org/downloads/)

[![GitHub stars](https://img.shields.io/github/stars/scarpettim/aoi-pcb-inspector.svg?label=Stars&style=social)](https://github.com/scarpettim/aoi-pcb-inspector/stargazers)
[![GitHub watchers](https://img.shields.io/github/watchers/scarpettim/aoi-pcb-inspector.svg?label=Watch&style=social)](https://github.com/scarpettim/aoi-pcb-inspector/watchers)

<!-- Optional UniBo seal: add docs/_static/logo_unibo.png locally and uncomment below.
<p align="left"><img src="docs/_static/logo_unibo.png" alt="Alma Mater Studiorum - University of Bologna" width="90"></p>
-->

# aoi-pcb-inspector v0.4.0

## Project for *Electronics for Applied Physics* & *87948 — Software and Computing for Applied Physics* (A.A. 2026/2027)

*Alma Mater Studiorum — University of Bologna, Department of Physics and Astronomy "Augusto Righi"*.

> **Repository scope & provenance:** This repository consolidates, modularizes, documents, and automatically tests the complete hardware/software Automated Optical Inspection (AOI) benchtop station originally developed for *Electronics for Applied Physics*, refactored to meet the scientific software engineering standards of *87948 — Software and Computing for Applied Physics*.

* [Overview](#overview)
* [Introduction](#introduction)
* [Theoretical overview](#theoretical-overview)
* [Program Architecture](#program-architecture)
* [Results](#results)
* [Future developments](#future-developments)
* [Prerequisites](#prerequisites)
* [Installation](#installation)
* [Usage](#usage)
* [Testing](#testing)
* [Contribution](#contribution)
* [References](#references)
* [Authors & Collaborators](#authors--collaborators)
* [License](#license)
* [Citation](#citation)

---

## Overview

`aoi-pcb-inspector` is a compact, low-cost, **template-free** benchtop Automated Optical Inspection (AOI) station for bare Printed Circuit Boards (PCBs). It integrates:

- A **3.3 V single-supply analog IR front-end** on a half-size `PP-UM2` perfboard (`TCST1103` optical fork, `MCP6002` TIA + RC filter + inverting Schmitt trigger, status LEDs), verified by an automated geometric/topological Design Rule Check (`drc.py`);
- A **parametric 3D-printed PLA mechanical rig** (`v11`, `160.3 cm³` / `~139 g`, 5 support-free `.stl` parts);
- Low-level **Arduino Nano 33 BLE Sense** firmware streaming full-FOV `320 × 240` grayscale frames from the `OV7675` parallel DVP bus;
- A modular **Python inspection package (`aoi_pcb`)** combining grayscale MABB auto-deskew, headless ImageJ Otsu binarization, an **INT8-quantized Micro-CNN Large** (`60,679` parameters, `69.2 KiB` Flash, `20.0 KiB` peak RAM), hysteresis spatial consensus, and side-by-side visual reporting.

Extended physical derivations, CircuiTikZ schematics, and figures are provided in [report/main.tex](report/main.tex) and the Sphinx documentation under [docs/](docs/).

---

## Introduction

Non-destructive bare-board inspection before component assembly prevents high-cost scrap on populated PCBs. Following the *DeepPCB* taxonomy [1], structural bare-board anomalies fall into **six morphological classes**:

1. **`open`** — complete copper trace interruption;
2. **`short`** — unintended conductive bridge between adjacent tracks;
3. **`mousebite`** — partial edge erosion reducing local conductor cross-section;
4. **`spur`** — irregular copper protrusion reducing dielectric clearance;
5. **`spurious copper`** — isolated residual copper island left after etching;
6. **`pin-hole`** — micro-cavity inside a track or pad.

Industrial AOI machines typically rely on telecentric macro optics and rigid pixel-by-pixel CAD/Gerber template matching. By contrast, `aoi-pcb-inspector` learns local defect morphologies directly (**template-free**), enabling generalization to unseen circuit families without per-board CAD registration.

**Conceptual vision vs. didactic hardware constraints:** Whereas an industrial deployment would pair telecentric macro optics and diffused ring lighting with an edge accelerator, this benchtop demonstrator works within the assigned educational hardware:
- The fixed-focus `OV7675` (`0.3 MP`) at `130.0 mm` working distance (`118.9 × 89.1 mm` FOV) cannot resolve `100 µm` industrial traces directly; test boards are therefore printed in controlled scale on `60 × 60 mm` matte cards (`~161 × 161 px` on sensor) to emulate macro magnification;
- The `nRF52840` Cortex-M4F (`256 KiB` SRAM) handles real-time DVP streaming and physical I/O, while multi-window scanning runs on the host PC (though the quantized model fits comfortably in MCU memory for future on-chip inference);
- Local morphology classification targets fabrication anomalies rather than global schematic netlist verification.

---

## Theoretical overview

### Binarization & Geometric Rectification
To decouple sample orientation and ambient room illumination from defect classification, the grayscale acquisition (`320 × 240`) is first separated from the matte black sled via **Otsu's between-class variance maximization** [2]:

$$\sigma_B^2(t) = \omega_0(t)\,\omega_1(t)\,\bigl(\mu_0(t) - \mu_1(t)\bigr)^2$$

Connected-component isolation extracts the primary PCB card, Minimum-Area Bounding Box (MABB) optimization recovers the skew angle $\theta \in [-45^\circ, +45^\circ)$ at `0.25°` resolution, bicubic grayscale rotation and guard-margin cropping normalize the board to `100 × 100 px`, and headless ImageJ runs contrast stretching + pure Otsu on the cropped ROI only.

### Micro-CNN Large, GAP & Full-Integer INT8 Quantization
The classifier operates on `32 × 32 × 1` binary patches (`Conv 16 → Pool → Conv 32 → Pool → Conv 64 → Conv 64 → Pool → GlobalAveragePooling2D → Dropout(0.25) → Dense 7`). Replacing `Flatten` with **Global Average Pooling (GAP)** yields structural translation invariance while holding peak `INT8` activation SRAM at `20.0 KiB` (dominated by the first full-resolution block) and total weights at `60,679` parameters (`70,888 B = 69.2 KiB` Flash). Two-stage training adds **1,439 Hard Negative Mining (HNM)** patches mined strictly from healthy training templates before Post-Training Full-Integer Quantization (`INT8` inputs, weights, and Softmax outputs) [3, 4].

### Analog IR Front-End (`PP-UM2 v4`, Single `3.30 V` Supply)
Using only three resistor values (`220 Ω`, `1 kΩ`, `10 kΩ`), the 5-stage THT circuit converts `TCST1103` [9] optical interruption into a clean `3.3 V` trigger on `D11` (`MCP6002` RRIO dual op-amp [10]):

$$I_F = \frac{V_{\text{DD}} - V_F}{R_{\text{IR}}} = \frac{3.30 - 1.10}{220} = 10.0\,\text{mA}, \qquad V_{\text{bias}} = V_{\text{DD}} \frac{10\,\text{k}\Omega}{30\,\text{k}\Omega + 10\,\text{k}\Omega} = 0.825\,\text{V}$$

$$V_{\text{OUT1}} = V_{\text{bias}} + I_C R_f \;\in [0.825, 3.225]\,\text{V}, \qquad f_c = \frac{1}{2\pi R_{\text{filt}} C_{\text{filt}}} = \frac{1}{2\pi (10\,\text{k}\Omega)(1.0\,\mu\text{F})} \approx 15.9\,\text{Hz}\;(-16.1\,\text{dB at } 100\,\text{Hz})$$

$$V_{\text{TL}} = \frac{V_{\text{ref}}/R_{\text{th}} + V_{\text{OL}}/R_h}{1/R_{\text{th}} + 1/R_h} = 1.664\,\text{V}, \qquad V_{\text{TH}} = \frac{V_{\text{ref}}/R_{\text{th}} + V_{\text{OH}}/R_h}{1/R_{\text{th}} + 1/R_h} = 1.913\,\text{V}, \qquad \Delta V_H \approx 249\,\text{mV}$$

for $V_{\text{ref}} = 1.80\,\text{V}$ (`RKT6V-10K`), $R_h = 30\,\text{k}\Omega$, $V_{\text{OL}} = 0.02\,\text{V}$, and $V_{\text{OH}} = 3.28\,\text{V}$.

---

## Program Architecture

```mermaid
flowchart LR
    subgraph HW["Benchtop Hardware Station (3.3 V)"]
        IR["1. IR Front-End<br/>TCST1103 + MCP6002<br/>TIA -> RC 15.9 Hz -> Schmitt"]
        MCU["2. Arduino Nano 33 BLE<br/>OV7675 Direct DVP<br/>320x240 Grayscale"]
        LED["6. Status LEDs<br/>L-53GD / L-53ID<br/>440 Ohm (A6/A7)"]
        IR -->|"D11 Trigger"| MCU
        MCU -.->|"Grove A6/A7"| LED
    end

    subgraph SW["Host Software Pipeline (Python / LiteRT / ImageJ)"]
        GEO["3. Geometry & Otsu<br/>geometry.py + imagej_bridge.py<br/>MABB Deskew -> 100x100 Mask"]
        CNN["4. Micro-CNN INT8<br/>inference.py<br/>32x32 Scan + Hysteresis + NMS"]
        REP["5. Report & Verdict<br/>reporting.py + pipeline.py<br/>annotated.png (PASS / SCARTO)"]
        GEO --> CNN --> REP
    end

    MCU -->|"USB CAP (76.8 KB)"| GEO
    REP -.->|"USB LED,PASS/FAIL"| MCU
```

### Repository Layout

| Path | Role |
| :--- | :--- |
| [src/aoi_pcb/](src/aoi_pcb/) | Installable Python package (`geometry.py`, `inference.py`, `imagej_bridge.py`, `serial_client.py`, `reporting.py`, `pipeline.py`, `cli.py`) |
| [firmware/aoi_node/aoi_node.ino](firmware/aoi_node/aoi_node.ino) | Arduino Nano 33 BLE Sense + `OV7675` direct-register DVP streaming sketch |
| [macros/aoi_preprocess.ijm](macros/aoi_preprocess.ijm) | Headless ImageJ `-batch` contrast normalization + Otsu macro |
| [hardware/models/](hardware/models/) | Quantized `pcb_micro_cnn_large_int8.tflite` (`70,888 B`) & TFLite Micro C header `model_data_large.h` |
| [hardware/rig_3d/](hardware/rig_3d/) | Parametric PLA rig generator (`generate_rig_3d_v11.py`), 5 support-free STLs (`stl/`), and Three.js preview (`preview_rig_3d_v11.html`) |
| [hardware/circuit_ir/](hardware/circuit_ir/) | `PP-UM2 v4` interactive 3D/schematic viewer (`view_circuit_3d_v4.py`), automated DRC (`drc.py`), and technical BOM (`bom.md`) |
| [hardware/printables/](hardware/printables/) | 24-card `60 × 60 mm` physical test suite PDF and ground-truth solution key PDF |
| [training/](training/) | Colab training notebook (`progetto_electronics_PCB_Micro_CNN.ipynb`) and standalone script (`train_micro_cnn.py`) |
| [scripts/](scripts/) | Dataset downloader (`fetch_deeppcb.py`) and 500-board unseen-groups benchmark (`eval_unseen_groups.py`) |
| [tests/](tests/) | Offline `pytest` + `Hypothesis` unit, rotation-invariance, oracle, serial-mock, CLI, and DRC test suite |
| [report/main.tex](report/main.tex) | Full LaTeX technical report and 15-entry BibTeX bibliography ([report/bibliografia.bib](report/bibliografia.bib)) |
| [docs/](docs/) | Sphinx + ReadTheDocs documentation (`conf.py`, `architecture.rst`, `hardware.rst`, `api.rst`) |

---

## Results

### 1. Architecture Comparison & INT8 Quantization (DeepPCB `test.txt`)

| Metric | Micro-CNN Small | Micro-CNN Medium | **Micro-CNN Large (selected)** |
| :--- | :---: | :---: | :---: |
| Parameters / INT8 Flash | `6,119` / `12.2 KiB` | `19,015` / `25.8 KiB` | **`60,679` / `69.2 KiB`** |
| Peak Activation SRAM (Arena) | `~10 KiB` (`~20 KiB`) | `20.0 KiB` (`~40 KiB`) | **`20.0 KiB` (`~40 KiB`)** |
| Compute per 32×32 patch | `0.66M` MACs | `2.21M` MACs | **`4.87M` MACs** |
| Patch Test Accuracy (`FP32 → INT8`, `N = 8,895`) | `91.91% → 91.86%` | `94.75% → 94.61%` | **`96.38% → 96.38%` (0% drop)** |
| Macro F1 (7 classes, patch test) | `85.2%` | `90.9%` | **`94.1%`** |
| Edge-defect F1 (`spur` / `mousebite`) | `67.3%` / `79.3%` | `84.9%` / `84.8%` | **`91.3%` / `93.0%`** |
| Sliding Window Best F1 (50 boards, ratio `0.03/0.97`) | `66.0%` (th `0.70`) | `75.4%` (th `0.70`) | **`83.0%` (th `0.90`)** |
| Sliding Window th `0.90` (Prec / Rec / FP per healthy) | `91.0%` / `41.0%` / `0.18` | `89.0%` / `57.8%` / `0.22` | **`93.7%` / `74.5%` / `0.20`** |

> **Note on patch-count variance (`8,895` vs. `8,968`):** The Colab training notebook (`np.random.default_rng(303)`, `tries < 120`, `cv2.INTER_AREA`) extracted `8,895` test patches (`5,755 ok + 3,140 defects`, yielding `96.38%` INT8 accuracy and `94.1%` Macro F1). The standalone local confusion-matrix figure script (`report/figure/cm_e_esempio_test.png`, using `random.Random(42)`, `tries < 180`, `PIL.Resampling.BOX`) sampled `+73` additional valid `ok` patches (`5,828 ok + 3,140 defects = 8,968` patches, identical `3,140` defect support across all 6 defect classes), yielding `96.22%` INT8 accuracy and `93.6%` Macro F1.

### 2. Full 500-Board Generalization Benchmark (`scripts/eval_unseen_groups.py`)

Evaluated across all `500` defective boards and `500` healthy templates of `test.txt` (`1,000` full `320 × 320` scans in `50.5 s` CPU via LiteRT `XNNPACK`, `stride = 8`, relaxed ratio filter `0.002 / 0.998`):

| `unseen_test` Subset | Threshold | Boards | Precision | Recall | F1-score | FP / healthy |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| All (`test.txt`) | `0.80` | `500` | `72.3%` | `88.8%` | `79.7%` | `1.79` |
| Shared families (7 groups) | `0.80` | `168` | `82.4%` | `83.1%` | `82.7%` | `0.44` |
| 100% Novel families (4 groups) | `0.80` | `332` | `68.5%` | `91.6%` | `78.4%` | `2.47` |
| **All (`test.txt`)** | **`0.90`** | **`500`** | **`78.6%`** | **`84.8%`** | **`81.6%`** | **`1.23`** |
| **Shared families (7 groups)** | **`0.90`** | **`168`** | **`86.9%`** | **`78.4%`** | **`82.4%`** | **`0.24`** |
| **100% Novel families (4 groups)** | **`0.90`** | **`332`** | **`75.4%`** | **`88.0%`** | **`81.2%`** | **`1.73`** |

At threshold `0.90` on the **4 completely unseen families** (`group12000`, `12100`, `12300`, `90100`), per-class recall exceeds `80%` across all six categories: `open 87.2%`, `short 80.2%`, `mousebite 90.2%`, `spur 82.1%`, `copper 91.8%`, `pin-hole 96.3%`.

### 3. Physical Bench Validation (Pending Final Hardware Measurements)

The tables below mirror Tables 7–8 of [report/main.tex](report/main.tex) and will be populated upon completion of the benchtop measurement campaign on the assembled station:

| Electrical Node / Bench Check (`PP-UM2 v4`) | Nominal Design Target | Measured | Notes |
| :--- | :---: | :---: | :--- |
| Supply rail `V_DD` (Col `0`) | `3.30 V` | *TBD* | From Grove `A6/A7` |
| Virtual-ground bias `V_bias` (`P3`) | `0.825 V` | *TBD* | `30 kΩ / 10 kΩ` divider |
| TIA output `TP1` (open slot / fin inserted) | `1.83–3.23 V` (typ. `2.73 V`) / `0.825 V` | *TBD* | Depends on `TCST1103` CTR |
| 100 Hz flicker rejection (`TP1 → TP2`) | `-16.1 dB` | *TBD* | RC `f_c = 15.9 Hz` |
| Schmitt thresholds `V_TL / V_TH (ΔV_H)` | `1.66 V / 1.91 V (249 mV)` | *TBD* | `V_ref = 1.80 V` |
| Digital trigger `TP3 / D11` (`LOW / HIGH`) | `0.02 V / 3.28 V` | *TBD* | `MCP6002` RRIO |
| 24-card physical suite (`#01–#24`, `60 × 60 mm`, 4 novel families) | 3 `PASS` / 25 defects (`LG-Cu`) + palette A/B + `CAL-FOV/MTF` | *TBD* | `0°` & `±10°` tilt poses |

---

## Future developments

- **Aligned Hard Negative Mining (`0.002 / 0.998`):** Re-run Stage 2 HNM using the same `0.002 / 0.998` window activity bounds adopted in live scanning to suppress residual false positives near sparse track borders on unseen families.
- **Telecentric Macro Optics & Controlled Lighting:** Replace the fixed-focus `OV7675` lens with a telecentric macro assembly and diffused LED ring dome to inspect real bare copper PCBs without specular glare.
- **Full On-MCU TinyML Inference:** Deploy `hardware/models/model_data_large.h` directly in `TFLite Micro` on the `nRF52840` (`~40 KiB` tensor arena out of `256 KiB` SRAM) for standalone trigger-to-LED inspection without a host PC.
- **Hardware Bench Campaign:** Populate `TP1–TP4` oscilloscope captures, `CAL-FOV`/`CAL-MTF` optical resolution metrics, and live 24-card evaluation results.

---

## Prerequisites

Core runtime requirements are listed in [requirements.txt](requirements.txt) (`numpy`, `pillow`, `pyserial`, `ai-edge-litert`), and development/testing/documentation tools in [requirements-dev.txt](requirements-dev.txt) (`pytest`, `pytest-cov`, `hypothesis`, `ruff`, `sphinx`, `sphinx-rtd-theme`).

Optional external dependencies (not required for offline testing or CI):
- **Arduino IDE / CLI** with `Arduino_TinyML_Shield` library to flash [firmware/aoi_node/aoi_node.ino](firmware/aoi_node/aoi_node.ino);
- **ImageJ / Fiji** (`ij.jar` + Java runtime) for headless `-batch` execution of [macros/aoi_preprocess.ijm](macros/aoi_preprocess.ijm) (use `--no-imagej` to run the pure-Python Otsu fallback);
- **DeepPCB dataset** fetched on demand via [scripts/fetch_deeppcb.py](scripts/fetch_deeppcb.py) (excluded from Git).

---

## Installation

Python versions supported: ![Python version](https://img.shields.io/badge/python-3.10%20%7C%203.11%20%7C%203.12%20%7C%203.13-blue.svg)

The package uses PEP 621 metadata in [pyproject.toml](pyproject.toml) alongside a compatibility [setup.py](setup.py) shim:

```mermaid
graph LR;
    A("Install<br/>Requirements") -->|"python -m pip install -r requirements.txt"| B("Install<br/>aoi-pcb-inspector")
    B -->|"python -m pip install ."| C("Package<br/>Install")
    B -->|"python -m pip install --editable ."| D("Development<br/>Mode")
```

For development, testing, linting, and Sphinx documentation builds:

```bash
git clone https://github.com/scarpettim/aoi-pcb-inspector.git
cd aoi-pcb-inspector
python -m pip install -r requirements-dev.txt
python -m pip install --editable .
```

---

## Usage

You can use `aoi_pcb` as a Python library or directly through the `aoi-pcb` CLI entry point (or `python -m aoi_pcb`):

```bash
# Inspect available commands and version
aoi-pcb --help
aoi-pcb --version

# Run the PP-UM2 v4 Design Rule Check and print analytical analog equations
aoi-pcb drc
aoi-pcb drc --json

# Run an offline inspection on a local image (pure-Python Otsu fallback)
aoi-pcb run --image path/to/capture.png --no-imagej --output-dir output

# Run live inspection with Arduino Nano 33 BLE Sense + ImageJ headless
aoi-pcb run --polarity dark_tracks --target-px 100 --guard 0.02 --open

# Regenerate the 5 printable 3D rig STL meshes and interactive preview HTML
aoi-pcb rig --no-browser

# Regenerate the interactive 3D PP-UM2 circuit soldering viewer HTML
aoi-pcb circuit --no-browser

# Download DeepPCB (gitignored) and run the 500-board unseen-groups benchmark
python scripts/fetch_deeppcb.py
aoi-pcb eval --split-dir split_pcb --stride 8
```

---

## Testing

### How to test

Run the full automated suite (zero physical hardware, ImageJ, or DeepPCB required):

```bash
python -m pytest -v --cov=aoi_pcb ./tests/
```

Linting and Sphinx documentation strict build checks:

```bash
ruff check .
sphinx-build -b html -W --keep-going docs docs/_build/html
```

### Testing approach

- **Unit & Property-Based Testing ([tests/test_geometry.py](tests/test_geometry.py)):** Verifies global Otsu separation on synthetic bimodal distributions (including `Hypothesis` random modes/ratios), 4-connected glare rejection and track-split merging, and **rotational invariance** of MABB auto-deskew over `[-35°, +35°]`.
- **Oracle & Real INT8 Model Tests ([tests/test_inference.py](tests/test_inference.py)):** Verifies NMS pairwise separation (`Hypothesis`), hysteresis spatial consensus acceptance/rejection rules, oracle zero-invocation guarantees on uniform black/white masks, byte-length consistency between `pcb_micro_cnn_large_int8.tflite` and `model_data_large.h`, and real LiteRT `INT8` inference outputs.
- **Decoupled Serial & Bridge Mocks ([tests/test_serial_mock.py](tests/test_serial_mock.py)):** Injects an in-memory `FakeSerialPort` implementing `SerialPortProtocol` to validate `PING`/`PONG`, chunked `IMG_START`/`IMG_END` framing, incomplete-frame and timeout errors, `LED,PASS`/`FAIL`/`READY`, mocked ImageJ subprocess invocation, visual reporting, and end-to-end pipeline execution.
- **Hardware Design Rule Check & Physics Verification ([tests/test_circuit_drc.py](tests/test_circuit_drc.py)):** Executes the real `PP-UM2 v4` DRC (`60` pins, `0` pin collisions, `0` physical 2D body overlaps, `0` bottom copper shorts, `19/19` connected nets) and verifies analytical equations for $I_F$, $V_{\text{bias}}$, $V_{\text{OUT1}}$, $f_c$, 100 Hz attenuation, Schmitt hysteresis ($V_{\text{OL}} < V_{\text{TL}} < V_{\text{ref}} < V_{\text{TH}} < V_{\text{OH}}$ via `Hypothesis`), and LED currents.
- **CLI Smoke & Branching Tests ([tests/test_cli.py](tests/test_cli.py)):** Exercises `--help`, `--version`, argument validation failures, `drc --json`, offline `run`, `rig --no-browser`, and `circuit --no-browser`.

---

## Contribution

This repository is an individual university coursework project for the Applied Physics M.Sc. program at the University of Bologna; external pull requests are not accepted for course grading, though issues, bug reports, and educational forks are welcome under the GPLv3 license.

---

## References

<blockquote>1- Tang, S., He, F., Huang, X., & Yang, J. (2019). Online PCB Defect Detector on a New PCB Defect Dataset. arXiv preprint arXiv:1902.06197. https://github.com/tangsanli5201/DeepPCB</blockquote>
<blockquote>2- Otsu, N. (1979). A Threshold Selection Method from Gray-Level Histograms. IEEE Transactions on Systems, Man, and Cybernetics, 9(1), 62–66. https://doi.org/10.1109/TSMC.1979.4310076</blockquote>
<blockquote>3- Abadi, M., et al. (2015). TensorFlow: Large-Scale Machine Learning on Heterogeneous Systems. https://www.tensorflow.org/</blockquote>
<blockquote>4- David, R., Duke, J., Jain, A., Janapa Reddi, V., Jeffries, N., Li, J., Kreeger, N., Nappier, I., Natraj, M., Wang, T., Warden, P., & Rhodes, R. (2021). TensorFlow Lite Micro: Embedded Machine Learning for TinyML Systems. Proceedings of Machine Learning and Systems (MLSys), Vol. 3, pp. 800–811.</blockquote>
<blockquote>5- Schneider, C. A., Rasband, W. S., & Eliceiri, K. W. (2012). NIH Image to ImageJ: 25 years of image analysis. Nature Methods, 9(7), 671–675. https://doi.org/10.1038/nmeth.2089</blockquote>
<blockquote>6- Bradski, G. (2000). The OpenCV Library. Dr. Dobb's Journal of Software Tools.</blockquote>
<blockquote>7- Harris, C. R., et al. (2020). Array programming with NumPy. Nature, 585(7825), 357–362. https://doi.org/10.1038/s41586-020-2649-2</blockquote>
<blockquote>8- Pedregosa, F., et al. (2011). Scikit-learn: Machine Learning in Python. Journal of Machine Learning Research, 12, 2825–2830.</blockquote>
<blockquote>9- Vishay Semiconductors (2011). TCST1103, TCST1202, TCST1300 — Transmissive Optical Sensor with Phototransistor Output (Document Number 83764, Rev. 2.0). https://www.vishay.com/docs/83764/tcst1103.pdf</blockquote>
<blockquote>10- Microchip Technology Inc. (2020). MCP6001/1R/1U/2/4 — 1 MHz, Low-Power Op Amp (DS20001733L). https://www.microchip.com/en-us/product/MCP6002</blockquote>
<blockquote>11- Nordic Semiconductor (2021). nRF52840 Product Specification (Arm Cortex-M4F MCU on Arduino Nano 33 BLE Sense). https://docs.nordicsemi.com/</blockquote>
<blockquote>12- Arduino S.r.l. (2023). Arduino Nano 33 BLE Sense & Arduino Tiny Machine Learning Kit — Technical Documentation. https://docs.arduino.cc/hardware/nano-33-ble-sense/</blockquote>
<blockquote>13- OmniVision Technologies, Inc. (2009). OV7675 1/9-inch Color CMOS VGA (640×480) CameraChip Sensor — Datasheet.</blockquote>
<blockquote>14- Kingbright Electronic (2015). L-53GD / L-53ID — 5 mm Solid State Lamp Datasheet.</blockquote>
<blockquote>15- Google (2026). Gemini [Large Language Model]. Used as technical assistance for code development, design verification, and technical documentation. https://gemini.google.com/</blockquote>

---

## Authors & Collaborators

### Author
* [**Michele Scarpetti**](https://github.com/scarpettim) (`@scarpettim`) — Alma Mater Studiorum, University of Bologna. Architecture, electronic circuit sizing and verification, dataset experiments, mechanical specifications, testing, and scientific responsibility.

### Acknowledgments & Collaborators
* **Savo Creation** (Morciano di Romagna, Italy) — Technical support for additive 3D printing fabrication (PLA benchtop rig) and physical hardware soldering of the `PP-UM2` analog board.
* **Google Gemini** (AI assistant) — Transparently acknowledged for collaborative assistance in Python/firmware/CAD code scaffolding and refactoring, DRC and circuit sizing cross-checks, and LaTeX/Sphinx documentation drafting. Every design choice, datasheet calculation, experiment, and code artifact was independently reviewed and verified by the author.

---

## License

The `aoi-pcb-inspector` project is licensed under the GNU General Public License v3.0 — see the [LICENSE](LICENSE) file for details.

---

## Citation

If you find `aoi-pcb-inspector` useful for research or teaching, please cite this repository (also provided in machine-readable [CITATION.cff](CITATION.cff)):

```BibTeX
@misc{aoi_pcb_inspector,
  author       = {Scarpetti, Michele},
  title        = {aoi-pcb-inspector: Compact Template-Free Automated Optical Inspection Station for Bare PCBs},
  year         = {2026},
  publisher    = {GitHub},
  howpublished = {\url{https://github.com/scarpettim/aoi-pcb-inspector}}
}
```
