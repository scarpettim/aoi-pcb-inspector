"""Decoupled USB-serial protocol client for the Arduino Nano 33 BLE Sense node.

Implements the ASCII + binary framing protocol spoken by
``firmware/aoi_node/aoi_node.ino`` over 115200 baud USB-CDC:

- ``PING`` -> ``PONG,OV7675_V2,320,240`` (or ``PONG,CAM_ERR,0,0``)
- ``CAP``  -> ``IMG_START,w,h\\n`` + ``w*h`` raw luminance bytes + ``IMG_END\\n``
- ``PRV``  -> ``IMG_START,160,120\\n`` + 19,200 bytes + ``IMG_END\\n``
- ``LED,PASS`` / ``LED,FAIL`` / ``LED,READY`` -> ``OK,LED_<STATE>``

The underlying serial port is typed via :class:`SerialPortProtocol` so that
every command, framing branch, and error path can be thoroughly tested with
in-memory mocks without physical Arduino hardware.

Author
------
Michele Scarpetti <scarpettim@gmail.com>
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

import numpy as np
import serial
from PIL import Image
from serial.tools import list_ports

__author__ = "Michele Scarpetti"
__email__ = "scarpettim@gmail.com"

logger = logging.getLogger(__name__)

BAUD_RATE: int = 115200
VALID_LED_STATES: tuple[str, ...] = ("PASS", "FAIL", "READY")


@runtime_checkable
class SerialPortProtocol(Protocol):
    """Minimal serial port interface required by :class:`AOISerialClient`."""

    def reset_input_buffer(self) -> None:
        """Discard unread bytes in the receive buffer."""

    def write(self, data: bytes) -> int | None:
        """Write raw bytes to the serial stream."""

    def readline(self) -> bytes:
        """Read bytes until a newline delimiter or timeout."""

    def read(self, size: int = 1) -> bytes:
        """Read up to ``size`` raw bytes from the serial stream."""

    def close(self) -> None:
        """Close the serial transport."""


def find_arduino_port(
    user_port: str | None = None,
    port_lister: Callable[[], list[Any]] | None = None,
) -> str:
    """Auto-detect the serial device path of an Arduino Nano 33 BLE Sense.

    Parameters
    ----------
    user_port : str or None, optional
        Explicit port path (e.g., ``/dev/cu.usbmodem1101`` or ``COM4``). When
        provided, returned unchanged.
    port_lister : callable or None, optional
        Custom port-enumeration callable (defaults to
        :func:`serial.tools.list_ports.comports`), injectable for testing.

    Returns
    -------
    str
        Serial port device string.

    Raises
    ------
    RuntimeError
        If no Arduino device is detected among available serial ports.
    """
    if user_port:
        return user_port
    lister = port_lister if port_lister is not None else list_ports.comports
    for port in lister():
        desc = getattr(port, "description", "") or ""
        device = getattr(port, "device", "") or ""
        vid = getattr(port, "vid", None)
        if vid == 0x2341 or "Arduino" in desc or "usbmodem" in device:
            logger.debug("Detected Arduino serial port: %s (%s)", device, desc)
            return str(device)
    raise RuntimeError(
        "Arduino Nano 33 BLE Sense not found (check USB connection or close Serial Monitor)."
    )


class AOISerialClient:
    """High-level client for the ``aoi_node.ino`` serial framing protocol.

    Parameters
    ----------
    port : SerialPortProtocol
        An open serial transport object implementing :class:`SerialPortProtocol`.

    Examples
    --------
    >>> # With a live port:
    >>> # with AOISerialClient.open("/dev/cu.usbmodem101") as client:
    >>> #     w, h = client.handshake()
    >>> #     frame = client.capture()
    >>> #     client.set_led("PASS")
    """

    def __init__(self, port: SerialPortProtocol) -> None:
        self._port = port

    @classmethod
    def open(
        cls,
        port_name: str | None = None,
        baud_rate: int = BAUD_RATE,
        timeout: float = 5.0,
        settle_seconds: float = 1.0,
    ) -> AOISerialClient:
        """Open a hardware USB-serial connection to the Arduino AOI node.

        Parameters
        ----------
        port_name : str or None, optional
            Explicit serial port path. Auto-detected when ``None``.
        baud_rate : int, optional
            Baud rate (default ``115200``).
        timeout : float, optional
            Read timeout in seconds (default ``5.0``).
        settle_seconds : float, optional
            Delay after opening the port to allow USB-CDC reset settle
            (default ``1.0``).

        Returns
        -------
        AOISerialClient
            Connected client instance.
        """
        device = find_arduino_port(port_name)
        ser = serial.Serial(device, baud_rate, timeout=timeout)
        if settle_seconds > 0.0:
            time.sleep(settle_seconds)
        return cls(ser)

    def close(self) -> None:
        """Close the underlying serial port."""
        self._port.close()

    def __enter__(self) -> AOISerialClient:
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()

    def handshake(self) -> tuple[int, int]:
        """Perform the ``PING`` / ``PONG`` camera readiness handshake.

        Returns
        -------
        tuple of (int, int)
            Reported inspection capture resolution ``(width, height)``,
            typically ``(320, 240)``.

        Raises
        ------
        RuntimeError
            If the node returns an unexpected reply or reports a camera error.
        """
        self._port.reset_input_buffer()
        self._port.write(b"PING\n")
        reply = self._port.readline().decode("utf-8", errors="ignore").strip()
        if not reply.startswith("PONG,OV7675_"):
            raise RuntimeError(
                f"Handshake failed (received: '{reply}'). "
                "Upload aoi_node.ino v2 and close any open Serial Monitor."
            )
        parts = reply.split(",")
        if len(parts) < 4:
            raise RuntimeError(f"Malformed PONG frame: '{reply}'.")
        w, h = int(parts[2]), int(parts[3])
        logger.info("Arduino ready -> %s", reply)
        return w, h

    def capture(
        self,
        out_png: Path | None = None,
        timeout_s: float = 6.0,
        command: bytes = b"CAP\n",
    ) -> np.ndarray:
        """Acquire a grayscale frame using ``CAP`` (320x240) or ``PRV`` (160x120).

        Parameters
        ----------
        out_png : pathlib.Path or None, optional
            If provided, saves the raw captured grayscale image to this PNG path.
        timeout_s : float, optional
            Maximum wait time in seconds for the ``IMG_START`` header
            (default ``6.0``).
        command : bytes, optional
            Wire command to send (default ``b"CAP\\n"``).

        Returns
        -------
        numpy.ndarray
            2D ``uint8`` luminance frame of shape ``(H, W)``.

        Raises
        ------
        RuntimeError
            If the node replies with ``ERR,...`` or transmits fewer than
            ``W * H`` payload bytes.
        TimeoutError
            If ``IMG_START`` is not received within ``timeout_s`` seconds.
        """
        self._port.reset_input_buffer()
        t0 = time.perf_counter()
        self._port.write(command)

        w = h = 0
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            line = self._port.readline().decode("utf-8", errors="ignore").strip()
            if line.startswith("IMG_START"):
                parts = line.split(",")
                w, h = (int(parts[1]), int(parts[2])) if len(parts) >= 3 else (160, 120)
                break
            if line.startswith("ERR,"):
                raise RuntimeError(f"Arduino capture error: {line}")
            if not line:
                # Avoid busy-spinning forever on a dead mock port returning b"".
                continue
        else:
            raise TimeoutError(f"Timeout waiting for IMG_START after {timeout_s:.1f}s.")

        nbytes = w * h
        raw = bytearray()
        while len(raw) < nbytes:
            chunk = self._port.read(nbytes - len(raw))
            if not chunk:
                break
            raw.extend(chunk)
        end_marker = self._port.readline().decode("utf-8", errors="ignore").strip()

        if len(raw) != nbytes:
            raise RuntimeError(f"Incomplete frame received: {len(raw)}/{nbytes} bytes.")

        arr = np.frombuffer(bytes(raw), dtype=np.uint8).reshape((h, w)).copy()
        if out_png is not None:
            out_png.parent.mkdir(parents=True, exist_ok=True)
            Image.fromarray(arr, mode="L").save(out_png)

        logger.info(
            "Captured %dx%d frame in %.2fs | std=%.1f | end=%s",
            w,
            h,
            time.perf_counter() - t0,
            float(arr.std()),
            end_marker or "<none>",
        )
        return arr

    def preview(self, out_png: Path | None = None, timeout_s: float = 6.0) -> np.ndarray:
        """Acquire a fast ``160x120`` preview frame via the ``PRV`` command."""
        return self.capture(out_png=out_png, timeout_s=timeout_s, command=b"PRV\n")

    def set_led(self, state: str | bool) -> str:
        """Update the Arduino RGB and external status LEDs.

        Parameters
        ----------
        state : {"PASS", "FAIL", "READY"} or bool
            Target LED state. Boolean ``True`` maps to ``"PASS"`` (green) and
            ``False`` maps to ``"FAIL"`` (red).

        Returns
        -------
        str
            Acknowledgment line returned by the firmware (e.g., ``"OK,LED_PASS"``).

        Raises
        ------
        ValueError
            If a string state other than ``PASS``, ``FAIL``, or ``READY`` is passed.
        """
        if isinstance(state, bool):
            token = "PASS" if state else "FAIL"
        else:
            token = state.upper()
            if token not in VALID_LED_STATES:
                raise ValueError(
                    f"Invalid LED state '{state}'; expected one of {VALID_LED_STATES}."
                )

        self._port.write(f"LED,{token}\n".encode("ascii"))
        reply = self._port.readline().decode("utf-8", errors="ignore").strip()
        logger.info("Arduino LED -> %s (%s)", token, reply)
        return reply


def arduino_handshake(ser: SerialPortProtocol) -> tuple[int, int]:
    """Functional wrapper around :meth:`AOISerialClient.handshake`."""
    return AOISerialClient(ser).handshake()


def arduino_capture(ser: SerialPortProtocol, out_png: Path | None = None) -> np.ndarray:
    """Functional wrapper around :meth:`AOISerialClient.capture`."""
    return AOISerialClient(ser).capture(out_png=out_png)


def arduino_set_led(ser: SerialPortProtocol | None, is_pass: bool) -> str | None:
    """Functional wrapper around :meth:`AOISerialClient.set_led` (no-op if ``ser is None``)."""
    if ser is None:
        return None
    return AOISerialClient(ser).set_led(is_pass)
