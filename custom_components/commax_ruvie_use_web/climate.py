"""Climate platform: boilers, FCU units and system air conditioners."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api.model import as_float, command, enum_suffix, pick_key
from .categories import DeviceKey
from .const import DOMAIN
from .coordinator import CommaxRuvieConfigEntry, CommaxRuvieCoordinator
from .entity import CommaxRuvieEntity

#: Fan tokens the wall-pad accepts, in Home Assistant's ordering.
FAN_TOKENS: dict[str, str] = {"low": "Low", "medium": "Middle", "high": "High"}


@dataclass(frozen=True, kw_only=True)
class ClimateSpec:
    """Maps a category onto the climate entity contract."""

    category: str
    power_element: str
    on_token: str
    off_token: str
    active_mode: HVACMode
    momentary: bool = False
    target_element: str | None = None
    target_candidates: tuple[str, ...] = ()
    current_candidates: tuple[str, ...] = ()
    mode_element: str | None = None
    mode_tokens: dict[HVACMode, str] = field(default_factory=dict)
    fan_element_candidates: tuple[str, ...] = ()
    min_temp: float = 5
    max_temp: float = 40


CLIMATES: tuple[ClimateSpec, ...] = (
    ClimateSpec(
        category="Boiler",
        power_element="boilerPower",
        on_token="On",
        off_token="Off",
        active_mode=HVACMode.HEAT,
        target_element="boilerRequestedTemperature",
        target_candidates=(
            "boilerRequestedTemperature",
            "boilerSetTemperature",
            "boilerReservedTemperature",
        ),
        current_candidates=("boilerCurrentTemperature", "boilerTemperature"),
        min_temp=5,
        max_temp=40,
    ),
    ClimateSpec(
        category="Fcu",
        power_element="fcuPower",
        on_token="On",
        off_token="Off",
        active_mode=HVACMode.HEAT,
        target_element="fcuSetTemperature",
        target_candidates=("fcuSetTemperature", "fcuRequestedTemperature"),
        current_candidates=("fcuCurrentTemperature", "fcuTemperature"),
        mode_element="fcuMode",
        mode_tokens={
            HVACMode.HEAT: "Heat",
            HVACMode.COOL: "Cool",
            HVACMode.FAN_ONLY: "Fan",
        },
        fan_element_candidates=("fcuWind", "fcuFanSpeed", "fcuWindLevel"),
        min_temp=5,
        max_temp=40,
    ),
    ClimateSpec(
        category="SystemAircon",
        power_element="systemAirconDo",
        on_token="Power-Start",
        off_token="Power-Stop",
        active_mode=HVACMode.COOL,
        momentary=True,
        target_element="systemAirconSetTemperature",
        target_candidates=(
            "systemAirconSetTemperature",
            "systemAirconRequestedTemperature",
        ),
        current_candidates=(
            "systemAirconCurrentTemperature",
            "systemAirconTemperature",
        ),
        min_temp=16,
        max_temp=30,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CommaxRuvieConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up a climate entity per discovered heating/cooling device."""
    coordinator = entry.runtime_data
    async_add_entities(
        CommaxRuvieClimate(coordinator, key, spec)
        for spec in CLIMATES
        for key in coordinator.keys_for(spec.category)
    )


class CommaxRuvieClimate(CommaxRuvieEntity, ClimateEntity):
    """A wall-pad heating or cooling unit."""

    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_target_temperature_step = 1

    def __init__(
        self,
        coordinator: CommaxRuvieCoordinator,
        key: DeviceKey,
        spec: ClimateSpec,
    ) -> None:
        """Derive the supported feature set from what the device actually reports."""
        super().__init__(coordinator, key)
        self._climate = spec
        self._attr_min_temp = spec.min_temp
        self._attr_max_temp = spec.max_temp

        values = coordinator.values(key)
        features = ClimateEntityFeature(0)

        self._target_key = pick_key(values, *spec.target_candidates)
        if self._target_key and spec.target_element:
            features |= ClimateEntityFeature.TARGET_TEMPERATURE

        self._fan_key = pick_key(values, *spec.fan_element_candidates)
        if self._fan_key:
            features |= ClimateEntityFeature.FAN_MODE
            self._attr_fan_modes = list(FAN_TOKENS)

        features |= ClimateEntityFeature.TURN_ON | ClimateEntityFeature.TURN_OFF
        self._attr_supported_features = features

        modes = [HVACMode.OFF, spec.active_mode]
        if spec.mode_element and pick_key(values, spec.mode_element):
            modes = [HVACMode.OFF, *spec.mode_tokens]
        self._attr_hvac_modes = modes

    # -- state --------------------------------------------------------------
    @property
    def hvac_mode(self) -> HVACMode | None:
        """Current mode: OFF unless the unit reports itself running."""
        if not self.power_state():
            return HVACMode.OFF
        spec = self._climate
        if spec.mode_element:
            token = (enum_suffix(self.value(spec.mode_element)) or "").lower()
            for mode, candidate in spec.mode_tokens.items():
                if candidate.lower() == token:
                    return mode
        return spec.active_mode

    @property
    def current_temperature(self) -> float | None:
        """Temperature measured by the unit, when it reports one."""
        return as_float(self.value(*self._climate.current_candidates))

    @property
    def target_temperature(self) -> float | None:
        """Temperature the unit is set to."""
        if not self._target_key:
            return None
        return as_float(self.values.get(self._target_key))

    @property
    def fan_mode(self) -> str | None:
        """Current fan level, mapped back to Home Assistant's vocabulary."""
        if not self._fan_key:
            return None
        token = (enum_suffix(self.values.get(self._fan_key)) or "").lower()
        return next(
            (mode for mode, pad in FAN_TOKENS.items() if pad.lower() == token), None
        )

    # -- commands -----------------------------------------------------------
    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Switch the unit off, or on into ``hvac_mode``."""
        spec = self._climate
        if hvac_mode == HVACMode.OFF:
            await self._async_power(on=False)
            return

        await self._async_power(on=True)
        if spec.mode_element and hvac_mode in spec.mode_tokens:
            token = spec.mode_tokens[hvac_mode]
            await self.async_send(
                {spec.mode_element: command(spec.mode_element, token)}
            )

    async def async_turn_on(self) -> None:
        """Turn the unit on in its default mode."""
        await self._async_power(on=True)

    async def async_turn_off(self) -> None:
        """Turn the unit off."""
        await self._async_power(on=False)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Set the target temperature."""
        temperature = kwargs.get(ATTR_TEMPERATURE)
        spec = self._climate
        if temperature is None or not spec.target_element:
            return
        if not self._target_key:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="feature_unsupported",
                translation_placeholders={"feature": "target temperature"},
            )
        await self.async_send({spec.target_element: str(round(temperature))})

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        """Set the fan level."""
        if not self._fan_key or fan_mode not in FAN_TOKENS:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="feature_unsupported",
                translation_placeholders={"feature": "fan mode"},
            )
        await self.async_send(
            {self._fan_key: command(self._fan_key, FAN_TOKENS[fan_mode])}
        )

    async def _async_power(self, *, on: bool) -> None:
        spec = self._climate
        token = spec.on_token if on else spec.off_token
        await self.async_send(
            {spec.power_element: command(spec.power_element, token)},
            force=spec.momentary,
        )
