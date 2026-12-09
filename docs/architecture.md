English · [简体中文](architecture.zh-CN.md)

# StudyMate architecture

StudyMate consists of two boards on the desk and a local service on the laptop. The main board collects air readings and taps and drives the outputs. The camera board provides video and the microphone. The local service combines perception, environment, session and feedback, decides at a pause whether to remind, and hands the reminder to the main board and the dev panel. This document covers module responsibilities, data flow and the key design decisions. Parameters and interface details link to the corresponding documents.

## Modules and responsibilities

| Module | Location | Responsibility |
| --- | --- | --- |
| Local service | [`src/studymate/agent/`](../src/studymate/agent/) | FastAPI service on the loopback address and the `sm` CLI. Handles event intake, session state, decisions, memory, device output and voice |
| Events and storage | [`storage.py`](../src/studymate/agent/storage.py), [`service_store.py`](../src/studymate/agent/service_store.py) | SQLite (WAL) storage. Writes are deduplicated by `event_id`; live events are published by sequence number |
| Decisions | [`fast_decisions.py`](../src/studymate/agent/fast_decisions.py), [`decision_model.py`](../src/studymate/agent/decision_model.py), [`policy.py`](../src/studymate/agent/policy.py) | Hard rules, the XGBoost base model and rule scoring |
| Personal adapter | [`personal_adapter.py`](../src/studymate/agent/personal_adapter.py), [`adapter_store.py`](../src/studymate/agent/adapter_store.py) | Builds labels from feedback, fits candidates, runs the replay gate, manages and compares versions |
| Sessions and memory | [`session_records.py`](../src/studymate/agent/session_records.py), [`memory.py`](../src/studymate/agent/memory.py), [`profile.py`](../src/studymate/agent/profile.py) | Structured session records, post-session summaries, an evidence-backed profile |
| Text models and chat | [`model.py`](../src/studymate/agent/model.py), [`ollama.py`](../src/studymate/agent/ollama.py), [`chat.py`](../src/studymate/agent/chat.py) | Text back-end routing, structured output, chat history and tool validation |
| Devices | [`devices.py`](../src/studymate/agent/devices.py), [`actions.py`](../src/studymate/agent/actions.py), [`taps.py`](../src/studymate/agent/taps.py), [`camera_relay.py`](../src/studymate/agent/camera_relay.py) | Board polling, action dispatch and receipts, tap reading, shared video relay |
| Voice | [`voice_*.py`](../src/studymate/agent/) | Audio capture, voice activity detection, recognition, intents, continuous conversation and speech synthesis |
| Local perception | [`perception/`](../perception/) | Video sources, pose and face landmarks, identity enrollment, calibration, expression and preview. Runs as a subprocess managed by the service |
| Board firmware | [`firmware/`](../firmware/) | Main board MicroPython sensing and output; camera board Arduino video and audio |
| Dev panel | [`web/`](../web/) | React single-page app that reads the service API and live events |

## Data flow

```mermaid
flowchart LR
  Perception["Local perception"] -->|State snapshots| Intake["Intake: validate, deduplicate, write"]
  Board["Main board"] -->|Air readings, taps| Intake
  Panel["Dev panel and voice"] -->|Session events, feedback| Intake
  Intake --> State["Session state and air trend"]
  State --> Rules["Hard rules"]
  Rules --> Base["XGBoost base model"]
  Base --> Adapter["Personal adapter"]
  Adapter --> Output["Main board output and panel"]
  Output -->|Responses| Intake
  State --> Record["Session records and summaries"]
  Record --> Training["Profile, history statistics and adapter training"]
  Training -.->|Next session| Adapter
```

Every decision records its inputs, the rules it hit, the model version, the class probabilities and the result. Feedback is linked to the decision and used for replay, evaluation and the next adapter version.

## Key design decisions

### A small local model for real-time decisions

Real-time decisions must return a result at every pause. They run often, take structured numeric inputs, and must be reproducible. The service therefore uses a local XGBoost base model and does not call a language model.

- Accuracy: on 2,000 synthetic in-distribution scenario cards from vignettes-v2, XGBoost with ratio features reaches 99.70% accuracy, the highest of seven candidates. On the distribution-shift set it reaches 99.45%, also the highest. [Model selection](model-selection.md)
- Size and latency: the model file is 583,563 bytes. In the experiment environment, the median time for per-card preprocessing and prediction is 626.62 µs (Apple M3 Max, single thread). [Full comparison report](../experiments/route-compare-v2/REPORT.md#deployment-size-latency-and-fit-time)
- The language-model route for comparison: on the 60 synthetic scenario cards of vignettes-v1, the local 0.8B language-model judge Kev-0.8B reaches 10.0% accuracy and makes false interruptions on 97.5% of the cards that call for quiet. The median warm single judgment takes 47.27 ms, and the service process holds 2,061.8 MiB of resident memory once ready. [vignettes-v1 route comparison](../experiments/route-compare/REPORT.md)
- Reproducibility: the same input always gives the same output. Decision records keep the input vector and probabilities for replay and comparison.

Language models handle open text tasks: post-session summaries, profile proposals, text chat and free voice replies.

### Hard rules first

Hard rules check whether the personal signal is valid, whether there is a pause, the pause length, cooldown, suggestion spacing and the per-session cap. When a rule fails, the service stays quiet and the model is not consulted. Explicit conditions guarantee the "do not interrupt" boundary; the model only picks an action at moments where a reminder is allowed. Parameters are in [Defaults](#defaults).

### A frozen base model and a personal adapter behind a replay gate

The base model is trained on synthetic scenario cards and then frozen. Personal differences are expressed by a small personal adapter that only adds offsets to the logits of the base model's five actions.

- Features: progress relative to the usual duration, CO₂ state, energy, interaction mode, tired expression and time of day.
- Candidates: a linear offset (L2 coefficient 1.0, each coefficient clipped to ±2.0) and a residual tree (depth 2, 8 rounds, learning rate 0.15).
- Sample weights decay with a 14-day half-life, so newer feedback weighs more.
- Replay still applies the hard rules. Samples where the rules require quiet count as quiet.

[Personal adapter and replay gate](#personal-adapter-and-replay-gate) describes the conditions for going live. This structure keeps the base model's overall performance on synthetic data. Personalization only takes effect in situations backed by feedback, and every change can be explained and rolled back.

### Local perception and self-enrollment

The perception process reads the camera on the laptop. It uses MediaPipe pose and face landmarks to judge activity, YuNet to detect faces and SFace to verify identity. Perception associates the face verified as you with a pose, tracks the same target across frames, and computes the activity state for you only. Enrollment stores only the SFace embedding and metadata, written to a temporary file with permissions `0600` and then atomically replaced. The service manages the perception subprocess and reloads the enrollment for the same model version after a restart. [Perception and enrollment](perception.md)

### Local voice pipeline

The whole voice pipeline can run on the laptop. Silero VAD segments speech, Parakeet transcribes it, and all-MiniLM-L6-v2 sentence embeddings match English commands to intents; at low confidence, a local Ollama model decides. The service executes definite commands directly, such as starting, pausing, resuming and ending a session and switching modes. Free replies go to a local Ollama model that gets only read-only query tools, so session state changes only through explicit commands. [Voice](voice.md)

When voice or the panel ends the current session, the service saves it. The voice end command reads out a wrap-up recap based on session statistics as part of its reply. Ending from the panel triggers the same recap in daily `live` mode when voice is enabled, the main board is online and an action token is configured. After the last sentence plays successfully, the main board raises the arm, waves back and forth three times and resets, in both Focus and Buddy modes. If playback does not finish or the session has already changed, the service skips the wave. [Wrap-up recap](voice.md#ending-a-session)

### Local text back end

By default, local Ollama's `/api/chat` handles text chat, bilingual summaries and profile proposals. Structured calls use a JSON schema, and the service validates summaries, profile text and evidence against the existing constraints. Text chat runs at most one tool per step. The service validates tool arguments first, and the result is passed to the model with the chat history. Older turns are compressed into a summary. The optional Codex CLI uses the same structure and tool validation, and falls back to local Ollama when a call fails. [Text back-end configuration](development.md#text-back-ends)

### Device authentication, receipts, idempotence and deduplication

Main board action requests carry a token and an action ID. `sm devices find` generates the token and syncs it over USB to both boards and to private local configuration. An invalid token returns HTTP 401. The main board deduplicates the 32 most recent finished IDs of the current boot plus the ID in progress, and a known ID always returns its original state. When a request or response is lost, the service queries the receipt by ID and can register an `expired` receipt for an unknown ID. The main board drives one output at a time. If turning a driver off fails, it blocks new physical output while sensor and status reads continue. Tap events are read by boot ID and sequence number, and the service persists its processing cursor and deduplicates. Manual panel actions can carry a `request_id` as an idempotency key. [Main board actions](../firmware/README.md#main-board-actions) · [Actions and receipts](dashboard-service-contract.md#actions-and-receipts)

### Event sequence numbers and resumption

Input events are deduplicated by `event_id`, and batch input is written in one transaction. Live events carry an `epoch` and a strictly increasing `seq`. After a disconnect, the panel resumes from the last `seq` it received. A service restart generates a new `epoch`; a subscription with a stale `epoch` gets HTTP 409 `epoch_mismatch`, and the panel reloads the snapshot. [Live event contract](dashboard-service-contract.md#probes-and-heartbeats)

### Privacy: in-memory processing and local storage

Camera frames, face crops and microphone audio are processed only in memory. The database stores events, sessions, decisions, outputs, feedback, self-reports, the profile and session summaries. It does not store frames, recordings, screen content, keystrokes or window titles. Relaying perception across computers sends only state summaries, not frames. For paths that send data off the laptop, see [the README privacy section](../README.md#privacy).

### Degradation and recovery

When the decision model or its dependencies are unavailable, the service uses rule scoring, and `GET /health` reports the actual back end and the reason. The shared video relay reconnects after the upstream drops and uses a full-frame watchdog to detect stalls. The camera board ends video on its own and cools down based on connection time and chip temperature. While a board is offline, air readings are treated as missing; collection resumes when it is back on the network.

When the text back end cannot produce a valid post-session summary, the service generates a bilingual template from record statistics. When text chat fails, SSE ends the turn with `chat_error` and an error code. [Service contract](dashboard-service-contract.md#text-chat)

## Intake and storage

Events are deduplicated by `event_id` and stored with their source, original sample time `ts_ms`, receive time and data origin. Real-time evaluation applies a late event from the next processable moment after it arrives. Offline replay processes events by their original time.

- `PersonSignal` contains a label, optional class probabilities and a 0–1 quality value. Perception sources can also provide a structured activity snapshot.
- `EnvReading` contains `co2_ppm`, `temperature_c`, `humidity_pct`, and a `valid`, `warming_up` or `unavailable` status.
- `SessionEvent` covers `start`, `pause`, `resume`, `break_start`, `break_end` and `stop`. Starting a session can record a target in minutes and an optional one-line goal locally.

Input is accepted over HTTP, Python `ingest(event)` and JSONL. Batch input is written in one transaction. The service can also read perception snapshots and poll the main board. Events, sessions, decisions, outputs, feedback, self-reports, the profile and session summaries are stored in local SQLite. Camera frames, recordings, screen content, keystrokes and window titles are not written to the database. [Service contract](dashboard-service-contract.md) · [Baseline collection](baseline-collection.md)

## Session state and memory

Session state updates with each event and can be recomputed from the event history. A session tracks the target, continuous study time, breaks, recent state shares, suggestions sent and rejection counts, and valid air readings and their trend.

Natural pauses and unknown states during the active phase count toward continuous study time. A manual pause freezes the timer. When you have been stably away for 120 seconds, a break is recorded retroactively from the moment you left, with source `auto_away`. When you return to the desk, the automatic break ends and continuous study time starts accumulating again.

At the start of each session, the service freezes the profile version and history statistics. The usual duration is the median effective study time of at least three completed real sessions. With fewer than three, the current target serves as the reference duration for model features. Past acceptance counts and explicit response counts are grouped by whether the target was reached, by default. No response does not count as a rejection. Profile evidence comes from valid study records and feedback. Profile proposals and the status of valid evidence can be reviewed in the panel.

## Personal adapter and replay gate

After a session ends, the service builds labels from valid feedback and fits two candidates: a linear offset and a residual tree. Both candidates and the current version are replayed on the same set of past feedback, comparing weighted log loss and the number of false interruptions. A candidate passes the gate only if neither metric is higher than the current version's. Among passing candidates, the one with the lowest log loss is chosen. The new version is used for subsequent decisions immediately, and a `decision_model_changed` event is published.

Each version records its parent, type, number of new labels, metrics before and after replay, and the three situations with the largest probability change. The panel and `sm model rollback` can switch to any existing version. For any past decision, the outputs of two versions can be compared side by side on the same snapshot and under the hard rules of that time. [Version interface](dashboard-service-contract.md#personal-decision-model-versions)

In simulated users, after the adapter learns from 10 sessions, the false interruption rate of the four non-control user types falls from 7.99% to 3.51%. [Personal adapter results](../data/personas-v1/RESULTS.md)

## State classification

The stable states are `engaged`, `pause`, `away` and `unknown`.

- Configuration defines separate label mappings for personal state events and perception snapshots. Unknown labels and low-quality or stale personal signals map to `unknown`.
- For events stabilized locally, the default hold times for engaged, pause and away are 10, 15 and 30 seconds. Entering engaged or pause requires at least two consistent fresh signals.
- Perception snapshots use the upstream stable state and its duration by default, provided perception is online, ready to decide and has no state transition in progress.

When the latest air reading is warming up or unavailable, the most recent valid reading within 120 seconds is used. With no valid reading, the air condition is marked unavailable. The CO₂ trend is the difference between the first and last valid readings in a 10-minute window, so fluctuations in between are allowed.

## Decisions and feedback

The service decides whether to remind when a valid study session enters a pause, reaches its target, or hits a re-evaluation point during a pause. When the target is reached but there is no pause yet, it records `deferred` with the reason and waits for a pause to evaluate again. Deferrals do not count toward the number of suggestions.

Hard rules check personal signal validity, whether there is a pause now, the pause length, cooldown, suggestion spacing and the per-session cap. Once they pass, the model can choose quiet, a short break, ventilation, wrap-up or a self-check prompt. Each decision records a snapshot of conditions, the model or configuration version, the rules hit and the reason. The model path also records class probabilities and the rule-based comparison. The rule fallback scores duration, air and load.

`baseline` computes and stores shadow decisions. Shadow suggestions use the same spacing and quotas and are recorded separately in `shadow_suggestions`. `live` records and outputs eligible suggestions. The panel can submit accept, snooze and state corrections. Recognized English spoken responses can also submit accept or snooze. Snooze starts the cooldown immediately. Personal state corrections are written to the feedback record.

Pre-reminder self-reports are scheduled at 20%–80% of the target duration by default, at most twice per session and at least 8 minutes apart. A self-report asks what you were just doing, your energy, and whether it was a good time to be reminded; every question can be skipped. Answers are used for cross-session evaluation. A valid energy self-report from the last 30 minutes is also an input feature of the fast loop.

## Defaults

Parameters are defined in the [default configuration](../src/studymate/agent/default.toml). The first table lists the default label mappings for personal state events and perception snapshots.

| Stable state | Personal state event | Perception snapshot |
| --- | --- | --- |
| `engaged` | `paper_study`, `screen_study`, `focused` | `paper_study`, `screen_study` |
| `pause` | `natural_pause` | `pause` |
| `away` | `away`, `no_face` | `away` |
| `unknown` | Unmapped or no valid input | `unknown`, unmapped or not ready |

| Parameter | Default |
| --- | --- |
| Minimum quality of personal state events, personal signal validity | 0.5, 20 seconds |
| Local stabilization time for engaged, pause, away | 10 seconds, 15 seconds, 30 seconds |
| Minimum consistent signals for engaged and pause | 2 |
| Auto break after being away, recent state share window | 120 seconds, 300 seconds |
| Air reading validity | 120 seconds |
| High CO₂ | At least 1000 ppm |
| CO₂ trend | At least 3 valid readings in the last 10 minutes, with a first-to-last increase of at least 100 ppm |
| Minimum pause on the model path, pause re-evaluation | 10 seconds, 1 second |
| Cooldown after a rejection, model-path cooldown after two rejections in total | 5 minutes, 15 minutes |
| Suggestion spacing, suggestion cap per session | 10 minutes, 3 |
| Default study target in the service | 45 minutes |

The rule fallback uses the current target as the usual duration. Load is high when continuous study time exceeds this reference duration. Let `r = min(continuous study time / usual duration, 1.5)`. The benefit is `B = 0.6 × r / 1.5 + 0.2 × [CO₂ high or rising] + 0.2 × [load high]`, and the acceptance probability is `p = sigmoid(−0.5 + 1.5 × r − 0.7 × rejections this session)`. A suggestion can be output when the hard rules pass and `B − (1 − p) ≥ 0`. With high load and the target reached, it chooses wrap-up. Otherwise, with valid air and CO₂ high or rising, it chooses ventilation. In all other cases it chooses a short break.

## Evaluation

| Question | Method and metrics |
| --- | --- |
| Decision model evaluation | Evaluate the fit to v2 synthetic labels on in-distribution, boundary, distribution-shift and rare-action data. Record accuracy, macro F1, per-class recall, confusion matrices and per-card preprocessing and prediction latency. |
| System verification | Check perception, decisions, board prompts, responses, session records, device recovery and event resumption. |

Offline decision model metrics come from the vignettes-v2 synthetic scenario cards. Personal adapter metrics come from simulated users. [Testing and verification](testing.md)
