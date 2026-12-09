English · [简体中文](dashboard-service-contract.zh-CN.md)

# Dev panel service contract

This document specifies the HTTP endpoints and SSE events between the local service and the dev panel, including fields, null values, status codes, idempotency keys and resumption rules. The examples below show excerpts of responses. Module relationships are in [Architecture](architecture.md).

## State and sources

`GET /state` and the SSE `state` event share one structure. The session start time is `started_ms` at the top level, `null` when idle. When the latest personal signal is a perception snapshot, `state.perception` keeps its original fields, including an offline closing snapshot. When the personal signal comes from `PersonSignal` or no signal has arrived yet, `state.perception` is `null`.

```json
{
  "started_ms": 1799999970000,
  "state": {
    "perception": {
      "raw_activity": "pause",
      "activity": "pause",
      "target_status": "verified",
      "reason": "uncalibrated_fallback",
      "facial_expression": "neutral",
      "online": true,
      "timestamp": "2027-01-15T08:00:00Z",
      "state_duration_seconds": 30
    }
  }
}
```

`sources[source name]` in `GET /health` provides `slot`, `source_type` and `data_origin`. `slot` is `personal` or `environment`; common `source_type` values are `http`, `file` and `device`. Fields without information are `null`. The validity periods of personal signals and air readings are at the top level, in seconds, read directly from the configuration in effect. The top-level `now_ms` is the service's current Unix time in milliseconds. `seq` is the last sequence number the service assigned on SSE, and `latest_event_seq` has the same value as `seq`. An empty log has sequence number `0`, and the cursor is kept after past events are deleted.

`decision_backend` is the fast loop back end, `xgboost` or `rules`. `decision_model_version` returns the base model in use, `"mvp"`, or a personal version (such as `"mvp+p4"`); it is `null` for the rules back end. `decision_fallback_reason` is `null` when the model loads successfully and returns the reason when it falls back to rules, for example `"model_missing"` or `"xgboost_unavailable"`. These fields are independent of the chat `model_backend`.

`model_backend` and `model` are the back end and model selected at startup for text tasks, or actually used by the most recently completed model call. The back end is `ollama`, `codex_cli`, or `fake` when `--fake` is used explicitly. When the Codex CLI default model is used, `model` is `null`. `model_fallback_reason` records why the service switched to Ollama, for example `codex_unavailable`, `codex_not_logged_in`, `codex_exit`, `codex_timeout` or `codex_invalid_output`. It is `forced` when `--fake` is used explicitly and `null` when the selected back end is used normally. `model_error` is the diagnostic code of a final failure in the startup check or the most recent text call, and returns to `null` after a success. When both back ends fail, `model_backend` and `model` point to the last Ollama attempt, `model_fallback_reason` keeps the Codex error, and `model_error` records the Ollama error.

`base_retrain_suggested` defaults to `false`. `base_retrain_reasons` contains `replay_loss_not_improved` when the loss has not improved in five consecutive replays with new labels, and `adapter_at_constraint` when the adapter parameters in effect have hit the constraint limits after five consecutive updates. The two conditions are independent.

`voice` in `GET /health` is always an object, including when voice is off, dependencies or models are missing, or it is loading. The panel can read its internal status fields directly.

```json
{
  "signal_seconds": 20,
  "valid_seconds": 120,
  "now_ms": 1796163708900,
  "epoch": "…",
  "seq": 1,
  "latest_event_seq": 1,
  "model_backend": "ollama",
  "model": "qwen3.5:9b",
  "model_fallback_reason": null,
  "model_error": null,
  "decision_backend": "xgboost",
  "decision_model_version": "mvp",
  "decision_fallback_reason": null,
  "sources": {
    "studymate_perception": {
      "last_received_ms": 1796163707507,
      "invalid_count": 0,
      "slot": "personal",
      "source_type": "http",
      "data_origin": "real"
    }
  }
}
```

## Raw input and air history

`GET /events` supports `source`, `type`, `since`, `until`, `before`, `before_seq`, `order` and `limit`. Pages default to 200 rows, up to 1000, and return `events`, `order`, `next_before` and `next_before_seq`. Times are Unix milliseconds, and both `since` and `until` include the boundary. Rows that are received but not yet applied carry `applied_ms: null`. The raw input stream and the SSE log have separate sequence numbers.

- To page by sequence number, use `order=seq` (the default). For the next page, pass `next_before_seq` as `before_seq` and keep the source, type and time range filters.
- To page by time, use `order=time`. When `order` is not given and any time condition is used, results are also sorted by time. For the next page, pass both `before=next_before` and `before_seq=next_before_seq`, so rows within the same millisecond are not skipped. `before` alone means strictly earlier than that time.
- Both cursors `null` means the last page has been read. Suggestions and their feedback can be viewed through the decision and SSE endpoints.

The example request `GET /events?source=main&type=EnvReading&order=time&limit=1` returns the excerpt below. Rows 3 and 2, in the same millisecond, are fetched by the first page and the next page respectively.

```json
{
  "events": [{
    "seq": 3,
    "event_id": "reading-3",
    "source": "main",
    "type": "EnvReading",
    "ts_ms": 1796163706059,
    "received_ms": 1796163706068,
    "applied_ms": null,
    "data_origin": "real",
    "payload": {"co2_ppm": 800, "temperature_c": 22.5, "humidity_pct": 45, "status": "valid"}
  }],
  "order": "time",
  "next_before": 1796163706059,
  "next_before_seq": 3
}
```

`GET /events/environment?since=1796163706009&until=1796163706059&limit=2` queries only air readings, newest first, and supports the same time, source, paging and limit parameters. The example returns `events[].seq = [3, 2]`, `order = "time"`, `next_before = 1796163706059` and `next_before_seq = 2`. Chart fields are read from each record's `payload`, with `ts_ms` on the x-axis. A paging request with `limit=1001` returns 422.

## Interaction modes

The interface values for Focus and Buddy are `focus` and `buddy`.
`POST /interaction-mode` accepts `{"interaction_mode":"focus"|"buddy","source":"tap"|"voice"|"panel"}`. When `source` is omitted, `panel` is used. The initial mode is `focus`, stored in the service database. The response contains the `interaction_mode` after the change, the `source` of this request, a boolean `changed`, the current `epoch` and an integer `seq`. Under the same `epoch` and `seq`, the switch receipt matches the mode in `GET /health`.

When the mode changes, `changed` is `true` and `seq` is the SSE sequence number of the corresponding `interaction_mode_changed`. When the same mode is set again, `changed` is `false` and `seq` is the global event cursor when the request was processed, that is, the `as_of_seq` at that moment. Setting the same mode again skips device feedback and event publishing.

`GET /health` returns the current interaction mode as `interaction_mode`, and the most recent actual switch as `interaction_mode_last_change`, `{source, ts_ms, seq}`. Both values match the corresponding SSE envelope. Without an actual switch, the field is `null`. `mode` still means `baseline` or `live`. Every switch publishes `interaction_mode_changed` on the global event stream, and the `data` of the event envelope is `{"interaction_mode":"buddy","source":"tap"}`. After a disconnect, the client can catch up by SSE sequence number.

Automatic reminders in Focus send OLED text and expressions. Buddy uses the output channels configured in the action group, and voice follows the spoken prompt switch and cache configuration.

A single tap starts a conversation under the readiness conditions of `POST /voice/conversation/start`, or ends the conversation in progress. While listening, the OLED shows `listening`. When conversation is unavailable, it shows the reason. A double tap switches modes; the OLED shows the mode text and icon in one frame for 2 seconds and plays the chime. When switching to Buddy, a cached English confirmation can also play; build the fixed voice cache with `sm voice build`.

### Tap result SSE

After the service processes a deduplicated tap event from the main board, it publishes one `tap` on the global `/events/stream`. For a double tap, the mode switch event is published first, then the tap result. The `kind` of the SSE envelope is always `tap`, and `data` contains the fields below.

| Field | Meaning |
| --- | --- |
| `tap_id` | `<boot_id>:<board sequence number>`, stable across retries |
| `kind` | `single` or `double` |
| `ts_ms` | Estimated time of occurrence, Unix milliseconds. The service's polling receive time minus the queue age when the main board responded; same as the outer `ts_ms` |
| `device_ms` | Milliseconds since main board boot when the event was queued |
| `effect` | `conversation_start`, `conversation_stop`, `mode_switch` or `ignored` |
| `conversation_id` | Given when a single tap successfully starts or stops a conversation; matches the ID in the corresponding `voice_conversation` event |
| `target_mode` | Given when a double tap switches successfully, `focus` or `buddy` |
| `reason` | Only for `ignored`. Can be a conversation rejection code such as `voice_input_unavailable` or `voice_busy`, `interrupted` when processing was cancelled, or `conversation_error` on an exception |

## Decisions and feedback

`GET /decisions`, `GET /decisions/{decision_id}`, the SSE `decision` event and session details use the same version of the decision fields. Every record carries `backend`, `model_version`, `probabilities` and `hard_rule`. `interaction_mode` is the mode when the decision was made: `focus`, `buddy` or `null`. When the back end is `rules`, `model_version` and `probabilities` are `null`. When a hard rule blocks inference, the back end and model version are kept and `probabilities` is `null`, for example with `hard_rule: "person_stale"`. Each record's `actions` lists the actions of the same decision and their results, returning the array `[]` when empty.

For a regular reminder, the success receipt of the first valid output confirms delivery and sets `emitted` and `emitted_ms`. Perceivable screen content, gestures and audible prompts can all confirm the reminder. Waiting, failure and full suppression do not use the session's suggestion quota. When the main board errors and the whole group fails to deliver, a separate 15-second retry interval starts. The user's response is stored through the original `decision_id` as `feedback` and `feedback_ts_ms`. After a window-opening suggestion is accepted, the recovery measurement of the original session is written to `ventilation_recovered_ms` and `ventilation_recovered_ppm`, and delivery of the follow-up is written separately to `ventilation_notified_ms`. These three return `null` until the corresponding event happens.

The decision record's `planned_outputs`, `delivered_outputs` and `suppressed_outputs` summarize the action groups linked to the decision. Channel lists are deduplicated, and omitted items are deduplicated by `{kind, reason}`. The same channel can be delivered in one group and omitted in another. Each record in `actions` returns the three fields of the group it belongs to. Historical records and decisions that never entered the action flow return empty arrays.

`base_probabilities` and `personalized_probabilities` are two five-action probability objects for the same input. `probabilities` is the same as `personalized_probabilities`. The actual action still passes through the hard rules and runtime state limits. When inference is skipped by a hard rule or the rules back end is used, both probability objects are `null`. For base model inference without an adapter, the two sets of probabilities are identical. When the adapter takes part in inference, `personalization` provides `kind`, the active situation `features`, and `margin_changes` for the action the model selected. Linear versions list the score correction of each active bin; tree versions give the total correction under `residual_tree`.

`contributions` is keyed by the five model actions. Each action's `delta_pp` is a number: the personalized probability minus the base probability, times 100, in percentage points. `corrections` lists all non-zero logit corrections for that action, each with `context`, `action` and `delta_logit`. The linear adapter uses the coefficients of the active bins item by item, and `bias` is the action bias. The residual tree uses TreeSHAP: bin items reflect the bin values of this input, and `tree_bias` is the tree's expected residual. For each action, these corrections sum to that action's personalized logit change (within floating-point precision). The example is an excerpt for one action.

```json
{
  "contributions": {
    "ventilate": {
      "delta_pp": -12.0,
      "corrections": [
        {"context": "co2_rising", "action": "ventilate", "delta_logit": -0.42}
      ]
    }
  }
}
```

For base model inference, all five `delta_pp` are 0 and every `corrections` is empty. When no model inference ran, `contributions` is `null`. It is also `null` when the conditions for recomputation are missing.

### Rules and probabilities

Version comparison uses the same historical input. When a hard rule hits before inference, `base_probabilities` and `personalized_probabilities` are `null` on both `left` and `right`. Runtime limits after inference can rewrite the final action, variant or `rule`; in that case the two probability objects the model already computed are kept. The final action and rule can differ between the two sides.

| `rule` value | Meaning |
|---|---|
| `person_stale` | Personal state not yet received or stale; inference skipped. |
| `not_in_pause` | Not currently in a pause; inference skipped. |
| `rejection_cooldown` | Still in the cooldown after the last snooze. |
| `repeated_rejection_cooldown` | Snoozed at least twice this session; still in the extended cooldown. |
| `pause_too_short` | The current pause is under 10 seconds; inference skipped. |
| `suggestion_spacing` | Not enough time since the last suggestion. |
| `session_limit` | The session's suggestion cap has been reached. |
| `goal_engaged`, `goal_away`, `goal_unknown` | Target reached; the suggestion is deferred while engaged, away or in an unknown state, respectively, until a pause. |
| `same_pause` | This pause already had a suggestion; the current candidate is suppressed. |
| `selfcheck_limit` | One self-check has already happened this session; the current self-check candidate is suppressed. |
| `environment_missing` | Device air readings are missing; the window-opening suggestion is suppressed. |
| `conversation_active` | A voice conversation is in progress; the suggestion is deferred. |
| `state_engaged`, `state_away`, `state_unknown` | The rules baseline or its comparison record stays quiet in the corresponding non-pause state. |
| `no_goal` | The rules baseline has no study duration and stays quiet. |
| `score_below_threshold` | The rules baseline score is below the action threshold. |
| `null` | The final decision has no named rule. |

### Personal decision model versions

| Endpoint | Response |
|---|---|
| `GET /decision-model/versions` | Returns `current_version`, `current_ordinal`, `versions` in ascending `ordinal` order, and `last_update`, the most recent attempt with new labels. The rules back end returns an empty version list, and the other three are `null`. |
| `POST /decision-model/rollback` | The request body is `{"version":"mvp+p2"}` and the response is `{"current_version":"mvp+p2","ordinal":2}`. The choice applies immediately to later decisions, and the next valid session wrap-up compares candidates as usual. |
| `GET /decisions/{decision_id}/compare?left=mvp&right=mvp%2Bp4` | Returns `decision_id` and two side-by-side objects, `left` and `right`. Each side contains `version`, `action`, `variant`, `rule` and the two sets of probabilities above. Uses the same historical snapshot and the hard rules of that time, and sends no reminder. |

A version card provides `version`, `ordinal`, `parent_version`, `kind` (`base`, `linear` or `tree`), `created_ms`, `new_labels`, `before`, `after` and `changes`. The base model's `ordinal` is 0. New versions get monotonically increasing integer ordinals, and existing versions keep their ordinals after a rollback. Each change contains `context`, `action`, `delta_pp`, `en` and `zh`, sorted by the absolute difference of the weighted mean action probability between the candidate and the current version in the same situation, at most three. `context` and `action` identify the situation and action, and `delta_pp` is in percentage points. The attached `zh` and `en` texts use the Unicode minus sign `−`, for example `CO₂ rising: ventilate −12.0 percentage points.`. `channel_acceptance` contains `accepted`, `answered` and `acceptance_rate` for each output channel.

The `data` of the SSE `decision_model_changed` event is `{"version":"mvp+p2","ordinal":2,"reason":"update"}`. When a new adapter passes the gate and is enabled, `reason` is `update`. A successful panel/API rollback is `rollback`, and a CLI rollback is `cli`. The CLI uses the same rollback endpoint and passes `"source":"cli"` in the request body; a regular rollback omits `source` or passes `"source":"panel"`.

Replay numbers include the weighted `log_loss` and the integers `false_interruptions`, `agreements`, `labels` and `silent_labels`. `last_update.candidates` is keyed by `linear` and `tree`; each entry gives `metrics` and `reasons` for not passing the gate. Reasons are `loss_increased`, `false_interruptions_increased` and `fit_failed`. When no candidate passes the gate, `previous_version` and `current_version` are the same.

An unknown decision or model version returns HTTP 404. When the base model is unavailable or the conditions for recomputation are missing, HTTP 409 is returned. CLI rollback uses `sm model rollback mvp+p2 --port <service port>` and calls the same endpoint as the panel.

### Feedback status

When answered, `feedback_answered` is `true`, `feedback` stores the response value, such as `accept` or `wait`, and `feedback_ts_ms` is the reply time. When unanswered, these three are `false`, `null` and `null`. After `accept` is submitted, `GET /decisions` returns the excerpt below, and SSE publishes an update for the same `decision_id` with a new sequence number.

```json
{
  "backend": "xgboost",
  "model_version": "mvp",
  "probabilities": {
    "silent": 0.448945,
    "ventilate": 0.012598,
    "short_rest": 0.522323,
    "wrapup": 0.014685,
    "selfcheck": 0.001449
  },
  "hard_rule": null,
  "feedback_answered": true,
  "feedback": "accept",
  "feedback_ts_ms": 1796163708176
}
```

A single stable pause is evaluated every second. A new decision is saved and pushed only when the action, variant, hard rule hit or back end changes. Probabilities changing over time do not produce a row on their own. One pause gives at most one suggestion, and a new pause records its own first evaluation. When the target is reached and there is no pause yet, each stable state writes at most one `deferred` while waiting for this pause.

## Session summaries and profile proposals

The `SessionRecord.summary` returned by `GET /records`, `GET /records/{session_id}` and `POST /records/{session_id}/recompute` contains the Chinese `summary` and `summary_en` (a string or `null`). The SSE `session_record` event returns the same fields in `data.summary`. Without an English summary, `summary_en` is `null`. Recomputation reuses the saved summary.

By default, local Ollama generates the Chinese and English summaries and the profile proposals in one structured call. Both languages state facts from the same record. The model's Chinese summary is at most 120 characters, and English summaries from the model or the template are at most 30 words. When the model's English exceeds the limit, the complete sentences at the start that fit are kept. If the first sentence already exceeds it, the model's Chinese summary and profile proposals are used and the English summary uses the template. When the model fails or the summary fails validation, a bilingual template generated from the same set of statistics is used, with `method` set to `template` and `error` set to the reason code.

`SessionRecord.profile_proposals` and the responses of `POST /profile/proposals`, `PATCH /profile/{entry_id}` and `DELETE /profile/{entry_id}` all use `ProposalResult`. `status` is `accepted` or `rejected`. Accepted proposals use the `action` values below, and the panel displays the result directly from this field.

| `action` | Meaning |
| --- | --- |
| `created` | Creates a profile entry. |
| `updated` | Changes the text, category, evidence, sample count, source or status of an existing entry. |
| `unchanged` | The proposal passes validation, and the fields above and the update time of the entry keep their values. |
| `retired` | Sets an existing entry to retired. |

Rejected proposals keep `reason`, and `action` is `null`. `status` gives the validation result. Proposal actions in requests use `add`, `update` and `retire`.

## Profile versions

Profile entries returned by `GET /profile` and `GET /profile/versions/{version}` contain the Chinese `text` and the English `text_en` (a string or `null`). The English panel shows a non-empty `text_en` first and otherwise uses `text`. Without an English translation, `text_en` is `null`.

Add or update proposals in `POST /profile/proposals` can pass `text_en`. Model-generated English profile text is at most 90 characters, including spaces and punctuation. Over the limit, the complete sentences from the start that fit are kept; if the first sentence is over the limit, it is treated as no translation provided. On update, if `text_en` is omitted or `null` and the Chinese text is unchanged, the saved translation is used; if the Chinese text changed, `text_en` is set to `null`. `PATCH /profile/{entry_id}` updates the translation by the same rules. Retiring an entry keeps its existing Chinese and English text.

`GET /profile/versions` returns an array with the current version first and the other frozen versions in reverse chronological order. After a change, `profile_version` in `GET /health` points to the unfrozen content readable at `GET /profile/versions/{version}`. A session in progress keeps using the `profile_version` in `GET /state` and the originally frozen version in the decision snapshot. The default `history_context_fields` of a frozen version is `["at_goal"]`.

```json
[
  {"version": "…", "session_id": null, "cutoff_ms": 1796163708219, "frozen": false},
  {"version": "…", "session_id": "…", "cutoff_ms": 1796163706115, "frozen": true}
]
```

## Probes and heartbeats

`GET /probes/options` provides three option groups, `activity`, `energy` and `suitability`, plus `questions` and `option_labels`. The request field enums are in `ProbeInput` in `/openapi.json`. The question titles and option labels are Chinese strings returned by the service, shown below as returned. The three questions ask what you were just doing or thinking about, how your energy is, and whether it was a good time to be reminded. The option labels read: studying (including pen and paper or thinking), thinking about something unrelated, distracted by something outside, resting or away from the seat, not sure, good, low, yes, no, can't tell.

When the daily configuration enables `energy_check_timing = "first_pause"`, a live session opens one energy self-report when it enters its first valid natural pause. `energy_probe_id` in the state corresponds to the energy question in the panel, and answers are submitted with `POST /probes/{probe_id}/answer`. The SSE `energy_check` records the original session, probe, mode, validity period and answer status. Within 30 seconds, `good` or `low` can be submitted from the panel. In Buddy, it can also be answered by voice after the spoken question plays successfully. A probe that has expired, has already been answered or belongs to another session returns 409.

```json
{
  "activity": ["studying", "unrelated", "distracted", "resting", "uncertain"],
  "energy": ["good", "low"],
  "suitability": ["yes", "no", "unclear"],
  "questions": [
    {"key": "activity", "title": "刚才在做或想什么？"},
    {"key": "energy", "title": "精力怎么样？"},
    {"key": "suitability", "title": "刚才适合被提醒吗？"}
  ],
  "option_labels": {
    "studying": "在学习（含纸笔或思考）",
    "unrelated": "想无关的事",
    "distracted": "被外界分心",
    "resting": "在休息或离座",
    "uncertain": "不确定",
    "good": "足",
    "low": "低",
    "yes": "适合",
    "no": "不适合",
    "unclear": "说不清"
  }
}
```

`GET /events/stream` and the chat SSE send a comment frame after 15 seconds of idle by default, adjustable with `stream_heartbeat_seconds`. The heartbeat frame is `: heartbeat\n\n`.

`/health`, setting change receipts (interaction mode, voice, voice effect) and every SSE data frame carry `epoch` and `seq`. The service generates a new `epoch` every time it starts or opens the database. Within one epoch, events are published with a strictly increasing `seq`, and replay uses the original sequence numbers. `/health.seq` equals `latest_event_seq`, and `now_ms` is the service clock. The response header `X-StudyMate-Epoch` gives the current epoch even before the stream has any data frame.

`GET /events/stream?after=latest` pushes from after the latest sequence number at the time of the request. When reconnecting, the snapshot's `/health.seq` and `/health.epoch` can be used as `after` and `epoch`. With `Last-Event-ID`, events after that number are replayed; when both a numeric `after` and that header are present, the larger number is used. Both the global SSE and the SSE for a given chat turn reject a stale `epoch` parameter with HTTP 409 and a `detail` of `{code:"epoch_mismatch", epoch, seq}`.

Cursors and snapshots belong to their own `epoch`. The `epoch` and `seq` in a snapshot can be used as connection parameters within the same epoch. A numeric `after` and `Last-Event-ID` also work in queries that omit `epoch`.

## Static panel and video configuration

`video_preview_url` in `GET /dashboard/config` is `null` when not configured. The same response's `manual_group` lists the action order of the default manual group; when voice is enabled, `{"target":"speaker","kind":"voice"}` is appended at the end.

```json
{
  "video_preview_url": "http://127.0.0.1:8765/preview.mjpg",
  "manual_group": [
    {"target": "oled", "kind": "display"},
    {"target": "servo", "kind": "gesture"},
    {"target": "speaker", "kind": "sound"}
  ]
}
```

The root path mounts `web/dist`, and API routes take precedence. Without that directory, the API still works and `GET /` returns 404.

With the perception preview on, `GET /preview/status` on the same port returns JSON, for example `{"running":true,"last_frame_ms":1800000000000,"clients":0}`. The frame time is in Unix milliseconds and is `null` before the first frame. `clients` counts only clients connected to the MJPEG stream. Perception updates the time for every frame it processes, skips JPEG encoding when nobody is watching, and also skips drawing in headless mode.

Perception's local HTTP interface ignores the query string; for example, `GET /preview.mjpg?dashboard_retry=3` still connects to the MJPEG stream. `GET /preview/status`, `GET /control/sources` and the control POSTs likewise match on the path only. The interface checks for a loopback Host and the request origin.

The panel uses the same-origin `GET /dashboard/preview-status`. Based on `video_preview_url`, the service queries `/preview/status` on the same host and port, connecting only to loopback addresses, with `localhost` mapped to `127.0.0.1`. Both the request timeout and the result cache are 1 second, and `age_ms` is still computed from the current time while cached. When the frame age strictly exceeds `video_preview_stall_seconds` (default `3`), `stalled` is `true`. Before the first frame, the frame time and frame age are both `null` and `stalled` is `false`. When the preview is configured but unreachable, stopped or returns an invalid response, the endpoint returns 200 with `configured` `true` and `reachable` `false`.

Not configured

```json
{"configured": false, "reachable": false, "last_frame_ms": null, "age_ms": null, "stalled": false}
```

Reachable and normal

```json
{"configured": true, "reachable": true, "last_frame_ms": 1800000000000, "age_ms": 500, "stalled": false}
```

Reachable but stalled

```json
{"configured": true, "reachable": true, "last_frame_ms": 1800000000000, "age_ms": 4500, "stalled": true}
```

## Three-axis acceleration

The panel shows three-axis acceleration in the sensor summary (「传感器汇总」). `GET /dashboard/accelerometer` reads the main board's `/motion`. A valid response looks like `{"status":"valid","axes_g":[-0.33,-0.43,-0.91],"device_ms":123000,"ts_ms":1800000000000,"data_origin":"real"}`. The three axis values follow the module's X, Y, Z order, in g, including gravity.

`device_ms` is the milliseconds since this boot when the main board read the sample. The main board also returns `age_ms` in `/motion`, the milliseconds that had passed since the sample when the response was generated. `ts_ms` equals the Unix milliseconds when the service received the board's response minus `age_ms`, so it includes one board-to-service transfer delay. For `warming_up` or `unavailable`, `axes_g`, `device_ms` and `ts_ms` are all `null`. Real devices have `data_origin` `real`.

The frontend polls about once per second while the main board is online and the accelerometer block is in the viewport, and computes the resultant acceleration in the browser. Polling stops when either condition fails. Live readings are not written to session records.

The main board's `GET /taps?after=0` uses `X-StudyMate-Token`; an invalid token returns 401. The service requests it every 200 milliseconds. `after` is the last sequence number received, and the known `boot_id` can be attached. The board returns `{"boot_id":"…","board_ms":4300,"events":[{"seq":1,"board_ms":4200,"kind":"double"}]}`. Both `board_ms` values are milliseconds since boot, for the response and for when the event was queued. `kind` is `single` or `double`. Sequence numbers start at 1 on every boot, and the board keeps the 16 most recent events. When a `boot_id` different from the current boot is passed, the available events of the current boot are returned. Reading the queue is repeatable, and the service deduplicates by boot ID and sequence number.

## XIAO video preview

The XIAO frame in video and perception (「视频和感知」) is off by default. When turned on, the page requests `GET /dashboard/camera-preview` with `X-StudyMate-Preview: 1`. Once connected to the relay, it receives HTTP 200 with `multipart/x-mixed-replace; boundary=frame`, each frame with a `Content-Length`. When the camera board is not configured, it returns HTTP 503 and `{"detail":"camera_unconfigured"}`. The browser draws the JPEG at its original size. The firmware currently captures `320 × 240` at up to `10 FPS`, and the video stream has no audio.

The panel and managed perception that has selected the camera board source share the service's single connection to the XIAO `/stream`. The service relays the same JPEG in memory, and slow clients can skip intermediate frames. Ten seconds after the last downstream leaves, the service disconnects the upstream. A new downstream that joins within the 10 seconds reuses the connection. Frames are not written to disk.

A single video connection on the board lasts at most 300 seconds. When the upstream connection fails and there are still downstreams, the service keeps reconnecting with backoff of 1, 2, 5 and 10 seconds, and resets the backoff after it receives a complete frame again. When the firmware reports `cooling`, the service retries per `Retry-After`. When it reports `thermal_hold`, the service probes every 10 seconds and resumes automatically once the temperature drops to the firmware's resume temperature. While waiting, the panel's downstream response stays open and continues receiving frames after recovery.

If an open upstream MJPEG stream receives no first or next complete frame for 8 consecutive seconds, the service ends that downstream response and reports `camera_stalled`. The panel can show no signal (「无信号」) after 3 seconds without a new frame; cooldown and overheating notices come from the status endpoint.

The panel queries the relay status through the same-origin `GET /dashboard/camera-preview/status`. The query returns HTTP 200 with `Cache-Control: no-store` and does not start a stream.

```json
{
  "status": "cooling",
  "remaining_seconds": 24,
  "retrying": true,
  "since_ms": 1800000000000,
  "next_retry_ms": 1800000024000,
  "server_now_ms": 1800000000000,
  "reason": null,
  "error": null
}
```

| `status` | Meaning |
| --- | --- |
| `idle` | No upstream connection; waiting for a downstream to start a preview. |
| `connecting` | Connecting or waiting for the first frame. |
| `streaming` | A complete frame has been received. |
| `cooling` | The firmware reports cooldown; `remaining_seconds` is the seconds remaining. |
| `thermal_hold` | The firmware reports an overheat hold. `remaining_seconds` is what remains of the fixed cooldown; after it reaches zero, the board keeps waiting for the chip to drop to the resume temperature. |
| `camera_unavailable` | `retrying=true` means the service keeps reconnecting. Only `retrying=false` counts as terminal. `reason` gives the cause, for example `no_subscribers`, `camera_unauthorized`, `camera_unconfigured` or `camera_stalled`. `error` is the same as `reason`. |

`reason=no_subscribers` only means nobody downstream is watching. It can also be returned after the service disconnects the upstream on its own, as a normal subscription state.

`since_ms` is when the current state was entered; repeated retries in the same state do not reset it. `next_retry_ms` is when the next reconnect is planned, `null` when none is planned or a reconnect is in progress. `server_now_ms` is the service's current time when the response was generated. All three are Unix milliseconds on the service clock. `next_retry_ms - server_now_ms` is the milliseconds until the next retry at the time of the response.

`remaining_seconds` is `null` in states other than cooldown and overheat hold. Once the stream has returned HTTP 200, later upstream failures are reported through the status endpoint.

The status query is independent of the MJPEG stream; video frames can still arrive after a status query times out.

## Video source switching

Set the service's `perception_control_port` to match perception's `--preview-port` or `--control-port`. The service sends requests only to `127.0.0.1`. The list query times out after 2 seconds. A switch waits synchronously for the result, with a default timeout of 5 seconds, adjustable with `video_source_switch_timeout_seconds`. The list consists of locally enumerated cameras and sources given in the explicit configuration or startup arguments. `kind` is `camera`, `file` or `http` (including HTTPS). `value` is the device index, the file path, or the redacted host and path (which can include a port), respectively.

**List** · `GET /dashboard/video-sources`

```json
{
  "reachable": true,
  "current_id": "camera:0",
  "switching": true,
  "switching_to": "clip",
  "sources": [
    {"id": "camera:0", "kind": "camera", "value": 0, "label": "摄像头 0"},
    {"id": "clip", "kind": "file", "value": "…/session.mp4", "label": "Replay"},
    {"id": "stream", "kind": "http", "value": "stream.example/live", "label": "Network stream"}
  ],
  "error": null
}
```

The `label` of an enumerated camera is generated by perception in Chinese, 「摄像头 0」 meaning "Camera 0". The labels of configured sources come from the source configuration.

Both `GET /control/sources` and `GET /dashboard/video-sources` return `switching` and `switching_to`. From when a valid switch request is queued until the frame thread completes or fails, `switching` is `true`. When several requests are waiting, `switching_to` points to the target being executed or the one that has waited longest. If a queued request times out and is cancelled, it is removed from the list state immediately. A switch that has already started can continue after the request times out, until the frame thread finishes. With no pending switch, the two fields are `false` and `null`.

**Switch succeeded** · `POST /dashboard/video-source` with the request body `{"id":"clip"}`

```json
{"reachable": true, "ok": true, "current_id": "clip", "error": null}
```

**Switch failed** · the new source failed to open and the original source has been restored

```json
{"reachable": true, "ok": false, "current_id": "clip", "error": "source_open_failed"}
```

**Switch timed out** · the service did not get a reply from perception

```json
{"reachable": false, "ok": false, "current_id": null, "error": "switch_timeout"}
```

`switch_timeout` means the switch request has timed out. If perception reports the timeout first, `reachable` is `true` and `current_id` is the source perception reported at that time. The switch may complete after the timeout, and a later list query can still confirm the result.

**Perception unreachable** · list query

```json
{"reachable": false, "current_id": null, "sources": [], "switching": false, "switching_to": null, "error": "perception_unavailable"}
```

Without a control port, the error is `perception_unconfigured`. When unreachable, the switch response gives the same `error` and `reachable: false`, and sets `ok` to `false`. These states and handled switch errors are all returned with HTTP 200, so check `reachable`, `ok` and `error`. An invalid request body returns HTTP 422. Other switch errors include `unknown_source`, `source_busy` and `source_restore_failed` (the original source could not be reopened either).

`state.perception` in `GET /state` returns `source_id`, `source_kind` and `calibration_source_mismatch` as is, and file sources also have `replay: true`. Without comparable source information, `calibration_source_mismatch` is `null`. When camera and HTTP(S) frame reads keep failing for 1 second, perception publishes `online: false, reason: "source_unavailable"` and reopens at intervals of 1, 2 and 5 seconds, capped at 5 seconds. During that 1 second the previous snapshot is used, and normal publishing resumes after recovery. A replay configured to stop at the end publishes `online: false, reason: "source_eof"`.

Decisions and their SSE events, session records and summaries mark replay data with `contains_replay_data`. A profile proposal that cites replay events, related sessions or related conversations is rejected with `replay_evidence`.

## Service-managed local perception

Enable it with `perception_managed = true` in the service configuration. The default source is `perception_source = "camera:0"`; file and HTTP(S) sources are also supported. When `device-camera` is selected, or the `/stream` address matching `camera_url` is configured explicitly, the subprocess pulls the stream through the service's loopback address at `/internal/camera-preview.mjpg`. The default is `perception_port = 8765`, and the preview of processed frames and control both use only the loopback address. Managed mode automatically sets `personal_source = "file"`, `perception_file = "data/local/perception-managed.json"`, `video_preview_url` and `perception_control_port`. Explicitly conflicting configuration is an error. With `--no-perception`, both managed perception and the personal signal are off, and the environment source keeps working as configured.

`GET /dashboard/perception-status` returns the structure below. The process ID is for internal management only. `hint` is a Chinese message from the service; the one shown asks you to face the camera and enroll yourself in the panel.

```json
{
  "managed": true,
  "status": "needs_enrollment",
  "reason": "not_enrolled",
  "calibration": "ready",
  "source_id": "camera:0",
  "started_ms": 1796163707507,
  "server_now_ms": 1796163708900,
  "epoch": "…",
  "enrolled": false,
  "enrollment": null,
  "last_enrollment": null,
  "pending_enrollment": null,
  "restarts": 0,
  "last_exit_code": null,
  "hint": "请面对摄像头并在面板登记本人。"
}
```

States are `disabled`, `starting`, `running`, `needs_enrollment`, `camera_denied`, `failed` and `stopped`. Waiting for the first snapshot and a stale snapshot use `awaiting_snapshot` and `snapshot_stale`. Snapshots from before a restart do not become decision input again.

`server_now_ms` is the server's Unix time in milliseconds when the GET response was generated. `epoch` is the same as the `epoch` of `/health` and SSE data frames and changes when the service process restarts or reopens the database.

`enrolled` is a boolean for whether the current perception has loaded your enrollment. When it is `false`, `enrollment` is `null`. After a successful load or re-enrollment, `enrollment` returns `{"enrolled_ms": 1796163707507, "sample_count": 1}`. `enrolled_ms` is the Unix millisecond timestamp of the loaded enrollment and `sample_count` is its number of samples, both integers.

`pending_enrollment` records the enrollment the service is processing, with `enrollment_id` and the integer Unix milliseconds `started_ms`. The enrollment has been running for `server_now_ms - started_ms` milliseconds. With no enrollment in progress, it is `null`. `last_enrollment` records the most recent finished panel enrollment request during this service run, with `enrollment_id`, `outcome` and `at_ms`.

A full service restart clears both fields to `null`, even if the local enrollment loaded successfully. A change of `epoch` means the enrollment state of the old epoch is no longer valid. That request has no terminal SSE. When the perception subprocess is restarted by hand, the service keeps the most recent result.

`calibration` is `ready`, `missing`, `source_mismatch` or `fallback`. Without calibration information for the current process, it is `null`. Preview, source switching, enrollment and identity verification still work without calibration. When coarse recognition is not enabled or the source is a video file, missing calibration returns `calibration: "missing"`. When enrolled with a fresh snapshot, the state is `running`, `reason` is `needs_calibration`, and the snapshot activity is `unknown` with `decision_ready: false`. `source_mismatch` uses `hint` to suggest switching the source or recalibrating.

For a live source without calibration and with coarse recognition enabled, `calibration: "fallback"` is returned. The state is `needs_enrollment` before enrollment and `running` after. The service configuration `perception_uncalibrated_fallback` defaults to `true`, and `perception_uncalibrated_idle_seconds` defaults to 20 seconds. With you verified and keyboard/mouse idle shorter than the threshold, the state is `screen_study`; at the threshold, it is `pause`. After you have been verified, 5 consecutive seconds with no face or body in the frame and no recent computer input can be judged `away`. The snapshot `reason` of these results is `uncalibrated_fallback`. When uncertain, the state is still `unknown`, with `target_not_verified`, `camera_quality_insufficient` or `computer_signal_invalid` giving the reason.

Stable `screen_study`, `pause` and `away` map to `engaged`, `pause` and `away`. The decision's `snapshot.calibration` keeps the calibration state of the perception snapshot used for the judgment.

`/health` provides `perception_status` and `perception_reason` at the top level. State changes are pushed as `perception_status` events on `GET /events/stream`, with the state fields in `data` and `epoch` and `seq` at the top level of the event. `server_now_ms` is provided by the status GET response.

`POST /dashboard/perception/restart` resets the automatic restart count, restarts, and returns the status structure. Unexpected subprocess exits and ports in use are both retried after 1, 2, 5 and 5 seconds. While waiting to retry because the port is in use, it returns `starting / port_in_use`. After 5 consecutive failures within 60 seconds, it returns `failed` with reason `restart_limit` or `port_in_use`. On exit, the service waits for the perception subprocess to exit. After handling macOS camera permission, you can restart by hand.

Preview still works in `needs_enrollment`. Service-managed perception reads your enrollment from `data/local/perception-enrollment.json` at startup. The file has permissions `0600` and contains only the SFace embedding, the enrollment time `enrolled_ms`, `sample_count`, `model_name` and `model_version`. When the model name or version does not match, the state is `needs_enrollment / enrollment_model_mismatch`. When reading or validating the file fails, it is `needs_enrollment / enrollment_load_failed`.

The panel calls the service's `POST /dashboard/perception/enroll` to enroll or re-enroll. The perception subprocess's `/control/enroll` is an internal interface the service reaches over the loopback address. The panel uses the service endpoints for enrollment, status queries and clearing.

```json
{"reachable":true,"ok":true,"error":null,"enrollment_id":"…"}
```

`ok: true` means accepted; only one enrollment request is accepted at a time. With `ok: false`, `error` can be `perception_unavailable`, `perception_unconfigured`, `enroll_timeout` or `source_busy`. The `enrollment_id` of a `source_busy` response points to the enrollment in progress. Other responses return the request's own unique `enrollment_id`.

When an accepted request ends, one `enrollment_result` is sent through `GET /events/stream`. The event's `data` contains `enrollment_id`, `outcome` and `at_ms`, the integer Unix milliseconds of the end time. A request with `ok: false` has no terminal SSE of its own; the panel can use the ID returned with `source_busy` to link to the enrollment already running.

The perception subprocess samples for at most 10 seconds. The service waits about 12 seconds for the result from acceptance, counting the I/O timeouts of the last query and the cancellation, so the slowest path from acceptance to the terminal state is about 14 seconds. `GET /dashboard/perception-status` can confirm the most recent result of a request by `last_enrollment.enrollment_id`. The endpoint provides only the most recent result and the enrollment currently in progress.

| `outcome` | Meaning |
| --- | --- |
| `saved` | Qualifying samples were collected and written successfully. The new enrollment replaces the enrollment file with an atomic write, and the event also contains `enrolled_ms` and `sample_count`. |
| `no_qualified_frames` | When the 10-second total sampling window ended, there were still not enough qualifying samples. The existing enrollment stays valid, and partial samples are not saved. |
| `save_failed` | Writing failed after sampling finished. For a first enrollment, the state is `needs_enrollment / enrollment_save_failed`, `enrolled` is `false` and `enrollment` is `null`. With an existing enrollment, the state is `running / enrollment_save_failed`, `enrolled` is `true`, and `enrollment` returns the metadata of the current enrollment. |
| `cancelled` | Clearing the enrollment, a perception restart or a broken control connection during sampling ended this request. |

`DELETE /dashboard/perception/enroll` and `sm perception clear` clear the file and the enrollment in the current process, and repeated calls succeed. The response contains `reachable`, `ok` and `error`; `ok: true` means cleared. Clearing during sampling ends the current request and produces `cancelled`. After the perception snapshot refreshes, the state becomes `needs_enrollment / not_enrolled`. On failure, `ok` is `false` and `error` can be `perception_unavailable`, `perception_unconfigured`, `clear_timeout` or `enrollment_clear_failed`.

The subprocess's standard output and error go to `data/local/perception.log`, which is ignored by Git, at most 1 MiB per file, keeping three files including the current one. Preview images are processed only in memory.

## Devices and signals

The main board `main` is an Adafruit Feather ESP32 V2 with the role `environment`. The camera board `camera` is a Seeed XIAO ESP32-S3 Sense with the role `video`. The service polls both boards when `environment_source = "device"`. Setting only `camera_url` explicitly also polls the camera board alone. The precedence is: the URL in the service configuration, then `data/local/devices.toml` written by the USB query (device mode), then the default `.local` address.

The main board's `/reading` is queried every 5 seconds and both boards' `/status` every 10 seconds, with a 2-second request limit. The main board's `boot_id + seq` forms a unique reading ID, and the sample time is the response receive time minus `age_ms`. Only `valid` readings enter environment decisions. Warm-up, CRC errors and missing sensors are still recorded with their original status. A device-configured slot that is offline is treated as missing air data.

The board's `/reading` and `/status` can add fields; the service parses only known fields. File replay snapshots have `computer_signal_valid` `false`, and `recent_input` and `idle_seconds` `null`. After you have been verified, 5 consecutive seconds without a detected face or body give an away judgment in replay.

### GET /dashboard/devices

Returns `{as_of_seq, devices, signals}`. Device IDs are fixed: main board `main`, camera board `camera` and the local machine `local`, with device kinds `board`, `board` and `host`. The local machine's `model` is `"Mac（本机）"` ("Mac (this machine)"). Device `name` values are Chinese display names from the service, such as 「主板」 ("main board") below. The response excerpt shows the main board and its CO₂ row.

```json
{
  "as_of_seq": 38,
  "devices": [{
    "device_id": "main",
    "name": "主板",
    "model": "Adafruit Feather ESP32 V2",
    "kind": "board",
    "status": "online",
    "host": "studymate-feather.local",
    "port": 80,
    "last_seen_ms": 1796163707507,
    "offline_since_ms": null,
    "consecutive_failures": 0,
    "attempts": 9,
    "last_error": null,
    "last_error_ms": null,
    "hint": null,
    "firmware_version": "1.0.0",
    "uptime_s": 85,
    "rssi_dbm": -47,
    "free_heap_bytes": 126672,
    "wifi_reconnects": 0,
    "offline_intervals": [{"from_ms": 1796163607507, "to_ms": 1796163619507}]
  }],
  "signals": [{
    "signal_id": "co2_ppm",
    "device_id": "main",
    "name": "CO₂",
    "unit": "ppm",
    "value": 635,
    "summary": null,
    "ts_ms": 1796163704507,
    "status": "valid",
    "data_origin": "real",
    "stale_after_s": 120,
    "placeholder": false,
    "last_value": 635,
    "last_ts_ms": 1796163704507,
    "source": "main"
  }]
}
```

The address is split into `host` and a numeric `port`; paths, user names, passwords and query strings never appear in device rows. Fields that do not apply are `null`. Device `status` values are:

- `unconfigured` means not enabled, with a configuration hint in `hint`.
- `never_seen` means configured and not yet successfully responded. It stays in this state however many failures occur. `attempts`, `consecutive_failures`, `last_error` and `last_error_ms` keep updating, `offline_since_ms` is `null`, and no offline interval is produced.
- `online` means connected successfully. A successful request to an actively polled board resets `consecutive_failures`, and `offline_since_ms` is `null`.
- `offline` means a board that has responded before failed 3 consecutive requests. With live perception, a perception interruption or process failure can also put the local machine offline. The main board's `/status` and `/reading` count toward the same failure count. `offline_since_ms` is the Unix milliseconds when it went offline.

`last_error` and `last_error_ms` keep the most recent error and when it was observed. Common errors are `dns_resolution_failed`, `connection_failed`, `request_timeout`, `http_error`, `invalid_response` or a board error code. When the address is unusable, the hint suggests refreshing with `sm devices find`. The board's `boot_id` and the restart times the service observed are still used on the service side for deduplication and logging. Frame size and frame rate are provided through the signal summary.

`offline_intervals` is always an array, produced from persisted state changes. It returns the 50 most recent intervals that intersect the last 24 hours, newest first, keeping the original start and end times. An entry still offline is `{"from_ms":...,"to_ms":null}`; it can still be queried after a service restart, and its end time is filled in when the device comes back online.

| Signal ID | Device | Unit or summary | Stale threshold |
| --- | --- | --- | --- |
| `co2_ppm`, `temperature_c`, `humidity_pct` | `main` | `ppm`, `°C`, `%RH` | Service air reading validity |
| `camera_frame` | `camera` | `{"width":320,"height":240,"fps":9.8}` | 25 seconds |
| `perception_snapshot` | `local` | `{"activity":"pause","state_duration_seconds":12.5}` | Service personal signal validity |
| `oled`, `servo`, `speaker` | `main` | `{"last_kind":"display","last_result":"ok","last_ts_ms":1796163719507}` | `null` |

`value` is a number or `null`. `summary` provides the video frame, perception or actuator summary per the table above. Unknown size, frame rate or activity duration is `null`. The sample time `ts_ms` is in Unix milliseconds. When the device is not online, the current observed value and time are `null`, and the last valid observation is in `last_value` and `last_ts_ms`. Observation signal states are `valid`, `idle`, `warming_up`, `crc_error`, `sensor_missing`, `stale`, `offline`, `never_seen` and `unconfigured`.

The OLED, servo and speaker have `placeholder` `false`, and `value` and `stale_after_s` `null`. With the main board online, their state is `ready`, `busy`, `error` or `not_initialized`. With the main board not online, the state is `unavailable`, and the last action summary is kept.

The camera board's `/status` returns `has_viewer`. When there is a viewer, or `frames_sent` increased between two consecutive polls, `camera_frame` is `valid` and `ts_ms` is the time of the latest frame; when the frame age exceeds 25 seconds, it becomes `stale`. With nobody watching, it is `idle`, and `ts_ms` is the most recent time `camera_ok: true` was read successfully. After the camera board boots, capture is triggered by the first viewer; before the first confirmation, `camera_ok` and the `ts_ms` of the idle signal are `null`. If `camera_ok` is `false`, the state is `sensor_missing`. While idle, `last_ts_ms` still keeps the time of the actual latest frame.

For the Arduino firmware, the device row returns the microphone and protection data from the board's `/status` in a `camera` object. The fields are `mic_ok`, `mic_has_listener`, `mic_sample_rate`, `audio_bytes_sent`, `audio_port`, `chip_temp_c`, `stream_seconds`, `last_stream_end` and `reset_reason`. For other devices, `camera` is `null`. [Arduino firmware interface](../firmware/camera/README.md)

Device readings have `data_origin` `real`, and file replay perception has `data_origin` `replay`. `source` returns the name of the matching `/health.sources` entry when there is one. The panel identifies signal rows by `device_id` and `signal_id`.

### SSE and history

When a device's state changes or any of its signals receives a new reading, `device_status` is pushed. Regular updates for the same device are pushed at most once per 5 seconds, with updates merged during throttling. When a main board action succeeds, fails or times out, the three actuators are refreshed immediately and the full main board state is pushed. Offline intervals are recorded at the actual time of the state change. The outer `seq` of the event is shared with other service events, and the SSE `id` equals that number. The `data` structure is below; the row shapes of `device` and `signals` are the same as in the GET, and `signals` always carries the device's full signal list.

```text
event: device_status
id: 39
data: {"seq":39,"ts_ms":1796163719507,"kind":"device_status","turn_id":null,"data":{"device":{…},"signals":[…]}}
```

`/health.devices` returns a map from device ID to status. The panel keeps a sequence number per device. An event is applied only when its `seq` is greater than the device's current sequence number. A GET overwrites only when its `as_of_seq` is not less than the device's current sequence number.

The main board history from `GET /events/environment` does not return points that fall inside offline intervals. Offline intervals are left empty in the history response. The raw events can still be audited through `GET /events?type=EnvReading`.

When the camera board is configured, `GET /dashboard/video-sources` adds `device-camera` (`kind: "http"`), with its address pointing to the service's loopback relay. Managed perception also loads this source; the default source is still the local camera. Board status can still be viewed with perception turned off.

## Actions and receipts

`GET /dashboard/actions` returns `{as_of_seq, actions, next_cursor}`, newest first by the request time of single-channel records or the publish time of group-level records. Within the same millisecond, group-level records come before single-channel records, each in descending record order. You can filter by `decision_id`, and page with `limit` plus the previous page's `next_cursor` passed as `cursor`. Clients should pass the cursor back unchanged; `null` means there is no next page.

```json
{
  "action_id": "01b7",
  "ts_ms": 1796163719507,
  "target": "oled",
  "kind": "display",
  "trigger": "decision",
  "decision_id": "8f60",
  "group_id": "99ad",
  "request_id": null,
  "result": "ok",
  "error": null,
  "duration_ms": 162,
  "detail": "Short break?\n2-5 min",
  "timeout_ms": 20000,
  "planned_outputs": ["display", "gesture", "sound", "voice"],
  "delivered_outputs": ["display"],
  "suppressed_outputs": [
    {"kind": "gesture", "reason": "interaction_mode_focus"},
    {"kind": "sound", "reason": "interaction_mode_focus"},
    {"kind": "voice", "reason": "interaction_mode_focus"}
  ]
}
```

`target` corresponds to the main board outputs `oled`, `servo` and `speaker`, and `kind` is `display`, `gesture`, `sound` or `voice`. `detail` is text, with the two screen lines separated by a newline. For manual triggers, `trigger` is `manual` and `decision_id` is `null`. `duration_ms` is the milliseconds from recording the request to recording the receipt. While in progress, `result`, `error` and `duration_ms` are all `null`. On completion, the result is `ok`, `failed`, `timeout` or `skipped`. Board `busy` and `expired` count as `failed`. An uninitialized output is recorded as `skipped / not_initialized`. When the board state is unknown, further action dispatch is blocked and `board_state_unknown` is recorded.

`planned_outputs` records the channels configured before the mode and voice switch are applied: `display`, `gesture`, `sound`, `voice`. Text and expressions share `display`. `delivered_outputs` records the channels for which the service has sent the board an HTTP POST; the execution result is still expressed by `result` and `error`. `suppressed_outputs` records the `{kind, reason}` omitted before dispatch. Reasons include `interaction_mode_focus`, `voice_disabled`, `voice_cache_missing`, `not_initialized`, `board_unconfigured`, `board_offline`, a `timeout` before dispatch, and `interrupted`. A channel still waiting to be dispatched appears only in the planned list.

The first `action_result` SSE for each `action_id` records the request, with `result` `null`. The second reports the result the service had at that time. After a timeout or cancellation, if the board's terminal state is confirmed, the same action publishes a later result. `data` is always the action object above, and the outer `seq` is shared with device and decision events. The panel compares sequence numbers per `action_id`. It applies only a larger SSE sequence number, and a GET overwrites only when its `as_of_seq` is greater than or equal to the existing sequence number of that action.

The three output fields in SSE are a snapshot of the action group when the event was published. The action list and test responses read the currently saved action group state. Later channels may appear only in newer action events; the panel can use `group_id` to link the progress of the whole group.

After the whole group ends, if every channel was omitted, the service saves a separate group-level record and publishes an `action_group` SSE whose `data` matches the group-level entry in the action list. The entry contains `status: "suppressed"`, `group_id`, `published_ms`, `reason`, `decision_id`, `request_id` and the three channel fields above. `published_ms` is the Unix milliseconds when the record was published, the same as the event's `ts_ms`. `reason` merges the distinct omission reasons in planned order, separated by a comma and a space. An action group with an empty configuration records `no_planned_outputs`. An action group that sent board requests is represented by its existing single-channel records. When single-channel receipts exist, the group-level entry is kept alongside them. The panel can identify the whole group by `status` and `group_id`. A manual call that fails the precheck returns an HTTP error.

`POST /dashboard/actions/test` accepts `{"target":"oled"}`, `{"target":"servo"}`, `{"target":"speaker"}` or `{"target":"all"}`. By default it uses the content of the short break prompt. Passing `{"action":"ventilate"}`, or giving it together with `"target":"all"`, selects an action group from the action map. Once accepted, it returns HTTP 200 and `{group_id, actions, min_interval_ms, replayed}`. Each action keeps its own `result` and `error`, for example display succeeded, servo `failed / busy`, chime succeeded.

A single manual action can pass the matching parameters. `oled` accepts `display` (`lines` up to two lines of up to 16 printable ASCII characters each, `hold_s` 1–60 seconds). `servo` accepts `gesture` (`hold_s` of `raise_hand` 0–10 seconds; `wave` uses a fixed rhythm). `speaker` accepts `sound` (`name` is `chime`, `volume` 0–1). Parameters that do not match the target or values out of range return 422. `manual_actions_configured` in `GET /dashboard/config` only indicates whether the service holds the action token. Device online status, output readiness and board receipts are shown by device status and action records respectively.

Screen expressions use `{"target":"oled","expression":"blink"}`. Available values are in [Main board OLED expressions](../firmware/README.md#main-board-oled-expressions). In the manual test endpoint, an expression is mutually exclusive with `display` text parameters, and its duration is fixed at 3 seconds. The action record's `kind` is `display`, and `detail` has the format `expression:<value>`. A `display` action the service sends to the main board can carry both `lines` and `expression`.

A manual test can attach a `request_id`, for example `{"target":"all","request_id":"panel-test_1"}`. It must be a string of 1–64 ASCII letters, digits, underscores or hyphens. The service saves the original value to every action record the group produces and returns it through `actions` in the successful test response, `GET /dashboard/actions`, and both the request and receipt `action_result` events. When not given, or when triggered by a decision, it returns `null`.

`request_id` is the idempotency key of manual actions. It is registered the first time the request passes body validation, the device precheck and rate limiting, and the response has `replayed: false`. The cache of completed results is valid only within this process, for 60 seconds from the first acceptance. A hit on the idempotency key returns `replayed: true`, with `group_id`, `actions` and `min_interval_ms` the same as the first result. While the same group is still running, a repeated request waits for the group to finish. Repeated requests do not dispatch actions, create new records or SSE, and are not subject to the 3-second rate limit. Once the first group has finished and the 60-second window has ended, the same key can be accepted as a new action. Requests rejected with HTTP 422, 409 and 429 do not register the key or create action records. The idempotency cache applies to the current service process. Requests without `request_id` are processed independently every time and return `replayed: false`.

The device precheck for a whole group rejects only when the main board is unconfigured, offline, or none of the three outputs is initialized, returning HTTP 409 with `{"detail":{"code":"board_unconfigured"}}`, `board_offline` or `not_initialized` as the error code. When testing a single output, an uninitialized or busy precheck can also return 409. The minimum interval between manual triggers is 3000 milliseconds. Triggering too often returns HTTP 429 with `{"detail":{"code":"rate_limited","retry_after_ms":3000}}` before dispatch; go by the wait time in the actual response.

Automatic actions trigger only in live mode. The send order is display, gesture, chime, and optional voice. Before a regular reminder is dequeued, the original session, the pause and the 20-second dispatch validity are checked again. The board's relative expiry is 30 seconds. `timeout_ms` is the longest time from recording the request until the service must have a result: 20 seconds for display, gesture and chime, 30 seconds for voice. A single HTTP request with no response for 3 seconds also counts as a timeout. After `accepted`, the final receipt is queried every 250 ms. A timeout keeps the board action ID pending confirmation, and the service also queries that ID after a restart. The same physical request is never resent. Manual tests can be called in baseline mode.

## Text chat

`POST /chat` accepts `{"message":"..."}` and returns the text chat SSE with an `X-StudyMate-Turn-ID` response header. `GET /chat/turns/{turn_id}/events` resumes the turn, and `POST /chat/turns/{turn_id}/cancel` cancels a running turn. Events are `chat_start`, `chat_tool_call`, `chat_tool_result` and `chat_text`, ending with `chat_end`, `chat_cancel` or `chat_error`.

Local Ollama is used by default. When the model returns a tool request, the service validates the arguments and executes it. The number of executions per turn is limited by `max_tool_rounds`; beyond it, the turn ends with `tool_loop_limit`. When the Ollama service or model is unavailable, `chat_error.data.code` is `ollama_unavailable`. A timeout returns `ollama_timeout`, invalid output returns `ollama_invalid_output`, and a generation response that reports an error returns `ollama_generation_failed`. When the model does not support tools or points to an Ollama cloud model, the codes are `ollama_tools_unsupported` and `ollama_local_model_required` respectively. When the Codex CLI is specified, failed model calls are taken over by Ollama, and the health status records the fallback reason. [Text back-end configuration](development.md#text-back-ends)

## Spoken prompts and responses

When voice is enabled, the last item of an action group reads pre-synthesized 16 kHz, 16-bit, two-channel PCM. When a local voice was selected through the voice interface and the cache is missing, the current prompt is synthesized on the spot. When no voice was selected through the voice interface and the pre-synthesized cache is missing, the action returns `result: "skipped", error: "voice_cache_missing"`. The chime and spoken prompts use `chime_volume` and `voice_volume` respectively.

### Voices and preview

`GET /voice/voices` returns `{"voices":[…]}`. Each item has `provider`, `voice`, `label`, `language`, `available` and `unavailable_reason`. VoiceStudio reads the local voice library. When a name cannot be addressed uniquely, `voice` uses the profile identifier. Kokoro reads American and British English voices from the installed model. Local voices in the current configuration or already discovered by this service run are shown even when unavailable. Available items have `unavailable_reason` `null`.

| `unavailable_reason` | Meaning |
| --- | --- |
| `model_missing` | The local model or dependency is not installed |
| `engine_unreachable` | The local voice back end cannot be started or read |
| `voice_deleted` | The voice back end is online, but the current or previously listed voice can no longer be found |
| `synthesis_failed` | The last synthesis attempt failed; select or preview it again |
| `cloud_engine_disabled` | Continuous conversation uses the local engine, or the service has no `OPENAI_API_KEY` |

`POST /voice/voice` accepts `{provider,voice}` from a list item, for example `{"provider":"voicestudio","voice":"<local voice identifier>"}`. The response contains the selected list item, `epoch` and `seq`. The change is written to the database and persists across restarts. `voice.selection` in `GET /health` returns the current `provider` and `voice`. An actual change sends `voice_changed`; the outer `epoch` and `seq` of the SSE match the receipt, and `data` is the selected list item. Selecting the same voice again returns the current cursor.

A provider that is not installed or cannot be read returns HTTP 409 with `detail.code` `voice_provider_unavailable`. A voice that does not exist gives `unknown_voice`. A local synthesis failure gives `voice_unavailable`. A cloud voice that cannot be selected gives `cloud_engine_disabled`. A local switch applies to subsequent synthesis. The fixed prompt cache is separated by engine and voice; missing clips are generated in the background, and the current prompt can still be synthesized on the spot.

The list always shows the optional OpenAI Realtime presets, with `provider` `openai`. They can be selected only when `voice_conversation_engine = "openai_realtime"` and a key is configured. A cloud selection keeps the most recent local voice for local templates and prompts. A cloud switch takes effect from the next Realtime session; a session in progress keeps the voice it was first bound to. After switching back to a local voice, new Realtime sessions use `voice_realtime_voice` from the configuration; switching voices never switches engines. When the configuration changes to the local engine or the key is removed, `voice.selection` still shows the saved cloud selection, the list marks it unavailable, and the panel can select any available local voice. The cloud voice for push-to-talk keeps reading its own configuration.

`POST /voice/preview` accepts the same `{provider,voice}`. The main board plays the fixed short sentence "Ready when you are." at the current `voice_volume`. A successful response is `{provider,voice,action_id,result:"ok"}`, and the corresponding playback can also be found in the action history. Preview is independent of selection and works on a service with automatic spoken prompts turned off. When the main board is unavailable, it returns HTTP 409 (for example `board_offline`, `board_unconfigured` or `not_initialized`). When the voice pipeline is in use, it returns `voice_busy` or `conversation_active`. Previews in the optional realtime configuration can also return `cloud_cap_reached`.

### Voice effect

`GET /voice/effect` returns `{preset,epoch,seq}`. `POST /voice/effect` accepts `{"preset":"off"|"light"|"medium"|"strong"}` and returns a snapshot of the same shape. Initially the configured value is used, and afterwards the selection in the database. An actual change sends `voice_effect_changed` with `data` `{preset}`. The outer `epoch` and `seq` of the SSE match the receipt, and setting the same value again returns the current cursor. When the dependencies needed to enable the effect are missing, it returns HTTP 409 and `voice_effect_unavailable`.

Sentence-by-sentence synthesis fixes the preset when the sentence starts, and sentences already synthesized or playing keep their original preset. Whole audio generated directly by Realtime fixes the preset when that response is requested. Chimes and self-test reference audio stay unchanged.

`GET /health` adds a `voice` object. For example:

```json
{
  "playback_enabled": true,
  "cache_ready": true,
  "clips_ready": 8,
  "clips_required": 8,
  "input": "mac",
  "recognition_model_ready": true,
  "microphone_permission": "authorized",
  "input_reason": null
}
```

`input` is the configured source (`none`, `mac` or `board`). Board input is provided by `/audio` on the same host as the camera board's `/status.audio_port`, authenticated with the action token, in 16 kHz, 16-bit, mono, little-endian PCM. `board_mic_connected` indicates whether the physical connection is open once the board adapter is ready, and is `null` for other sources. In formal mode the microphone stays connected. PCM before a window opens is kept only for about the last 600 ms, in an in-memory ring buffer. The firmware's audio connection has no continuous-streaming time limit like video.

`microphone_permission` can be `authorized`, `not_determined`, `denied`, `restricted` or `unavailable`. Board input does not use macOS permission and returns `unavailable`. `input_reason` can be `null`, `disabled`, `baseline`, `loading`, `unsupported_platform`, `missing_voice_dependencies`, `silero_model_missing`, `silero_load_failed`, `parakeet_cache_missing`, `parakeet_load_failed`, `microphone_permission_denied`, `microphone_capture_failed`, `recognition_failed`, `board_mic_busy`, `board_mic_offline` or `board_mic_unauthorized`. A board input error ends the current capture, and the code is reported through `voice_turn.reason`, `voice_window.error` or the self-test result. There is no automatic switch to Mac input. When models are missing, prepare the local Silero model and the Parakeet cache.

In formal mode, when at least one item of an automatic reminder's action group succeeds, a listening window opens 300 ms after the group ends, and the second OLED line shows `Listening...`. The window lasts at most 6 seconds. Once speech is detected, it is segmented and ended by Silero's minimum silence setting. If the panel submits feedback for that reminder first, the window closes immediately. Manual action tests in the panel and reminders in baseline mode do not open a window. When accept or snooze is recognized, the suggestion's feedback is updated. When nothing matches, the suggestion stays awaiting a response. Without speech, the window simply ends. `feedback_source` in the decision list, details and `decision` event is `null` (not answered), `panel` or `voice`.

If at least 250 ms of continuous speech is detected in the 300 ms before the window opens, and the speech continues after it opens, the service first treats it as ambient sound. When ambient sound continues to the end of the window without a pause of at least 300 ms, the window result is `ambient`. Once a pause reaches 300 ms, the speech that follows goes through the normal answer flow. Ambient sound is not sent to recognition, writes no feedback and does not trigger the "didn't catch that" prompt. Other windows accept only answers of at most 8 words with at most 4 seconds of effective speech in total. With punctuation removed, `yes`, `yeah`, `yep`, `ok`, `okay` and `no` match as standalone keywords only when the whole sentence is at most 4 words. Other matches such as `not now` and `sounds good` are still subject to the global word and duration limits. When recognition yields no words, the window ends with `silence`, `word_count` is 0, and the "didn't catch that" prompt is not played. When words are recognized but exceed the limits, match nothing or have conflicting intents, the result is `unknown`.

| Service setting | Default | Use |
| --- | ---: | --- |
| `voice_ambient_ms` | 300 | Look-back before the window opens for the ambient judgment; 0 turns it off |
| `voice_ambient_speech_ms` | 250 | Minimum continuous speech reaching the window boundary before it opens |
| `voice_vad_model` | `data/local/voice/models/silero_vad.onnx` | Local Silero ONNX file |
| `voice_vad_threshold` | 0.25 | Silero speech probability threshold |
| `voice_vad_min_speech_ms` | 32 | Silero minimum speech duration |
| `voice_vad_min_silence_ms` | 480 | Silero minimum silence duration |
| `voice_board_agc` | `true` | Removes DC from the board microphone and brings candidate speech to −20 dBFS based on the RMS of about the last 1 second, with a gain cap of 30 dB. Gain is applied only when the upstream WebRTC gain gate marks it or its energy is at least 6 dB above the noise floor.|
| `voice_max_words` | 8 | Maximum words in a reply |
| `voice_max_speech_ms` | 4000 | Maximum total duration of frames that VAD marks as speech |
| `voice_single_word_max_words` | 4 | Maximum sentence length in words for the six words above to match as standalone keywords |

Voice feedback stores `word_count` and `speech_ms`. In the decision list, details and `decision` event they correspond to `feedback_word_count` and `feedback_speech_ms`. Without voice statistics, both are `null`.

The `voice_window` SSE event uses the global `seq` and links the events of one window through `window_id`. The `data` of the three phases is listed below in order.

```jsonl
{"phase":"started","window_id":"w-1","decision_id":"…","started_ms":1800000001000}
{"phase":"ended","window_id":"w-1","decision_id":"…","started_ms":1800000001000,"ended_ms":1800000002300,"speech_detected":true,"reason":"answered","word_count":2,"speech_ms":450}
{"phase":"result","window_id":"w-1","decision_id":"…","started_ms":1800000001000,"ended_ms":1800000002300,"speech_detected":true,"intent":"accept","keywords":["okay","sure"],"recognition_ms":52,"word_count":2,"speech_ms":450,"transcript":"Okay, sure."}
```

The `reason` of the `ended` event is `answered` (recognized as accept or snooze), `unknown` (speech detected but no single intent matched), `silence` (no speech detected or the transcript has no words), `ambient` (speech accumulated during the ambient phase reached the threshold), `panel` (the panel responded first) or `error` (capture or recognition failed, or the capture flow was interrupted). When `reason` is `error`, an `error` text is also included, for example `"Microphone capture failed."`. `ended_ms` records when capture actually ended. When recognition is needed, `ended` is sent after recognition completes, followed by `result`. Windows not sent to recognition have `word_count` `null`. On a normal shutdown, the window is settled and `ended` is sent before subscriptions close. If the process exits abnormally, a restart adds an `ended` for any unfinished window, with reason `error` and duration `null`. Subscriptions resume from the last event sequence number received and can replay persisted end events. Older historical events may lack newly added fields.

`intent` is `accept`, `wait` or `unknown`. For silence, existing ambient speech, panel feedback first, or an error, there are only start and end events. The full transcript is attached only to the result event sent to subscribers online at that moment; events replayed on resumption carry only metadata. Audio is never written to disk or uploaded, and transcripts are not stored in the database.

### Manual voice self-test

`sm voice selftest` sends `POST /voice/selftest` to the local service with the request body `{"volume":0.15}`. The service must have no session or action in progress, have the configured capture source and recognizer ready, and be connected to an initialized main board speaker. First run `sm voice build --provider voicestudio` to cache the two self-test phrases. For each phrase, a separate capture window first completes the ambient judgment, then the main board actually plays the phrase. The self-test is not linked to a reminder, writes no feedback and produces no `voice_window` SSE. When the preconditions are not met, it returns HTTP 409.

The response contains `passed` and `clips`. Each clip reports `expected`, `intent`, `passed`, `reason`, `word_count`, `speech_ms`, `after_playback_ms`, `peak_pcm16`, `rms_dbfs`, `snr_db` and `error`. Timing runs from the main board's playback completion receipt to the result. The signal-to-noise ratio estimates the noise floor from the ambient check phase and is `null` when it cannot be estimated. Neither the response nor the terminal output contains transcripts, and self-test audio is processed only in memory.

### Free voice conversation

`POST /voice/turn/start` starts push-to-talk and returns `{"voice_turn_id":"…"}`; calling it again interrupts the current conversation. The microphone opens only after the main board clip currently playing has received its completion receipt. On release, send the same `voice_turn_id` to `POST /voice/turn/stop`, or omit the request body to stop the current push-to-talk. Push-to-talk lasts at most 20 seconds. After the reply finishes, follow-up can happen automatically: each window lasts at most 6 seconds and uses the ambient judgment and 700 ms silence detection. The first turn and follow-ups total at most four turns. In local mode, an empty transcript ends the current turn.

`/health.voice.dialogue` returns `backend`, `model`, `available`, `reason`, `provider` and `cloud_audio`. `backend` can be `none` (default), `ollama` or `openai_realtime`. `provider` is determined by who generates the answer: `local` for local, `openai` for the optional OpenAI realtime configuration.

| `provider` | `cloud_audio` | Data transfer |
| --- | --- | --- |
| `openai` | `true` (`voice_realtime_input = "audio"`, default) | The optional OpenAI configuration sends the question audio |
| `openai` | `false` (`voice_realtime_input = "text"`) | The optional OpenAI configuration sends the local transcript |
| `local` | `false` | Processed locally |

Starting or stopping voice fails with HTTP 409 and an error body of `{"detail":{"code":"no_active_turn"}}`, where `code` takes the values below.

| Endpoint | `code` | Condition |
| --- | --- | --- |
| `POST /voice/turn/start` | `voice_dialogue_disabled` | `voice_llm = "none"`; voice conversation is off |
| `POST /voice/turn/start` | `voice_input_unavailable` | Capture or recognition is not ready or unavailable |
| `POST /voice/turn/start` | `voicestudio_unavailable` | The synthesis service is not ready or unavailable |
| `POST /voice/turn/start` | `microphone_permission_denied` | Microphone permission is denied or restricted |
| `POST /voice/turn/start` | `selftest_active` | The voice self-test is running |
| `POST /voice/turn/start` | `chat_busy` | A text chat is in progress |
| `POST /voice/turn/start` | `openai_key_missing` | The service process did not receive `OPENAI_API_KEY` |
| `POST /voice/turn/start` | `openai_model_price_unknown` | The current model cannot be used for voice submission |
| `POST /voice/turn/start` | `cloud_cap_reached` | The daily cloud quota has been reached |
| `POST /voice/turn/stop` | `no_active_turn` | No push-to-talk turn is waiting for release, or the given ID is no longer valid |

Voice conversation occupies the chat entry during capture, generation, playback and automatic follow-up. During that time `POST /chat` returns HTTP 409 and `{"detail":{"code":"voice_busy"}}`. A text chat can still be cancelled through `POST /chat/turns/{turn_id}/cancel`, and a voice conversation can still be interrupted by a new push-to-talk request.

`GET /voice/turn` and `/health.voice.dialogue.active` both return the same snapshot of the current turn. When idle, they return JSON `null`. When the panel opens or SSE reconnects, `GET /voice/turn` can restore the interface.

```json
{
  "voice_turn_id": "54a7",
  "chain_id": "043f",
  "round": 2,
  "trigger": "followup",
  "phase": "listening",
  "phase_ts_ms": 1796163719507,
  "followup_deadline_ms": 1796163725507
}
```

`phase` and `phase_ts_ms` take `data.phase` and the outer `ts_ms` of the most recent `voice_turn` event for the current `voice_turn_id`. While automatic follow-up is in `listening`, `followup_deadline_ms` is the Unix milliseconds by which the window closes at the latest; in other phases it is `null`. On an interruption, the previous turn's end event can still arrive, and the panel matches it by turn ID.

The `data` of the `voice_turn` SSE includes `voice_turn_id`, `chain_id`, `round`, `trigger` (`ptt` for manual capture, `followup` for automatic follow-up) and `chat_turn_id`. The `phase` values go through `started`, `listening`, `captured` and `transcribed`; during generation, `filler_started`, `first_sentence`, `synthesized` for each sentence and `playback_started` are also sent. An overlong sentence additionally sends `truncated`. Each turn synthesizes at most two sentences. A sentence over 20 words is first shortened at the last usable comma or clause boundary within 20 words. When there is no usable boundary, or the synthesized audio exceeds 9 seconds, that sentence and everything after it are dropped, keeping the sentences that already qualified. When even the first sentence cannot be played, the cached failure prompt plays. Dynamic synthesis uses `voice_dialogue_steps`, default 8; pre-synthesis uses `voice_steps`, default 16. The turn ends with `ended`, `cancelled` or `error`, carrying `reason` and `timings`. Phases can be omitted for empty input, fixed commands or failures, and filler and generation events can interleave.

`timings` comes with every `voice_turn` event and gives the times known up to that phase. The common field `started_ms` is the Unix milliseconds when the turn started: for push-to-talk, when the service received the press request; for automatic follow-up, when the capture window opened. Later fields include `capture_ended_ms`, `recognition_elapsed_ms`, `filler_started_ms`, `first_sentence_ms`, `synthesized_ms` (an array of times, one per sentence), `playback_started_ms` and `finished_ms`. Apart from the recognition time, which is a duration, these times are Unix milliseconds. Main board playback start counts from sending the audio request, and playback completion from the main board receipt. Voice transcripts and replies that were played go into `/chat/history` with message `source` `voice`; audio stays only in processing memory.

The `data.text` of `transcribed` is the full transcript of the turn's input. Each answer segment sends one `playback_started`, whose `data.text` is the reply text added in that segment. In local mode each segment is one sentence. The optional OpenAI mode estimates segment boundaries from the audio duration already received when reply transcript deltas arrive; when an intermediate alignment point is missing, it takes the nearest word boundary by duration ratio. The last segment carries all remaining text, or `""` when there are no deltas. In this mode, segment `text` keeps the boundary whitespace needed for concatenation. `timings.playback_started_ms` is when the first segment started. Filler uses `filler_started`.

In `GET /chat/history`, the `data` of voice end events (`chat_end`, `chat_cancel`, `chat_error`) carries `voice_turn_id`, `trigger`, `timings` (including `started_ms`) and `reason`. A turn with no transcript creates no chat message.

In `audio` mode, when a reply arrives but the cloud transcript is empty, the service can transcribe the same capture locally with Parakeet. On success it sends `transcribed` with `transcript_source` `local_fallback`, and stores the transcript and reply in the chat history. The fallback transcription runs in parallel with playback.

The optional OpenAI mode pre-connects a realtime session. It submits only when the key is released or the follow-up ends, and does not upload when the follow-up is silent or judged as ambient sound. The default `audio` mode submits PCM and enables cloud transcription. With `text`, local VAD and Parakeet produce text that is submitted as `input_text`; empty text is not submitted. Both inputs have this optional realtime interface generate the spoken reply. If the connection is not yet up at submission, `connecting` is sent first and the service waits at most 5 seconds; a timeout ends with `openai_connect_timeout` and tries to play the cached failure prompt. Up to four turns in the same chain share a cloud session. When the chain ends or is interrupted, the current session closes and the next is pre-connected; the new session carries as background only up to six recent text and voice messages, totaling at most 800 characters. The model fetches the profile and study records by calling local functions as needed, and transcription of reminder responses always stays local. [OpenAI Realtime text events](https://developers.openai.com/api/docs/guides/realtime-conversations)

The optional OpenAI mode publishes `submitted`, `first_audio`, `response_audio_done` and `tool_called` (with the tool name `tool`). The corresponding Unix millisecond fields in `timings` are `connecting_ms`, `submitted_ms`, `first_audio_ms`, `response_audio_done_ms` and `transcribed_ms`. `transcribed` can arrive after the first audio packet. The cached filler plays only if there is still no reply audio 1.2 seconds after submission. The reply is sent in order as audio clips of at most 9 seconds; beyond 18 seconds, `truncated` is sent and cloud generation is cancelled. The cloud terminal event carries `usage` (a `responses` list and a `transcription` object or `null`) and `estimated_usd`. [OpenAI Realtime events](https://developers.openai.com/api/reference/resources/realtime/server-events)

In the optional OpenAI mode, the `start_study` tool accepts `goal_minutes` and a boolean `confirmed`. 5 to 180 minutes (inclusive) starts directly. Out of range, it first returns `{"needs_confirmation":true,"goal_minutes":2}` (taking a heard 2 minutes as an example) and creates no session this time. The model repeats the duration it heard and asks the user to confirm or correct it; only after the user explicitly confirms can it call again with `confirmed:true`. When the duration is omitted or `null`, the service default is used.

`get_state` provides both the session's elapsed time and the continuous study time, in minutes and as text. When answering about durations, the model uses the text with units, for example `0 min 12 sec`.

## Continuous voice conversation

`POST /voice/conversation/start` and `POST /voice/conversation/stop` need no request body. Start and stop each play a chime once. Once a start request is accepted, it returns an object of the same shape as `/health.voice.conversation`, with `active` `true` and `state` `started`. When idle, `active` is `false`, and `conversation_id`, `state` and `started_ms` are all `null`. A successful stop returns the ended conversation record.

Both engines require `voice_input` to be `board` or `mac`, and use the same switches, events and history structure. Failures return HTTP 409 with the response `{"detail":{"code":"…"}}`.

| Condition | `code` |
| --- | --- |
| A continuous conversation already exists, or a push-to-talk or wake word switch is requested during the conversation | `conversation_active` |
| No conversation to stop | `no_active_conversation` |
| The microphone is unavailable or local recognition is not ready | `voice_input_unavailable` |
| The system denies microphone access | `microphone_permission_denied` |
| A push-to-talk or wake turn occupies the voice pipeline | `voice_busy` |
| The self-test or a reminder is using the voice pipeline | `selftest_active` or `voice_window_active` |
| Local Ollama or the selected synthesis back end is unavailable | `ollama_unavailable`, `voicestudio_unavailable` or `kokoro_unavailable` |
| The configured Ollama model does not declare tool capability, or is served by a remote Ollama | `ollama_tools_unsupported` or `ollama_local_model_required` |
| The optional OpenAI engine lacks `OPENAI_API_KEY` | `openai_key_missing` |
| The optional realtime engine rejects the request | `openai_model_price_unknown` or `cloud_cap_reached` |

The default is `voice_conversation_engine = "local"`: Silero segments, Parakeet recognizes, local Ollama generates, and VoiceStudio synthesizes and plays sentence by sentence. `voice_conversation_history_max_chars` defaults to `8000` and keeps consecutive complete turns starting from the most recent, by the total characters of user and assistant text. The optional `openai_realtime` engine sends audio within one session, maps `voice_vad_threshold` and `voice_vad_min_silence_ms` to server-side VAD, and the server provides the pre-roll buffer. Both engines use five tools and the study duration confirmation rule. The board microphone uses `voice_board_agc` audio processing.

Continuous conversation and push-to-talk share intent and slot recognition. High-confidence intents are classified by local sentence embeddings; at low confidence, local Ollama makes a JSON judgment. Execution results and live data fill local templates. Study commands support subject, duration, pause and resume. Queries support today's effective minutes, session count and longest continuous stretch, and yesterday's session summary. A target outside 5 to 180 minutes needs confirmation in the next turn. `mode_focus` and `mode_buddy` go through the same mode switch method with `source: "voice"`; an actual change sends `interaction_mode_changed` and uses the same screen and chime as a tap switch. Replies to voice requests use voice templates, and the Buddy tap confirmation phrase is not played again. The free chat tools of the continuous conversation model read records, and study state operations are executed by the service. Set `voice_provider = "kokoro"` to use the local `af_heart` voice, or adjust local generation and synthesis with `voice_conversation_voicestudio_steps` and `voice_conversation_first_sentence_words`.

Local continuous conversation uses `voice_conversation_preroll_ms` (600), `voice_conversation_vad_silence_ms` (700) and `voice_conversation_tail_ms` (200). The recognizer receives the audio before the trigger and the tail after the endpoint. Durations are in milliseconds. Capture arrives in frames, and the last frame is trimmed to the set tail length. `first_audio_ms` works back from the VAD endpoint to when the user finished speaking, so it includes the time spent judging silence and waiting for the tail. Push-to-talk, reminder capture and cloud VAD each use their own settings.

`voice.conversation` in `GET /health` and the start response contain `engine`, `idle_s` and `max_s`: the engine and the actual limits in seconds. While active, they show the values bound when that conversation started; when idle, they show the configured values. The stop response returns these three values for the ended conversation.

Each turn captures, processes and plays in order, then waits `voice_conversation_echo_guard_ms` (default `400`) after playback ends. Microphone frames are dropped during speaker playback and the guard period. The conversation exits automatically after `voice_conversation_idle_s` (default `60`) of continuous silence, on reaching `voice_conversation_max_s` (default `600`), or on an engine or device error. End reasons include `idle`, `max_duration` and `error`. A manual stop uses `user_stop`. No reminder response window opens during the conversation. A suggestion that real-time decisions would have sent is recorded as `deferred` with `reason` `conversation_active`. After the conversation ends, later decisions are re-evaluated on the current state. Audio is processed only in memory.

### History

`GET /voice/conversations?limit=200` returns `{as_of_seq, conversations}`, newest first by start time. `limit` uses the event paging range. Each record contains `conversation_id`, `engine`, `idle_s`, `max_s`, `started_ms`, `ended_ms`, `end_reason` and `turn_count`. The engine and limits are fixed at the start. `engine` is `local` or `openai_realtime`. When the limits cannot be determined, the corresponding fields are `null`. For an active record, `ended_ms` and `end_reason` are `null`.

`GET /voice/conversations/{conversation_id}` returns the same record fields plus `as_of_seq` and the ordered `turns`. Each turn has `turn_id` (the chat record ID), `turn` (the in-conversation number starting at `1`), `user_message`, `reply`, `started_ms`, `ended_ms`, `status` and `timings`. An unknown ID returns 404. Turn status is `running`, `completed`, `cancelled` or `error`. When the conversation ends, unfinished turns with recognized text are kept: marked `error` when it ended with `error`, and `cancelled` for other reasons. Chat records use `source = "voice"` and are linked to the corresponding study session.

The `reply` of a record in progress updates with speaker confirmations, so the sentences already played can be read after a refresh. For replies whose audio the cloud generates directly, the complete audio receipt is authoritative. Caption deltas sent before local or cloud playback update separately from this field.

### Live events

Continuous voice events use the `epoch`, `seq`, `ts_ms` and reconnection mechanism of `/events/stream`. When reading the current state, use `/health.epoch` and `/health.seq` to join the event stream. Within the same epoch, when merging a history snapshot, apply only later events whose `seq` is greater than the snapshot's `as_of_seq`.

| Event | `data` |
| --- | --- |
| `voice_conversation` | `conversation_id`, `started_ms` and `phase`. Phases are `started`, `listening`, `user_speaking`, `thinking`, `speaking` and `ended`. `started` also carries `engine`, `idle_s`, `max_s` and `trigger` (`tap`, `panel` or `voice`). Fields missing in historical events are `null`. `ended` also carries `ended_ms` and `end_reason`. |
| `voice_transcript` | `conversation_id`, `turn`, `role`, `phase`, `text`. `role` is `user` or `assistant`. The `text` of `user.partial` and both kinds of `final` is the accumulated text of the turn; the `text` of `assistant.delta` is appended directly. |
| `voice_turn` | Sent at the end of each turn. `trigger` is `conversation`, `chain_id` and `conversation_id` are both the conversation ID, and `round` is the in-conversation number. The other fields are `voice_turn_id`, `chat_turn_id`, `phase` (`ended`, `cancelled`, `error`), `reason` and `timings`. |
| `chat_start`, `chat_end` | For continuous voice turns, `data` carries `conversation_id` and the in-conversation number `turn`, and the event's outer `turn_id` is the chat turn ID. |

Each conversation sends at most 10 `voice_transcript` events per second. Short cloud deltas can be merged. The local engine sends only `user.final` and pushes `assistant.delta` sentence by sentence. Cloud transcripts arrive asynchronously, so user and assistant events can interleave; update by the same `turn` and `role`. Queued captions are sent before a turn completes, the next turn starts or the conversation ends.

`voice_turn.data.timings` is the same as `timings` in the turn history. `first_audio_ms` is the estimated time from the end of the user's speech to the first speaker request, including the VAD silence judgment. `recognition_elapsed_ms`, `first_sentence_elapsed_ms` and `first_synthesis_elapsed_ms` record the time to recognize, generate the first sentence and synthesize the first sentence. Cloud recognition time is measured from the VAD endpoint confirmation to transcript completion, and cloud first-sentence synthesis time is `null`. `started_ms`, `captured_ms`, `playback_started_ms` and `finished_ms` are Unix milliseconds. Durations that were not measured are `null`. The echo guard time starts only after the main board confirms audio playback has finished.

### Reminders and air recovery

The window-opening reminder uses the CO2 reading at decision time, rounded to 10 ppm for the spoken prompt and the OLED. A short break uses the regular prompt, and a confirmation is spoken after a snooze. The screen has at most two lines of at most 16 printable ASCII characters each.

After a window-opening reminder is accepted, within the next 15 minutes, when a new reading falls below 800 ppm or drops at least 300 ppm from the original decision, one "air recovered" action is sent. The OLED shows `CO2 <value> ppm` and `Fresh air`. With voice on, it says "Air's fresh again. Ready to get back to it?". `action_result.data.decision_id` and `/dashboard/actions?decision_id=…` use the original window-opening decision ID. Air recovery opens no new response window and is deferred during a conversation.
