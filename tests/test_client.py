"""Tests for the read-modify-write behaviour of the client."""

from __future__ import annotations

import pytest

from custom_components.commax_ruvie_use_web.api.client import RuvieClient
from custom_components.commax_ruvie_use_web.api.soap import SoapResponse, parse_response
from custom_components.commax_ruvie_use_web.categories import CATEGORY_BY_NAME

LIGHT_OFF = """<?xml version="1.0" encoding="UTF-8"?>
<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/"
 xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
 <SOAP-ENV:Body><ns:getLightItemResponse xmlns:ns="urn:cds">
  <return xsi:type="ns:light"><order>1</order>
   <lightPower>lightPower-Off</lightPower></return>
 </ns:getLightItemResponse></SOAP-ENV:Body></SOAP-ENV:Envelope>"""

ACK = """<?xml version="1.0" encoding="UTF-8"?>
<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/"
 xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
 <SOAP-ENV:Body><ns:setLightResponse xmlns:ns="urn:cds"><return>0</return>
 </ns:setLightResponse></SOAP-ENV:Body></SOAP-ENV:Envelope>"""


class RecordingClient(RuvieClient):
    """A client whose transport is replaced by a scripted responder."""

    def __init__(self) -> None:
        """Start with an empty call log; the transport is never used."""
        self.calls: list[tuple[str, str]] = []

    async def async_call(self, method: str, inner: str = "") -> SoapResponse:
        """Record the call and answer from the canned responses."""
        self.calls.append((method, inner))
        raw = LIGHT_OFF if method.startswith("get") else ACK
        return parse_response(method, raw)


@pytest.fixture
def client() -> RecordingClient:
    return RecordingClient()


async def test_set_device_patches_only_the_command_element(
    client: RecordingClient,
) -> None:
    spec = CATEGORY_BY_NAME["Light"]
    written = await client.async_set_device(spec, 1, {"lightPower": "lightPower-On"})

    assert written is True
    assert client.calls[0][0] == "getLightItem"

    method, inner = client.calls[1]
    assert method == "setLight"
    # The full struct is echoed back, with the order preserved and the power patched.
    assert '<in xsi:type="ns:light">' in inner
    assert "<order>1</order>" in inner
    assert "<lightPower>lightPower-On</lightPower>" in inner


async def test_set_device_skips_a_no_op_write(client: RecordingClient) -> None:
    spec = CATEGORY_BY_NAME["Light"]
    written = await client.async_set_device(spec, 1, {"lightPower": "lightPower-Off"})

    assert written is False
    assert [method for method, _ in client.calls] == ["getLightItem"]


async def test_force_overrides_the_no_op_check(client: RecordingClient) -> None:
    spec = CATEGORY_BY_NAME["Light"]
    written = await client.async_set_device(
        spec, 1, {"lightPower": "lightPower-Off"}, force=True
    )

    assert written is True
    assert [method for method, _ in client.calls] == ["getLightItem", "setLight"]


async def test_momentary_categories_always_write(client: RecordingClient) -> None:
    """A `Do` element reports the last action, so re-sending it must not be skipped."""
    spec = CATEGORY_BY_NAME["Curtain"]
    written = await client.async_set_device(spec, 1, {"curtainDo": "curtainDo-Open"})

    assert written is True
    assert client.calls[1][0] == "setCurtain"
