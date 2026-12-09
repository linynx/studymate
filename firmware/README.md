English · [简体中文](README.zh-CN.md)

# StudyMate board firmware

The main board `main` uses an Adafruit Feather ESP32 V2 and MicroPython 1.26.0. The SCD4x, ADXL345 and OLED share one I²C bus. The camera board `camera` uses a Seeed XIAO ESP32-S3 Sense and Arduino-ESP32; build and deployment steps are in [Camera board](camera/README.md). The design of action authentication, receipts and deduplication is in [Architecture](../docs/architecture.md#device-authentication-receipts-idempotence-and-deduplication).

## Main board USB backup and deployment

From the repository root, set `MAIN_USB` to the main board's serial device and `WIFI_CONFIG` to the local Wi-Fi configuration file. Keep real credentials in `data/local/`, which Git ignores. `uvx mpremote connect list` lists serial ports. [Wi-Fi configuration format](shared/wifi_config.example.py)

First back up the files on the main board:

```sh
mkdir -p data/local/hardware-backups/main
uvx mpremote connect "$MAIN_USB" fs cp -r :/ data/local/hardware-backups/main/
```

The main board needs `ssd1306.py`. Install the MicroPython SSD1306 driver with `uvx mpremote connect "$MAIN_USB" mip install ssd1306`. Copy the Wi‑Fi configuration and the program, then soft reset:

```sh
uvx mpremote connect "$MAIN_USB" fs cp "$WIFI_CONFIG" :/wifi_config.py
uvx mpremote connect "$MAIN_USB" fs cp firmware/shared/device_http.py firmware/main/scd4x.py firmware/main/adxl345.py firmware/main/main.py firmware/main/actuators.py firmware/main/action_http.py firmware/main/oled_eyes.py :/ + reset
```

The main board runs `main.py` automatically on power-up and uses the host name `studymate-feather`. If the Mac cannot resolve the board's host name, run `uv run sm devices find` once the board is on the network. The command queries the USB serial ports that are plugged in and recognized, saves the addresses to `data/local/devices.toml`, and restarts the MicroPython board it queried over the REPL so that it runs automatically again. Wait until the board is back on the network before starting or restarting the local service.

The main board listens on 80 and serves `/status` and `/reading`. The camera board listens on 8080 and serves `/status` and `/stream`, and announces the `/audio` port through `/status`. Interface fields are in [Devices and signals](../docs/dashboard-service-contract.md#devices-and-signals).

The ADXL345 returns `valid` and `axes_g` in X, Y, Z order through `GET /motion`. The module sits in parallel on the I²C bus at `0x53` and uses a 25 Hz output rate, a ±4 g range and full resolution. It can return `warming_up` while the sensor is being configured and `unavailable` when the chip cannot be read. When the main board is online and the three-axis acceleration in the sensor summary (「传感器汇总」) is in the viewport, the panel reads about one set per second.

The firmware reads the ADXL345's `INT_SOURCE` and queues single or double taps. Parameters are in `firmware/main/adxl345.py`: a threshold of 3.25 g, a maximum pulse of 20 ms, a 40 ms latency between taps, then a 200 ms window to start the second tap. All three axes take part in detection. The main board disables detection while the servo moves, for 1 second after it stops, and while the speaker plays. Token and sequence formats are in the [service contract](../docs/dashboard-service-contract.md#three-axis-acceleration). Parameter units and the sampling mechanism are in the [ADXL345 datasheet](https://www.analog.com/media/en/technical-documentation/data-sheets/adxl345.pdf).

## Main board actions

After deployment, run `uv run sm devices find` over USB to sync the main board's `action_config.py` and the local `data/local/devices.toml`, which are used to authenticate action requests. The token is generated on first use.

- `POST /action` accepts `{id, kind, params, expires_ms}`. An invalid `X-StudyMate-Token` returns HTTP 401. The relative expiry counts from when the board receives the HTTP request. An action that has already started runs to the end of its own duration.
- `display` accepts at most two lines of 16 printable ASCII characters and a `hold_s` of 1 to 60 seconds, default 20 seconds. It returns `done` as soon as the OLED write completes, and the next action can run while the text stays up. After the timeout, the readings page returns.
- `display` can also send `expression: "blink"`, `"happy"` or `"tired"` and omit `lines`. `hold_s` is 1 to 10 seconds, default 3 seconds. The animation plays in the firmware main loop at up to 10 FPS, then returns `done` and restores the readings page.
- The `listening`, `focus` and `buddy` expressions can be shown alone, and an expression can share a frame with `lines`. A combined display returns `done` immediately after it is written to the OLED and uses the duration range of plain text. Sending `{"expression":"listening"}` alone keeps the listening icon up; sending `{"expression":"listening","hold_s":0}` clears that state. Timed text and expressions can cover the listening icon, and the current listening state returns when their time ends.
- The `gesture` action `raise_hand` accepts a `hold_s` of 0 to 10 seconds, default 3 seconds. The `wave` at the end of a session raises the arm at a fixed rhythm, waves back and forth three times and returns. GPIO4 outputs 50 Hz PWM, returns to rest, waits the configured settle time and then turns PWM off. The servo travel constants are `REST_NS` at 1.50 ms and `RAISED_NS` at 2.20 ms. The actual angle depends on the servo and the mechanical mounting. For other assemblies, fix the body first, verify with a small travel, then adjust the constants. The servo uses the external 5 V, with the supply negative tied to board ground.
- `sound` accepts `name: "chime"` and a `volume` of 0 to 1, default 0.2. The notes are 523, 659 and 784 Hz, 0.9 seconds in total. I²S BCLK, LRCLK and DIN connect to GPIO25, 19 and 21. The amplifier uses the external 5 V with shared ground.
- `POST /audio` accepts raw 16 kHz, 16-bit, little-endian two-channel PCM, up to 10 seconds. The request headers are `X-StudyMate-Token`, `X-Action-ID`, `X-Expires-Ms` and the standard `Content-Length`. Network and I²S are processed in chunks, and `written_bytes` records the PCM bytes actually written. SCD4x measurements and HTTP readings continue during sound and actions.
- `GET /action/<id>` returns `accepted`, `done`, `busy`, `expired` or `error`. Busy requests are not queued. The 32 most recent finished IDs of the current boot and the ID in progress are deduplicated, and reading a result with GET needs no token. Business results of an action POST use HTTP 200; protocol errors use HTTP 400.
- `/status` includes `last_action` and `actuators`. The `completed_ms` of an action receipt is milliseconds since board boot, and `reason` gives the error code. The initial state means the board's drivers have started.

The main board drives only one of the player, servo and OLED at a time. While a static frame stays up, other devices can still run actions. The readings page and the listening icon are written to the screen only when output is idle. Success is returned only after PWM has returned and turned off, or I²S has drained and turned off. A failure to turn a driver off sets `/status.output_fault`; the board keeps serving sensor and status reads and rejects new physical output until restart. Sending an action of the same kind with zero expiry for an unknown action ID registers an `expired` receipt. A known ID always returns its original state, which lets the host handle lost requests or responses.

## Main board OLED expressions

The board and the local action API support `blink`, `happy`, `tired`, `listening`, `focus`, `buddy`, `supportive`, `surprised`, `thinking`, `relaxed`, `reminder` and `standby`. To play an expression only, use `expression` and `hold_s`. Air sampling and HTTP keep running during the animation. `reminder` is a high-priority regular display expression and does not accept `source: "perception"`. `standby` can be used as an AI background expression and follows the lease and preemption rules of perception expressions.

Display requests from the perception bridge set `source: "perception"` in `params`, and each new valid request renews the lease for 15 seconds. Display priority is reminder/listening, then AI expression, then the air page. A new AI expression can replace an AI animation in progress. After the animation finishes, the expression stays, and when the lease expires the air page returns. When a reminder or listening ends, an AI expression that is still valid is restored. A perception request that meets a high-priority display or a motion/audio action returns `busy` with reason `display_priority`, while caching the latest expression and renewing the lease. Retrying with the same action ID does not renew the lease. Sensor sampling and the HTTP data interface keep running. In `GET /status`, `display_owner` shows who owns the display and `perception_display_active` shows whether the AI lease is still valid.

Deploy from the repository root. Set `MAIN_USB` to the main board's serial port and back up the board files first. Expressions use [MicroPython RoboEyes (GPL‑3.0)](https://github.com/mchobby/micropython-roboeyes) and [FBGFX's `fbutil.py`](https://raw.githubusercontent.com/mchobby/esp8266-upy/HEAD/FBGFX/lib/fbutil.py).

```sh
mkdir -p data/local/roboeyes-upstream
curl -fsSLo data/local/roboeyes-upstream/roboeyes.py https://raw.githubusercontent.com/mchobby/micropython-roboeyes/HEAD/lib/roboeyes.py
curl -fsSLo data/local/roboeyes-upstream/fbutil.py https://raw.githubusercontent.com/mchobby/esp8266-upy/HEAD/FBGFX/lib/fbutil.py
uvx mpremote connect "$MAIN_USB" fs cp data/local/roboeyes-upstream/roboeyes.py data/local/roboeyes-upstream/fbutil.py firmware/main/oled_eyes.py firmware/main/actuators.py :/ + reset
```

Without the expression dependencies installed, expression requests return `expression_unavailable`, and text display still works.
