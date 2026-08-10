"""End-to-end setup tests: the integration must actually boot inside HA."""

from __future__ import annotations

from unittest.mock import AsyncMock

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import (
    ATTR_ENTITY_ID,
    SERVICE_LOCK,
    SERVICE_OPEN,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    STATE_OFF,
    STATE_ON,
    Platform,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.commax_ruvie_use_web.const import CONF_ALLOW_DOOR_OPEN, DOMAIN


async def _setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


@pytest.mark.usefixtures("mock_client", "mock_discovery")
async def test_entry_sets_up_every_platform(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)

    assert config_entry.state is ConfigEntryState.LOADED
    assert hass.states.get("light.light_1") is not None

    # One entity per platform the fixture devices cover.
    domains = {state.domain for state in hass.states.async_all()}
    assert {
        Platform.LIGHT,
        Platform.SWITCH,
        Platform.CLIMATE,
        Platform.FAN,
        Platform.COVER,
        Platform.LOCK,
        Platform.VALVE,
        Platform.SENSOR,
    } <= domains


@pytest.mark.usefixtures("mock_client", "mock_discovery")
async def test_light_state_reflects_the_payload(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)

    assert hass.states.get("light.light_1").state == STATE_OFF
    assert hass.states.get("light.light_2").state == STATE_ON


@pytest.mark.usefixtures("mock_discovery")
async def test_turning_a_light_on_sends_the_vendor_token(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    await _setup(hass, config_entry)

    await hass.services.async_call(
        Platform.LIGHT,
        SERVICE_TURN_ON,
        {ATTR_ENTITY_ID: "light.light_1"},
        blocking=True,
    )

    spec, order, fields = mock_client.async_set_device.call_args.args
    assert spec.category == "Light"
    assert order == 1
    assert fields == {"lightPower": "lightPower-On"}


@pytest.mark.usefixtures("mock_discovery")
async def test_a_command_updates_optimistically_without_reading_back(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """A confirming read races the device and flickers the state back.

    So a command must not read the device back; it reflects the commanded value
    at once and lets the next poll reconcile.
    """
    await _setup(hass, config_entry)
    entity_id = "light.light_1"
    assert hass.states.get(entity_id).state == STATE_OFF
    mock_client.async_get_item.reset_mock()

    await hass.services.async_call(
        Platform.LIGHT,
        SERVICE_TURN_ON,
        {ATTR_ENTITY_ID: entity_id},
        blocking=True,
    )
    await hass.async_block_till_done()

    # No read-back, and the state shows the commanded value immediately.
    assert mock_client.async_get_item.call_args_list == []
    assert hass.states.get(entity_id).state == STATE_ON


@pytest.mark.usefixtures("mock_discovery")
async def test_curtain_commands_are_forced(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """`curtainDo` reports the last action, so a repeat must still be sent."""
    await _setup(hass, config_entry)

    await hass.services.async_call(
        Platform.COVER,
        "close_cover",
        {ATTR_ENTITY_ID: "cover.curtain"},
        blocking=True,
    )

    _, _, fields = mock_client.async_set_device.call_args.args
    assert fields == {"curtainDo": "curtainDo-Close"}
    assert mock_client.async_set_device.call_args.kwargs["force"] is True


@pytest.mark.usefixtures("mock_client", "mock_discovery")
async def test_door_open_is_refused_until_opted_in(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    entity_id = "lock.door_lock"

    assert hass.states.get(entity_id).state == "locked"
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            Platform.LOCK,
            SERVICE_OPEN,
            {ATTR_ENTITY_ID: entity_id},
            blocking=True,
        )


@pytest.mark.usefixtures("mock_discovery")
async def test_door_open_works_once_opted_in(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        config_entry, options={CONF_ALLOW_DOOR_OPEN: True}
    )
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    await hass.services.async_call(
        Platform.LOCK,
        SERVICE_OPEN,
        {ATTR_ENTITY_ID: "lock.door_lock"},
        blocking=True,
    )

    _, _, fields = mock_client.async_set_device.call_args.args
    assert fields == {"dlDo": "dlDo-Door-Open"}


@pytest.mark.usefixtures("mock_client", "mock_discovery")
async def test_gas_valve_cannot_be_opened_by_default(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    state = hass.states.get("valve.gas_valve")

    assert state.state == "closed"
    # OPEN must not be advertised, so Home Assistant itself rejects the call.
    assert state.attributes["supported_features"] == 2


@pytest.mark.usefixtures("mock_client", "mock_discovery")
async def test_metering_combines_value_and_point(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)

    water = hass.states.get("sensor.metering_water")
    assert water is not None
    # 958 + point 1 -> 958.1, not 958.
    assert water.state == "958.1"
    assert water.attributes["device_class"] == "water"

    power = hass.states.get("sensor.metering_power_now")
    assert power is not None
    assert power.state == "1507.0"
    assert power.attributes["device_class"] == "power"


@pytest.mark.usefixtures("mock_client", "mock_discovery")
async def test_unload(hass: HomeAssistant, config_entry: MockConfigEntry) -> None:
    await _setup(hass, config_entry)

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.NOT_LOADED


@pytest.mark.usefixtures("mock_client", "mock_discovery")
async def test_services_are_registered(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)

    assert hass.services.has_service(DOMAIN, "soap_call")
    assert hass.services.has_service(DOMAIN, "relogin")


@pytest.mark.usefixtures("mock_client", "mock_discovery")
async def test_boiler_is_a_climate_entity(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    await _setup(hass, config_entry)
    state = hass.states.get("climate.boiler")

    assert state.state == "heat"
    assert state.attributes["temperature"] == 24
    assert state.attributes["current_temperature"] == 22.5


@pytest.mark.usefixtures("mock_discovery")
async def test_all_lights_commands_the_light_struct(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """All-lights must drive the Light struct, not the composite BundleLight."""
    await _setup(hass, config_entry)

    await hass.services.async_call(
        Platform.SWITCH,
        SERVICE_TURN_OFF,
        {ATTR_ENTITY_ID: "switch.all_lights"},
        blocking=True,
    )

    spec, _, fields = mock_client.async_set_device.call_args.args
    assert spec.category == "Light"
    assert fields == {"lightPower": "lightPower-AllOff"}
    assert mock_client.async_set_device.call_args.kwargs["force"] is True

    await hass.async_block_till_done()
    # Every light reflects the change at once, not just the one written to.
    assert hass.states.get("light.light_1").state == STATE_OFF
    assert hass.states.get("light.light_2").state == STATE_OFF


@pytest.mark.usefixtures("mock_client", "mock_discovery")
async def test_lock_service_locks(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    await _setup(hass, config_entry)

    await hass.services.async_call(
        Platform.LOCK,
        SERVICE_LOCK,
        {ATTR_ENTITY_ID: "lock.door_lock"},
        blocking=True,
    )

    _, _, fields = mock_client.async_set_device.call_args.args
    assert fields == {"dlDo": "dlDo-Door-Close"}


@pytest.mark.usefixtures("mock_discovery")
async def test_proxy_407_does_not_trigger_reauth(
    hass: HomeAssistant, config_entry: MockConfigEntry, mock_client: AsyncMock
) -> None:
    """407 is the relay's own credential, not the user's — reauth cannot fix it."""
    from custom_components.commax_ruvie_use_web.api import RuvieProxyAuthError

    mock_client.async_get_item.side_effect = RuvieProxyAuthError("407")
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    assert not list(config_entry.async_get_active_flows(hass, {"reauth"}))


@pytest.mark.usefixtures("mock_client", "mock_discovery")
async def test_disabled_categories_create_no_entities(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    """Only the enabled categories become entities."""
    from custom_components.commax_ruvie_use_web.const import CONF_ENABLED_CATEGORIES

    config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        config_entry, data={**config_entry.data, CONF_ENABLED_CATEGORIES: ["Light"]}
    )
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get("light.light_1") is not None
    # Boiler is installed but not enabled, so no climate entity exists.
    assert hass.states.get("climate.boiler") is None
    assert hass.states.get("valve.gas_valve") is None
