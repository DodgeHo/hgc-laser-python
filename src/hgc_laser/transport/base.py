from abc import ABC, abstractmethod


class TransportError(RuntimeError):
    """Raised on serial port open, read, or write failure."""


class Transport(ABC):
    """Abstract base class for byte-stream transports."""

    @abstractmethod
    def open(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def close(self) -> None:
        raise NotImplementedError

    @abstractmethod
    def write(self, payload: bytes) -> None:
        raise NotImplementedError

    @abstractmethod
    def read(self, size: int) -> bytes:
        raise NotImplementedError

    @abstractmethod
    def flush_input(self) -> None:
        """Discard all bytes currently waiting in the receive buffer."""
        raise NotImplementedError

    @property
    @abstractmethod
    def is_open(self) -> bool:
        raise NotImplementedError
