"""Tests for device discovery."""

from __future__ import annotations

from custom_components.commax_ruvie_use_web.api.client import ItemResult
from custom_components.commax_ruvie_use_web.api.discovery import async_discover
from custom_components.commax_ruvie_use_web.api.exceptions import RuvieFaultError


class FakeClient:
    """Answers `getXItem` from a canned installation."""

    def __init__(self, installed: dict[str, int], *, report_counts: bool) -> None:
        """Build a wall-pad with ``installed`` devices per category."""
        self.installed = installed
        self.report_counts = report_counts
        self.reads: list[tuple[str, int]] = []
        #: What enable-device-category advertises; defaults to the truth.
        self.installed_report = installed

    async def async_get_item(self, category: str, order: int = 1) -> ItemResult:
        """Return a stub reading, or fault when the device does not exist."""
        self.reads.append((category, order))

        if category == "DeviceCategory":
            if not self.report_counts:
                raise RuvieFaultError("getDeviceCategoryItem", "not supported")
            return ItemResult(
                category=category,
                order=order,
                values={k.lower(): str(v) for k, v in self.installed_report.items()},
                inner=None,
                return_type=None,
            )

        if order > self.installed.get(category, 0):
            raise RuvieFaultError(f"get{category}Item", "no such device")
        return ItemResult(
            category=category,
            order=order,
            values={"order": str(order)},
            inner=None,
            return_type=None,
        )


async def test_discovery_probes_past_the_reported_count() -> None:
    """The reported count is not trusted; probing confirms the real boundary.

    Some firmware under-reports (a `light` count of 7 still answers for order 8),
    so discovery reads one past the last real device to find where it faults.
    """
    client = FakeClient({"Light": 3, "Boiler": 1, "Curtain": 0}, report_counts=True)

    discovery = await async_discover(client)

    assert discovery.orders("Light") == [1, 2, 3]
    assert discovery.orders("Boiler") == [1]
    # Order 4 is probed (and faults), which is how the boundary is found.
    light_reads = [order for category, order in client.reads if category == "Light"]
    assert light_reads == [1, 2, 3, 4]


async def test_a_reported_zero_skips_the_category_entirely() -> None:
    client = FakeClient({"Light": 1, "Curtain": 0}, report_counts=True)

    discovery = await async_discover(client)

    assert discovery.orders("Curtain") == []
    assert not any(category == "Curtain" for category, _ in client.reads)


async def test_categories_missing_from_the_report_are_still_probed() -> None:
    """The report's key spellings are unverified, so absence must not mean zero."""
    client = FakeClient({"Light": 1, "Curtain": 2}, report_counts=True)
    # `Curtain` is installed but omitted from enable-device-category.
    client.installed_report = {"Light": 1}

    discovery = await async_discover(client)

    assert discovery.orders("Curtain") == [1, 2]


async def test_discovery_falls_back_to_probing() -> None:
    """A wall-pad without `getDeviceCategoryItem` is still fully discovered."""
    client = FakeClient({"Light": 2, "Curtain": 1}, report_counts=False)

    discovery = await async_discover(client)

    assert discovery.orders("Light") == [1, 2]
    assert discovery.orders("Curtain") == [1]
    assert discovery.orders("Boiler") == []


async def test_probing_stops_at_the_first_gap() -> None:
    """Probing must not run past a fault, or it would walk the whole max_order."""
    client = FakeClient({"Light": 1}, report_counts=False)

    await async_discover(client)

    light_orders = [order for category, order in client.reads if category == "Light"]
    assert light_orders == [1, 2]


async def test_probing_is_bounded_by_max_order() -> None:
    """Probing stops at ``max_order`` so a device that never faults is bounded."""
    client = FakeClient({"Light": 999}, report_counts=True)

    discovery = await async_discover(client)

    # Light's max_order is 12, so probing cannot run away.
    assert discovery.orders("Light") == [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12]
