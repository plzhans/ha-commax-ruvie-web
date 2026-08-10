"""Exceptions raised by the Commax Ruvie API client."""

from __future__ import annotations


class RuvieError(Exception):
    """Base error for every failure raised by this client."""


class RuvieConnectionError(RuvieError):
    """The login server, the relay proxy or the wall-pad was unreachable."""


class RuvieAuthError(RuvieError):
    """The Ruvie credentials were rejected."""


class RuvieProxyAuthError(RuvieError):
    """The relay proxy demanded credentials of its own (HTTP 407).

    Deliberately not a :class:`RuvieAuthError`: the user's Ruvie password is
    fine, so sending them through reauthentication would be a dead end. What is
    missing is the relay proxy credential, which is a separate option.
    """


class RuvieFaultError(RuvieError):
    """The wall-pad answered with a SOAP Fault."""

    def __init__(self, method: str, faultstring: str) -> None:
        """Store the failing method next to the fault string."""
        super().__init__(f"{method}: {faultstring}")
        self.method = method
        self.faultstring = faultstring


class RuvieResponseError(RuvieError):
    """The wall-pad answered with something this client cannot parse."""
