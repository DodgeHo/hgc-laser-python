from dataclasses import dataclass


@dataclass(slots=True)
class SerialConfig:
    """Serial port and Modbus configuration for an HG-C laser displacement sensor.

    Attributes:
        port:      Serial port name, e.g. ``"COM4"`` or ``"/dev/ttyUSB0"``.
        baudrate:  Baud rate. HG-C factory default is 115200.
        bytesize:  Data bits (7 or 8). Default 8.
        parity:    Parity: ``"N"`` none, ``"E"`` even, ``"O"`` odd. Default ``"N"``.
        stopbits:  Stop bits (1 or 2). Default 1.
        timeout:   Read timeout in seconds. Default 1.0.
        slave_id:  Modbus RTU slave address 1–247. Default 1.
    """
    port: str
    baudrate: int = 115200
    bytesize: int = 8
    parity: str = "N"
    stopbits: int = 1
    timeout: float = 1.0
    slave_id: int = 1
