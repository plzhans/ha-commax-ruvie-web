"""Fixtures for the Home Assistant integration tests."""

from __future__ import annotations

from collections.abc import Generator
from unittest.mock import AsyncMock, patch

from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.commax_ruvie_use_web.api.client import ItemResult, RuvieSession
from custom_components.commax_ruvie_use_web.categories import DeviceKey, Discovery
from custom_components.commax_ruvie_use_web.const import (
    CONF_ENABLED_CATEGORIES,
    DOMAIN,
    SELECTABLE_CATEGORY_SLUGS,
)

pytest_plugins = ("pytest_homeassistant_custom_component",)

SESSION = RuvieSession(
    {
        "code": "OK",
        "ls": "203.0.113.10",
        "device": "192.0.2.20",
        "ssl": "N",
        "mac": "aabbccddeeff",
        "dong": "101",
        "ho": "1502",
    }
)

#: One device per platform, with payloads shaped like the wall-pad's.
FIXTURE_DEVICES: dict[DeviceKey, dict[str, str]] = {
    DeviceKey(category="Light", order=1): {
        "order": "1",
        "lightPower": "lightPower-Off",
    },
    DeviceKey(category="Light", order=2): {
        "order": "2",
        "lightPower": "lightPower-On",
    },
    DeviceKey(category="BundleLight", order=1): {
        "bundleLightPower": "bundleLightPower-AllOff"
    },
    DeviceKey(category="Boiler", order=1): {
        "boilerPower": "boilerPower-On",
        "boilerRequestedTemperature": "24",
        "boilerCurrentTemperature": "22.5",
    },
    DeviceKey(category="GasValve", order=1): {"gvStatus": "gvStatus-Close"},
    DeviceKey(category="FanSystem", order=1): {
        "fanSystemPower": "fanSystemPower-Off",
        "fanSystemWind": "fanSystemWind-Low",
    },
    DeviceKey(category="Curtain", order=1): {"curtainStatus": "curtainStatus-Close"},
    DeviceKey(category="DoorLock", order=1): {"dlStatus": "dlStatus-Close"},
    DeviceKey(category="Outlet", order=1): {"outletPower": "outletPower-On"},
    DeviceKey(category="SmartMetering", order=1): {
        "order": "1",
        "waterValue": "958",
        "waterPointValue": "1",
        "gasValue": "118",
        "gasPointValue": "7",
        "electricityValue": "38852",
        "electricityPointValue": "6",
        "electricityInstantaneousValue": "1507",
        "electricityInstantaneousPointValue": "0",
    },
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(
    enable_custom_integrations: None,
) -> None:
    """Let Home Assistant load this custom integration in every test."""
    return


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """Return a configured wall-pad entry with every category enabled."""
    return MockConfigEntry(
        domain=DOMAIN,
        title="Commax Ruvie 101-1502",
        unique_id="aabbccddeeff",
        data={
            CONF_USERNAME: "tester",
            CONF_PASSWORD: "secret",
            # Tests exercise every platform, so enable all categories rather
            # than only the default set.
            CONF_ENABLED_CATEGORIES: list(SELECTABLE_CATEGORY_SLUGS),
        },
    )


@pytest.fixture
def mock_client() -> Generator[AsyncMock]:
    """Replace the SOAP client with one answering from FIXTURE_DEVICES."""
    with patch(
        "custom_components.commax_ruvie_use_web.coordinator.RuvieClient", autospec=True
    ) as client_class:
        client = client_class.return_value
        client.session = SESSION
        client.async_ensure_session = AsyncMock(return_value=SESSION)
        client.async_set_device = AsyncMock(return_value=True)

        async def _get_item(category: str, order: int = 1) -> ItemResult:
            key = DeviceKey(category=category, order=order)
            values = FIXTURE_DEVICES.get(key)
            if values is None:
                raise LookupError(key)
            return ItemResult(
                category=category,
                order=order,
                values=dict(values),
                inner="".join(f"<{k}>{v}</{k}>" for k, v in values.items()),
                return_type=None,
            )

        client.async_get_item = AsyncMock(side_effect=_get_item)
        yield client


@pytest.fixture
def mock_discovery() -> Generator[None]:
    """Skip probing and hand the coordinator the fixture device list."""

    async def _discover(_client: object) -> Discovery:
        return Discovery(devices=list(FIXTURE_DEVICES))

    with patch(
        "custom_components.commax_ruvie_use_web.coordinator.async_discover",
        side_effect=_discover,
    ):
        yield
