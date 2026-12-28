System Architecture & Algorithm Overview
========================================

The ``aoi-pcb-inspector`` pipeline decouples real-time hardware acquisition on the
benchtop station from deterministic image preprocessing and quantized neural
classification on the host PC.

Four-Stage Inspection Pipeline
------------------------------

1. **Acquisition (Hardware or Offline)**

   - Live mode communicates over 115,200 baud USB-CDC with
     ``firmware/aoi_node/aoi_node.ino`` running on an Arduino Nano 33 BLE Sense
     (Arm Cortex-M4F @ 64 MHz). Direct ``NRF_P0->IN`` / ``NRF_P1->IN`` register
     polling of the ``OV7675`` VGA ``YUV422`` bus performs 2x2 luminance subsampling
     to deliver full-FOV ``320 x 240`` 8-bit grayscale frames (``76,800 B``).
   - Offline mode loads local PNG/JPEG captures directly for reproducible testing.

2. **Grayscale Geometric Rectification (:mod:`aoi_pcb.geometry`)**

   - Global Otsu thresholding separates the light PCB card from the matte black sled.
   - 4-connected component labeling (:func:`aoi_pcb.geometry._largest_card_mask`)
     rejects stray glare while merging regions divided by dark copper tracks.
   - Minimum-Area Bounding Box (MABB) optimization
     (:func:`aoi_pcb.geometry._min_area_angle`) searches ``[-45, +45)`` degrees
     (1.0 deg coarse, 0.25 deg fine; ``+/-0.75 deg`` deadband).
   - Bicubic grayscale rotation, proportional guard-margin cropping, and
     anti-aliased ``BOX`` rescaling normalize the sample to ``100 x 100 px`` (1:1 CNN scale).

3. **Deterministic Otsu Binarization (:mod:`aoi_pcb.imagej_bridge`)**

   - Headless ImageJ ``-batch`` executes ``macros/aoi_preprocess.ijm`` on the
     cropped PCB ROI only (eliminating dark background bias): 0.5% contrast
     normalization followed by pure Otsu thresholding.
   - A pure-Python fallback (:func:`aoi_pcb.imagej_bridge.binarize_otsu_python`)
     is available via ``--no-imagej`` for headless CI environments.

4. **Micro-CNN Large INT8 Inference (:mod:`aoi_pcb.inference`)**

   - **Architecture:** ``Conv(16) -> MaxPool -> Conv(32) -> MaxPool -> Conv(64) -> Conv(64) -> MaxPool -> GAP -> Dense(7)``
     (``60,679`` parameters, ``69.2 KiB`` Flash INT8, ``20.0 KiB`` peak SRAM activations,
     ``4.87M`` MACs/patch).
   - **Training:** Two-stage training on DeepPCB with Stage 2 Hard Negative Mining
     (``1,439`` hard negatives mined strictly from training healthy templates) and
     full-integer INT8 post-training quantization (``96.38%`` accuracy in both Float32
     and INT8 on ``8,895`` Colab test patches; ``96.22%`` on ``8,968`` locally re-extracted
     patches with identical ``3,140`` defect support).
   - **Hysteresis Spatial Consensus & NMS:** Accepts a candidate immediately if
     ``conf >= 0.92``, or if ``conf >= 0.75`` with at least one same-class neighbor
     within ``2.2 * stride``, followed by greedy Euclidean NMS (``18 px`` radius).

DeepPCB Generalization Benchmark
--------------------------------

On the full official ``test.txt`` split (``500`` defective + ``500`` healthy boards,
``stride = 8``, ratio filter ``0.002 / 0.998``, threshold ``0.90``):

.. list-table::
   :header-rows: 1
   :widths: 35 12 13 13 13 14

   * - Subset of ``unseen_test``
     - Boards
     - Precision
     - Recall
     - F1-score
     - FP / healthy
   * - All (``test.txt``)
     - 500
     - 78.6%
     - 84.8%
     - 81.6%
     - 1.23
   * - Shared families (7 groups)
     - 168
     - 86.9%
     - 78.4%
     - 82.4%
     - 0.24
   * - 100% Novel families (4 groups)
     - 332
     - 75.4%
     - 88.0%
     - 81.2%
     - 1.73
