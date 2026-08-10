"""Diagnostics support for Commax Ruvie.

The wall-pad payloads are the main thing worth sharing in a bug report, since
element names vary between firmware revisions.
"""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant

from .const import CONF_DEVICE_ID, CONF_DEVICE_TOKEN, CONF_PROXY_AUTH
from .coordinator import CommaxRuvieConfigEntry

TO_REDACT = {
    CONF_USERNAME,
    CONF_PASSWORD,
    CONF_DEVICE_ID,
    CONF_DEVICE_TOKEN,
    CONF_PROXY_AUTH,
    "ls",
    "device",
    "mac",
    "home",
    "dong",
    "ho",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: CommaxRuvieConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data
    session = coordinator.client.session

    return {
        "entry": {
            "data": async_redact_data(dict(entry.data), TO_REDACT),
            "options": async_redact_data(dict(entry.options), TO_REDACT),
        },
        "session": async_redact_data(dict(session.raw) if session else {}, TO_REDACT),
        "discovery": {
            "counts": coordinator.discovery.counts,
            "devices": [str(key) for key in coordinator.discovery.devices],
        },
        "state": {
            str(key): item.values for key, item in (coordinator.data or {}).items()
        },
    }
