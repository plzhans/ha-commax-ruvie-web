"""Async client for a Commax Ruvie wall-pad.

Two hops are involved:

1. ``POST`` to the Ruvie login endpoint returns a relay descriptor -- the proxy
   host ``ls``, the wall-pad address ``device`` and whether the wall-pad speaks
   TLS (``ssl``).
2. Every SOAP call is then sent to ``device:29700`` *through* the ``ls`` forward
   proxy on port 30128.

The wall-pad is an embedded gSOAP device that drops overlapping requests, so all
traffic is serialised behind a single lock.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
import logging
from typing import Any
from urllib.parse import parse_qsl

import aiohttp
from yarl import URL

from ..categories import CategorySpec
from .exceptions import (
    RuvieAuthError,
    RuvieConnectionError,
    RuvieFaultError,
    RuvieProxyAuthError,
    RuvieResponseError,
)
from .soap import (
    SoapResponse,
    build_envelope,
    default_return_type,
    fields_to_xml,
    parse_response,
    read_tag,
    replace_tag,
)

_LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True, kw_only=True)
class RuvieCredentials:
    """Everything needed to obtain a relay session."""

    login_url: str
    user_id: str
    password: str
    device_id: str = ""
    device_token: str = ""
    os_code: str = "2"
    lang_code: str = "ko"


@dataclass(frozen=True, kw_only=True)
class RuvieTransportOptions:
    """Tunables for the relay hop; the defaults match stock Ruvie deployments."""

    proxy_port: int = 30128
    device_port: int = 29700
    proxy_auth: str = ""
    soap_namespace: str = "urn:cds"
    timeout: int = 15
    login_user_agent: str = ""
    soap_user_agent: str = "gSOAP/2.7"


@dataclass(frozen=True)
class RuvieSession:
    """Relay descriptor returned by the login endpoint."""

    raw: dict[str, str] = field(default_factory=dict)

    @property
    def proxy_host(self) -> str:
        """Forward-proxy host that fronts the home network."""
        return self.raw.get("ls", "")

    @property
    def device_host(self) -> str:
        """Wall-pad address inside the home network."""
        return self.raw.get("device", "")

    @property
    def use_tls(self) -> bool:
        """Whether the wall-pad expects TLS behind the proxy."""
        return self.raw.get("ssl", "N").upper() == "Y"

    @property
    def proxy_auth(self) -> str | None:
        """Proxy credential carried by the login response, if any."""
        value = self.raw.get("proxy_auth", "")
        return value if value.lower().startswith("basic ") else None

    @property
    def home_id(self) -> str:
        """Stable per-home identifier used as the config entry unique id."""
        for key in ("mac", "home", "device"):
            if value := self.raw.get(key):
                return value
        return ""

    @property
    def label(self) -> str:
        """``dong-ho`` label for the wall-pad device, when the server sends it."""
        dong, ho = self.raw.get("dong"), self.raw.get("ho")
        return f"{dong}-{ho}" if dong and ho else self.home_id


@dataclass(frozen=True)
class ItemResult:
    """A single ``get<Category>Item`` result."""

    category: str
    order: int
    values: dict[str, str]
    inner: str | None
    return_type: str | None


class RuvieClient:
    """Talks SOAP to one wall-pad through the Ruvie relay."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        credentials: RuvieCredentials,
        options: RuvieTransportOptions | None = None,
    ) -> None:
        """Bind the client to an aiohttp session and a set of credentials."""
        self._http = session
        self._credentials = credentials
        self._options = options or RuvieTransportOptions()
        self._session: RuvieSession | None = None
        self._login_lock = asyncio.Lock()
        self._call_lock = asyncio.Lock()

    @property
    def session(self) -> RuvieSession | None:
        """The cached relay session, if a login has succeeded."""
        return self._session

    # -- session ------------------------------------------------------------
    async def async_login(self) -> RuvieSession:
        """Authenticate and cache a fresh relay session."""
        payload = {
            "password": self._credentials.password,
            "lang_code": self._credentials.lang_code,
            "os_code": self._credentials.os_code,
            "user_id": self._credentials.user_id,
            "device_id": self._credentials.device_id,
            "device_token": self._credentials.device_token,
        }
        headers = {
            "Accept": "*/*",
            "Accept-Language": "ko-KR,ko;q=0.9",
        }
        if agent := self._options.login_user_agent:
            headers["User-Agent"] = agent

        try:
            async with self._http.post(
                self._credentials.login_url,
                data=payload,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=self._options.timeout),
            ) as response:
                body = await response.text()
                status = response.status
        except TimeoutError as err:
            raise RuvieConnectionError("login timed out") from err
        except aiohttp.ClientError as err:
            raise RuvieConnectionError(f"login request failed: {err}") from err

        parsed = dict(parse_qsl(body.strip(), keep_blank_values=True))
        if status != 200 or "code" not in parsed:
            raise RuvieAuthError(f"login rejected (HTTP {status})")

        session = RuvieSession(parsed)
        if not session.proxy_host or not session.device_host:
            raise RuvieAuthError("login response carried no relay information")

        _LOGGER.debug(
            "Ruvie login ok: proxy=%s device=%s ssl=%s",
            session.proxy_host,
            session.device_host,
            session.use_tls,
        )
        self._session = session
        return session

    async def async_ensure_session(self, *, force: bool = False) -> RuvieSession:
        """Return the cached session, logging in once if needed.

        Concurrent callers share a single in-flight login.
        """
        if force:
            self._session = None
        async with self._login_lock:
            if self._session is not None and not force:
                return self._session
            return await self.async_login()

    def invalidate_session(self) -> None:
        """Drop the cached session so the next call logs in again."""
        self._session = None

    # -- transport ----------------------------------------------------------
    def _proxy_auth(self) -> aiohttp.BasicAuth | None:
        """Resolve the proxy credential as ``user:password``.

        The relay's Squid proxy challenges for Basic auth. The credential is
        entered as ``user:password``; aiohttp encodes it correctly for both the
        plain forward proxy and the ``CONNECT`` tunnel used by TLS wall-pads.
        Anything without a colon cannot form a Basic credential and is ignored.
        """
        raw = self._options.proxy_auth.strip()
        if not raw and self._session is not None:
            raw = self._session.proxy_auth or ""
        user, sep, password = raw.partition(":")
        if not sep:
            return None
        return aiohttp.BasicAuth(user, password)

    async def _async_send(self, method: str, inner: str) -> str:
        """POST one SOAP envelope through the relay and return the raw body."""
        session = await self.async_ensure_session()
        payload = build_envelope(method, inner, self._options.soap_namespace)
        scheme = "https" if session.use_tls else "http"
        target = URL.build(
            scheme=scheme,
            host=session.device_host,
            port=self._options.device_port,
            path="/",
        )
        proxy = URL.build(
            scheme="http",
            host=session.proxy_host,
            port=self._options.proxy_port,
        )
        auth = self._proxy_auth()
        headers = {
            "User-Agent": self._options.soap_user_agent,
            "Content-Type": "text/xml; charset=utf-8",
            "SOAPAction": '""',
            "Connection": "close",
        }

        # The wall-pad serves a self-signed certificate; verification is
        # meaningless here because the peer is reached through the vendor relay.
        ssl_option: Any = False if session.use_tls else None

        try:
            async with self._http.post(
                target,
                data=payload.encode("utf-8"),
                headers=headers,
                proxy=proxy,
                proxy_auth=auth,
                ssl=ssl_option,
                timeout=aiohttp.ClientTimeout(total=self._options.timeout),
            ) as response:
                body = await response.text(errors="replace")
                if response.status == 407:
                    raise RuvieProxyAuthError(
                        "the relay proxy requires its own credential "
                        "(HTTP 407 Proxy Authentication Required)"
                    )
                if response.status == 401:
                    raise RuvieAuthError(
                        f"the wall-pad rejected the request (HTTP {response.status})"
                    )
        except TimeoutError as err:
            raise RuvieConnectionError(f"{method} timed out") from err
        except aiohttp.ClientError as err:
            raise RuvieConnectionError(f"{method} failed: {err}") from err

        return body

    async def async_call(self, method: str, inner: str = "") -> SoapResponse:
        """Invoke one SOAP method, retrying once with a fresh session.

        Raises:
            RuvieFaultError: the wall-pad returned a SOAP Fault.
            RuvieConnectionError: the relay or wall-pad was unreachable.

        """
        async with self._call_lock:
            try:
                raw = await self._async_send(method, inner)
            except RuvieConnectionError, RuvieResponseError:
                _LOGGER.debug("Retrying %s after refreshing the relay session", method)
                await self.async_ensure_session(force=True)
                raw = await self._async_send(method, inner)

        response = parse_response(method, raw)
        if response.fault:
            raise RuvieFaultError(method, response.fault)
        return response

    # -- device level -------------------------------------------------------
    async def async_get_item(self, category: str, order: int = 1) -> ItemResult:
        """Read one device: ``get<Category>Item`` with the given ``order``."""
        response = await self.async_call(
            f"get{category}Item", f"<order>{int(order)}</order>"
        )
        return ItemResult(
            category=category,
            order=order,
            values=response.values,
            inner=response.inner,
            return_type=response.return_type,
        )

    async def async_set_device(
        self,
        spec: CategorySpec,
        order: int,
        fields: dict[str, Any],
        *,
        force: bool = False,
    ) -> bool:
        """Write ``fields`` to a device and report whether a write was sent.

        ``set<Category>`` requires the full device struct echoed back with only
        the command elements changed, so the current state is read first and
        patched. When the device already matches the request the write is
        skipped -- except for momentary ``Do`` commands, which must always fire.

        Returns:
            ``True`` if a write was sent, ``False`` if it was skipped as a no-op.

        """
        current = await self.async_get_item(spec.category, order)
        if current.inner is None:
            raise RuvieResponseError(
                f"get{spec.category}Item returned no struct to patch"
            )

        must_write = force or spec.momentary
        if not must_write and fields:
            unchanged = all(
                read_tag(current.inner, key) == str(value)
                for key, value in fields.items()
            )
            if unchanged:
                _LOGGER.debug(
                    "Skipping set%s(order=%s): already in the requested state",
                    spec.category,
                    order,
                )
                return False

        inner = current.inner
        for key, value in fields.items():
            inner = replace_tag(inner, key, value)

        xsi_type = current.return_type or default_return_type(spec.category)
        await self.async_call(
            f"set{spec.category}", f'<in xsi:type="{xsi_type}">{inner}</in>'
        )
        return True

    async def async_raw_call(
        self, method: str, order: int | None, fields: dict[str, Any] | None
    ) -> SoapResponse:
        """Escape hatch: call an arbitrary SOAP method with arbitrary elements."""
        inner = "" if order is None else f"<order>{int(order)}</order>"
        return await self.async_call(method, inner + fields_to_xml(fields))
