"""Fan platform: the wall-pad's heat-recovery ventilation unit."""

from __future__ import annotations

from typing import Any

from homeassistant.components.fan import FanEntity, FanEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util.percentage import (
    ordered_list_item_to_percentage,
    percentage_to_ordered_list_item,
)

from .api.model import command, enum_suffix
from .coordinator import CommaxRuvieConfigEntry
from .entity import CommaxRuvieEntity

CATEGORY = "FanSystem"
COMMAND_ELEMENT = "fanSystemDo"

#: Ordered low -> high, matching the wall-pad's Wind tokens.
SPEED_TOKENS: list[str] = ["Low", "Middle", "High"]
SPEED_ELEMENTS = ("fanSystemWind", "fanSystemWindLevel", "fanSystemFanSpeed")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CommaxRuvieConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up a fan entity per discovered ventilation unit."""
    coordinator = entry.runtime_data
    async_add_entities(
        CommaxRuvieFan(coordinator, key) for key in coordinator.keys_for(CATEGORY)
    )


class CommaxRuvieFan(CommaxRuvieEntity, FanEntity):
    """Ventilation with three wind levels."""

    _attr_supported_features = (
        FanEntityFeature.SET_SPEED
        | FanEntityFeature.TURN_ON
        | FanEntityFeature.TURN_OFF
    )
    _attr_speed_count = len(SPEED_TOKENS)

    @property
    def is_on(self) -> bool | None:
        """Whether the unit is running."""
        return self.power_state()

    @property
    def percentage(self) -> int | None:
        """Current wind level as a percentage, or 0 while the unit is off."""
        if self.power_state() is False:
            return 0
        token = enum_suffix(self.value(*SPEED_ELEMENTS))
        if token is None:
            return None
        match = next(
            (t for t in SPEED_TOKENS if t.lower() == token.lower()),
            None,
        )
        if match is None:
            return None
        return ordered_list_item_to_percentage(SPEED_TOKENS, match)

    async def async_turn_on(
        self,
        percentage: int | None = None,
        preset_mode: str | None = None,
        **kwargs: Any,
    ) -> None:
        """Start the unit, optionally at a specific wind level."""
        await self._async_do("Power", "On")
        if percentage:
            await self.async_set_percentage(percentage)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Stop the unit."""
        await self._async_do("Power", "Off")

    async def async_set_percentage(self, percentage: int) -> None:
        """Set the wind level; 0% stops the unit."""
        if percentage == 0:
            await self.async_turn_off()
            return
        token = percentage_to_ordered_list_item(SPEED_TOKENS, percentage)
        await self._async_do("Wind", token)

    async def _async_do(self, group: str, token: str) -> None:
        # fanSystemDo is a momentary trigger, so writes are never skipped.
        await self.async_send(
            {COMMAND_ELEMENT: command(COMMAND_ELEMENT, group, token)}, force=True
        )
