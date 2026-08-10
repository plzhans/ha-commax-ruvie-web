"""Light platform: the wall-pad's individually switched room lights."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import ColorMode, LightEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api.model import command
from .coordinator import CommaxRuvieConfigEntry
from .entity import CommaxRuvieEntity

CATEGORY = "Light"
COMMAND_ELEMENT = "lightPower"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CommaxRuvieConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up one light per discovered ``Light`` device."""
    coordinator = entry.runtime_data
    async_add_entities(
        CommaxRuvieLight(coordinator, key) for key in coordinator.keys_for(CATEGORY)
    )


class CommaxRuvieLight(CommaxRuvieEntity, LightEntity):
    """A binary wall-pad light."""

    _attr_color_mode = ColorMode.ONOFF
    _attr_supported_color_modes: set[ColorMode] = {ColorMode.ONOFF}

    @property
    def is_on(self) -> bool | None:
        """Whether the light is currently reported as on."""
        return self.power_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the light on."""
        await self.async_send({COMMAND_ELEMENT: command(COMMAND_ELEMENT, "On")})

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the light off."""
        await self.async_send({COMMAND_ELEMENT: command(COMMAND_ELEMENT, "Off")})
