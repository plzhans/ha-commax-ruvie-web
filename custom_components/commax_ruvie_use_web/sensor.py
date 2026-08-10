"""Sensor platform: metering, standby-power cutoff and diagnostic status.

Metering values are confirmed against real hardware. Each reading is split
across two elements: ``<name>Value`` holds the integer part and
``<name>PointValue`` the fractional digits, so ``waterValue=958`` with
``waterPointValue=1`` means 958.1 m³.
"""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import (
    UnitOfEnergy,
    UnitOfPower,
    UnitOfVolume,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .api.model import as_float
from .categories import DeviceKey
from .coordinator import CommaxRuvieConfigEntry, CommaxRuvieCoordinator
from .entity import CommaxRuvieEntity

#: Categories that only get a diagnostic status sensor, disabled by default.
STATUS_CATEGORIES = ("RoomAuto", "Rf")


@dataclass(frozen=True, kw_only=True)
class MeterSpec:
    """One metering reading, assembled from a Value/PointValue element pair."""

    key: str
    """Translation key and unique-id suffix."""

    base: str
    """Element prefix, e.g. ``water`` for waterValue + waterPointValue."""

    device_class: SensorDeviceClass | None = None
    unit: str | None = None
    state_class: SensorStateClass = SensorStateClass.TOTAL_INCREASING


#: The meters a SmartMetering device reports. Confirmed element names.
METERS: tuple[MeterSpec, ...] = (
    MeterSpec(
        key="water",
        base="water",
        device_class=SensorDeviceClass.WATER,
        unit=UnitOfVolume.CUBIC_METERS,
    ),
    MeterSpec(
        key="gas",
        base="gas",
        device_class=SensorDeviceClass.GAS,
        unit=UnitOfVolume.CUBIC_METERS,
    ),
    MeterSpec(
        key="electricity",
        base="electricity",
        device_class=SensorDeviceClass.ENERGY,
        unit=UnitOfEnergy.KILO_WATT_HOUR,
    ),
    MeterSpec(
        key="hot_water",
        base="warmwater",
        device_class=SensorDeviceClass.WATER,
        unit=UnitOfVolume.CUBIC_METERS,
    ),
    # District-heating heat quantity: the unit varies by provider (Mcal/GJ), so
    # it is reported as a plain increasing number rather than asserting one.
    MeterSpec(key="heating", base="heatpower"),
    # Instantaneous electricity is the live draw, not a cumulative total.
    MeterSpec(
        key="power_now",
        base="electricityInstantaneous",
        device_class=SensorDeviceClass.POWER,
        unit=UnitOfPower.WATT,
        state_class=SensorStateClass.MEASUREMENT,
    ),
)


def _combine(values: dict[str, str], base: str) -> float | None:
    """Merge ``<base>Value`` and ``<base>PointValue`` into one number."""
    whole = values.get(f"{base}Value")
    if as_float(whole) is None:
        return None
    point = values.get(f"{base}PointValue")
    if point and point.isdigit():
        return as_float(f"{whole}.{point}")
    return as_float(whole)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: CommaxRuvieConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Create metering sensors and diagnostic status sensors."""
    coordinator = entry.runtime_data
    entities: list[SensorEntity] = []

    for key in coordinator.keys_for("SmartMetering"):
        values = coordinator.values(key)
        entities.extend(
            CommaxRuvieMeter(coordinator, key, meter)
            for meter in METERS
            if _combine(values, meter.base) is not None
        )

    for category in STATUS_CATEGORIES:
        entities.extend(
            CommaxRuvieStatus(coordinator, key)
            for key in coordinator.keys_for(category)
        )

    async_add_entities(entities)


class CommaxRuvieMeter(CommaxRuvieEntity, SensorEntity):
    """A single utility meter reading."""

    _provides_own_name = True

    def __init__(
        self,
        coordinator: CommaxRuvieCoordinator,
        key: DeviceKey,
        meter: MeterSpec,
    ) -> None:
        """Bind the sensor to one meter of the SmartMetering device."""
        super().__init__(coordinator, key)
        self._meter = meter
        self._attr_unique_id = f"{self._attr_unique_id}_{meter.key}"
        self._attr_translation_key = meter.key
        self._attr_translation_placeholders = {}
        self._attr_device_class = meter.device_class
        self._attr_native_unit_of_measurement = meter.unit
        self._attr_state_class = meter.state_class

    @property
    def native_value(self) -> float | None:
        """The combined meter reading."""
        return _combine(self.values, self._meter.base)

    @property
    def extra_state_attributes(self) -> dict[str, str]:
        """The source element base, for troubleshooting."""
        return {"element": f"{self._meter.base}Value"}


class CommaxRuvieStatus(CommaxRuvieEntity, SensorEntity):
    """Raw status of a read-only device, for diagnostics and templates."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    @property
    def native_value(self) -> str | None:
        """The primary state token, or the first payload value."""
        if token := self.state_token():
            return token
        return next(iter(self.values.values()), None)
