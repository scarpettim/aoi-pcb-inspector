"""Automated Design Rule Check (DRC) and analytical tests for PP-UM2 v4.

Imports ``hardware/circuit_ir/drc.py`` directly and verifies:
- 0 pin collisions, 0 M3 keep-out violations, 60 populated pins in bounds.
- 0 physical 2D component body overlaps.
- 0 bottom-layer copper short circuits across distinct nets.
- 19/19 electrical nets fully connected.
- All analytical equations of the 3.3 V analog IR front-end against design specs.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

REPO_ROOT = Path(__file__).resolve().parents[1]
DRC_PATH = REPO_ROOT / "hardware" / "circuit_ir" / "drc.py"


def _load_drc_module():
    spec = importlib.util.spec_from_file_location("aoi_pp_um2_drc", DRC_PATH)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["aoi_pp_um2_drc"] = mod
    spec.loader.exec_module(mod)
    return mod


drc = _load_drc_module()


def test_pp_um2_v4_drc_passes_zero_violations_all_19_nets() -> None:
    """Real topological & physical DRC passes with 0 errors and 19/19 nets connected."""
    report = drc.run_drc()
    assert report.pin_count == 60
    assert report.net_count == 19
    assert report.connected_nets == 19
    assert report.pin_collisions == []
    assert report.body_overlaps == []
    assert report.short_circuits == []
    assert report.disconnected_nets == []
    assert report.passed is True


def test_analog_frontend_nominal_equations() -> None:
    """Verifies I_F, V_bias, V_OUT1, f_c, 100 Hz rejection, Schmitt, and LED currents."""
    # Stage 1: TCST1103 IR emitter current (Eq. 1)
    i_f = drc.ir_led_current(vdd=3.30, vf=1.10, r_ir=220.0)
    assert i_f == pytest.approx(0.010, abs=1e-6)  # 10.0 mA

    # Stage 2: V_bias virtual-ground divider and TIA output (Eq. 3 & 4)
    v_bias = drc.vbias_voltage(vdd=3.30, r_top=30_000.0, r_bot=10_000.0)
    assert v_bias == pytest.approx(0.825, abs=1e-6)
    assert drc.tia_output_voltage(v_bias, ic_amp=0.0, r_f=1000.0) == pytest.approx(0.825, abs=1e-6)
    assert drc.tia_output_voltage(v_bias, ic_amp=i_f * 0.10, r_f=1000.0) == pytest.approx(1.825, abs=1e-6)
    assert drc.tia_output_voltage(v_bias, ic_amp=i_f * 0.19, r_f=1000.0) == pytest.approx(2.725, abs=1e-6)
    assert drc.tia_output_voltage(v_bias, ic_amp=i_f * 0.24, r_f=1000.0) == pytest.approx(3.225, abs=1e-6)
    # Saturation clipping at MCP6002 V_OH = 3.28 V
    assert drc.tia_output_voltage(v_bias, ic_amp=i_f * 0.30, r_f=1000.0) == pytest.approx(3.28, abs=1e-6)

    # Stage 3: RC low-pass filter (Eq. 5)
    fc = drc.rc_cutoff_frequency(r_filt=10_000.0, c_filt=1.0e-6)
    assert fc == pytest.approx(15.9155, abs=1e-3)
    atten_100 = drc.rc_attenuation_db(100.0, fc)
    assert atten_100 == pytest.approx(-16.07, abs=0.05)

    # Stage 4: Inverting Schmitt trigger thresholds (Eq. 6)
    v_tl, v_th, dvh = drc.schmitt_thresholds(
        v_ref=1.80, vdd=3.30, r_pot=10_000.0, r_h=30_000.0, v_ol=0.02, v_oh=3.28
    )
    assert v_tl == pytest.approx(1.664, abs=0.002)
    assert v_th == pytest.approx(1.913, abs=0.002)
    assert dvh == pytest.approx(0.249, abs=0.002)
    # Thresholds sit cleanly inside the nominal [0.825 V, 2.725 V] swing
    assert 0.825 < v_tl < v_th < 2.725

    # Stage 5: External 5 mm status LED currents within nRF52840 5 mA standard drive limit
    i_green = drc.status_led_current(vdd=3.30, vf=2.10, r_led=440.0)
    i_red = drc.status_led_current(vdd=3.30, vf=1.90, r_led=440.0)
    assert i_green * 1e3 == pytest.approx(2.727, abs=0.01)
    assert i_red * 1e3 == pytest.approx(3.182, abs=0.01)
    assert i_green < 0.005 and i_red < 0.005


@given(v_ref=st.floats(min_value=0.30, max_value=3.00, allow_nan=False, allow_infinity=False))
@settings(max_examples=40)
def test_schmitt_thresholds_ordering_property(v_ref: float) -> None:
    """Property test: V_OL < V_TL < V_ref < V_TH < V_OH for any trimmer setting."""
    v_ol, v_oh = 0.02, 3.28
    v_tl, v_th, dvh = drc.schmitt_thresholds(v_ref=v_ref, v_ol=v_ol, v_oh=v_oh)
    assert v_ol < v_tl < v_ref < v_th < v_oh
    assert dvh == pytest.approx(v_th - v_tl, abs=1e-12)
    assert dvh > 0.0
