"""Tests for the config and options flow."""

from __future__ import annotations

from datetime import timedelta
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_PASSWORD, CONF_SCAN_INTERVAL, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.commax_ruvie_use_web.api.exceptions import (
    RuvieAuthError,
    RuvieConnectionError,
)
from custom_components.commax_ruvie_use_web.const import CONF_ALLOW_DOOR_OPEN, DOMAIN
from tests.conftest import SESSION

USER_INPUT = {
    CONF_USERNAME: "tester",
    CONF_PASSWORD: "secret",
    "advanced": {"login_url": "https://www.ruvie.co.kr/app/login/ruvie_new.php"},
}


@pytest.fixture
def mock_login() -> AsyncMock:
    """Patch the login and the device read the config flow uses to validate."""
    with (
        patch(
            "custom_components.commax_ruvie_use_web.config_flow.RuvieClient.async_login",
            autospec=True,
        ) as login,
        patch(
            "custom_components.commax_ruvie_use_web.config_flow.RuvieClient.async_get_item",
            autospec=True,
        ),
    ):
        login.return_value = SESSION
        yield login


@pytest.mark.usefixtures("mock_client", "mock_discovery")
async def test_user_flow_creates_an_entry(
    hass: HomeAssistant, mock_login: AsyncMock
) -> None:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Commax Ruvie 101-1502"
    assert result["result"].unique_id == "aabbccddeeff"
    assert result["data"][CONF_USERNAME] == "tester"
    # The collapsed section is flattened into the stored data, not nested.
    assert "advanced" not in result["data"]
    assert result["data"]["login_url"].endswith("ruvie_new.php")


@pytest.mark.usefixtures("mock_client", "mock_discovery")
async def test_wrong_proxy_credential_is_reported(
    hass: HomeAssistant, mock_login: AsyncMock
) -> None:
    """A 407 on the validating read must surface as a proxy-auth error."""
    from custom_components.commax_ruvie_use_web.api import RuvieProxyAuthError

    with patch(
        "custom_components.commax_ruvie_use_web.config_flow.RuvieClient.async_get_item",
        side_effect=RuvieProxyAuthError("407"),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], USER_INPUT
        )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_proxy_auth"}


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (RuvieAuthError("nope"), "invalid_auth"),
        (RuvieConnectionError("offline"), "cannot_connect"),
    ],
)
@pytest.mark.usefixtures("mock_client", "mock_discovery")
async def test_user_flow_reports_errors_and_recovers(
    hass: HomeAssistant,
    mock_login: AsyncMock,
    error: Exception,
    expected: str,
) -> None:
    mock_login.side_effect = error
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )

    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": expected}

    # The form must stay usable once the cause is gone.
    mock_login.side_effect = None
    mock_login.return_value = SESSION
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.usefixtures("mock_client", "mock_discovery")
async def test_duplicate_wall_pad_is_rejected(
    hass: HomeAssistant, mock_login: AsyncMock, config_entry: MockConfigEntry
) -> None:
    config_entry.add_to_hass(hass)

    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], USER_INPUT
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.usefixtures("mock_client", "mock_discovery")
async def test_reauth_updates_the_password(
    hass: HomeAssistant, mock_login: AsyncMock, config_entry: MockConfigEntry
) -> None:
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reauth_flow(hass)

    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_PASSWORD: "rotated"}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert config_entry.data[CONF_PASSWORD] == "rotated"


@pytest.mark.usefixtures("mock_client", "mock_discovery")
async def test_options_flow_stores_choices(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM

    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {CONF_SCAN_INTERVAL: 60, CONF_ALLOW_DOOR_OPEN: True},
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.options[CONF_ALLOW_DOOR_OPEN] is True
    assert config_entry.options[CONF_SCAN_INTERVAL] == 60


@pytest.mark.usefixtures("mock_client", "mock_discovery")
async def test_polling_interval_accepts_one_hour(
    hass: HomeAssistant, config_entry: MockConfigEntry
) -> None:
    """An hourly interval must be selectable, not clipped by the form's ceiling."""
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SCAN_INTERVAL: 3600}
    )
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.options[CONF_SCAN_INTERVAL] == 3600
    coordinator = config_entry.runtime_data
    assert coordinator.update_interval == timedelta(seconds=3600)
