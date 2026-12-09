English · [简体中文](hardware.zh-CN.md)

# Bill of materials, wiring and device setup

The desk device consists of a main board and a camera board. This document gives the bill of materials, pin-by-pin wiring, networking, device discovery and authentication steps. The design of authentication, receipts and deduplication for device output is in [Architecture](architecture.md#device-authentication-receipts-idempotence-and-deduplication).

## Bill of materials

| Part | Quantity | Role |
| --- | --- | --- |
| Adafruit Feather ESP32 V2 | 1 | Main board. Collects air data and drives the display, servo and speaker |
| OLED FeatherWing 128×32 | 1 | Shows air readings, expressions and reminders |
| SCD4x breakout | 1 | Measures CO₂, temperature and relative humidity |
| Miuzei MS18 9 g micro servo | 1 | Raises the arm |
| MAX98357A I²S amplifier + 4 Ω speaker | 1 each | Plays the chime and voice |
| Seeed XIAO ESP32-S3 Sense | 1 set | The expansion board carries an OV3660 camera, a PDM microphone and a microSD slot |
| Breadboard, jumper wires, USB data cables, external regulated 5 V supply | As the bench requires | Wire distribution, power and debugging for both boards, power for the servo and amplifier |
| ADXL345 accelerometer | 1 | Measures three-axis acceleration and detects taps |

## Pin-by-pin wiring

| Module | Module pin or wire color | Connects to | Notes |
| --- | --- | --- | --- |
| OLED, SCD4x, ADXL345 | `SCL` on each module | Feather `SCL` / GPIO20 | In parallel, sharing 100 kHz I²C |
| OLED, SCD4x, ADXL345 | `SDA` on each module | Feather `SDA` / GPIO22 | OLED `0x3C`, SCD4x `0x62`, ADXL345 `0x53` |
| OLED, SCD4x, ADXL345 | OLED `3V`, SCD4x `VDD`, Adafruit ADXL345 `VIN` | Feather `3V` | 3.3 V supply |
| OLED, SCD4x, ADXL345 | `GND` on each module | Feather `GND` | All modules share ground with the main board |
| MS18 servo | Orange-yellow `Signal` | Feather `A5` / GPIO4 | 50 Hz PWM |
| MS18 servo | Red `V+`, dark brown `GND` | External 5 V positive, supply negative | Supply negative connects to Feather `GND` |
| MAX98357A | Blue `BCL` / `BCLK` | Feather `A1` / GPIO25 | Bit clock |
| MAX98357A | Green `LRC` / `LRCLK` | Feather `MO` / GPIO19 | Left/right channel clock |
| MAX98357A | Yellow `DIN` | Feather `MI` / GPIO21 | I²S data out |
| MAX98357A | Red `V` / `VIN`, black `G` / `GND` | External 5 V positive, supply negative | Supply negative connects to Feather `GND` |
| Speaker | Both speaker wires | Amplifier `SPK+`, `SPK−` | Both wires go to the amplifier output and stay floating from ground |
| XIAO camera and microphone | Sense expansion board connector | XIAO board-to-board connector | Routed inside the expansion board. PDM clock GPIO42, data GPIO41 |

Each board is powered over its own USB. The servo and amplifier use the external regulated 5 V. The external supply shares ground with the Feather, with separate positive rails. Disconnect USB and the external supply before rewiring. The ADXL345 shares I²C with the OLED and SCD4x; tie its address select pin low to use `0x53`. [Firmware deployment and main board actions](../firmware/README.md#main-board-actions) · [XIAO camera and microphone](../firmware/camera/README.md#http-and-usb)

The main board firmware enables the Feather V2's STEMMA QT power before initializing I²C. [Adafruit Feather V2 pinouts](https://learn.adafruit.com/adafruit-esp32-feather-v2/pinouts)

## Networking, discovery and authentication

The main board `main` is the Adafruit Feather ESP32 V2. It handles CO₂, temperature, humidity and the on-board OLED. The camera board `camera` is the Seeed XIAO ESP32-S3 Sense. It provides MJPEG on demand and token-authenticated microphone PCM. [Firmware backup and deployment steps](../firmware/README.md)

Put both boards and the laptop on the same Wi-Fi. The example configuration turns on board polling with `environment_source = "device"`, and the service uses the mDNS host names of both boards by default. After deployment, connect both boards over USB, wait until they are on the network, and run:

```sh
uv run sm devices find
```

`sm devices find` writes the current board addresses to `data/local/devices.toml`, which Git ignores, and restarts the MicroPython board it queried over the REPL so that its boot program runs again. The Arduino camera board is queried over USB CDC and needs no restart at runtime. Explicit `main_url` and `camera_url` values take precedence. Setting only `camera_url` explicitly polls the camera board alone. Devices and signals can be viewed at `GET /dashboard/devices`. While a board is offline, air data is treated as missing; collection resumes when it is back on the network. The local service listens only on the loopback address. [Device interface contract](dashboard-service-contract.md#devices-and-signals)

Action and microphone tokens are also configured by `sm devices find`. The first run generates the tokens, syncs them over USB to the discovered main board and Arduino camera board, and writes them to private local configuration. The daily configuration's `decision_mode = "live"` sends main board actions according to decisions. Manual tests in the dev panel also work in `baseline` mode. Set `voice_enabled = true` to enable spoken prompts. The example below configures the short-break action group.

```toml
voice_enabled = false

[action_map.short_rest]
display = { lines = ["Short break?", "2-5 min"], hold_s = 20 }
gesture = { name = "raise_hand", hold_s = 3 }
sound = { name = "chime", volume = 0.02 }
voice = "Would you like a short break?"
```

[Action interface contract](dashboard-service-contract.md#actions-and-receipts) · [Firmware wiring and deployment](../firmware/README.md#main-board-actions)

## Checking device connections only

Start with `--no-perception` to keep device polling and turn off managed perception. Personal state is unknown when there is no source. Check online status, firmware version and action readiness in the dev panel's connection and devices section (「连接和设备」) or at `GET /dashboard/devices`. The protocol, receipts, wiring, backup and rollback of board actions are in the [board firmware documentation](../firmware/README.md).
