from __future__ import annotations

import os
import struct
import time
from collections.abc import Generator
from dataclasses import dataclass

from .session import SerialConfig
from .transport import SerialTransport, TransportError
from .protocol.modbus_rtu_codec import (
    build_read_holding_registers,
    build_write_multiple_registers,
    parse_read_holding_registers_response,
    parse_write_multiple_registers_response,
    ModbusCodecError,
)
from .protocol.commands import (
    REG_MEASUREMENT,
    REG_SENSOR_ADDRESS,
    REG_BAUD_RATE,
    REG_LASER_STATE,
    REG_PRECISION_MODE,
    LASER_ON,
    LASER_OFF,
    PRECISION_NAME_MAP,
    BAUD_CODE_MAP,
)


# ---------------------------------------------------------------------------
# Public result type
# ---------------------------------------------------------------------------

@dataclass(slots=True)
class MeasurementResult:
    """A single displacement measurement.

    Attributes:
        displacement_um: Signed displacement in micrometres (µm).
        displacement_mm: Displacement in millimetres (float).
    """
    displacement_um: int

    @property
    def displacement_mm(self) -> float:
        return self.displacement_um / 1000.0

    def __repr__(self) -> str:
        return f"MeasurementResult({self.displacement_um} µm / {self.displacement_mm:.3f} mm)"


# ---------------------------------------------------------------------------
# Low-level client
# ---------------------------------------------------------------------------

class HgcModbusClient:
    """Low-level Modbus RTU client for HG-C laser displacement sensors.

    Responsible for raw frame building, sending, and parsing. Use
    :class:`LaserDevice` for a higher-level API.

    Args:
        config: Serial port and Modbus configuration.
    """

    # FC03 response sizes for common read quantities
    _FC03_RESPONSE_SIZE = {1: 7, 2: 9}
    _FC10_RESPONSE_SIZE = 8

    def __init__(self, config: SerialConfig) -> None:
        self._config = config
        self._transport = SerialTransport(config)

    @classmethod
    def from_env(cls, port: str | None = None) -> "HgcModbusClient":
        """Create an instance from environment variables.

        Environment variables (all optional):
        - ``HGC_LASER_PORT``      serial port, e.g. ``COM4``
        - ``HGC_LASER_BAUD``      baud rate, default 115200
        - ``HGC_LASER_SLAVE_ID``  Modbus slave address, default 1
        """
        config = SerialConfig(
            port=port or os.environ.get("HGC_LASER_PORT", "COM1"),
            baudrate=int(os.environ.get("HGC_LASER_BAUD", "115200")),
            slave_id=int(os.environ.get("HGC_LASER_SLAVE_ID", "1")),
        )
        return cls(config)

    # ---- context manager ----

    def __enter__(self) -> "HgcModbusClient":
        self.open()
        return self

    def __exit__(self, *_) -> None:
        self.close()

    def open(self) -> None:
        self._transport.open()

    def close(self) -> None:
        self._transport.close()

    # ---- raw I/O ----

    def _read_registers(self, address: int, quantity: int) -> list[int]:
        frame = build_read_holding_registers(self._config.slave_id, address, quantity)
        self._transport.write(frame)
        response_size = self._FC03_RESPONSE_SIZE.get(quantity, 5 + quantity * 2)
        try:
            raw = self._transport.read(response_size)
            return parse_read_holding_registers_response(raw).values
        except (ModbusCodecError, TransportError):
            self._transport.flush_input()
            raise

    def _write_registers(self, address: int, values: list[int]) -> None:
        frame = build_write_multiple_registers(self._config.slave_id, address, values)
        self._transport.write(frame)
        try:
            raw = self._transport.read(self._FC10_RESPONSE_SIZE)
            parse_write_multiple_registers_response(raw)
        except (ModbusCodecError, TransportError):
            self._transport.flush_input()
            raise

    # ---- register-level operations ----

    def read_measurement_raw(self) -> int:
        """Read raw displacement as signed int32 (µm)."""
        values = self._read_registers(REG_MEASUREMENT, 2)
        combined = (values[0] << 16) | values[1]
        return struct.unpack(">i", struct.pack(">I", combined))[0]

    def read_laser_state(self) -> int:
        """Return current laser state: 0=ON, 1=OFF."""
        return self._read_registers(REG_LASER_STATE, 1)[0]

    def read_precision_mode(self) -> int:
        """Return precision mode code (0=low-speed-high-precision, 1=standard, 2=high-speed)."""
        return self._read_registers(REG_PRECISION_MODE, 1)[0]

    def set_laser_state(self, state: int) -> None:
        """Write laser state. Use ``LASER_ON`` or ``LASER_OFF`` constants."""
        self._write_registers(REG_LASER_STATE, [state])

    def set_precision_mode(self, mode: int) -> None:
        """Write precision mode code."""
        self._write_registers(REG_PRECISION_MODE, [mode])

    def read_address(self) -> int:
        """Read the current Modbus slave address from register 0x0001."""
        return self._read_registers(REG_SENSOR_ADDRESS, 1)[0]

    def write_address(self, new_address: int) -> None:
        """Write a new Modbus slave address to register 0x0001.

        Args:
            new_address: New slave address, 1–247.

        Note:
            A power-cycle of the sensor is required before it responds
            on the new address.
        """
        if not 1 <= new_address <= 247:
            raise ValueError(f"Invalid slave address: {new_address!r}. Must be 1–247.")
        self._write_registers(REG_SENSOR_ADDRESS, [new_address])

    def read_baud_code(self) -> int:
        """Read the baud-rate code from register 0x0002 (0=9600 … 4=115200)."""
        return self._read_registers(REG_BAUD_RATE, 1)[0]

    def write_baud_code(self, code: int) -> None:
        """Write a baud-rate code to register 0x0002.

        Args:
            code: Baud code 0–4 (0=9600, 1=19200, 2=38400, 3=57600, 4=115200).

        Note:
            A power-cycle of the sensor is required before it communicates
            at the new baud rate.
        """
        if code not in BAUD_CODE_MAP:
            raise ValueError(f"Invalid baud code: {code!r}. Valid codes: {sorted(BAUD_CODE_MAP)}")
        self._write_registers(REG_BAUD_RATE, [code])


# ---------------------------------------------------------------------------
# High-level device API
# ---------------------------------------------------------------------------

class LaserDevice:
    """High-level interface for a single HG-C laser displacement sensor.

    Example::

        from hgc_laser import LaserDevice, SerialConfig
        with LaserDevice(SerialConfig(port="COM4")) as dev:
            dev.laser_on()
            result = dev.measure()
            print(result.displacement_mm)

    Args:
        config: Serial port and Modbus configuration.
    """

    def __init__(self, config: SerialConfig) -> None:
        self._client = HgcModbusClient(config)

    @classmethod
    def from_env(cls, port: str | None = None) -> "LaserDevice":
        """Create from environment variables (same vars as :meth:`HgcModbusClient.from_env`)."""
        c = HgcModbusClient.from_env(port=port)
        obj = cls.__new__(cls)
        obj._client = c
        return obj

    def __enter__(self) -> "LaserDevice":
        self._client.open()
        return self

    def __exit__(self, *_) -> None:
        self._client.close()

    def open(self) -> None:
        self._client.open()

    def close(self) -> None:
        self._client.close()

    # ---- sensor API ----

    def measure(self) -> MeasurementResult:
        """Read a single displacement measurement."""
        um = self._client.read_measurement_raw()
        return MeasurementResult(displacement_um=um)

    def laser_on(self) -> None:
        """Enable laser emission."""
        self._client.set_laser_state(LASER_ON)

    def laser_off(self) -> None:
        """Disable laser emission."""
        self._client.set_laser_state(LASER_OFF)

    def is_laser_on(self) -> bool:
        """Return True if laser is currently emitting."""
        return self._client.read_laser_state() == LASER_ON

    def set_precision_mode(self, mode: str) -> None:
        """Set precision mode by name.

        Valid values: ``"low_speed_high_precision"``, ``"standard"``, ``"high_speed"``.
        """
        if mode not in PRECISION_NAME_MAP:
            raise ValueError(f"Unknown precision mode: {mode!r}. Valid: {list(PRECISION_NAME_MAP)}")
        self._client.set_precision_mode(PRECISION_NAME_MAP[mode])

    @property
    def raw_client(self) -> HgcModbusClient:
        """Access the underlying low-level client."""
        return self._client

    # ---- address management ----

    def get_address(self) -> int:
        """Read the current Modbus slave address stored in the sensor."""
        return self._client.read_address()

    def set_address(self, new_address: int) -> None:
        """Change the sensor's Modbus slave address.

        Args:
            new_address: Target address, 1–247.

        Note:
            The sensor must be power-cycled after this call before it will
            respond on the new address.
        """
        self._client.write_address(new_address)

    # ---- baud rate management ----

    def get_baud(self) -> int:
        """Read the sensor's current baud rate (decoded from baud code register).

        Returns:
            Baud rate as an integer, e.g. 115200.

        Raises:
            ValueError: If the sensor returns an unrecognised baud code.
        """
        code = self._client.read_baud_code()
        if code not in BAUD_CODE_MAP:
            raise ValueError(f"Unknown baud code from sensor: {code!r}")
        return BAUD_CODE_MAP[code]

    def set_baud(self, baud: int) -> None:
        """Change the sensor's baud rate.

        Args:
            baud: Target baud rate. Supported values: 9600, 19200, 38400,
                  57600, 115200.

        Note:
            The sensor must be power-cycled after this call before it will
            communicate at the new baud rate.

        Raises:
            ValueError: If *baud* is not a supported rate.
        """
        reverse = {v: k for k, v in BAUD_CODE_MAP.items()}
        if baud not in reverse:
            raise ValueError(
                f"Unsupported baud rate: {baud}. Supported: {sorted(reverse)}"
            )
        self._client.write_baud_code(reverse[baud])

    # ---- continuous (polling) output ----

    def stream(
        self,
        interval_s: float = 0.1,
        count: int | None = None,
    ) -> Generator[MeasurementResult, None, None]:
        """Yield measurements at *interval_s* second intervals.

        This is a software-polling stream: the method polls the sensor over
        Modbus RTU and yields one :class:`MeasurementResult` per poll cycle.

        Args:
            interval_s: Delay between polls in seconds (default 0.1 s = 10 Hz).
            count:       Total number of samples to yield.  ``None`` means
                         stream indefinitely until the caller stops iterating.

        Yields:
            :class:`MeasurementResult` for each measurement.

        Example::

            with LaserDevice(SerialConfig(port="COM4")) as dev:
                for sample in dev.stream(interval_s=0.05, count=100):
                    print(sample.displacement_mm)
        """
        emitted = 0
        while count is None or emitted < count:
            yield self.measure()
            emitted += 1
            if count is None or emitted < count:
                time.sleep(interval_s)
