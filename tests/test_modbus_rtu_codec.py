"""Tests for modbus_rtu_codec — no hardware required."""
import pytest

from hgc_laser.protocol.modbus_rtu_codec import (
    crc16_modbus,
    append_crc,
    verify_and_strip_crc,
    build_read_holding_registers,
    build_write_multiple_registers,
    parse_read_holding_registers_response,
    parse_write_multiple_registers_response,
    ModbusCodecError,
)


# ---------------------------------------------------------------------------
# CRC helpers
# ---------------------------------------------------------------------------

def test_crc_known_value_read_measurement():
    """Manual example: 01 03 00 00 00 02 → CRC = C4 0B"""
    body = bytes.fromhex("010300000002")
    crc = crc16_modbus(body)
    assert crc == 0x0BC4, f"Expected 0x0BC4 got 0x{crc:04X}"


def test_crc_known_value_laser_on():
    """Manual example: 01 10 00 07 00 01 02 00 00 → CRC = A7 E7"""
    body = bytes.fromhex("011000070001020000")
    crc = crc16_modbus(body)
    assert crc == 0xE7A7, f"Expected 0xE7A7 got 0x{crc:04X}"


def test_append_crc_roundtrip():
    data = bytes([0x01, 0x03, 0x00, 0x00, 0x00, 0x02])
    frame = append_crc(data)
    assert verify_and_strip_crc(frame) == data


def test_verify_and_strip_crc_bad():
    frame = bytes.fromhex("010300000002C40A")  # wrong CRC
    with pytest.raises(ModbusCodecError, match="CRC mismatch"):
        verify_and_strip_crc(frame)


# ---------------------------------------------------------------------------
# FC03 request builder
# ---------------------------------------------------------------------------

def test_build_read_holding_registers_measurement():
    """01 03 00 00 00 02 C4 0B — matches manual."""
    frame = build_read_holding_registers(slave_id=1, address=0x0000, quantity=2)
    assert frame == bytes.fromhex("010300000002C40B")


def test_build_read_holding_registers_laser_state():
    """01 03 00 07 00 01 35 CB — matches manual."""
    frame = build_read_holding_registers(slave_id=1, address=0x0007, quantity=1)
    assert frame == bytes.fromhex("010300070001 35CB".replace(" ", ""))


def test_build_read_registers_invalid_slave():
    with pytest.raises(ModbusCodecError):
        build_read_holding_registers(slave_id=0, address=0, quantity=1)


def test_build_read_registers_invalid_quantity():
    with pytest.raises(ModbusCodecError):
        build_read_holding_registers(slave_id=1, address=0, quantity=0)


# ---------------------------------------------------------------------------
# FC03 response parser
# ---------------------------------------------------------------------------

def test_parse_fc03_two_registers():
    # Build a synthetic response: slave=1, func=3, byte_count=4, values=[0x0001, 0x0234]
    body = bytes([0x01, 0x03, 0x04, 0x00, 0x01, 0x02, 0x34])
    from hgc_laser.protocol.modbus_rtu_codec import append_crc
    frame = append_crc(body)
    resp = parse_read_holding_registers_response(frame)
    assert resp.slave_id == 1
    assert resp.values == [0x0001, 0x0234]


def test_parse_fc03_bad_function_code():
    body = bytes([0x01, 0x10, 0x02, 0x00, 0x01])
    frame = append_crc(body)
    with pytest.raises(ModbusCodecError, match="function code"):
        parse_read_holding_registers_response(frame)


# ---------------------------------------------------------------------------
# FC10 request builder
# ---------------------------------------------------------------------------

def test_build_write_multiple_registers_laser_on():
    """01 10 00 07 00 01 02 00 00 A7 E7 — matches manual."""
    frame = build_write_multiple_registers(slave_id=1, address=0x0007, values=[0x0000])
    assert frame == bytes.fromhex("011000070001020000A7E7")


def test_build_write_multiple_registers_two_values():
    frame = build_write_multiple_registers(slave_id=1, address=0x0005, values=[0x0001, 0x0002])
    # Verify CRC is correct by parsing
    from hgc_laser.protocol.modbus_rtu_codec import verify_and_strip_crc
    body = verify_and_strip_crc(frame)
    assert body[0] == 1 and body[1] == 0x10


def test_build_write_multiple_registers_invalid_value():
    with pytest.raises(ModbusCodecError):
        build_write_multiple_registers(slave_id=1, address=0, values=[0x10000])


# ---------------------------------------------------------------------------
# FC10 response parser
# ---------------------------------------------------------------------------

def test_parse_fc10_response():
    # slave=1, func=0x10, address=0x0007, quantity=0x0001
    body = bytes([0x01, 0x10, 0x00, 0x07, 0x00, 0x01])
    frame = append_crc(body)
    resp = parse_write_multiple_registers_response(frame)
    assert resp.slave_id == 1
    assert resp.address == 0x0007
    assert resp.quantity == 1


def test_parse_fc10_wrong_function():
    body = bytes([0x01, 0x03, 0x00, 0x07, 0x00, 0x01])
    frame = append_crc(body)
    with pytest.raises(ModbusCodecError, match="function code"):
        parse_write_multiple_registers_response(frame)
