# Technical Bill of Materials (BOM) — Analog IR Front-End (`PP-UM2 v4`)

All components mounted on the half-size `PP-UM2` perfboard (`28.0 × 73.5 mm`, `10 × 27` grid, `2.54 mm` pitch) are standard **Through-Hole Technology (THT)** parts operating from a single `V_DD = 3.3 V` supply drawn from the Arduino TinyML Shield Grove `A6/A7` port. Only **three resistor values** (`220 Ω`, `1 kΩ`, `10 kΩ`) are required across the entire circuit.

| Part Number / Code | Component Description | Qty | Circuit Role | Official Datasheet / Reference |
| :--- | :--- | :---: | :--- | :--- |
| `TCST1103` | Vishay transmissive optical sensor (IR LED 950 nm + NPN phototransistor, `3.1 mm` gap) | 1 | Sled end-stop presence detection | [Vishay Doc. 83764](https://www.vishay.com/docs/83764/tcst1103.pdf) |
| `MCP6002-I/P` | Microchip dual 1 MHz Rail-to-Rail I/O Op-Amp, DIP-8 (+ 8-pin IC socket) | 1 | `U1A`: TIA; `U1B`: inverting Schmitt trigger | [Microchip DS20001733L](https://www.microchip.com/en-us/product/MCP6002) |
| `RKT6V-10K` | Horizontal single-turn trimmer potentiometer, `10 kΩ`, triangular `5 × 5 mm` footprint | 1 | Adjustable comparator reference `V_ref` | Standard 6 mm horizontal trimmer |
| `FG28X5R1H105KRT06` | TDK MLCC ceramic capacitor, `1.0 µF`, `50 V`, X5R, non-polarized, `5.0 mm` lead pitch | 1 | `C_filt` in RC low-pass filter (`f_c = 15.9 Hz`) | [TDK FG Series](https://product.tdk.com/en/search/capacitor/ceramic/lead-mlcc/info?part_no=FG28X5R1H105KRT06) |
| `K104K15X7RF5TH5` | Vishay MLCC ceramic capacitor, `100 nF`, `50 V`, X7R, `2.54 mm` pitch | 2 | `C_dec` (`P8–P4` decoupling) & `C_bias` (`V_bias` bypass) | [Vishay K-Series](https://www.vishay.com/docs/45171/kseries.pdf) |
| `CF1/4W-220R` | Carbon film axial resistor, `220 Ω`, `0.25 W`, 5% | 5 | `R_IR` (1×) + green/red status LED series pairs (`2×220 Ω = 440 Ω` each) | Standard 0.25 W THT resistor |
| `CF1/4W-1K` | Carbon film axial resistor, `1.0 kΩ`, `0.25 W`, 5% | 1 | `R_f` TIA transimpedance gain (optional parallel pair for `500 Ω` anti-saturation) | Standard 0.25 W THT resistor |
| `CF1/4W-10K` | Carbon film axial resistor, `10 kΩ`, `0.25 W`, 5% | 8 | `V_bias` divider (`3+1`), `R_filt` (`1`), Schmitt hysteresis `R_h` (`3` in series = `30 kΩ`) | Standard 0.25 W THT resistor |
| `L-53GD` / `L-53ID` | Kingbright `5 mm` diffused LED, Green (`V_F ≈ 2.1 V`) / Red (`V_F ≈ 1.9 V`) | 1 + 1 | Front-panel `PASS` (green) and `SCARTO` (red) indicators | [Kingbright L-53GD / L-53ID](https://www.kingbrightusa.com/) |
| `ZL265-4SG` | 4-pin female connector housing, `2.00 mm` pitch (Grove compatible) | 2 | Shield connections (`A6/A7` 4-wire + `D11` trigger 1-wire) | Standard 2.00 mm Grove header |
| `PH1-40` | Male breakaway pin header strip, `2.54 mm` pitch (cut to 15 pins total) | 15 pins | Headers `J1` (5), `J2` (3), `J3` (3) and gold test points `TP1–TP4` (4) | Standard 2.54 mm pin header |
| `PP-UM2` | Single-sided FR4 universal perfboard, cut in half (`28.0 × 73.5 mm`, `10 × 27` grid) | 1/2 | Mechanical & electrical carrier mounted on 3D column via two M3 spacers | Standard 2.54 mm FR4 perfboard |

## Nominal Electrical Design Targets (`V_DD = 3.30 V`)

- **IR LED forward current:** `I_F = (3.30 - 1.10) / 220 = 10.0 mA` (`22.0 mW` dissipation in `R_IR`).
- **TIA bias (`V_CE`):** `V_bias = 3.30 × 10k / (30k + 10k) = 0.825 V` (places the phototransistor on the linear `I_C(V_CE)` plateau).
- **TIA output (`TP1`):** `0.825 V` dark (fin inserted) vs `1.825 V` (min CTR 10%) / `2.725 V` (typ CTR 19%) / `3.225 V` (high CTR 24%) open slot.
- **RC low-pass filter (`TP2`):** `f_c = 1 / (2π · 10 kΩ · 1.0 µF) = 15.92 Hz` (`-16.1 dB` attenuation of 100 Hz room-lighting flicker).
- **Inverting Schmitt trigger (`TP3` / `D11`):** at `V_ref = 1.80 V` with `R_h = 30 kΩ`, `V_TL = 1.664 V`, `V_TH = 1.913 V`, hysteresis `ΔV_H = 249 mV`, rail-to-rail output `0.02 V` (`LOW`) / `3.28 V` (`HIGH`).
- **Status LED currents:** `I_LED,G ≈ 2.73 mA`, `I_LED,R ≈ 3.18 mA` (well within the `5.0 mA` standard-drive limit of the `nRF52840` GPIO pins).

## Mechanical & Wiring Verification

Run the automated Design Rule Check directly from Python or the package CLI:

```bash
python3 hardware/circuit_ir/drc.py
# or after installing the package:
aoi-pcb drc
```

Verified result on `PP-UM2 v4`: **60 pins**, **0 pin collisions**, **0 body overlaps**, **0 copper shorts**, **19/19 electrical nets connected**.
