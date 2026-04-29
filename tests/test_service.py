"""Tests for the service layer — no hardware required (uses mock transport)."""
from __future__ import annotations

import struct
import pytest
from unittest.mock import MagicMock, patch, call

from hgc_laser.session import SerialConfig
from hgc_laser.service import HgcModbusClient, LaserDevice, MeasurementResult
from hgc_laser.protocol.modbus_rtu_codec import (
    append_crc,
    build_write_multiple_registers,
)
from hgc_laser.protocol.commands import (
    REG_LASER_STATE, REG_SENSOR_ADDRESS, REG_BAUD_RATE,
    LASER_ON, LASER_OFF,
)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _fc03_response(values: list[int]) -> bytes:
    """Build a synthetic FC03 response frame."""
    payload = b"".join(struct.pack(">H", v) for v in values)
    body = bytes([0x01, 0x03, len(payload)]) + payload
    return append_crc(body)


def _fc10_response(address: int, quantity: int) -> bytes:
    """Build a synthetic FC10 acknowledgement frame."""
    body = bytes([
        0x01, 0x10,
        (address >> 8) & 0xFF, address & 0xFF,
        (quantity >> 8) & 0xFF, quantity & 0xFF,
    ])
    return append_crc(body)


def _make_client(read_returns: list[bytes]) -> HgcModbusClient:
    """Create an HgcModbusClient whose transport always succeeds."""
    config = SerialConfig(port="COM_TEST")
    client = HgcModbusClient(config)
    transport = MagicMock()
    transport.is_open = True
    read_returns_iter = iter(read_returns)
    transport.read.side_effect = lambda size: next(read_returns_iter)
    client._transport = transport
    return client


# ---------------------------------------------------------------------------
# HgcModbusClient tests
# ---------------------------------------------------------------------------

class TestHgcModbusClient:
    def test_read_measurement_positive(self):
        # 1234567 µm = 0x0012D687  → high word=0x0012, low word=0xD687
        um = 1_234_567
        combined = struct.pack(">i", um)
        hi = (combined[0] << 8) | combined[1]
        lo = (combined[2] << 8) | combined[3]
        client = _make_client([_fc03_response([hi, lo])])
        assert client.read_measurement_raw() == um

    def test_read_measurement_negative(self):
        um = -500_000
        combined = struct.pack(">i", um)
        hi = (combined[0] << 8) | combined[1]
        lo = (combined[2] << 8) | combined[3]
        client = _make_client([_fc03_response([hi, lo])])
        assert client.read_measurement_raw() == um

    def test_read_laser_state_on(self):
        client = _make_client([_fc03_response([LASER_ON])])
        assert client.read_laser_state() == LASER_ON

    def test_set_laser_state_sends_correct_frame(self):
        ack = _fc10_response(REG_LASER_STATE, 1)
        client = _make_client([ack])
        client.set_laser_state(LASER_ON)
        written_bytes = client._transport.write.call_args[0][0]
        expected = build_write_multiple_registers(1, REG_LASER_STATE, [LASER_ON])
        assert written_bytes == expected

    def test_from_env_defaults(self, monkeypatch):
        monkeypatch.delenv("HGC_LASER_PORT", raising=False)
        monkeypatch.delenv("HGC_LASER_BAUD", raising=False)
        monkeypatch.delenv("HGC_LASER_SLAVE_ID", raising=False)
        client = HgcModbusClient.from_env(port="COM9")
        assert client._config.port == "COM9"
        assert client._config.baudrate == 115200
        assert client._config.slave_id == 1

    def test_from_env_overrides(self, monkeypatch):
        monkeypatch.setenv("HGC_LASER_BAUD", "9600")
        monkeypatch.setenv("HGC_LASER_SLAVE_ID", "3")
        client = HgcModbusClient.from_env(port="COM5")
        assert client._config.baudrate == 9600
        assert client._config.slave_id == 3


# ---------------------------------------------------------------------------
# LaserDevice tests
# ---------------------------------------------------------------------------

class TestLaserDevice:
    def _make_device(self, read_returns: list[bytes]) -> LaserDevice:
        config = SerialConfig(port="COM_TEST")
        dev = LaserDevice(config)
        dev._client = _make_client(read_returns)
        return dev

    def test_measure_returns_result(self):
        um = 2500
        combined = struct.pack(">i", um)
        hi = (combined[0] << 8) | combined[1]
        lo = (combined[2] << 8) | combined[3]
        dev = self._make_device([_fc03_response([hi, lo])])
        result = dev.measure()
        assert isinstance(result, MeasurementResult)
        assert result.displacement_um == um
        assert abs(result.displacement_mm - 2.5) < 1e-9

    def test_laser_on_off(self):
        ack_on = _fc10_response(REG_LASER_STATE, 1)
        ack_off = _fc10_response(REG_LASER_STATE, 1)
        dev = self._make_device([ack_on, ack_off])
        dev.laser_on()
        dev.laser_off()
        calls = dev._client._transport.write.call_args_list
        assert calls[0][0][0] == build_write_multiple_registers(1, REG_LASER_STATE, [LASER_ON])
        assert calls[1][0][0] == build_write_multiple_registers(1, REG_LASER_STATE, [LASER_OFF])

    def test_is_laser_on_true(self):
        dev = self._make_device([_fc03_response([LASER_ON])])
        assert dev.is_laser_on() is True

    def test_is_laser_on_false(self):
        dev = self._make_device([_fc03_response([LASER_OFF])])
        assert dev.is_laser_on() is False

    def test_set_precision_mode_invalid(self):
        dev = self._make_device([])
        with pytest.raises(ValueError, match="Unknown precision mode"):
            dev.set_precision_mode("turbo")

    def test_measurement_result_repr(self):
        r = MeasurementResult(displacement_um=12345)
        assert "12345" in repr(r)
        assert "12.345" in repr(r)


# ---------------------------------------------------------------------------
# Address change tests
# ---------------------------------------------------------------------------

class TestAddressChange:
    def _make_client(self, read_returns):
        return _make_client(read_returns)

    def test_read_address(self):
        client = _make_client([_fc03_response([5])])
        assert client.read_address() == 5

    def test_write_address_sends_correct_frame(self):
        ack = _fc10_response(REG_SENSOR_ADDRESS, 1)
        client = _make_client([ack])
        client.write_address(3)
        written = client._transport.write.call_args[0][0]
        assert written == build_write_multiple_registers(1, REG_SENSOR_ADDRESS, [3])

    def test_write_address_invalid_low(self):
        with pytest.raises(ValueError, match="Invalid slave address"):
            _make_client([]).write_address(0)

    def test_write_address_invalid_high(self):
        with pytest.raises(ValueError, match="Invalid slave address"):
            _make_client([]).write_address(248)

    def test_device_get_address(self):
        config = SerialConfig(port="COM_TEST")
        dev = LaserDevice(config)
        dev._client = _make_client([_fc03_response([7])])
        assert dev.get_address() == 7

    def test_device_set_address_sends_frame(self):
        config = SerialConfig(port="COM_TEST")
        dev = LaserDevice(config)
        ack = _fc10_response(REG_SENSOR_ADDRESS, 1)
        dev._client = _make_client([ack])
        dev.set_address(10)
        written = dev._client._transport.write.call_args[0][0]
        assert written == build_write_multiple_registers(1, REG_SENSOR_ADDRESS, [10])


# ---------------------------------------------------------------------------
# Baud rate change tests
# ---------------------------------------------------------------------------

class TestBaudChange:
    def test_read_baud_code(self):
        client = _make_client([_fc03_response([4])])
        assert client.read_baud_code() == 4

    def test_write_baud_code_sends_correct_frame(self):
        ack = _fc10_response(REG_BAUD_RATE, 1)
        client = _make_client([ack])
        client.write_baud_code(0)
        written = client._transport.write.call_args[0][0]
        assert written == build_write_multiple_registers(1, REG_BAUD_RATE, [0])

    def test_write_baud_code_invalid(self):
        with pytest.raises(ValueError, match="Invalid baud code"):
            _make_client([]).write_baud_code(99)

    def test_device_get_baud(self):
        config = SerialConfig(port="COM_TEST")
        dev = LaserDevice(config)
        dev._client = _make_client([_fc03_response([4])])
        assert dev.get_baud() == 115200

    def test_device_get_baud_all_codes(self):
        from hgc_laser.protocol.commands import BAUD_CODE_MAP
        for code, rate in BAUD_CODE_MAP.items():
            config = SerialConfig(port="COM_TEST")
            dev = LaserDevice(config)
            dev._client = _make_client([_fc03_response([code])])
            assert dev.get_baud() == rate

    def test_device_set_baud_sends_frame(self):
        config = SerialConfig(port="COM_TEST")
        dev = LaserDevice(config)
        ack = _fc10_response(REG_BAUD_RATE, 1)
        dev._client = _make_client([ack])
        dev.set_baud(9600)
        written = dev._client._transport.write.call_args[0][0]
        assert written == build_write_multiple_registers(1, REG_BAUD_RATE, [0])

    def test_device_set_baud_invalid(self):
        config = SerialConfig(port="COM_TEST")
        dev = LaserDevice(config)
        dev._client = _make_client([])
        with pytest.raises(ValueError, match="Unsupported baud rate"):
            dev.set_baud(12345)


# ---------------------------------------------------------------------------
# Continuous output (stream) tests
# ---------------------------------------------------------------------------

class TestStream:
    def _make_device_with_measurements(self, um_values: list[int]) -> LaserDevice:
        """Build a LaserDevice that returns the given µm values in sequence."""
        frames = []
        for um in um_values:
            combined = struct.pack(">i", um)
            hi = (combined[0] << 8) | combined[1]
            lo = (combined[2] << 8) | combined[3]
            frames.append(_fc03_response([hi, lo]))
        config = SerialConfig(port="COM_TEST")
        dev = LaserDevice(config)
        dev._client = _make_client(frames)
        return dev

    def test_stream_yields_correct_count(self):
        dev = self._make_device_with_measurements([1000, 2000, 3000])
        results = list(dev.stream(interval_s=0, count=3))
        assert len(results) == 3

    def test_stream_yields_correct_values(self):
        um_values = [500, 1500, 2500]
        dev = self._make_device_with_measurements(um_values)
        results = list(dev.stream(interval_s=0, count=3))
        assert [r.displacement_um for r in results] == um_values

    def test_stream_returns_measurement_result_instances(self):
        dev = self._make_device_with_measurements([0])
        results = list(dev.stream(interval_s=0, count=1))
        assert all(isinstance(r, MeasurementResult) for r in results)

    def test_stream_zero_count_yields_nothing(self):
        dev = self._make_device_with_measurements([])
        results = list(dev.stream(interval_s=0, count=0))
        assert results == []

    def test_stream_is_generator(self):
        import types
        dev = self._make_device_with_measurements([100, 200])
        gen = dev.stream(interval_s=0, count=2)
        assert isinstance(gen, types.GeneratorType)
