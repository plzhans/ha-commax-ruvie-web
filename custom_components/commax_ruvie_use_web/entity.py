"""Base entity shared by every Commax Ruvie platform."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .api.model import as_bool, enum_suffix, pick
from .categories import CATEGORY_BY_NAME, CategorySpec, DeviceKey
from .const import DOMAIN, MANUFACTURER
from .coordinator import CommaxRuvieCoordinator


class CommaxRuvieEntity(CoordinatorEntity[CommaxRuvieCoordinator]):
    """An entity backed by one ``category``/``order`` pair on the wall-pad."""

    _attr_has_entity_name = True

    #: Subclasses that name themselves (via ``translation_key``) set this so the
    #: base does not overwrite it with the order-based name.
    _provides_own_name: bool = False

    def __init__(self, coordinator: CommaxRuvieCoordinator, key: DeviceKey) -> None:
        """Bind the entity to a discovered device."""
        super().__init__(coordinator)
        self.key = key
        self.spec: CategorySpec = CATEGORY_BY_NAME[key.category]

        entry = coordinator.config_entry
        hub_id = str(entry.unique_id)
        self._attr_unique_id = f"{hub_id}_{key.category}_{key.order}"

        # One Home Assistant device per *physical* device (조명 1, 조명 2,
        # 보일러 1, ...), each hanging off the wall-pad hub via `via_device`.
        # Splitting per device lets the user assign each one to an area/room,
        # which is what carries through to HomeKit; the wall-pad itself reports
        # no room information.
        base_key = _translation_key(key.category)
        device_placeholders: dict[str, str] = {}
        if len(coordinator.keys_for(key.category)) > 1:
            device_translation_key = base_key
            device_placeholders = {"order": str(key.order)}
        else:
            device_translation_key = f"{base_key}_single"

        # Put the wall-pad number in the model so it survives a rename: the
        # device page still shows e.g. "Light 1" after the user renames the
        # device to "거실 조명".
        model = self.spec.name
        if device_placeholders:
            model = f"{self.spec.name} {key.order}"

        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{hub_id}:{key.category}:{key.order}")},
            translation_key=device_translation_key,
            translation_placeholders=device_placeholders,
            via_device=(DOMAIN, hub_id),
            manufacturer=MANUFACTURER,
            model=model,
        )

        # The device already names the physical unit, so its primary entity has
        # no name of its own. Entities that name themselves (metering) are kept.
        if not self._provides_own_name:
            self._attr_name = None

    @property
    def available(self) -> bool:
        """Report unavailable while the wall-pad stops answering for this device."""
        return super().available and self.coordinator.item(self.key) is not None

    @property
    def values(self) -> dict[str, str]:
        """Last payload values for this device."""
        return self.coordinator.values(self.key)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Surface the wall-pad address and raw payload.

        ``order`` is the wall-pad's number for this device (Light 1..8, ...); it
        never changes, so it stays a reliable reference after the entity is
        renamed. The full payload is kept under ``raw`` for troubleshooting.
        """
        return {
            "category": self.key.category,
            "order": self.key.order,
            "raw": self.values,
        }

    # -- convenience --------------------------------------------------------
    def value(self, *candidates: str) -> str | None:
        """Read the first matching element from the last payload."""
        return pick(self.values, *candidates)

    def state_token(self) -> str | None:
        """Return the enum suffix of this category's primary state element."""
        return enum_suffix(self.value(*self.spec.state_keys))

    def power_state(self) -> bool | None:
        """Interpret the primary state element as on/off.

        Deliberately not named ``is_on``: several platforms define that as a
        property and would shadow this helper.
        """
        return as_bool(self.value(*self.spec.state_keys))

    async def async_send(self, fields: dict[str, Any], *, force: bool = False) -> None:
        """Write ``fields`` to this device."""
        await self.coordinator.async_send(self.key, fields, force=force)


def _translation_key(category: str) -> str:
    """Convert ``SystemAircon`` to the snake_case translation key ``system_aircon``."""
    out: list[str] = []
    for index, char in enumerate(category):
        if char.isupper() and index:
            out.append("_")
        out.append(char.lower())
    return "".join(out)
