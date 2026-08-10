"""Integration-level services.

``soap_call`` is the escape hatch for wall-pad features this integration does
not model yet; ``relogin`` forces a fresh relay session after an ISP or
wall-pad address change.
"""

from __future__ import annotations

from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
import voluptuous as vol

from .api import RuvieError
from .const import (
    ATTR_CONFIG_ENTRY_ID,
    ATTR_FIELDS,
    ATTR_METHOD,
    ATTR_ORDER,
    DOMAIN,
    SERVICE_RELOGIN,
    SERVICE_SOAP_CALL,
)
from .coordinator import CommaxRuvieConfigEntry, CommaxRuvieCoordinator

SOAP_CALL_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_CONFIG_ENTRY_ID): cv.string,
        vol.Required(ATTR_METHOD): cv.string,
        vol.Optional(ATTR_ORDER): vol.All(vol.Coerce(int), vol.Range(min=0)),
        vol.Optional(ATTR_FIELDS): vol.Schema({cv.string: vol.Coerce(str)}),
    }
)

RELOGIN_SCHEMA = vol.Schema({vol.Required(ATTR_CONFIG_ENTRY_ID): cv.string})


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the integration services once."""
    if hass.services.has_service(DOMAIN, SERVICE_SOAP_CALL):
        return

    hass.services.async_register(
        DOMAIN,
        SERVICE_SOAP_CALL,
        _async_soap_call,
        schema=SOAP_CALL_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_RELOGIN,
        _async_relogin,
        schema=RELOGIN_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )


def _coordinator(call: ServiceCall) -> CommaxRuvieCoordinator:
    """Resolve the target config entry, raising a user-facing error if unusable."""
    entry_id: str = call.data[ATTR_CONFIG_ENTRY_ID]
    entry: CommaxRuvieConfigEntry | None = call.hass.config_entries.async_get_entry(
        entry_id
    )
    if entry is None or entry.domain != DOMAIN:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="entry_not_found",
            translation_placeholders={"entry_id": entry_id},
        )
    if not hasattr(entry, "runtime_data") or entry.runtime_data is None:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="entry_not_loaded",
            translation_placeholders={"entry_id": entry_id},
        )
    return entry.runtime_data


async def _async_soap_call(call: ServiceCall) -> ServiceResponse:
    """Call an arbitrary SOAP method and return the parsed response."""
    coordinator = _coordinator(call)
    try:
        response = await coordinator.client.async_raw_call(
            call.data[ATTR_METHOD],
            call.data.get(ATTR_ORDER),
            call.data.get(ATTR_FIELDS),
        )
    except RuvieError as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="soap_call_failed",
            translation_placeholders={"error": str(err)},
        ) from err

    return {"method": response.method, "values": dict(response.values)}


async def _async_relogin(call: ServiceCall) -> ServiceResponse:
    """Force a fresh relay session and report the new endpoints."""
    coordinator = _coordinator(call)
    try:
        session = await coordinator.client.async_ensure_session(force=True)
    except RuvieError as err:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="relogin_failed",
            translation_placeholders={"error": str(err)},
        ) from err

    await coordinator.async_request_refresh()
    return {
        "proxy_host": session.proxy_host,
        "device_host": session.device_host,
        "label": session.label,
    }
