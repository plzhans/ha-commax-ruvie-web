"""Tests for the SOAP envelope and response parsing layer."""

from __future__ import annotations

import pytest

from custom_components.commax_ruvie_use_web.api.exceptions import RuvieResponseError
from custom_components.commax_ruvie_use_web.api.soap import (
    build_envelope,
    default_return_type,
    extract_return,
    fields_to_xml,
    parse_response,
    read_tag,
    replace_tag,
    xml_escape,
)

GET_LIGHT_RESPONSE = """<?xml version="1.0" encoding="UTF-8"?>
<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/"
 xmlns:ns="urn:cds" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
 <SOAP-ENV:Body>
  <ns:getLightItemResponse>
   <return xsi:type="ns:light">
    <order>2</order><lightPower>lightPower-On</lightPower><lightName>Living</lightName>
   </return>
  </ns:getLightItemResponse>
 </SOAP-ENV:Body>
</SOAP-ENV:Envelope>"""

FAULT_RESPONSE = """<?xml version="1.0" encoding="UTF-8"?>
<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/">
 <SOAP-ENV:Body>
  <SOAP-ENV:Fault>
   <faultcode>SOAP-ENV:Client</faultcode>
   <faultstring>no such device</faultstring>
  </SOAP-ENV:Fault>
 </SOAP-ENV:Body>
</SOAP-ENV:Envelope>"""

CATEGORY_RESPONSE = """<?xml version="1.0" encoding="UTF-8"?>
<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/">
 <SOAP-ENV:Body>
  <ns:getDeviceCategoryItemResponse xmlns:ns="urn:cds">
   <return>
    <enable-device-category>
     <light>8</light><boiler>4</boiler><curtain>0</curtain>
    </enable-device-category>
   </return>
  </ns:getDeviceCategoryItemResponse>
 </SOAP-ENV:Body>
</SOAP-ENV:Envelope>"""


def test_build_envelope_embeds_method_and_namespace() -> None:
    envelope = build_envelope("getLightItem", "<order>1</order>", "urn:cds")
    assert 'xmlns:ns="urn:cds"' in envelope
    assert "<ns:getLightItem><order>1</order></ns:getLightItem>" in envelope


def test_fields_to_xml_escapes_values() -> None:
    assert fields_to_xml({"name": "a&b"}) == "<name>a&amp;b</name>"
    assert xml_escape('<"x">') == "&lt;&quot;x&quot;&gt;"


def test_parse_response_flattens_nested_values() -> None:
    response = parse_response("getLightItem", GET_LIGHT_RESPONSE)
    assert response.fault is None
    assert response.values["lightPower"] == "lightPower-On"
    assert response.values["order"] == "2"
    assert response.return_type == "ns:light"
    assert "lightName" in (response.inner or "")


def test_parse_response_flattens_device_category_counts() -> None:
    response = parse_response("getDeviceCategoryItem", CATEGORY_RESPONSE)
    assert response.values == {"light": "8", "boiler": "4", "curtain": "0"}


def test_parse_response_surfaces_fault() -> None:
    response = parse_response("setLight", FAULT_RESPONSE)
    assert response.fault == "no such device"
    assert response.values == {}


def test_parse_response_rejects_garbage() -> None:
    with pytest.raises(RuvieResponseError):
        parse_response("getLightItem", "not xml at all <")


def test_parse_response_recovers_from_undeclared_prefixes() -> None:
    """Embedded gSOAP stacks emit `xsi:type` without declaring the prefix."""
    sloppy = (
        "<SOAP-ENV:Envelope><SOAP-ENV:Body><ns:getLightItemResponse>"
        '<return xsi:type="ns:light"><order>1</order>'
        "<lightPower>lightPower-On</lightPower></return>"
        "</ns:getLightItemResponse></SOAP-ENV:Body></SOAP-ENV:Envelope>"
    )
    response = parse_response("getLightItem", sloppy)
    assert response.fault is None
    assert response.values["lightPower"] == "lightPower-On"
    assert response.return_type == "ns:light"
    assert "<order>1</order>" in (response.inner or "")


def test_parse_response_recovers_faults_from_undeclared_prefixes() -> None:
    sloppy = (
        "<SOAP-ENV:Body><SOAP-ENV:Fault xsi:x=''>"
        "<faultstring>nope</faultstring>"
        "</SOAP-ENV:Fault></SOAP-ENV:Body>"
    )
    assert parse_response("setLight", sloppy).fault == "nope"


def test_extract_return_keeps_inner_xml_verbatim() -> None:
    extracted = extract_return(GET_LIGHT_RESPONSE)
    assert extracted is not None
    xsi_type, inner = extracted
    assert xsi_type == "ns:light"
    assert "<lightPower>lightPower-On</lightPower>" in inner


def test_read_and_replace_tag_are_exact() -> None:
    inner = (
        "<lightPower>lightPower-Off</lightPower><lightPowerLimit>3</lightPowerLimit>"
    )
    assert read_tag(inner, "lightPower") == "lightPower-Off"

    patched = replace_tag(inner, "lightPower", "lightPower-On")
    assert "<lightPower>lightPower-On</lightPower>" in patched
    # The sibling element with a shared prefix must be untouched.
    assert "<lightPowerLimit>3</lightPowerLimit>" in patched


def test_replace_tag_appends_when_missing() -> None:
    assert replace_tag("<order>1</order>", "gvDo", "gvDo-Close") == (
        "<order>1</order><gvDo>gvDo-Close</gvDo>"
    )


def test_default_return_type_lowercases_first_letter() -> None:
    assert default_return_type("SystemAircon") == "ns:systemAircon"
    assert default_return_type("Light") == "ns:light"
