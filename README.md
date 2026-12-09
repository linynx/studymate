<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/hero-dark.gif">
    <img src="docs/readme/hero-light.gif" alt="StudyMate, the study companion that protects your attention" width="100%">
  </picture>
</p>

<p align="center">
  <b>English</b> · <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <a href="#film">Film</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#results">Results</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#documentation">Docs</a>
</p>

# StudyMate

**The study companion that protects your attention.**

StudyMate is a plush on the desk and a service on the laptop. It reads your focus from the laptop camera and keyboard activity, and the air from a CO₂ sensor. It tracks how long you have studied against your goal. At a natural pause it decides whether to suggest a short break, an open window or a wrap-up, or to stay quiet. Real-time decisions run on the laptop. After each session, a personal adapter learns from your answers and goes live only if a replay of your history shows it interrupts less.

## Film

<p align="center">
  <a href="https://www.youtube.com/watch?v=rjbqR2Djkjc"><img src="docs/readme/film.png" alt="Watch the film (2:56)" width="100%"></a>
</p>

<p align="center"><a href="https://www.youtube.com/watch?v=rjbqR2Djkjc">Watch the film (2:56)</a></p>

## One study session

<p align="center">
  <a href="https://www.youtube.com/watch?v=rjbqR2Djkjc">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="docs/readme/moments-dark.png">
      <img src="docs/readme/moments-light.png" alt="One study session, five moments: it listens, watches and stays quiet, reads the air, remembers, and knows when to stop." width="100%">
    </picture>
  </a>
</p>

| Moment | | What happens |
| --- | --- | --- |
| 01 · Start | It listens. | You say the subject and the time. The session starts by voice. |
| 02 · Focus | It watches, and stays quiet. | Local perception recognizes you and tracks focus. Hard rules hold every reminder until a pause. |
| 03 · Break | It reads the air. | When CO₂ builds up, it suggests opening a window at the next pause. |
| 04 · Recall | It remembers. | Ask how long you studied. It answers from your own session records. |
| 05 · Wrap-up | It knows when to stop. | At your goal, it can suggest wrapping up at the next pause. End the session by voice or from the panel to save it to your study log. In daily use with voice playback available, it reads out the recap. After the final sentence plays, the plush waves three times in either interaction mode. |

## Highlights

- **Decisions run on the laptop.** Hard rules gate every decision. An XGBoost base model then scores five actions. The model file is 583,563 bytes. [Model selection](docs/model-selection.md)
- **A personal adapter, behind a replay gate.** After each session, the service fits a linear offset and a residual tree on your valid feedback. A candidate goes live only if, replayed on your past feedback, neither weighted log loss nor false interruptions increase. Every version can be compared and rolled back. [Architecture](docs/architecture.md#personal-adapter-and-replay-gate)
- **Local perception that knows it is you.** MediaPipe pose and face landmarks give the activity state. YuNet and SFace verify identity. Enrollment stores one face embedding, written atomically with `0600` permissions. [Perception](docs/perception.md)
- **A local voice pipeline.** Silero VAD segments speech, Parakeet transcribes it, and sentence embeddings map English commands to intents. Low-confidence intents and free replies go to a local Ollama model. Free replies get read-only tools, so only explicit commands change a session. [Voice](docs/voice.md)
- **Authenticated, acknowledged, idempotent device output.** Every board action carries a token and an action ID. The main board deduplicates recent IDs and reports a receipt for each. The host recovers lost requests by ID, and the board drives one output at a time. [Firmware](firmware/README.md#main-board-actions)
- **Live events that resume.** Inputs are deduplicated by `event_id`. Every live event carries an `epoch` and a strictly increasing `seq`. The panel reconnects from its last `seq`, and a stale `epoch` gets HTTP 409 so the panel rebuilds from a fresh snapshot. [Service contract](docs/dashboard-service-contract.md#probes-and-heartbeats)
- **Privacy by construction.** Camera frames, face crops and microphone audio are processed in memory. The database stores no frames, recordings, screen content, keystrokes or window titles. [Privacy](#privacy)

## How it works

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/system-dark.png">
    <img src="docs/readme/system-light.png" alt="A plush on the desk, a laptop beside it." width="100%">
  </picture>
</p>

<details>
<summary>Text version of the system diagram</summary>

```mermaid
flowchart LR
  Webcam["Laptop camera and keyboard/mouse activity"] --> Perception["Local perception"]
  Camera["XIAO ESP32-S3 Sense"] -->|MJPEG| Relay["Shared video relay"]
  Relay --> Perception
  Relay --> Panel["Dev panel"]
  Camera -->|Microphone PCM| Service["StudyMate service"]
  Perception -->|State snapshots| Service
  Main["Feather ESP32 V2"] -->|Air readings, motion, taps| Service
  Service -->|OLED, servo, chime, voice| Main
  Service <-->|API and live events| Panel
  Service <-->|Sessions, feedback, profile, adapters| DB["Local SQLite"]
```

</details>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/decide-dark.png">
    <img src="docs/readme/decide-light.png" alt="It knows when to speak. And when to stay quiet." width="100%">
  </picture>
</p>

Two interaction modes share the same decisions. In Focus, reminders appear as OLED text and eyes. In Buddy, they can also use the arm, a chime and voice. A double tap on the plush switches modes; a single tap starts or ends a conversation. Each decision is logged with its inputs, the rules it hit and the class probabilities. [Architecture](docs/architecture.md)

## Results

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/results-dark.png">
    <img src="docs/readme/results-light.png" alt="Seven models, one benchmark. Then a layer that learns you." width="100%">
  </picture>
</p>

- **Base model.** On 2,000 synthetic in-distribution scenario cards (vignettes-v2), XGBoost with duration-ratio features reaches 99.70% accuracy, the highest of seven candidates. It also leads on the distribution-shift set at 99.45%. It misses no reminders (0/637) and makes false interruptions on 0.44% of quiet cards (6/1,363). [Model selection](docs/model-selection.md)
- **Personal adapter.** In simulated users over 8 seeds, the adapter learns from the first 10 sessions. On session 11, false interruptions for the four non-control user types fall from 7.99% to 3.51%, and action agreement rises from 79.33% to 82.06%. The control user is unchanged. [Design](data/personas-v1/EXPERIMENT.md) · [Results and learning curves](data/personas-v1/RESULTS.md)

## Quick start

Install uv, Python 3.12+, Node.js 20+, FFmpeg and Ollama. Start Ollama and run `ollama pull qwen3.5:9b`. On macOS, XGBoost needs `libomp`. Run the StudyMate commands from the repository root.

1. Wire the boards and flash the firmware. Put the laptop and both boards on the same Wi-Fi network. Connect both boards over USB and register them; this also provisions the action and microphone tokens. [Hardware](docs/hardware.md) · [Firmware](firmware/README.md)

   ```sh
   uv run --locked sm devices find
   ```

2. Build the dev panel and download the perception models. [Perception](docs/perception.md)

   ```sh
   npm --prefix web ci && npm --prefix web run build
   uv run --locked --extra perception python -m perception.download_models
   ```

3. Copy the daily configuration, then install the speech models and a voice back end, and build the fixed prompts. [Voice](docs/voice.md)

   ```sh
   mkdir -p data/local
   cp -n examples/mvp-service.toml data/local/voice-service.toml
   ```

4. Start the service.

   ```sh
   uv run --locked --extra model --extra perception --extra voice sm serve --service-config data/local/voice-service.toml
   ```

Open the [dev panel](http://127.0.0.1:8710/). In the video and perception section (视频和感知), check the frame and click 登记本人 to enroll. Check board status under connection and devices (连接和设备). To talk, tap the plush once, or open 对话 in the top bar and turn on continuous conversation. [Devices and feedback](docs/feedback-integration.md)

## Hardware

| Part | Role |
| --- | --- |
| Adafruit Feather ESP32 V2 | Main board, MicroPython. Reads the air, drives the outputs. |
| SCD4x | CO₂, temperature and humidity |
| ADXL345 | Three-axis acceleration and tap detection |
| OLED FeatherWing 128×32 | Eyes, readings and short text |
| MS18 micro servo | The arm |
| MAX98357A + 4 Ω speaker | Chime and voice |
| Seeed XIAO ESP32-S3 Sense | Camera board, Arduino. MJPEG video and microphone PCM. |

Full bill of materials, pin-by-pin wiring and power: [Hardware](docs/hardware.md).

## Repository structure

| Directory | Contents |
| --- | --- |
| [`src/studymate/agent/`](src/studymate/agent/) | The service: event intake, session state, hard rules and decisions, personal adapter, memory, device actions, voice, HTTP API and CLI (`sm`) |
| [`perception/`](perception/) | Local perception: video sources, pose and face landmarks, identity enrollment, calibration, expression, preview and labeled evaluation |
| [`firmware/`](firmware/) | Main board MicroPython firmware and camera board Arduino firmware |
| [`web/`](web/) | Dev panel in React, TypeScript and Vite |
| [`models/`](models/) | Trained XGBoost base model and its model card |
| [`data/`](data/) | Synthetic scenario cards (vignettes-v1, vignettes-v2) and the simulated-user experiment (personas-v1) |
| [`experiments/`](experiments/) | Decision model comparisons with reports, results and reproduction scripts |
| [`examples/`](examples/) | Service configuration and example input events |
| [`scripts/`](scripts/) | Voice intent evaluation |
| [`tools/`](tools/) | Perception relay across computers, main board file maintenance, OLED priority check |
| [`tests/`](tests/) | Python test suite and the voice intent holdout set |
| [`docs/`](docs/) | Documentation and README figures |

## Documentation

| Document | Covers |
| --- | --- |
| [Architecture](docs/architecture.md) | Modules, data flow, state, decisions, adapter, design decisions and defaults |
| [Model selection](docs/model-selection.md) | Problem, features, candidates, experiment design, results and the adapter evaluation |
| [Hardware](docs/hardware.md) | Bill of materials, wiring, discovery and authentication |
| [Firmware](firmware/README.md) | Main board deployment, actions and receipts, OLED expressions; [camera board](firmware/camera/README.md) |
| [Perception](docs/perception.md) | Models, enrollment, calibration, video sources, expression thresholds |
| [Voice](docs/voice.md) | Prompts, microphones, recognition, intents, conversation, voices |
| [Devices and feedback](docs/feedback-integration.md) | Taps, interaction modes, OLED priority, perception on another computer |
| [Development](docs/development.md) | Service, inputs, model training, session records, dev panel |
| [Service contract](docs/dashboard-service-contract.md) | HTTP and SSE interface between service and panel |
| [Testing](docs/testing.md) | Automated tests, device checks, offline evaluation |
| [Baseline collection](docs/baseline-collection.md) | Shadow decisions without board reminders |

## Privacy

Camera frames, face crops and microphone audio are processed in memory. Enrollment keeps one face embedding and its metadata, with file permissions `0600`. Study events, session records, the profile, adapter versions, conversation transcripts and spoken replies can be written to the local SQLite database. Frames, recordings, screen content, keystrokes and window titles are not.

Session summaries, profile proposals and text chat run through local Ollama by default. Their data stays on the laptop. Two optional configurations send data off the laptop.

- If you select the Codex CLI for text tasks, it sends the session records and context each task needs to a cloud model. [Text back ends](docs/development.md#text-back-ends)
- The optional OpenAI voice configuration sends the question audio or its transcript, plus recent conversation context, to the realtime API. The default local voice configuration sends nothing. [Voice](docs/voice.md)

Decisions, perception, identity verification and the default voice pipeline stay on the laptop.

## Team and acknowledgments

Columbia EECS 4764 (AIoT) Fall 2026 · Group 8: Yuxuan Lin, Muyun Yang, Jinglin Xie.

StudyMate builds on MediaPipe, OpenCV Zoo (YuNet, SFace), sherpa-onnx (Silero VAD, Parakeet), all-MiniLM-L6-v2, Ollama, Kokoro-82M and XGBoost, each under its own license. The OLED eyes use [MicroPython RoboEyes](https://github.com/mchobby/micropython-roboeyes) (GPL-3.0) and FBGFX `fbutil.py`, which are downloaded during deployment and not included in this repository.

The plush is shaped like a Minion. The Minions characters are © Universal Pictures / Illumination.

## License

[MIT](LICENSE) © 2026 Yuxuan Lin, Muyun Yang, Jinglin Xie. Third-party components keep their own licenses.
