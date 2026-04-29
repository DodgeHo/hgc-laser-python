from __future__ import annotations

from dataclasses import dataclass


class ModbusCodecError(ValueError):
    """Raised when a Modbus RTU frame cannot be built or parsed."""


# ---------------------------------------------------------------------------
# CRC-16/Modbus
# ---------------------------------------------------------------------------

def crc16_modbus(data: bytes) -> int:
    """Compute CRC-16/Modbus checksum."""
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            lsb = crc & 0x0001
            crc >>= 1
            if lsb:
                crc ^= 0xA001
    return crc & 0xFFFF


def append_crc(frame_wo_crc: bytes) -> bytes:
    """Append two CRC bytes (little-endian) to a frame."""
    crc = crc16_modbus(frame_wo_crc)
    return frame_wo_crc + bytes((crc & 0xFF, (crc >> 8) & 0xFF))


def verify_and_strip_crc(frame: bytes) -> bytes:
    """Verify CRC and return the frame body (without CRC bytes).

    Raises:
        ModbusCodecError: if the frame is too short or CRC does not match.
    """
    if len(frame) < 4:
        raise ModbusCodecError("Frame too short")
    body = frame[:-2]
    expected = crc16_modbus(body)
    got = frame[-2] | (frame[-1] << 8)
    if expected != got:
        raise ModbusCodecError(f"CRC mismatch: expected=0x{expected:04X} got=0x{got:04X}")
    return body


# ---------------------------------------------------------------------------
# FC03 – Read Holding Registers
# ---------------------------------------------------------------------------

def build_read_holding_registers(slave_id: int, address: int, quantity: int) -> bytes:
    """Build a Modbus FC03 (Read Holding Registers) request frame.

    Example from manual: 01 03 00 00 00 02 C4 0B
    """
    if not 1 <= slave_id <= 247:
        raise ModbusCodecError("Invalid slave_id")
    if not 0 <= address <= 0xFFFF:
        raise ModbusCodecError("Invalid address")
    if not 1 <= quantity <= 125:
        raise ModbusCodecError("Invalid quantity (1-125)")
    pdu = bytes((
        slave_id, 0x03,
        (address >> 8) & 0xFF, address & 0xFF,
        (quantity >> 8) & 0xFF, quantity & 0xFF,
    ))
    return append_crc(pdu)


@dataclass(slots=True)
class ReadHoldingRegistersResponse:
    slave_id: int
    values: list[int]


def parse_read_holding_registers_response(frame: bytes) -> ReadHoldingRegistersResponse:
    """Parse a Modbus FC03 response frame."""
    body = verify_and_strip_crc(frame)
    if len(body) < 5:
        raise ModbusCodecError("Response frame too short")
    slave_id, func, byte_count = body[0], body[1], body[2]
    if func != 0x03:
        raise ModbusCodecError(f"Unexpected function code: 0x{func:02X}")
    if len(body) != 3 + byte_count:
        raise ModbusCodecError("Byte count mismatch")
    if byte_count % 2 != 0:
        raise ModbusCodecError("Register byte count must be even")
    payload = body[3:]
    values = [(payload[i] << 8) | payload[i + 1] for i in range(0, len(payload), 2)]
    return ReadHoldingRegistersResponse(slave_id=slave_id, values=values)


# ---------------------------------------------------------------------------
# FC06 – Write Single Register  (kept for completeness; HG-C prefers FC10)
# ---------------------------------------------------------------------------

def build_write_single_register(slave_id: int, address: int, value: int) -> bytes:
    """Build a Modbus FC06 (Write Single Register) request frame."""
    if not 1 <= slave_id <= 247:
        raise ModbusCodecError("Invalid slave_id")
    if not 0 <= address <= 0xFFFF:
        raise ModbusCodecError("Invalid address")
    if not 0 <= value <= 0xFFFF:
        raise ModbusCodecError("Invalid register value")
    pdu = bytes((
        slave_id, 0x06,
        (address >> 8) & 0xFF, address & 0xFF,
        (value >> 8) & 0xFF, value & 0xFF,
    ))
    return append_crc(pdu)


# ---------------------------------------------------------------------------
# FC10 – Write Multiple Registers  (used by LaserPoint.exe for all writes)
# ---------------------------------------------------------------------------

def build_write_multiple_registers(slave_id: int, address: int, values: list[int]) -> bytes:
    """Build a Modbus FC10 (Write Multiple Registers) request frame.

    HG-C example from manual: 01 10 00 07 00 01 02 00 00 A7 E7  (laser ON)
    """
    if not 1 <= slave_id <= 247:
        raise ModbusCodecError("Invalid slave_id")
    if not 0 <= address <= 0xFFFF:
        raise ModbusCodecError("Invalid address")
    if not values:
        raise ModbusCodecError("values must be non-empty")
    quantity = len(values)
    if not 1 <= quantity <= 123:
        raise ModbusCodecError("Invalid quantity (1-123)")
    byte_count = quantity * 2
    data = bytearray()
    for v in values:
        if not 0 <= v <= 0xFFFF:
            raise ModbusCodecError(f"Invalid register value: {v}")
        data += bytes(((v >> 8) & 0xFF, v & 0xFF))
    pdu = bytes((
        slave_id, 0x10,
        (address >> 8) & 0xFF, address & 0xFF,
        (quantity >> 8) & 0xFF, quantity & 0xFF,
        byte_count,
    )) + bytes(data)
    return append_crc(pdu)


@dataclass(slots=True)
class WriteMultipleRegistersResponse:
    slave_id: int
    address: int
    quantity: int


def parse_write_multiple_registers_response(frame: bytes) -> WriteMultipleRegistersResponse:
    """Parse a Modbus FC10 response frame.

    Expected body (before CRC): [slave_id, 0x10, addr_hi, addr_lo, qty_hi, qty_lo]
    """
    body = verify_and_strip_crc(frame)
    if len(body) != 6:
        raise ModbusCodecError(f"FC10 response must be 6 bytes, got {len(body)}")
    slave_id, func = body[0], body[1]
    if func != 0x10:
        raise ModbusCodecError(f"Unexpected function code: 0x{func:02X}")
    address = (body[2] << 8) | body[3]
    quantity = (body[4] << 8) | body[5]
    return WriteMultipleRegistersResponse(slave_id=slave_id, address=address, quantity=quantity)
