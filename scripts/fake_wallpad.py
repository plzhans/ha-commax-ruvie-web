#!/usr/bin/env python
"""A stand-in for the Ruvie service, so the integration can be driven locally.

It serves two things:

* the login endpoint, which normally hands back the relay addresses — here it
  points both of them at this machine;
* the relay proxy port, answering the wall-pad's SOAP calls from an in-memory
  house whose state actually changes when you send commands.

Run it, then add the integration with the login URL printed at startup. Any user
id and password are accepted.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import logging
import re

from aiohttp import web

_LOGGER = logging.getLogger("fake_wallpad")

LOGIN_PORT = 8099
PROXY_PORT = 30128

# The house this fake reports. Keys are (category, order).
HOUSE: dict[tuple[str, int], dict[str, str]] = {
    ("Light", 1): {"order": "1", "lightPower": "lightPower-Off"},
    ("Light", 2): {"order": "2", "lightPower": "lightPower-On"},
    ("Light", 3): {"order": "3", "lightPower": "lightPower-Off"},
    ("BundleLight", 1): {"order": "1", "bundleLightPower": "bundleLightPower-AllOff"},
    ("Boiler", 1): {
        "order": "1",
        "boilerPower": "boilerPower-On",
        "boilerRequestedTemperature": "24",
        "boilerCurrentTemperature": "22.5",
    },
    ("GasValve", 1): {"order": "1", "gvStatus": "gvStatus-Close"},
    ("FanSystem", 1): {
        "order": "1",
        "fanSystemPower": "fanSystemPower-Off",
        "fanSystemWind": "fanSystemWind-Low",
    },
    ("Curtain", 1): {"order": "1", "curtainStatus": "curtainStatus-Close"},
    ("DoorLock", 1): {"order": "1", "dlStatus": "dlStatus-Close"},
    ("Outlet", 1): {"order": "1", "outletPower": "outletPower-On"},
    ("Outlet", 2): {"order": "2", "outletPower": "outletPower-Off"},
    ("SmartMetering", 1): {
        "order": "1",
        "smWaterCurrent": "12.3",
        "smGasCurrent": "4.1",
        "smElectricCurrent": "451.0",
        "smHotWaterCurrent": "8.7",
    },
}

CATEGORY_COUNTS = {
    "light": 3,
    "bundlelight": 1,
    "boiler": 1,
    "gasvalve": 1,
    "fansystem": 1,
    "curtain": 1,
    "doorlock": 1,
    "outlet": 2,
    "smartmetering": 1,
    "systemaircon": 0,
    "fcu": 0,
    "rf": 0,
    "roomauto": 0,
    "readypowershoutoffswitch": 0,
}

# Momentary `Do` commands report the last action; map them onto the status
# element the entities actually read, so the UI settles on a real state.
DO_EFFECTS: dict[str, tuple[str, str]] = {
    "curtainDo-Open": ("curtainStatus", "curtainStatus-Open"),
    "curtainDo-Close": ("curtainStatus", "curtainStatus-Close"),
    "curtainDo-Stop": ("curtainStatus", "curtainStatus-Stop"),
    "dlDo-Door-Open": ("dlStatus", "dlStatus-Open"),
    "dlDo-Door-Close": ("dlStatus", "dlStatus-Close"),
    "gvDo-Close": ("gvStatus", "gvStatus-Close"),
    "gvDo-Open": ("gvStatus", "gvStatus-Open"),
    "fanSystemDo-Power-On": ("fanSystemPower", "fanSystemPower-On"),
    "fanSystemDo-Power-Off": ("fanSystemPower", "fanSystemPower-Off"),
    "fanSystemDo-Wind-Low": ("fanSystemWind", "fanSystemWind-Low"),
    "fanSystemDo-Wind-Middle": ("fanSystemWind", "fanSystemWind-Middle"),
    "fanSystemDo-Wind-High": ("fanSystemWind", "fanSystemWind-High"),
}

_METHOD_RE = re.compile(r"<ns:(\w+)>")
_LEAF_RE = re.compile(r"<([A-Za-z_][\w.-]*)>([^<]*)</\1>")

ENVELOPE = (
    '<?xml version="1.0" encoding="UTF-8"?>'
    '<SOAP-ENV:Envelope xmlns:SOAP-ENV="http://schemas.xmlsoap.org/soap/envelope/"'
    ' xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"'
    ' xmlns:ns="urn:cds"><SOAP-ENV:Body>{body}</SOAP-ENV:Body></SOAP-ENV:Envelope>"'
)


def _envelope(body: str) -> str:
    return ENVELOPE.format(body=body).rstrip('"')


def _fault(message: str) -> str:
    return _envelope(
        "<SOAP-ENV:Fault><faultcode>SOAP-ENV:Client</faultcode>"
        f"<faultstring>{message}</faultstring></SOAP-ENV:Fault>"
    )


def _struct(values: dict[str, str]) -> str:
    return "".join(f"<{k}>{v}</{k}>" for k, v in values.items())


def _handle_soap(payload: str) -> str:
    """Answer one SOAP call against the in-memory house."""
    method_match = _METHOD_RE.search(payload)
    if not method_match:
        return _fault("no method")
    method = method_match.group(1)
    leaves = dict(_LEAF_RE.findall(payload))
    order = int(leaves.get("order", "1") or 1)

    if method == "getDeviceCategoryItem":
        inner = "".join(f"<{k}>{v}</{k}>" for k, v in CATEGORY_COUNTS.items())
        return _envelope(
            "<ns:getDeviceCategoryItemResponse><return>"
            f"<enable-device-category>{inner}</enable-device-category>"
            "</return></ns:getDeviceCategoryItemResponse>"
        )

    if method.startswith("get") and method.endswith("Item"):
        category = method[3:-4]
        values = HOUSE.get((category, order))
        if values is None:
            return _fault(f"no such device: {category} {order}")
        xsi = f"ns:{category[0].lower()}{category[1:]}"
        return _envelope(
            f"<ns:{method}Response>"
            f'<return xsi:type="{xsi}">{_struct(values)}</return>'
            f"</ns:{method}Response>"
        )

    if method.startswith("set"):
        category = method[3:]
        values = HOUSE.get((category, order))
        if values is None:
            return _fault(f"no such device: {category} {order}")
        for key, value in leaves.items():
            if key == "order":
                continue
            if effect := DO_EFFECTS.get(value):
                values[effect[0]] = effect[1]
            elif key in values or not key.endswith("Do"):
                values[key] = value
        _LOGGER.info("set %s[%s] -> %s", category, order, values)
        return _envelope(
            f"<ns:{method}Response><return>0</return></ns:{method}Response>"
        )

    return _fault(f"unsupported method: {method}")


async def _login(request: web.Request) -> web.Response:
    form = await request.post()
    _LOGGER.info("login as %r", form.get("user_id"))
    host = request.url.host or "127.0.0.1"
    body = (
        "code=OK"
        f"&ls={host}"
        f"&device={host}"
        "&ssl=N"
        "&home=fake-home"
        "&mac=aabbccddeeff"
        "&dong=101"
        "&ho=1502"
    )
    return web.Response(text=body, content_type="text/plain")


async def _proxy(request: web.Request) -> web.Response:
    """Stand in for both the relay proxy and the wall-pad behind it."""
    payload = await request.text()
    return web.Response(text=_handle_soap(payload), content_type="text/xml")


async def _run(login_port: int, proxy_port: int) -> None:
    login_app = web.Application()
    login_app.router.add_post("/login", _login)

    proxy_app = web.Application()
    proxy_app.router.add_route("*", "/{tail:.*}", _proxy)

    runners = []
    for app, port in ((login_app, login_port), (proxy_app, proxy_port)):
        runner = web.AppRunner(app)
        await runner.setup()
        await web.TCPSite(runner, "127.0.0.1", port).start()
        runners.append(runner)

    print("\n  가짜 월패드 준비 완료")
    print(f"  로그인 주소: http://127.0.0.1:{login_port}/login")
    print("  아이디와 비밀번호는 아무거나 넣으면 됩니다.")
    print(f"  기기 {len(HOUSE)}개")
    print("  조명 3, 콘센트 2, 보일러, 환기, 커튼, 도어락, 가스밸브, 검침\n")

    try:
        await asyncio.Event().wait()
    finally:
        for runner in runners:
            await runner.cleanup()


def main() -> None:
    """Parse arguments and serve until interrupted."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--login-port", type=int, default=LOGIN_PORT)
    parser.add_argument("--proxy-port", type=int, default=PROXY_PORT)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(_run(args.login_port, args.proxy_port))


if __name__ == "__main__":
    main()
