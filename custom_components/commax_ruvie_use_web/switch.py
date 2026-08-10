"""Switch platform: outlets and the all-lights bundle control."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import (
    SwitchDeviceClass,
    SwitchEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api.model import command
from .categories import DeviceKey
from .coordinator import CommaxRuvieConfigEntry, CommaxRuvieCoordinator
from .entity import CommaxRuvieEntity


@dataclass(frozen=True, kw_only=True)
class RuvieSwitchSpec:
    """Maps a category onto on/off command tokens."""

    category: str
    element: str
    on_token: str
    off_token: str
    device_class: SwitchDeviceClass | None = None


SWITCHES: tuple[RuvieSwitchSpec, ...] = (
    RuvieSwitchSpec(
        category="Outlet",
        element="outletPower",
        on_token="On",
        off_token="Off",
        device_class=SwitchDeviceClass.OUTLET,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CommaxRuvieConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up outlet switches and the all-lights control."""
    coordinator = entry.runtime_data
    entities: list[SwitchEntity] = [
        CommaxRuvieSwitch(coordinator, key, spec)
        for spec in SWITCHES
        for key in coordinator.keys_for(spec.category)
    ]
    # The BundleLight device carries the "all lights" control, but the command
    # goes to the Light struct (lightPower-AllOn/AllOff), which is what actually
    # drives the lights.
    entities.extend(
        CommaxRuvieAllLights(coordinator, key)
        for key in coordinator.keys_for("BundleLight")
    )
    async_add_entities(entities)


class CommaxRuvieSwitch(CommaxRuvieEntity, SwitchEntity):
    """An on/off wall-pad device."""

    def __init__(
        self,
        coordinator: CommaxRuvieCoordinator,
        key: DeviceKey,
        switch: RuvieSwitchSpec,
    ) -> None:
        """Remember which command tokens this switch uses."""
        super().__init__(coordinator, key)
        self._switch = switch
        self._attr_device_class = switch.device_class

    @property
    def is_on(self) -> bool | None:
        """Whether the device is currently reported as on."""
        return self.power_state()

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn the device on."""
        await self._async_command(self._switch.on_token)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn the device off."""
        await self._async_command(self._switch.off_token)

    async def _async_command(self, token: str) -> None:
        element = self._switch.element
        await self.async_send({element: command(element, token)})


class CommaxRuvieAllLights(CommaxRuvieEntity, SwitchEntity):
    """Turns every light on or off at once (the 일괄조명 control)."""

    @property
    def is_on(self) -> bool | None:
        """Whether every light is currently on."""
        return self.coordinator.all_lights_on()

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Turn all lights on."""
        await self.coordinator.async_send_all_lights(on=True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Turn all lights off."""
        await self.coordinator.async_send_all_lights(on=False)
