"""Config and options flow for Commax Ruvie."""

from __future__ import annotations

from collections.abc import Mapping
import logging
import os
from typing import Any

from homeassistant.config_entries import (
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_PASSWORD, CONF_SCAN_INTERVAL, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.data_entry_flow import SectionConfig, section
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
import voluptuous as vol

from .api import (
    RuvieAuthError,
    RuvieClient,
    RuvieConnectionError,
    RuvieCredentials,
    RuvieError,
    RuvieProxyAuthError,
    RuvieSession,
    RuvieTransportOptions,
)
from .const import (
    CONF_ALLOW_DOOR_OPEN,
    CONF_ALLOW_GAS_OPEN,
    CONF_DEVICE_ID,
    CONF_DEVICE_PORT,
    CONF_DEVICE_TOKEN,
    CONF_ENABLED_CATEGORIES,
    CONF_LOGIN_URL,
    CONF_PROXY_AUTH,
    CONF_PROXY_PORT,
    CONF_TIMEOUT,
    DEFAULT_DEVICE_PORT,
    DEFAULT_ENABLED_SLUGS,
    DEFAULT_LOGIN_URL,
    DEFAULT_PROXY_PORT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_TIMEOUT,
    DOMAIN,
    LOGIN_USER_AGENT,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    SELECTABLE_CATEGORY_SLUGS,
)
from .coordinator import CommaxRuvieConfigEntry

_LOGGER = logging.getLogger(__name__)

#: Fields almost nobody needs to touch, tucked into a collapsed section so the
#: first screen shows only the three that matter.
ADVANCED_SECTION = "advanced"

CATEGORY_SELECTOR = SelectSelector(
    SelectSelectorConfig(
        options=list(SELECTABLE_CATEGORY_SLUGS),
        multiple=True,
        mode=SelectSelectorMode.LIST,
        translation_key="device_category",
    )
)

STEP_USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_USERNAME): TextSelector(),
        vol.Required(CONF_PASSWORD): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
        # The relay sits behind a Squid proxy that needs its own credential;
        # collecting it here avoids a setup that fails on 407.
        vol.Optional(CONF_PROXY_AUTH, default=""): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        ),
        vol.Optional(
            CONF_ENABLED_CATEGORIES, default=list(DEFAULT_ENABLED_SLUGS)
        ): CATEGORY_SELECTOR,
        vol.Required(ADVANCED_SECTION): section(
            vol.Schema(
                {
                    vol.Optional(CONF_DEVICE_ID, default=""): TextSelector(),
                    vol.Optional(CONF_DEVICE_TOKEN, default=""): TextSelector(),
                    vol.Optional(
                        CONF_LOGIN_URL, default=DEFAULT_LOGIN_URL
                    ): TextSelector(),
                }
            ),
            SectionConfig(collapsed=True),
        ),
    }
)


def _flatten(user_input: dict[str, Any]) -> dict[str, Any]:
    """Merge the collapsed advanced section back into a flat mapping."""
    flat = dict(user_input)
    flat.update(flat.pop(ADVANCED_SECTION, {}) or {})
    return flat


def _dev_suggested() -> dict[str, str]:
    """Pre-fill the setup form from ``RUVIE_DEV_*`` environment variables.

    A local-development convenience only: the variables are never set in a
    normal Home Assistant install, so this returns an empty dict there and the
    form behaves exactly as before.
    """
    env = os.environ
    suggested: dict[str, str] = {}
    if value := env.get("RUVIE_DEV_USER"):
        suggested[CONF_USERNAME] = value
    if value := env.get("RUVIE_DEV_PASSWORD"):
        suggested[CONF_PASSWORD] = value
    if value := env.get("RUVIE_DEV_PROXY"):
        suggested[CONF_PROXY_AUTH] = value
    return suggested


STEP_REAUTH_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_PASSWORD): TextSelector(
            TextSelectorConfig(type=TextSelectorType.PASSWORD)
        )
    }
)


class CommaxRuvieConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the UI setup of a Commax Ruvie wall-pad."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Collect credentials and verify them against the Ruvie login server."""
        errors: dict[str, str] = {}

        if user_input is not None:
            flat = _flatten(user_input)
            session, error = await self._async_validate(flat)
            if session is not None:
                await self.async_set_unique_id(session.home_id)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"Commax Ruvie {session.label}".strip(),
                    data=flat,
                )
            errors["base"] = error or "unknown"

        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                STEP_USER_SCHEMA, user_input or _dev_suggested()
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start reauthentication after the login server rejected the session."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new password and verify it."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()

        if user_input is not None:
            candidate = {**entry.data, **user_input}
            session, error = await self._async_validate(candidate)
            if session is not None:
                return self.async_update_reload_and_abort(entry, data=candidate)
            errors["base"] = error or "unknown"

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=STEP_REAUTH_SCHEMA,
            errors=errors,
            description_placeholders={CONF_USERNAME: entry.data[CONF_USERNAME]},
        )

    async def _async_validate(
        self, data: Mapping[str, Any]
    ) -> tuple[RuvieSession | None, str | None]:
        """Log in and read one device, translating failures into error keys.

        Reading a device (not just logging in) is what proves the relay proxy
        credential, since a bad or missing one only surfaces as a 407 on the
        first SOAP call.
        """
        client = RuvieClient(
            async_create_clientsession(self.hass),
            RuvieCredentials(
                login_url=data.get(CONF_LOGIN_URL) or DEFAULT_LOGIN_URL,
                user_id=data[CONF_USERNAME],
                password=data[CONF_PASSWORD],
                device_id=data.get(CONF_DEVICE_ID, ""),
                device_token=data.get(CONF_DEVICE_TOKEN, ""),
            ),
            RuvieTransportOptions(
                login_user_agent=LOGIN_USER_AGENT,
                proxy_auth=str(data.get(CONF_PROXY_AUTH, "")),
            ),
        )
        try:
            session = await client.async_login()
            if not session.home_id:
                return None, "no_home_id"
            await client.async_get_item("DeviceCategory", 1)
        except RuvieAuthError:
            return None, "invalid_auth"
        except RuvieProxyAuthError:
            return None, "invalid_proxy_auth"
        except RuvieConnectionError:
            return None, "cannot_connect"
        except RuvieError:
            _LOGGER.exception("Unexpected error while validating Ruvie credentials")
            return None, "unknown"

        return session, None

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: CommaxRuvieConfigEntry,
    ) -> CommaxRuvieOptionsFlow:
        """Return the options flow handler."""
        return CommaxRuvieOptionsFlow()


class CommaxRuvieOptionsFlow(OptionsFlow):
    """Polling, relay and safety options."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show and store the options."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        current = {**self.config_entry.data, **self.config_entry.options}
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_ENABLED_CATEGORIES,
                    default=current.get(
                        CONF_ENABLED_CATEGORIES, list(DEFAULT_ENABLED_SLUGS)
                    ),
                ): CATEGORY_SELECTOR,
                vol.Optional(
                    CONF_SCAN_INTERVAL,
                    default=current.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=MIN_SCAN_INTERVAL,
                        max=MAX_SCAN_INTERVAL,
                        step=5,
                        mode=NumberSelectorMode.BOX,
                        unit_of_measurement="s",
                    )
                ),
                vol.Optional(
                    CONF_TIMEOUT, default=current.get(CONF_TIMEOUT, DEFAULT_TIMEOUT)
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=5, max=120, step=1, mode=NumberSelectorMode.BOX
                    )
                ),
                vol.Optional(
                    CONF_PROXY_PORT,
                    default=current.get(CONF_PROXY_PORT, DEFAULT_PROXY_PORT),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=1, max=65535, step=1, mode=NumberSelectorMode.BOX
                    )
                ),
                vol.Optional(
                    CONF_DEVICE_PORT,
                    default=current.get(CONF_DEVICE_PORT, DEFAULT_DEVICE_PORT),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=1, max=65535, step=1, mode=NumberSelectorMode.BOX
                    )
                ),
                vol.Optional(
                    CONF_PROXY_AUTH, default=current.get(CONF_PROXY_AUTH, "")
                ): TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD)),
                vol.Optional(
                    CONF_ALLOW_DOOR_OPEN,
                    default=current.get(CONF_ALLOW_DOOR_OPEN, False),
                ): BooleanSelector(),
                vol.Optional(
                    CONF_ALLOW_GAS_OPEN,
                    default=current.get(CONF_ALLOW_GAS_OPEN, False),
                ): BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
