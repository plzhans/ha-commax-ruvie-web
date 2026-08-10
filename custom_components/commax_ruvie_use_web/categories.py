"""Device category registry for the Commax Ruvie wall-pad.

This mirrors the SOAP surface of the wall-pad: every installed category is read
with ``get<Category>Item`` and (when writable) controlled with ``set<Category>``.

Only the *command* element names below are confirmed from captured traffic. The
*state* element names are looked up through candidate lists because different
wall-pad firmware revisions spell them differently; see
:func:`custom_components.commax_ruvie_use_web.api.model.pick` for the lookup rules.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final


@dataclass(frozen=True, kw_only=True)
class CategorySpec:
    """Describes one wall-pad device category."""

    category: str
    """SOAP category name, e.g. ``Light`` for ``getLightItem``/``setLight``."""

    name: str
    """Human readable default name."""

    settable: bool = False
    """Whether a ``set<Category>`` method exists."""

    max_order: int = 1
    """Highest ``order`` to probe when the wall-pad does not report a count."""

    state_keys: tuple[str, ...] = ()
    """Candidate element names holding the primary (power/status) state."""

    command_key: str | None = None
    """Element name used to issue commands."""

    momentary: bool = False
    """``True`` when the command element is a one-shot ``Do`` trigger.

    Momentary commands are always written even if the current value already
    matches, because the element reports the last action rather than a state.
    """


#: Category keys as reported by ``getDeviceCategoryItem`` are normalised
#: (lowercased, non-alphanumerics stripped) before lookup, so ``bundle-light``,
#: ``bundleLight`` and ``BUNDLE_LIGHT`` all resolve to the same spec.
CATEGORIES: Final[tuple[CategorySpec, ...]] = (
    CategorySpec(
        category="Light",
        name="Light",
        settable=True,
        max_order=12,
        state_keys=("lightPower",),
        command_key="lightPower",
    ),
    CategorySpec(
        category="BundleLight",
        name="All lights",
        settable=True,
        # The all-lights control lives on this device but sends its command to
        # the Light struct (lightPower-AllOn/AllOff); see switch.py.
        state_keys=("bundleLightPower",),
        command_key="bundleLightPower",
    ),
    CategorySpec(
        category="Boiler",
        name="Boiler",
        settable=True,
        max_order=8,
        state_keys=("boilerPower",),
        command_key="boilerPower",
    ),
    CategorySpec(
        category="GasValve",
        name="Gas valve",
        settable=True,
        # The wall-pad has no separate status element; the command element
        # echoes the last action (e.g. gvDo-Close), so it doubles as state.
        state_keys=("gvStatus", "gvState", "gasValveStatus", "gvDo"),
        command_key="gvDo",
        momentary=True,
    ),
    CategorySpec(
        category="FanSystem",
        name="Ventilation",
        settable=True,
        max_order=2,
        # This firmware exposes no readable fan state, only Do commands.
        state_keys=("fanSystemPower", "fanSystemStatus"),
        command_key="fanSystemDo",
        momentary=True,
    ),
    CategorySpec(
        category="SystemAircon",
        name="System air conditioner",
        settable=True,
        max_order=8,
        # No readable state on the observed firmware, only Do commands.
        state_keys=("systemAirconPower", "systemAirconStatus"),
        command_key="systemAirconDo",
        momentary=True,
    ),
    CategorySpec(
        category="Fcu",
        name="FCU",
        settable=True,
        max_order=8,
        state_keys=("fcuPower",),
        command_key="fcuPower",
    ),
    CategorySpec(
        category="Outlet",
        name="Outlet",
        settable=True,
        max_order=12,
        state_keys=("outletPower", "outletStatus"),
        command_key="outletPower",
    ),
    CategorySpec(
        category="Curtain",
        name="Curtain",
        settable=True,
        max_order=4,
        state_keys=("curtainStatus", "curtainState", "curtainDo"),
        command_key="curtainDo",
        momentary=True,
    ),
    CategorySpec(
        category="DoorLock",
        name="Door lock",
        settable=True,
        # Confirmed against real hardware: the status element is `dlSt`
        # (dlSt-Door-Open / dlSt-Door-Close), not dlStatus.
        state_keys=("dlSt", "dlStatus", "dlState", "doorLockStatus"),
        command_key="dlDo",
        momentary=True,
    ),
    CategorySpec(
        category="ReadyPowerShoutOffSwitch",
        name="Standby power cutoff",
        max_order=8,
    ),
    CategorySpec(category="SmartMetering", name="Metering", max_order=2),
    CategorySpec(category="RoomAuto", name="Room automation", max_order=8),
    CategorySpec(category="Rf", name="RF module", max_order=4),
)

CATEGORY_BY_NAME: Final[dict[str, CategorySpec]] = {
    spec.category: spec for spec in CATEGORIES
}


def normalise_key(key: str) -> str:
    """Lowercase ``key`` and drop every non-alphanumeric character."""
    return "".join(ch for ch in key.lower() if ch.isalnum())


CATEGORY_BY_NORMALISED: Final[dict[str, CategorySpec]] = {
    normalise_key(spec.category): spec for spec in CATEGORIES
}

#: Extra spellings seen in ``enable-device-category`` payloads.
_ALIASES: Final[dict[str, str]] = {
    "lights": "Light",
    "alllight": "BundleLight",
    "alllights": "BundleLight",
    "gas": "GasValve",
    "valve": "GasValve",
    "vent": "FanSystem",
    "ventilation": "FanSystem",
    "fan": "FanSystem",
    "aircon": "SystemAircon",
    "airconditioner": "SystemAircon",
    "door": "DoorLock",
    "lock": "DoorLock",
    "concent": "Outlet",
    "metering": "SmartMetering",
    "energy": "SmartMetering",
    "standbypower": "ReadyPowerShoutOffSwitch",
}


def spec_for_reported_key(key: str) -> CategorySpec | None:
    """Resolve a key from ``enable-device-category`` to a :class:`CategorySpec`."""
    norm = normalise_key(key)
    if spec := CATEGORY_BY_NORMALISED.get(norm):
        return spec
    if alias := _ALIASES.get(norm):
        return CATEGORY_BY_NAME[alias]
    return None


@dataclass(frozen=True, kw_only=True)
class DeviceKey:
    """Identifies a single physical device: a category plus its 1-based order."""

    category: str
    order: int

    def __str__(self) -> str:
        """Render as ``Category:order``, the key used in diagnostics."""
        return f"{self.category}:{self.order}"


@dataclass
class Discovery:
    """Result of probing the wall-pad for installed devices."""

    devices: list[DeviceKey] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)

    def orders(self, category: str) -> list[int]:
        """Return the discovered orders for ``category``, ascending."""
        return sorted(d.order for d in self.devices if d.category == category)
