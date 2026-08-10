# Commax Ruvie (Web)

*[한국어](https://github.com/plzhans/ha-commax-ruvie-web/blob/main/README.md) · English*

[![GitHub](https://img.shields.io/badge/GitHub-plzhans%2Fha--commax--ruvie--web-181717?logo=github)](https://github.com/plzhans/ha-commax-ruvie-web)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://github.com/hacs/integration)
[![Release](https://img.shields.io/github/v/release/plzhans/ha-commax-ruvie-web)](https://github.com/plzhans/ha-commax-ruvie-web/releases)
[![Downloads](https://img.shields.io/github/downloads/plzhans/ha-commax-ruvie-web/total)](https://github.com/plzhans/ha-commax-ruvie-web/releases)
[![Stars](https://img.shields.io/github/stars/plzhans/ha-commax-ruvie-web)](https://github.com/plzhans/ha-commax-ruvie-web/stargazers)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](https://github.com/plzhans/ha-commax-ruvie-web/blob/main/LICENSE)

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=plzhans&repository=ha-commax-ruvie-web&category=integration)

Connects a COMMAX Ruvie wall-pad to Home Assistant. Everything you do at the
wall-pad — lights, heating, ventilation, curtains — becomes available on your
dashboard, in automations, and through voice assistants.

## How this differs from the usual approach

Getting a wall-pad into Home Assistant normally requires **hardware that speaks
the wall-pad's packets**: an RS-485 converter or bridge hub (EW11 and similar)
wired onto the wall-pad's bus, plus the packet settings for your model.

This integration needs **none of that hardware**. It connects the same way the
Ruvie app does, so it works from your account alone. It goes over the internet,
which means a connection is required — and that it works while you are away.

## How the connection works

Your wall-pad cannot be reached directly from the internet. Home Assistant signs
in to the Ruvie server first, and from then on both status checks and commands
travel through that server.

- **First connection** — sign in with your ID and password and receive how to
  reach your wall-pad.
- **Status check** — every polling interval, Home Assistant asks the Ruvie
  server for each device's state.
- **Control** — pressing a button sends the command to the wall-pad through the
  Ruvie server.

The wall-pad never announces changes on its own, so Home Assistant asks at a
fixed rhythm — the **polling interval** below.

## Supported devices

Whatever is installed on your wall-pad is detected automatically. Only the
devices you actually have will appear.

| Device | In Home Assistant |
| --- | --- |
| Lights | On / off |
| All-lights control | All on / all off |
| Boiler | On / off, target temperature |
| FCU heater-cooler | On / off, temperature, mode, fan speed |
| System air conditioner | On / off |
| Ventilation | On / off, three fan speeds |
| Curtains | Open / close / stop |
| Outlets | On / off |
| Door lock | Lock (opening: see **Safety**) |
| Gas valve | Close (opening: see **Safety**) |
| Meters | Water · gas · electricity · heating |

## What you need

- **A Ruvie app account** — the ID and password you already use in the app
- **Home Assistant 2026.3 or newer**

## Installation

### Through HACS (recommended)

1. In HACS, open the **⋮** menu → **Custom repositories**
2. Add `https://github.com/plzhans/ha-commax-ruvie-web` with the type set to
   **Integration**
3. Find **Commax Ruvie (Web)** in the list and download it
4. Restart Home Assistant

### Copying the files yourself

Copy the `custom_components/commax_ruvie_use_web` folder into the `custom_components`
folder inside your Home Assistant configuration directory, then restart.

## Connecting your account

1. **Settings → Devices & services → Add integration**
2. Search for **Commax Ruvie (Web)**
3. Enter your Ruvie app ID and password, plus the **proxy credential**

Leave the **Advanced** fields (device ID/token, login endpoint) empty.

Once connected, the devices on your wall-pad are found and added automatically.
Lights, all-lights, boiler, FCU, air conditioner and metering start enabled; the
rest (ventilation, curtains, outlets, gas valve, door lock) can be turned on in
**Configure → Device types to control** when you need them.

## Settings

Use the **Configure** button on the integration page.

| Setting | Default | What it does |
| --- | --- | --- |
| Polling interval | 1 hour | How often the wall-pad is checked (15 s – 1 hour) |
| Request timeout | 15 s | How long to wait for a reply |
| Allow remote door opening | off | See **Safety** |
| Allow remote gas-valve opening | off | See **Safety** |
| Device types to control | 6 types | Which device types become entities |
| Proxy port | 30128 | Leave as is |
| Wall-pad port | 29700 | Leave as is |

### Polling interval

The wall-pad does not announce changes, so the integration asks it regularly.

This interval is **how long it takes for something you changed at the wall-pad
to appear in Home Assistant**. With the hourly default, a light switched off at
the wall can take up to an hour to show as off.

**Commands you send from Home Assistant always apply immediately**, whatever the
interval is. The interval only affects reading state back.

A shorter interval means more requests to Commax's servers. For a home with 16
devices:

| Interval | Requests per day | Delay before a wall-side change shows |
| --- | --- | --- |
| 1 minute | ~23,000 | up to 1 minute |
| 5 minutes | ~4,600 | up to 5 minutes |
| **1 hour (default)** | **~380** | up to 1 hour |

Lower it if you are building automations that need live state. The extra request
volume — and any rate limiting Commax may apply — is yours to manage.

## Safety

**Opening the front door and opening the gas valve are blocked by default.**

Until you enable them, the open buttons do not appear in Home Assistant at all.

Enabling remote door opening means the front door can be opened from anywhere
Home Assistant reaches — including automations and voice assistants. A mistaken
automation or a misheard voice command is enough to open it.

On most wall-pads the gas valve can only be closed remotely, not opened. Closing
works by default.

## Troubleshooting

### A value shows as "unknown"

Wall-pad models report their status slightly differently. If switching works but
the current state stays blank, this is why.

Open the device page, choose **Download diagnostics**, and attach the file to an
[issue](https://github.com/plzhans/ha-commax-ruvie-web/issues) — that is enough to
add support for your model.

### Some devices are missing

Devices the wall-pad does not report are not added. If they are still missing
after a restart, attach diagnostics to an issue as above.

### "The Ruvie server rejected these credentials"

Check that the same ID and password work in the Ruvie app. If you changed your
password, Home Assistant will ask you to enter it again.

### The connection keeps dropping

When your public IP changes, the wall-pad address changes with it. Run
`commax_ruvie_use_web.relogin` from **Developer tools → Actions** to fetch the new one.

## Contributing

The architecture and protocol notes are in
[docs/ARCHITECTURE.md](https://github.com/plzhans/ha-commax-ruvie-web/blob/main/docs/ARCHITECTURE.md).

## Credits

Not affiliated with or endorsed by COMMAX.

## License

MIT — see [LICENSE](https://github.com/plzhans/ha-commax-ruvie-web/blob/main/LICENSE).
