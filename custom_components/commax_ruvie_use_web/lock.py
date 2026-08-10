"""Lock platform: the front-door lock.

Remote *opening* crosses a physical security boundary, so it stays disabled
until the user opts in from the integration options.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.lock import LockEntity, LockEntityFeature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api.model import command, enum_suffix
from .categories import DeviceKey
from .const import DOMAIN
from .coordinator import CommaxRuvieConfigEntry, CommaxRuvieCoordinator
from .entity import CommaxRuvieEntity

CATEGORY = "DoorLock"
COMMAND_ELEMENT = "dlDo"
STATE_ELEMENTS = ("dlSt", "dlStatus", "dlState", "doorLockStatus", "dlDo")

_LOCKED_TOKENS = {"close", "closed", "lock", "locked"}
_UNLOCKED_TOKENS = {"open", "opened", "unlock", "unlocked"}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CommaxRuvieConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up a lock per discovered door lock."""
    coordinator = entry.runtime_data
    async_add_entities(
        CommaxRuvieLock(coordinator, key) for key in coordinator.keys_for(CATEGORY)
    )


class CommaxRuvieLock(CommaxRuvieEntity, LockEntity):
    """A wall-pad door lock."""

    def __init__(self, coordinator: CommaxRuvieCoordinator, key: DeviceKey) -> None:
        """Advertise the ``open`` feature only when the user allowed it."""
        super().__init__(coordinator, key)
        if coordinator.allow_door_open:
            self._attr_supported_features = LockEntityFeature.OPEN

    @property
    def is_locked(self) -> bool | None:
        """Whether the door is reported locked, or ``None`` when unknown."""
        token = enum_suffix(self.value(*STATE_ELEMENTS))
        if token is None:
            return None
        token = token.lower()
        if token in _LOCKED_TOKENS:
            return True
        if token in _UNLOCKED_TOKENS:
            return False
        return None

    async def async_lock(self, **kwargs: Any) -> None:
        """Lock the door."""
        await self._async_do("Door-Close")

    async def async_unlock(self, **kwargs: Any) -> None:
        """Unlock the door.

        The wall-pad has no separate unlock: unlocking *is* opening, so this is
        gated by the same option as :meth:`async_open`.
        """
        await self.async_open(**kwargs)

    async def async_open(self, **kwargs: Any) -> None:
        """Open the door, if the user enabled remote opening."""
        if not self.coordinator.allow_door_open:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="door_open_disabled",
            )
        await self._async_do("Door-Open")

    async def _async_do(self, token: str) -> None:
        await self.async_send(
            {COMMAND_ELEMENT: command(COMMAND_ELEMENT, token)}, force=True
        )
