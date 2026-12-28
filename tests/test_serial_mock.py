"""Mocked serial protocol, ImageJ bridge, reporting, and pipeline tests.

Exercises :mod:`aoi_pcb.serial_client`, :mod:`aoi_pcb.imagej_bridge`,
:mod:`aoi_pcb.reporting`, and :mod:`aoi_pcb.pipeline` completely offline
without requiring a physical Arduino board or local ImageJ installation.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from PIL import Image

from aoi_pcb.imagej_bridge import binarize_otsu_python, run_imagej
from aoi_pcb.pipeline import InspectionConfig, run_inspection
from aoi_pcb.reporting import render_report_image, save_report
from aoi_pcb.serial_client import (
    AOISerialClient,
    SerialPortProtocol,
    arduino_set_led,
    find_arduino_port,
)


class FakeSerialPort:
    """In-memory mock serial port implementing :class:`SerialPortProtocol`."""

    def __init__(self, rx_stream: bytes = b"", chunk_limit: int = 512) -> None:
        self._rx = bytearray(rx_stream)
        self._chunk_limit = chunk_limit
        self.tx_log: list[bytes] = []
        self.reset_count: int = 0
        self.closed: bool = False

    def reset_input_buffer(self) -> None:
        self.reset_count += 1

    def write(self, data: bytes) -> int:
        self.tx_log.append(bytes(data))
        return len(data)

    def readline(self) -> bytes:
        if not self._rx:
            return b""
        nl = self._rx.find(b"\n")
        if nl == -1:
            out = bytes(self._rx)
            self._rx.clear()
            return out
        out = bytes(self._rx[: nl + 1])
        del self._rx[: nl + 1]
        return out

    def read(self, size: int = 1) -> bytes:
        n = min(size, self._chunk_limit, len(self._rx))
        out = bytes(self._rx[:n])
        del self._rx[:n]
        return out

    def close(self) -> None:
        self.closed = True


# ------------------------------------------------------------------------------
# Serial client protocol tests
# ------------------------------------------------------------------------------
def test_fake_serial_satisfies_protocol() -> None:
    """FakeSerialPort adheres strictly to the runtime-checkable SerialPortProtocol."""
    assert isinstance(FakeSerialPort(), SerialPortProtocol)


def test_handshake_success_and_error_branches() -> None:
    """Verifies PING/PONG parsing on success, CAM_ERR, and malformed replies."""
    port_ok = FakeSerialPort(b"PONG,OV7675_V2,320,240\n")
    with AOISerialClient(port_ok) as client:
        assert client.handshake() == (320, 240)
    assert port_ok.tx_log == [b"PING\n"]
    assert port_ok.closed

    port_err = FakeSerialPort(b"PONG,CAM_ERR,0,0\n")
    with pytest.raises(RuntimeError, match="Handshake failed"):
        AOISerialClient(port_err).handshake()

    port_malformed = FakeSerialPort(b"PONG,OV7675_V2,320\n")
    with pytest.raises(RuntimeError, match="Malformed PONG"):
        AOISerialClient(port_malformed).handshake()


def test_capture_full_frame_framing_and_png_save(tmp_path: Path) -> None:
    """Verifies CAP framing (IMG_START + chunked payload + IMG_END) and PNG write."""
    w, h = 16, 12
    expected = np.arange(w * h, dtype=np.uint8).reshape((h, w))
    stream = f"IMG_START,{w},{h}\n".encode("ascii") + expected.tobytes() + b"IMG_END\n"
    port = FakeSerialPort(stream, chunk_limit=37)  # force multi-chunk reads
    out_png = tmp_path / "capture.png"

    frame = AOISerialClient(port).capture(out_png=out_png)
    assert port.tx_log == [b"CAP\n"]
    assert frame.shape == (h, w)
    assert np.array_equal(frame, expected)
    assert out_png.is_file()
    reloaded = np.array(Image.open(out_png).convert("L"), dtype=np.uint8)
    assert np.array_equal(reloaded, expected)


def test_capture_incomplete_frame_raises() -> None:
    """Truncated byte payload raises RuntimeError with exact byte count."""
    stream = b"IMG_START,10,10\n" + bytes(42)
    port = FakeSerialPort(stream)
    with pytest.raises(RuntimeError, match="Incomplete frame received: 42/100"):
        AOISerialClient(port).capture()


def test_capture_firmware_error_and_timeout() -> None:
    """Firmware ERR line raises RuntimeError; empty port raises TimeoutError."""
    port_err = FakeSerialPort(b"ERR,CAM_NOT_READY\n")
    with pytest.raises(RuntimeError, match="ERR,CAM_NOT_READY"):
        AOISerialClient(port_err).capture()

    port_silent = FakeSerialPort(b"")
    with pytest.raises(TimeoutError, match="IMG_START"):
        AOISerialClient(port_silent).capture(timeout_s=0.05)


def test_preview_and_led_commands() -> None:
    """Verifies PRV command and LED,PASS / LED,FAIL / LED,READY signaling."""
    payload = np.full((8, 10), 123, dtype=np.uint8)
    port = FakeSerialPort(
        b"IMG_START,10,8\n"
        + payload.tobytes()
        + b"IMG_END\n"
        + b"OK,LED_PASS\n"
        + b"OK,LED_FAIL\n"
        + b"OK,LED_READY\n"
    )
    client = AOISerialClient(port)
    prv = client.preview()
    assert prv.shape == (8, 10)
    assert client.set_led(True) == "OK,LED_PASS"
    assert client.set_led(False) == "OK,LED_FAIL"
    assert client.set_led("READY") == "OK,LED_READY"
    assert port.tx_log == [b"PRV\n", b"LED,PASS\n", b"LED,FAIL\n", b"LED,READY\n"]

    with pytest.raises(ValueError, match="Invalid LED state"):
        client.set_led("BLINK")

    assert arduino_set_led(None, True) is None


def test_find_arduino_port_detection() -> None:
    """Detects explicit port, Arduino VID 0x2341, usbmodem path, or raises."""
    assert find_arduino_port("/dev/cu.custom") == "/dev/cu.custom"

    fake_ports = [
        SimpleNamespace(device="/dev/cu.Bluetooth", description="BT", vid=0x0000),
        SimpleNamespace(device="/dev/cu.usbmodem1101", description="Nano 33 BLE", vid=0x2341),
    ]
    assert find_arduino_port(None, port_lister=lambda: fake_ports) == "/dev/cu.usbmodem1101"

    with pytest.raises(RuntimeError, match="not found"):
        find_arduino_port(None, port_lister=lambda: [])


# ------------------------------------------------------------------------------
# ImageJ bridge mock, reporting, and offline end-to-end pipeline tests
# ------------------------------------------------------------------------------
@dataclass
class _FakeCompletedProcess:
    returncode: int
    stdout: str = ""
    stderr: str = ""


def test_run_imagej_mock_success_and_failure(tmp_path: Path) -> None:
    """Verifies ImageJ batch argument formatting, mask parsing, and error handling."""
    in_png = tmp_path / "rect.png"
    out_mask = tmp_path / "mask.png"
    macro = tmp_path / "macro.ijm"
    macro.write_text("// stub", encoding="utf-8")
    Image.fromarray(np.full((64, 64), 200, dtype=np.uint8), mode="L").save(in_png)

    captured_cmd: list[str] = []

    def fake_ok_runner(cmd: list[str], capture_output: bool, text: bool) -> _FakeCompletedProcess:
        captured_cmd.extend(cmd)
        # Simulate ImageJ writing an inverted/grey mask
        arr = np.full((64, 64), 255, dtype=np.uint8)
        arr[:, 20:26] = 0
        Image.fromarray(arr, mode="L").save(out_mask)
        return _FakeCompletedProcess(returncode=0)

    mask = run_imagej(
        ij_cmd=["java", "-jar", "ij.jar"],
        in_png=in_png,
        out_mask=out_mask,
        polarity="dark_tracks",
        macro_path=macro,
        runner=fake_ok_runner,
    )
    assert "-batch" in captured_cmd
    assert f"{in_png};{out_mask};dark_tracks" in captured_cmd
    assert set(np.unique(mask).tolist()).issubset({0, 255})

    with pytest.raises(ValueError, match="Unsupported polarity"):
        run_imagej(["java"], in_png, out_mask, polarity="inverted", macro_path=macro)

    def fake_fail_runner(*args, **kwargs) -> _FakeCompletedProcess:
        return _FakeCompletedProcess(returncode=1, stderr="Java OOM")

    with pytest.raises(RuntimeError, match="ImageJ preprocessing failed"):
        run_imagej(["java"], in_png, tmp_path / "missing.png", macro_path=macro, runner=fake_fail_runner)


def test_binarize_otsu_python_and_reporting(tmp_path: Path) -> None:
    """Verifies pure-Python Otsu fallback polarity inversion and report rendering."""
    gray = np.full((100, 100), 235, dtype=np.uint8)
    gray[:, 30:38] = 25

    dark_mask = binarize_otsu_python(gray, polarity="dark_tracks")
    light_mask = binarize_otsu_python(gray, polarity="light_tracks")
    assert dark_mask[50, 34] == 0 and dark_mask[50, 80] == 255
    assert light_mask[50, 34] == 255 and light_mask[50, 80] == 0

    meta = {"angle": -4.5, "raw_side": 160, "out_side": 100}
    dets = [{"cx": 34, "cy": 50, "cls": 1, "label": "open", "conf": 0.95}]
    img_fail = render_report_image(gray, dark_mask, dets, meta)
    assert img_fail.mode == "RGB"
    assert img_fail.width > 600

    out_png = tmp_path / "annotated.png"
    save_report(gray, dark_mask, [], meta, out_png)
    assert out_png.is_file()


def test_pipeline_end_to_end_with_mock_serial_and_python_otsu(tmp_path: Path) -> None:
    """Runs the full 4-stage pipeline using a mocked Arduino stream + real INT8 model."""
    # Construct a 160x120 synthetic frame with a centered bright PCB card on dark sled
    frame = np.full((120, 160), 15, dtype=np.uint8)
    frame[20:100, 40:120] = 235
    frame[25:95, 55:60] = 25
    frame[25:95, 85:90] = 25

    stream = (
        b"PONG,OV7675_V2,160,120\n"
        b"IMG_START,160,120\n"
        + frame.tobytes()
        + b"IMG_END\n"
        + b"OK,LED_PASS\n"
        + b"OK,LED_FAIL\n"
    )
    port = FakeSerialPort(stream)
    client = AOISerialClient(port)

    cfg = InspectionConfig(
        output_dir=tmp_path / "out",
        target_px=100,
        stride=8,
        use_imagej=False,
    )
    res = run_inspection(cfg, serial_client=client)
    assert res.report_path.is_file()
    assert res.patches_evaluated > 0
    assert port.tx_log[0] == b"PING\n"
    assert port.tx_log[1] == b"CAP\n"
    assert port.tx_log[2] in (b"LED,PASS\n", b"LED,FAIL\n")
