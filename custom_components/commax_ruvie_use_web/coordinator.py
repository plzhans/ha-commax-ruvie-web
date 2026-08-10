"""Polling coordinator for a Commax Ruvie wall-pad."""

from __future__ import annotations

from datetime import timedelta
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_PASSWORD, CONF_SCAN_INTERVAL, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryError,
    HomeAssistantError,
)
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    ItemResult,
    RuvieAuthError,
    RuvieClient,
    RuvieCredentials,
    RuvieError,
    RuvieProxyAuthError,
    RuvieTransportOptions,
    async_discover,
)
from .api.model import as_bool, pick
from .categories import CATEGORY_BY_NAME, CategorySpec, DeviceKey, Discovery
from .const import (
    CONF_ALLOW_DOOR_OPEN,
    CONF_ALLOW_GAS_OPEN,
    CONF_DEVICE_ID,
    CONF_DEVICE_PORT,
    CONF_DEVICE_TOKEN,
    CONF_ENABLED_CATEGORIES,
    CONF_LANG_CODE,
    CONF_LOGIN_URL,
    CONF_OS_CODE,
    CONF_PROXY_AUTH,
    CONF_PROXY_PORT,
    CONF_SOAP_NS,
    CONF_TIMEOUT,
    DEFAULT_DEVICE_PORT,
    DEFAULT_ENABLED_SLUGS,
    DEFAULT_LANG_CODE,
    DEFAULT_LOGIN_URL,
    DEFAULT_OS_CODE,
    DEFAULT_PROXY_PORT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SOAP_NS,
    DEFAULT_TIMEOUT,
    DOMAIN,
    LOGIN_USER_AGENT,
    SLUG_TO_CATEGORY,
    SOAP_USER_AGENT,
)

_LOGGER = logging.getLogger(__name__)

type CommaxRuvieConfigEntry = ConfigEntry[CommaxRuvieCoordinator]


class CommaxRuvieCoordinator(DataUpdateCoordinator[dict[DeviceKey, ItemResult]]):
    """Polls every discovered device and fans the results out to entities."""

    config_entry: CommaxRuvieConfigEntry

    def __init__(self, hass: HomeAssistant, entry: CommaxRuvieConfigEntry) -> None:
        """Build the client from ``entry`` and set up the polling interval."""
        options = {**entry.data, **entry.options}
        scan_interval = int(options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))

        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )

        credentials = RuvieCredentials(
            login_url=options.get(CONF_LOGIN_URL, DEFAULT_LOGIN_URL),
            user_id=entry.data[CONF_USERNAME],
            password=entry.data[CONF_PASSWORD],
            device_id=options.get(CONF_DEVICE_ID, ""),
            device_token=options.get(CONF_DEVICE_TOKEN, ""),
            os_code=str(options.get(CONF_OS_CODE, DEFAULT_OS_CODE)),
            lang_code=str(options.get(CONF_LANG_CODE, DEFAULT_LANG_CODE)),
        )
        transport = RuvieTransportOptions(
            proxy_port=int(options.get(CONF_PROXY_PORT, DEFAULT_PROXY_PORT)),
            device_port=int(options.get(CONF_DEVICE_PORT, DEFAULT_DEVICE_PORT)),
            proxy_auth=str(options.get(CONF_PROXY_AUTH, "")),
            soap_namespace=str(options.get(CONF_SOAP_NS, DEFAULT_SOAP_NS)),
            timeout=int(options.get(CONF_TIMEOUT, DEFAULT_TIMEOUT)),
            login_user_agent=LOGIN_USER_AGENT,
            soap_user_agent=SOAP_USER_AGENT,
        )

        # The relay proxy and the wall-pad both speak plain HTTP/1.1 with
        # `Connection: close`, so this integration keeps its own session rather
        # than sharing Home Assistant's pooled one.
        self.client = RuvieClient(
            async_create_clientsession(hass),
            credentials,
            transport,
        )
        self.discovery = Discovery()
        self.allow_door_open = bool(options.get(CONF_ALLOW_DOOR_OPEN, False))
        self.allow_gas_open = bool(options.get(CONF_ALLOW_GAS_OPEN, False))
        # Stored values are lowercase selector slugs; map them to category
        # names, tolerating a category name that slips through unchanged.
        self.enabled_categories = {
            SLUG_TO_CATEGORY.get(value, value)
            for value in options.get(CONF_ENABLED_CATEGORIES, DEFAULT_ENABLED_SLUGS)
        }

    async def _async_setup(self) -> None:
        """Log in and enumerate the installed devices once, before first refresh."""
        try:
            await self.client.async_ensure_session(force=True)
            self.discovery = await async_discover(self.client)
        except RuvieAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except RuvieProxyAuthError as err:
            # Reauthentication cannot fix this — the Ruvie login already
            # succeeded. Point at the option that can.
            raise ConfigEntryError(
                translation_domain=DOMAIN,
                translation_key="proxy_auth_required",
            ) from err
        except RuvieError as err:
            raise UpdateFailed(f"Discovery failed: {err}") from err

        if not self.discovery.devices:
            raise UpdateFailed("The wall-pad reported no controllable devices")

    async def _async_update_data(self) -> dict[DeviceKey, ItemResult]:
        """Read every enabled device once.

        Disabled categories are skipped entirely -- no entity, no request -- so
        turning a category off also cuts its share of the relay traffic.
        """
        wanted = [
            key
            for key in self.discovery.devices
            if key.category in self.enabled_categories
        ]
        if not wanted:
            return {}

        results: dict[DeviceKey, ItemResult] = {}
        failures: list[str] = []
        for key in wanted:
            try:
                results[key] = await self.client.async_get_item(key.category, key.order)
            except RuvieAuthError as err:
                raise ConfigEntryAuthFailed(str(err)) from err
            except RuvieProxyAuthError as err:
                raise ConfigEntryError(
                    translation_domain=DOMAIN,
                    translation_key="proxy_auth_required",
                ) from err
            except RuvieError as err:
                failures.append(f"{key}: {err}")

        if not results:
            raise UpdateFailed("No device could be read: " + "; ".join(failures[:3]))
        if failures:
            _LOGGER.debug("Some devices did not answer: %s", "; ".join(failures))
        return results

    # -- helpers used by the entity platforms -------------------------------
    def item(self, key: DeviceKey) -> ItemResult | None:
        """Return the last reading for ``key``."""
        return (self.data or {}).get(key)

    def values(self, key: DeviceKey) -> dict[str, str]:
        """Return the last payload values for ``key``, empty when unavailable."""
        item = self.item(key)
        return item.values if item else {}

    def all_lights_on(self) -> bool | None:
        """Whether every light currently reports on, for the all-lights switch."""
        states = [
            as_bool(pick(self.values(key), "lightPower"))
            for key in self.discovery.devices
            if key.category == "Light"
        ]
        present = [s for s in states if s is not None]
        return all(present) if present else None

    async def async_send_all_lights(self, *, on: bool) -> None:
        """Turn every light on or off with one wall-pad command.

        The wall-pad's Light struct carries ``lightPower-AllOn``/``-AllOff``
        commands that act on all lights at once; the composite BundleLight
        panel does not drive the lights directly.
        """
        lights = [d for d in self.discovery.devices if d.category == "Light"]
        if not lights:
            return

        spec = CATEGORY_BY_NAME["Light"]
        token = "lightPower-AllOn" if on else "lightPower-AllOff"
        try:
            await self.client.async_set_device(
                spec, lights[0].order, {"lightPower": token}, force=True
            )
        except RuvieAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except RuvieProxyAuthError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="proxy_auth_required",
            ) from err
        except RuvieError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"device": "Light:all", "error": str(err)},
            ) from err

        # Reflect the change on every light at once, not just the one we wrote.
        per_light = "lightPower-On" if on else "lightPower-Off"
        data = dict(self.data or {})
        for key in lights:
            current = data.get(key)
            values = dict(current.values) if current else {}
            values["lightPower"] = per_light
            data[key] = ItemResult(
                category=key.category,
                order=key.order,
                values=values,
                inner=current.inner if current else None,
                return_type=current.return_type if current else None,
            )
        self.async_set_updated_data(data)

    def keys_for(self, category: str) -> list[DeviceKey]:
        """Return the discovered devices of ``category``, if it is enabled.

        Platforms build their entities from this, so a disabled category simply
        yields none.
        """
        if category not in self.enabled_categories:
            return []
        return [d for d in self.discovery.devices if d.category == category]

    async def async_send(
        self, key: DeviceKey, fields: dict[str, Any], *, force: bool = False
    ) -> None:
        """Write ``fields`` and optimistically reflect them at once.

        The wall-pad's ``set`` response carries no state, and reading it back
        immediately races the device: the change is acknowledged before it is
        committed, so a confirming read returns the *old* value and the entity
        flickers back. Instead the commanded values are applied to the cached
        payload straight away and the next scheduled poll reconciles them.
        """
        spec: CategorySpec = CATEGORY_BY_NAME[key.category]
        try:
            await self.client.async_set_device(spec, key.order, fields, force=force)
        except RuvieAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except RuvieProxyAuthError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="proxy_auth_required",
            ) from err
        except RuvieError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"device": str(key), "error": str(err)},
            ) from err
        self._apply_optimistic(key, fields)

    def _apply_optimistic(self, key: DeviceKey, fields: dict[str, Any]) -> None:
        """Merge the commanded ``fields`` into the cached reading and publish."""
        current = self.item(key)
        values = dict(current.values) if current else {}
        values.update({k: str(v) for k, v in fields.items()})
        data = dict(self.data or {})
        data[key] = ItemResult(
            category=key.category,
            order=key.order,
            values=values,
            inner=current.inner if current else None,
            return_type=current.return_type if current else None,
        )
        self.async_set_updated_data(data)
