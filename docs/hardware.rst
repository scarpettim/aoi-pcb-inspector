Hardware Subsystems (3D Rig & Analog IR Front-End)
==================================================

Parametric 3D Mechanical Rig (v11)
----------------------------------

Generated purely in Python using NumPy (``hardware/rig_3d/generate_rig_3d_v11.py``),
the benchtop structure consists of five watertight binary ``.stl`` parts printed flat
in PLA with **zero supports** and **zero printed threads** (standard ``M3`` bolts and
external hex nuts throughout):

- **Total solid volume:** ``160.3 cm^3`` (``~139.1 g`` PLA at 3 perimeters, 20% infill;
  ``-33.6%`` filament reduction vs v9).
- **Working distance:** ``130.0 mm`` lens-to-PCB surface, yielding a ``118.9 x 89.1 mm``
  field of view (``~161 x 161 px`` on ``60 x 60 mm`` test cards).
- **Optical barrier coupling:** Solid ``1.6 mm`` floor cradle for the Vishay ``TCST1103``
  (optical axis at ``Z = 7.55 mm``) paired with a flat clip-in sled fin (``1.8 mm`` thick,
  mid-plane ``Z = 7.60 mm``) requiring zero mid-air gluing.

Analog IR Front-End (``PP-UM2 v4``)
-----------------------------------

Implemented in Through-Hole Technology (THT) on a half-size ``PP-UM2`` FR4 perfboard
(``28.0 x 73.5 mm``, ``10 x 27`` grid at ``2.54 mm`` pitch) powered from a single
:math:`V_{\text{DD}} = 3.30\,\text{V}` supply using only three resistor values
(``220 Ohm``, ``1 kOhm``, ``10 kOhm``):

1. **IR Emitter Current (``TCST1103``):**

   .. math::

      I_F = \frac{V_{\text{DD}} - V_F}{R_{\text{IR}}} = \frac{3.30 - 1.10}{220} = 10.0\,\text{mA}

2. **Virtual-Ground Bias & Transimpedance Amplifier (``MCP6002-A``):**

   .. math::

      V_{\text{bias}} = V_{\text{DD}} \frac{10\,\text{k}\Omega}{30\,\text{k}\Omega + 10\,\text{k}\Omega} = 0.825\,\text{V},
      \qquad
      V_{\text{OUT1}} = V_{\text{bias}} + I_C R_f

3. **First-Order RC Low-Pass Filter (100 Hz Flicker Rejection):**

   .. math::

      f_c = \frac{1}{2\pi R_{\text{filt}} C_{\text{filt}}} = \frac{1}{2\pi \cdot 10\,\text{k}\Omega \cdot 1.0\,\mu\text{F}} \approx 15.9\,\text{Hz}
      \quad (-16.1\,\text{dB at } 100\,\text{Hz})

4. **Inverting Schmitt Trigger (``MCP6002-B``):**
   At :math:`V_{\text{ref}} = 1.80\,\text{V}` (``RKT6V-10K``) with :math:`R_h = 30\,\text{k}\Omega`:

   .. math::

      V_{\text{TL}} = 1.664\,\text{V}, \qquad V_{\text{TH}} = 1.913\,\text{V}, \qquad \Delta V_H \approx 249\,\text{mV}

5. **Status LEDs (``L-53GD`` / ``L-53ID``):**
   Limited by ``440 Ohm`` (``2 x 220 Ohm``) to :math:`I_{\text{LED,G}} \approx 2.73\,\text{mA}`
   and :math:`I_{\text{LED,R}} \approx 3.18\,\text{mA}` (within the ``5 mA`` ``nRF52840``
   standard-drive limit).

Automated Design Rule Check (DRC)
---------------------------------

The perfboard layout is programmatically verified by ``hardware/circuit_ir/drc.py``
(exposed via ``aoi-pcb drc`` and ``tests/test_circuit_drc.py``), guaranteeing
**60 pins**, **0 pin collisions**, **0 physical body overlaps**, **0 bottom-layer
copper shorts**, and **19/19 connected nets**.
