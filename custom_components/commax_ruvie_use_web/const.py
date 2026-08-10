"""Constants for the Commax Ruvie integration."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "commax_ruvie_use_web"
MANUFACTURER: Final = "COMMAX"
MODEL: Final = "Ruvie wall-pad"

# --- config entry keys -------------------------------------------------------
CONF_LOGIN_URL: Final = "login_url"
CONF_DEVICE_ID: Final = "device_id"
CONF_DEVICE_TOKEN: Final = "device_token"
CONF_OS_CODE: Final = "os_code"
CONF_LANG_CODE: Final = "lang_code"

CONF_PROXY_PORT: Final = "proxy_port"
CONF_PROXY_AUTH: Final = "proxy_auth"
CONF_DEVICE_PORT: Final = "device_port"
CONF_SOAP_NS: Final = "soap_ns"
CONF_TIMEOUT: Final = "timeout"

CONF_ALLOW_DOOR_OPEN: Final = "allow_door_open"
CONF_ALLOW_GAS_OPEN: Final = "allow_gas_open"

CONF_ENABLED_CATEGORIES: Final = "enabled_categories"


def _category_slug(category: str) -> str:
    """Convert ``SystemAircon`` to the ``system_aircon`` selector option key."""
    out: list[str] = []
    for index, char in enumerate(category):
        if char.isupper() and index:
            out.append("_")
        out.append(char.lower())
    return "".join(out)


# Device categories the user can turn on or off. Everything installed is still
# discovered; this only decides which categories become entities.
SELECTABLE_CATEGORIES: Final = (
    "Light",
    "BundleLight",
    "Boiler",
    "Fcu",
    "SystemAircon",
    "FanSystem",
    "Curtain",
    "Outlet",
    "GasValve",
    "DoorLock",
    "SmartMetering",
)

# On out of the box; the rest the user enables when they want to control it.
DEFAULT_ENABLED_CATEGORIES: Final = (
    "Light",
    "BundleLight",
    "Boiler",
    "Fcu",
    "SystemAircon",
    "SmartMetering",
)

# Home Assistant selector option keys must be lowercase, so the UI stores these
# slugs; the coordinator maps them back to category names.
SELECTABLE_CATEGORY_SLUGS: Final = tuple(
    _category_slug(c) for c in SELECTABLE_CATEGORIES
)
DEFAULT_ENABLED_SLUGS: Final = tuple(
    _category_slug(c) for c in DEFAULT_ENABLED_CATEGORIES
)
SLUG_TO_CATEGORY: Final = {_category_slug(c): c for c in SELECTABLE_CATEGORIES}

# --- defaults ----------------------------------------------------------------
DEFAULT_LOGIN_URL: Final = "https://www.ruvie.co.kr/app/login/ruvie_new.php"
DEFAULT_OS_CODE: Final = "2"
DEFAULT_LANG_CODE: Final = "ko"
DEFAULT_PROXY_PORT: Final = 30128
DEFAULT_DEVICE_PORT: Final = 29700
DEFAULT_SOAP_NS: Final = "urn:cds"
DEFAULT_TIMEOUT: Final = 15
# Every poll reads *each* discovered device through the vendor's relay, so the
# request count scales with the size of the installation. The default is
# deliberately conservative: hourly keeps a typical 16-device home under 400
# requests a day. Commands are unaffected by this interval, so the cost of the
# default is only how quickly wall-side changes show up. Users who want live
# state can lower it.
DEFAULT_SCAN_INTERVAL: Final = 3600
MIN_SCAN_INTERVAL: Final = 15
MAX_SCAN_INTERVAL: Final = 3600

LOGIN_USER_AGENT: Final = "Container/7 CFNetwork/3860.600.12 Darwin/25.5.0"
SOAP_USER_AGENT: Final = "gSOAP/2.7"

# --- services ----------------------------------------------------------------
SERVICE_SOAP_CALL: Final = "soap_call"
SERVICE_RELOGIN: Final = "relogin"

ATTR_CONFIG_ENTRY_ID: Final = "config_entry_id"
ATTR_METHOD: Final = "method"
ATTR_ORDER: Final = "order"
ATTR_FIELDS: Final = "fields"
