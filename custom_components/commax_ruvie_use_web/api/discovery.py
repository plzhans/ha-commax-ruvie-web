"""Discovery of the devices installed behind a wall-pad.

``getDeviceCategoryItem`` reports an ``enable-device-category`` block with a
count per category, which is the cheap path. Firmware that omits a category (or
spells it unexpectedly) falls back to probing ``order`` 1..N until the wall-pad
faults.
"""

from __future__ import annotations

import logging

from ..categories import (
    CATEGORIES,
    CategorySpec,
    DeviceKey,
    Discovery,
    spec_for_reported_key,
)
from .client import RuvieClient
from .exceptions import RuvieFaultError, RuvieResponseError
from .model import as_int

_LOGGER = logging.getLogger(__name__)


async def async_discover(client: RuvieClient) -> Discovery:
    """Probe the wall-pad and return every device that answers."""
    reported = await _async_reported_counts(client)
    discovery = Discovery(counts=dict(reported))

    for spec in CATEGORIES:
        count = reported.get(spec.category)
        if count == 0:
            _LOGGER.debug("%s reported as not installed", spec.category)
            continue
        orders = await _async_orders_for(client, spec)
        discovery.devices.extend(
            DeviceKey(category=spec.category, order=order) for order in orders
        )
        if orders:
            discovery.counts.setdefault(spec.category, len(orders))

    _LOGGER.debug("Discovered %d devices", len(discovery.devices))
    return discovery


async def _async_reported_counts(client: RuvieClient) -> dict[str, int]:
    """Read ``enable-device-category`` and map it onto known categories."""
    try:
        item = await client.async_get_item("DeviceCategory", 1)
    except (RuvieFaultError, RuvieResponseError) as err:
        _LOGGER.debug("DeviceCategory unavailable, falling back to probing: %s", err)
        return {}

    counts: dict[str, int] = {}
    for key, value in item.values.items():
        spec = spec_for_reported_key(key)
        if spec is None:
            continue
        count = as_int(value)
        if count is not None:
            counts[spec.category] = count
    return counts


async def _async_orders_for(client: RuvieClient, spec: CategorySpec) -> list[int]:
    """Return the orders that actually answer for ``spec``.

    The reported ``count`` is only used to skip a category entirely (handled by
    the caller when it is 0); it is *not* trusted as an upper bound. Some
    firmware under-reports -- a home with a ``light`` count of 7 can still answer
    for order 8 -- so probing runs up to ``max_order`` and stops at the first
    order that faults or comes back empty.
    """
    orders: list[int] = []
    for order in range(1, spec.max_order + 1):
        try:
            item = await client.async_get_item(spec.category, order)
        except RuvieFaultError, RuvieResponseError:
            break
        if not item.values:
            break
        orders.append(order)
    return orders
