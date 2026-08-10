"""Cover platform: motorised curtains."""

from __future__ import annotations

from typing import Any

from homeassistant.components.cover import (
    CoverDeviceClass,
    CoverEntity,
    CoverEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api.model import command, enum_suffix
from .coordinator import CommaxRuvieConfigEntry
from .entity import CommaxRuvieEntity

CATEGORY = "Curtain"
COMMAND_ELEMENT = "curtainDo"
STATE_ELEMENTS = ("curtainStatus", "curtainState", "curtainDo")

_CLOSED_TOKENS = {"close", "closed"}
_OPEN_TOKENS = {"open", "opened"}
_OPENING_TOKENS = {"opening"}
_CLOSING_TOKENS = {"closing"}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CommaxRuvieConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up a cover per discovered curtain."""
    coordinator = entry.runtime_data
    async_add_entities(
        CommaxRuvieCurtain(coordinator, key) for key in coordinator.keys_for(CATEGORY)
    )


class CommaxRuvieCurtain(CommaxRuvieEntity, CoverEntity):
    """A curtain driven by open/close/stop pulses.

    The wall-pad reports no position, so the entity exposes state only.
    """

    _attr_device_class = CoverDeviceClass.CURTAIN
    _attr_supported_features = (
        CoverEntityFeature.OPEN | CoverEntityFeature.CLOSE | CoverEntityFeature.STOP
    )

    @property
    def is_closed(self) -> bool | None:
        """Whether the curtain is fully closed, or ``None`` when unknown."""
        token = self._token()
        if token in _CLOSED_TOKENS:
            return True
        if token in _OPEN_TOKENS:
            return False
        return None

    @property
    def is_opening(self) -> bool:
        """Whether the curtain reports itself moving open."""
        return self._token() in _OPENING_TOKENS

    @property
    def is_closing(self) -> bool:
        """Whether the curtain reports itself moving closed."""
        return self._token() in _CLOSING_TOKENS

    async def async_open_cover(self, **kwargs: Any) -> None:
        """Open the curtain."""
        await self._async_do("Open")

    async def async_close_cover(self, **kwargs: Any) -> None:
        """Close the curtain."""
        await self._async_do("Close")

    async def async_stop_cover(self, **kwargs: Any) -> None:
        """Stop the curtain where it is."""
        await self._async_do("Stop")

    def _token(self) -> str | None:
        token = enum_suffix(self.value(*STATE_ELEMENTS))
        return token.lower() if token else None

    async def _async_do(self, token: str) -> None:
        await self.async_send(
            {COMMAND_ELEMENT: command(COMMAND_ELEMENT, token)}, force=True
        )
