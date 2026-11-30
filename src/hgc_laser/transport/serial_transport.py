from __future__ import annotations

from .base import Transport, TransportError
from ..session import SerialConfig

try:
    import serial  # type: ignore
except Exception:
    serial = None


class SerialTransport(Transport):
    """Concrete serial-port transport using pyserial."""

    def __init__(self, config: SerialConfig) -> None:
        self._config = config
        self._port = None

    def open(self) -> None:
        if self._port is not None and self._port.is_open:
            return
        if serial is None:
            raise TransportError("pyserial is required; install with: pip install pyserial")
        try:
            self._port = serial.Serial(
                port=self._config.port,
                baudrate=self._config.baudrate,
                bytesize=self._config.bytesize,
                parity=self._config.parity,
                stopbits=self._config.stopbits,
                timeout=self._config.timeout,
            )
        except Exception as exc:
            raise TransportError(f"Failed to open serial port: {exc}") from exc

    def close(self) -> None:
        if self._port is None:
            return
        try:
            self._port.close()
        except Exception as exc:
            raise TransportError(f"Failed to close serial port: {exc}") from exc

    def write(self, payload: bytes) -> None:
        if not self.is_open:
            raise TransportError("Serial port is not open")
        written = self._port.write(payload)
        if written != len(payload):
            raise TransportError(f"Short write: {written}/{len(payload)} bytes")

    def read(self, size: int) -> bytes:
        if not self.is_open:
            raise TransportError("Serial port is not open")
        buf = bytearray()
        while len(buf) < size:
            chunk = self._port.read(size - len(buf))
            if not chunk:
                # pyserial returns b'' on a true timeout — no more data coming
                break
            buf.extend(chunk)
        if len(buf) != size:
            raise TransportError(f"Read timeout: expected {size} bytes, got {len(buf)}")
        return bytes(buf)

    def flush_input(self) -> None:
        if self._port and self._port.is_open:
            self._port.reset_input_buffer()

    @property
    def is_open(self) -> bool:
        return bool(self._port and self._port.is_open)
