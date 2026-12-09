English · [简体中文](feedback-integration.zh-CN.md)

# Air sensing and device feedback

The Feather reads CO₂, temperature, humidity and tap events. The local service uses air readings together with study state, session progress and past feedback to decide. Before first use, complete wiring, firmware deployment, device discovery and self-enrollment as in [Quick start](../README.md#quick-start). The decision flow is in [Architecture](architecture.md).

## Taps and display

A single tap starts or ends continuous conversation. A double tap switches between Focus and Buddy. Automatic reminders in Focus use OLED text and expressions. Buddy uses the OLED, servo, chime and voice as configured. Accept and snooze are linked to a specific suggestion. After a ventilation suggestion is accepted, the service tracks recovery from valid CO₂ readings. [Interaction modes](dashboard-service-contract.md#interaction-modes) · [Reminders and air recovery](dashboard-service-contract.md#reminders-and-air-recovery)

Automatic perception expressions require the main board to report `background_expressions: true`. During an active session in formal mode, expressions are chosen from online live perception snapshots no older than 3 seconds. While the expression is unchanged, its lease is renewed every 5 seconds. The OLED handles display in this order: reminders and listening, perception expressions, air readings. After foreground output ends, an expression with a valid lease can be restored. [Main board OLED expressions](../firmware/README.md#main-board-oled-expressions)

## Running perception on another computer

Connect both computers to the same network and sync their system clocks. On the service computer, run the following commands from the repository root. Replace `RECEIVER_IP` with the LAN address of the service computer.

```sh
uv run --locked python tools/perception_relay.py init --url http://RECEIVER_IP:8712/perception
uv run --locked python tools/perception_relay.py receive --state-path data/local/remote-perception.json
```

Copy the generated `data/local/perception-relay-client.json` over a secure channel to the repository root of the perception computer. On that computer, start standalone perception writing snapshots to `data/local/perception.json`, then start the relay.

```sh
uv run --locked python tools/perception_relay.py send --state-path data/local/perception.json --config perception-relay-client.json
```

Set the following fields in the local configuration on the service side, then start the service.

```toml
perception_managed = false
personal_source = "file"
perception_file = "data/local/remote-perception.json"
environment_source = "device"
```

The receiver accepts only state summaries authenticated by pairing. The relay keeps the sample time and source and does not transmit camera frames. The service treats stale state by the personal signal validity, 20 seconds by default. [Standalone perception](perception.md#startup-and-file-input)

## Main board maintenance

With the main board connected over USB, you can back up and maintain the air sensing and display modules. Set `MAIN_USB` to the main board's serial port. Backup and deployment use the same file list.

```sh
uv run --locked --with pyserial python tools/feather_display_files.py backup --port "$MAIN_USB" --files main.py scd4x.py actuators.py oled_eyes.py
uv run --locked --with pyserial python tools/feather_display_files.py deploy --port "$MAIN_USB" --files main.py scd4x.py actuators.py oled_eyes.py
```

For the first deployment, install the full drivers and expression dependencies as in the [firmware documentation](../firmware/README.md).
