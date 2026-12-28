aoi-pcb-inspector Documentation
===============================

**Template-free benchtop Automated Optical Inspection (AOI) station for bare Printed Circuit Boards**
combining an analog IR optical-barrier front-end, a parametric 3D-printed PLA rig,
an Arduino Nano 33 BLE Sense ``OV7675`` DVP streaming node, headless ImageJ Otsu
preprocessing, and an INT8-quantized ``Micro-CNN Large`` classifier.

Developed by **Michele Scarpetti** at *Alma Mater Studiorum — University of Bologna*
(Department of Physics and Astronomy "Augusto Righi") for the courses
*Electronics for Applied Physics* and *87948 — Software and Computing for Applied Physics*
(A.A. 2026/2027).

.. toctree::
   :maxdepth: 2
   :caption: Contents

   architecture
   hardware
   api

Quick Start
-----------

Install the package in editable mode and run the offline CLI verification tools:

.. code-block:: bash

   python -m pip install -r requirements-dev.txt
   python -m pip install --editable .

   aoi-pcb --help
   aoi-pcb drc
   python -m pytest -v --cov=aoi_pcb

Indices and Tables
------------------

* :ref:`genindex`
* :ref:`modindex`
* :ref:`search`
