"""HG-C laser displacement sensor register map.

Evidence: HG-C series manual (Modbus RTU section) + LaserPoint.exe string analysis.
All addresses are Modbus holding-register addresses (FC03 read / FC10 write).
"""
from __future__ import annotations

# ---------------------------------------------------------------------------
# Register addresses
# ---------------------------------------------------------------------------

REG_MEASUREMENT = 0x0000
"""Current displacement: 2 registers (4 bytes), big-endian signed int32, unit µm."""

REG_SENSOR_ADDRESS = 0x0001
"""Modbus slave address (read = current, write = change address)."""

REG_BAUD_RATE = 0x0002
"""Baud rate code (see BAUD_CODE_MAP)."""

REG_ZERO_OFFSET = 0x0005
"""Zero / calibration offset."""

REG_LASER_STATE = 0x0007
"""Laser emission: 0x0000 = ON, 0x0001 = OFF."""

REG_PRECISION_MODE = 0x0008
"""Response time / precision mode (see PRECISION_MODE_MAP)."""

# ---------------------------------------------------------------------------
# Laser state values
# ---------------------------------------------------------------------------

LASER_ON = 0x0000
LASER_OFF = 0x0001

# ---------------------------------------------------------------------------
# Precision mode constants
# ---------------------------------------------------------------------------

PRECISION_LOW_SPEED_HIGH_PRECISION = 0x0000
PRECISION_STANDARD = 0x0001
PRECISION_HIGH_SPEED = 0x0002

PRECISION_MODE_MAP: dict[int, str] = {
    PRECISION_LOW_SPEED_HIGH_PRECISION: "low_speed_high_precision",
    PRECISION_STANDARD: "standard",
    PRECISION_HIGH_SPEED: "high_speed",
}

PRECISION_NAME_MAP: dict[str, int] = {v: k for k, v in PRECISION_MODE_MAP.items()}

# ---------------------------------------------------------------------------
# Baud rate code map  (partially confirmed from manual; 115200 is factory default)
# ---------------------------------------------------------------------------

BAUD_CODE_MAP: dict[int, int] = {
    0: 9600,
    1: 19200,
    2: 38400,
    3: 57600,
    4: 115200,
}

# ---------------------------------------------------------------------------
# Example frames from manual (used for regression tests)
# ---------------------------------------------------------------------------

EXAMPLE_READ_MEASUREMENT_REQUEST = bytes.fromhex("010300000002C40B")
"""FC03 read registers 0000H–0001H (displacement), slave 01."""

EXAMPLE_READ_LASER_STATE_REQUEST = bytes.fromhex("010300070001 35CB".replace(" ", ""))
"""FC03 read register 0007H (laser state), slave 01."""

EXAMPLE_READ_PRECISION_MODE_REQUEST = bytes.fromhex("010300080001 05C8".replace(" ", ""))
"""FC03 read register 0008H (precision mode), slave 01."""

EXAMPLE_WRITE_LASER_ON_REQUEST = bytes.fromhex("011000070001020000A7E7")
"""FC10 write 0x0000 → register 0007H (laser ON), slave 01."""
