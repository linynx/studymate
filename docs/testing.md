English · [简体中文](testing.zh-CN.md)

# Testing and verification

StudyMate is verified on four layers. Automated tests cover the service, perception, firmware logic and the dev panel. Interface contracts fix the fields and status codes between the service and the panel and between the service and the boards. Device checks verify output and audio capture on the physical boards. Offline evaluation measures the decision model, personal adapter, voice intents and perception on fixed datasets. Module relationships are in [Architecture](architecture.md).

## Automated tests

Run from the repository root.

```sh
uv run --locked pytest -q
uv run --locked --extra model --extra perception --extra voice pytest -q
npm --prefix web ci
npm --prefix web run typecheck
npm --prefix web test
npm --prefix web run build
```

[`tests/`](../tests/) has 34 Python test modules, and the dev panel has 48 test files under [`web/src/`](../web/src/).

| Scope | Coverage |
| --- | --- |
| Events and sessions | Intake validation, deduplication, time progression, shadow and live decisions, probes, session records and recomputation |
| Decisions and memory | Features, rules, personal adapter, replay gate, version switching, profile evidence |
| Perception | Managed perception, enrollment persistence, calibration, video source switching and shared relay, cross-computer relay |
| Devices and firmware | Main board reading and action firmware, OLED expressions and display priority, three-axis acceleration, taps and interaction modes, action receipts |
| Voice and chat | Capture, voice activity detection, reminder responses, push-to-talk, continuous conversation, intents, wake, voices and voice effects |
| Dev panel | State, live event resumption, manual control, sessions and profile |

## Interface contracts

The [service contract](dashboard-service-contract.md) specifies the HTTP endpoints, SSE events, null values, status codes, idempotency keys and resumption rules used by the dev panel. The [firmware documentation](../firmware/README.md#main-board-actions) specifies board actions, receipt states and authentication.

## Device checks

Connect both boards and start the service as in the [Hardware](hardware.md) and [Voice](voice.md) documents.

1. In the dev panel's connection and devices section (「连接和设备」), check both boards' online status, firmware version, action readiness and audio capture status.
2. In the sensor summary (「传感器汇总」), check air readings and three-axis acceleration. In video and perception (「视频和感知」), check the video preview and self-enrollment.
3. Trigger the OLED, servo and chime one by one and confirm the receipt for each action.
4. Run the voice self-test. The main board plays two fixed test phrases, the camera board captures them, and the laptop recognizes them and reports intent, word count and timing. [Voice self-test](voice.md#fixed-prompts-and-audio-capture)

## Offline evaluation

| Evaluation | Data | Metrics | Entry |
| --- | --- | --- | --- |
| Decision model | vignettes-v2 synthetic scenario cards, four fixed test sets | Accuracy, macro F1, per-class recall, false interruptions, missed suggestions, latency | [Model selection](model-selection.md) |
| Decision route screening | The 60 synthetic scenario cards of vignettes-v1 | Out-of-fold metrics over 10 seeds, condition sensitivity, latency and memory | [vignettes-v1 route comparison](../experiments/route-compare/REPORT.md) |
| Personal adapter | Simulated users, 8 seeds | Action agreement, macro F1, false interruptions, missed reminders, log loss, learning curves | [Personal adapter results](../data/personas-v1/RESULTS.md) |
| Voice intents | [`voice-intent-holdout.json`](../tests/data/voice-intent-holdout.json), 120 English sentences | Command accuracy, chit-chat false trigger rate, latency per path | [English voice intent model](voice.md#english-voice-intent-model) |
| Perception state and expressions | Labeled clips collected locally | Per-class results for each state and expression | [Perception evaluation](perception.md#local-video-preview-and-headless-operation) |

The voice intent evaluation set covers 10 sentences for each of ten command intents plus 20 chit-chat sentences. The evaluation script checks before running that no evaluation sentence duplicates a training example.
