"""Tests for the tolerant payload readers."""

from __future__ import annotations

from custom_components.commax_ruvie_use_web.api.model import (
    as_bool,
    as_float,
    as_int,
    command,
    enum_suffix,
    find_by_substring,
    pick,
    pick_key,
)
from custom_components.commax_ruvie_use_web.categories import spec_for_reported_key

PAYLOAD = {
    "order": "1",
    "boilerPower": "boilerPower-On",
    "boiler_current_temperature": "23.5",
    "boilerRequestedTemperature": "24",
}


def test_pick_is_insensitive_to_case_and_separators() -> None:
    assert pick(PAYLOAD, "boilerCurrentTemperature") == "23.5"
    assert pick(PAYLOAD, "missing", "boilerPower") == "boilerPower-On"
    assert pick(PAYLOAD, "nothing") is None
    assert pick({}, "boilerPower") is None


def test_pick_key_returns_the_payload_spelling() -> None:
    assert pick_key(PAYLOAD, "boilerCurrentTemperature") == "boiler_current_temperature"
    assert pick_key(PAYLOAD, "nope") is None


def test_find_by_substring() -> None:
    assert find_by_substring(PAYLOAD, "requested") == "24"
    assert find_by_substring(PAYLOAD, "zzz") is None


def test_enum_suffix_handles_multi_segment_tokens() -> None:
    assert enum_suffix("lightPower-On") == "On"
    assert enum_suffix("fanSystemDo-Power-On") == "On"
    assert enum_suffix("plain") == "plain"
    assert enum_suffix(None) is None


def test_as_bool_maps_vendor_vocabulary() -> None:
    assert as_bool("lightPower-On") is True
    assert as_bool("bundleLightPower-AllOff") is False
    assert as_bool("systemAirconDo-Power-Start") is True
    assert as_bool("gvDo-Close") is False
    assert as_bool("curtainDo-Stop") is False
    assert as_bool("lightPower-Weird") is None


def test_numeric_parsers_tolerate_units() -> None:
    assert as_float("23.5") == 23.5
    assert as_float("24C") == 24.0
    assert as_float("") is None
    assert as_float("--") is None
    assert as_int("24.7") == 24


def test_command_builds_dashed_tokens() -> None:
    assert command("lightPower", "On") == "lightPower-On"
    assert command("fanSystemDo", "Wind", "High") == "fanSystemDo-Wind-High"


def test_reported_category_keys_resolve_across_spellings() -> None:
    for key in ("light", "Light", "LIGHT"):
        spec = spec_for_reported_key(key)
        assert spec is not None and spec.category == "Light"

    assert spec_for_reported_key("bundle-light").category == "BundleLight"
    assert spec_for_reported_key("gas").category == "GasValve"
    assert spec_for_reported_key("totally-unknown") is None
