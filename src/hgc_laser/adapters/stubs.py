"""Adapter error type for HG-C capabilities that cannot yet be Python-implemented.

All three originally-stubbed capabilities (continuous output, address change,
baud rate change) are now fully implemented in :class:`~hgc_laser.service.LaserDevice`.
This module is retained for backward compatibility and for future stubs.
"""


class AdapterStubError(NotImplementedError):
    """Raised when a stubbed adapter method is called before evidence is captured."""
