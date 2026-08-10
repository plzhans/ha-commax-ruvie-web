"""Transport-level client for Commax Ruvie wall-pads.

This package is deliberately free of Home Assistant imports so it can be
exercised, and reused, on its own.
"""

from .client import (
    ItemResult,
    RuvieClient,
    RuvieCredentials,
    RuvieSession,
    RuvieTransportOptions,
)
from .discovery import async_discover
from .exceptions import (
    RuvieAuthError,
    RuvieConnectionError,
    RuvieError,
    RuvieFaultError,
    RuvieProxyAuthError,
    RuvieResponseError,
)

__all__ = [
    "ItemResult",
    "RuvieAuthError",
    "RuvieClient",
    "RuvieConnectionError",
    "RuvieCredentials",
    "RuvieError",
    "RuvieFaultError",
    "RuvieProxyAuthError",
    "RuvieResponseError",
    "RuvieSession",
    "RuvieTransportOptions",
    "async_discover",
]
