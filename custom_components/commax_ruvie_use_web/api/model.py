"""Helpers for reading loosely-specified wall-pad payloads.

Firmware revisions disagree on element spelling (``curtainStatus`` vs
``curtainState``) and always encode enums as ``<element>elementName-Value</element>``.
These helpers absorb both quirks so the entity platforms can stay declarative.
"""

from __future__ import annotations

from typing import Any

_TRUE_TOKENS = {"on", "start", "open", "opened", "run", "running", "allon", "1", "y"}
_FALSE_TOKENS = {"off", "stop", "close", "closed", "idle", "alloff", "0", "n"}


def pick(values: dict[str, str], *candidates: str) -> str | None:
    """Return the first present, non-empty value among ``candidates``.

    Lookup is case- and separator-insensitive, so ``fcu_set_temperature`` in the
    payload still resolves for a ``fcuSetTemperature`` candidate.
    """
    if not values:
        return None
    normalised = {_norm(key): value for key, value in values.items()}
    for candidate in candidates:
        value = normalised.get(_norm(candidate))
        if value:
            return value
    return None


def pick_key(values: dict[str, str], *candidates: str) -> str | None:
    """Return the actual payload key matching one of ``candidates``."""
    lookup = {_norm(key): key for key in values}
    for candidate in candidates:
        if key := lookup.get(_norm(candidate)):
            return key
    return None


def find_by_substring(values: dict[str, str], *needles: str) -> str | None:
    """Return the first value whose key contains one of ``needles``."""
    for needle in needles:
        target = _norm(needle)
        for key, value in values.items():
            if target in _norm(key) and value:
                return value
    return None


def enum_suffix(value: str | None) -> str | None:
    """Extract ``On`` from ``lightPower-On``; pass plain values through."""
    if value is None:
        return None
    return value.rpartition("-")[2] if "-" in value else value


def as_bool(value: str | None) -> bool | None:
    """Interpret a wall-pad enum as on/off, or ``None`` when undecidable."""
    suffix = enum_suffix(value)
    if suffix is None:
        return None
    token = _norm(suffix)
    if token in _TRUE_TOKENS:
        return True
    if token in _FALSE_TOKENS:
        return False
    return None


def as_float(value: str | None) -> float | None:
    """Parse a numeric payload value, tolerating units and blanks."""
    if value is None:
        return None
    cleaned = "".join(ch for ch in value if ch.isdigit() or ch in "-.")
    if not cleaned or cleaned in {"-", ".", "-."}:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def as_int(value: str | None) -> int | None:
    """Parse an integer payload value, tolerating units and blanks."""
    number = as_float(value)
    return None if number is None else int(number)


def command(element: str, *parts: Any) -> str:
    """Build a command token such as ``fanSystemDo-Power-On``."""
    return "-".join([element, *(str(part) for part in parts)])


def _norm(value: str) -> str:
    return "".join(ch for ch in value.lower() if ch.isalnum())
