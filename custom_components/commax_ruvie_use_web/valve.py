"""Valve platform: the gas shut-off valve.

Ruvie wall-pads only allow the valve to be *closed* remotely -- opening is a
manual action at the valve itself on most installations. Opening is therefore
advertised only when the user explicitly enables it in the options.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.valve import (
    ValveDeviceClass,
    ValveEntity,
    ValveEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api.model import command, enum_suffix
from .categories import DeviceKey
from .const import DOMAIN
from .coordinator import CommaxRuvieConfigEntry, CommaxRuvieCoordinator
from .entity import CommaxRuvieEntity

CATEGORY = "GasValve"
COMMAND_ELEMENT = "gvDo"
STATE_ELEMENTS = ("gvStatus", "gvState", "gasValveStatus", "gvDo")

_CLOSED_TOKENS = {"close", "closed", "off"}
_OPEN_TOKENS = {"open", "opened", "on"}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CommaxRuvieConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up a valve per discovered gas valve."""
    coordinator = entry.runtime_data
    async_add_entities(
        CommaxRuvieGasValve(coordinator, key) for key in coordinator.keys_for(CATEGORY)
    )


class CommaxRuvieGasValve(CommaxRuvieEntity, ValveEntity):
    """The gas shut-off valve."""

    _attr_device_class = ValveDeviceClass.GAS
    _attr_reports_position = False

    def __init__(self, coordinator: CommaxRuvieCoordinator, key: DeviceKey) -> None:
        """Advertise ``open`` only when the user allowed it."""
        super().__init__(coordinator, key)
        features = ValveEntityFeature.CLOSE
        if coordinator.allow_gas_open:
            features |= ValveEntityFeature.OPEN
        self._attr_supported_features = features

    @property
    def is_closed(self) -> bool | None:
        """Whether the valve is reported closed, or ``None`` when unknown."""
        token = enum_suffix(self.value(*STATE_ELEMENTS))
        if token is None:
            return None
        token = token.lower()
        if token in _CLOSED_TOKENS:
            return True
        if token in _OPEN_TOKENS:
            return False
        return None

    async def async_close_valve(self, **kwargs: Any) -> None:
        """Close the gas valve."""
        await self._async_do("Close")

    async def async_open_valve(self, **kwargs: Any) -> None:
        """Open the gas valve, if the user enabled remote opening."""
        if not self.coordinator.allow_gas_open:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="gas_open_disabled",
            )
        await self._async_do("Open")

    async def _async_do(self, token: str) -> None:
        await self.async_send(
            {COMMAND_ELEMENT: command(COMMAND_ELEMENT, token)}, force=True
        )
