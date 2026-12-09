English · [简体中文](perception.zh-CN.md)

# Camera, enrollment and state perception

Perception runs on the laptop. It reads camera frames and keyboard/mouse idle time and outputs stable study state snapshots. This document covers model download, self-enrollment, calibration, video sources and evaluation. The design rationale is in [Architecture](architecture.md#local-perception-and-self-enrollment).

## Service management and enrollment

The local service manages the perception subprocess, with `camera:0` as the default source. In the dev panel's video and perception section (「视频和感知」), make sure only you are in the frame, then click Enroll me (「登记本人」). After perception or the service restarts, it automatically loads the local enrollment for the same model version. A successful re-enrollment overwrites the previous embedding. While the service runs, `uv run --locked sm perception clear` clears the enrollment. Without calibration, coarse recognition is available. To turn off managed perception and personal state input, add `--no-perception` to the service start command. [Quick start](../README.md#quick-start)

The standalone examples below use perception port 8766. The service and panel use 8710.

## Video sources and switching

`--source camera:1` is equivalent to `--camera 1`. On macOS, listing cameras does not open the devices, and the list shows both the name and the OpenCV index. The name order is only a guide; go by the actual frame.

In managed mode, `perception_source` in the service configuration selects the starting source, for example `perception_source = "camera:1"`. `perception_port` changes the port shared by preview and control. When managed, the service sets the snapshot path and two loopback addresses, and explicitly conflicting values in the configuration cause a startup error.

Use `--source file:./session.mp4` to play an existing video, or `--source http:https://stream.example/live` to read an HTTP(S) stream. To switch between several sources from the panel, list them in a TOML file passed with `--sources-config`, then pick the starting source by ID, for example `--source clip`. Relative file paths are resolved against the directory of the TOML file.

```toml
loop_file = true

[[sources]]
id = "clip"
kind = "file"
value = "session.mp4"
label = "Replay"

[[sources]]
id = "stream"
kind = "http"
value = "https://stream.example/live"
label = "Network stream"
```

File sources loop at their original frame rate, or 30 FPS when the frame rate is unknown. Set `loop_file` to `false` to stop at the end of the clip; sources can still be switched. Replay frames show `REPLAY`. Decisions and session records that use replay carry the `contains_replay_data` flag, and replay cannot serve as profile evidence.

When running perception standalone, add `--preview-port 8766` to the perception command and set `perception_control_port = 8766` in the service configuration. To see the preview in the panel, also set `video_preview_url = "http://127.0.0.1:8766/preview.mjpg"`. When only control is needed, perception can use `--no-window --control-port 8766`. The panel switches by source ID. In the list, HTTP(S) addresses show only the host, optional port and path. Check the calibration after moving the camera.

Once the camera board is connected, `device-camera` can be selected in the panel. The XIAO preview in video and perception and a perception process using that source share the service's single connection to the board and each receive the same JPEG frames. [Shared relay interface](dashboard-service-contract.md#xiao-video-preview)

## Downloading and installing perception models

Install the extra dependencies and download the models from the repository root. The download script verifies each file's byte count and SHA-256 and moves a file into `perception/models/` only after it passes.

```sh
uv sync --locked --extra perception
uv run --locked --extra perception python -m perception.download_models
```

| Model file | Bytes | Official source |
| --- | ---: | --- |
| `pose_landmarker_lite.task` | 5,777,746 | [MediaPipe Pose Landmarker Lite](https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task) |
| `face_landmarker.task` | 3,758,596 | [MediaPipe Face Landmarker](https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task) |
| `face_detection_yunet_2023mar.onnx` | 232,589 | [OpenCV Zoo YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) |
| `face_recognition_sface_2021dec.onnx` | 38,696,353 | [OpenCV Zoo SFace](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface) |

The first time the camera opens on macOS, grant camera permission to the terminal app that starts perception. If permission was denied, turn it on under System Settings → Privacy & Security → Camera and restart that app. The commands below use camera index `0`. To use another camera, pass the same index to calibration and the main program, and keep the camera in the same position. On a Mac, the computer signal comes from the system idle time `HIDIdleTime` and is marked invalid when it cannot be read. [Apple's camera permission guide](https://support.apple.com/en-gb/guide/mac-help/mchlf6d108da/26/mac/26)

## Enrollment and calibration

```sh
uv run --locked --extra perception python -m perception.target_calibration --camera 0
```

1. In the enrollment window, keep only your own face in the frame, with the shortest side of the face box at least 80 pixels. Each press of `E` captures one reference. After at least three, press Space to continue. `R` clears the enrollment and `Q` cancels.
2. After pressing Space, each stage gives 8 seconds to get ready, then samples for 10 seconds. Complete, in order: reading the screen only, using the keyboard and mouse, reading or writing on paper, pausing while seated, and leaving the seat.
3. Each of the four seated stages needs a valid pose ratio of at least 60% and a valid computer signal ratio of at least 80%. The away stage must not contain a verified or continuously tracked you. Passing produces `perception/target_calibration_profile.json`, which the main program reads.

Without a calibration file, preview, source switching and enrollment still work. For a live source without calibration, the default is a coarse split into screen study, pause and away based on whether you are in the frame and keyboard/mouse activity. In the service configuration, `perception_uncalibrated_idle_seconds` adjusts the keyboard/mouse threshold (default 20 seconds), and setting `perception_uncalibrated_fallback` to `false` keeps the state `unknown` without calibration. A standalone perception process can use `--uncalibrated-idle-seconds` and `--no-uncalibrated-fallback`. For file replay, the keyboard/mouse signal is invalid, and the state stays `unknown` without calibration.

Enrollment, calibration and per-stage quality checks can also run automatically from video. Prepare a JSON manifest giving the start and end seconds within the video for enrollment and the five stages, as intervals `[start_s, end_s)`. `--source` sets the default video; when a segment uses another video, add `source` to that segment.

```json
{
  "enroll": {"start_s": 0, "end_s": 3},
  "screen_reading": {"start_s": 3, "end_s": 13},
  "screen_typing": {"start_s": 13, "end_s": 23},
  "paper_study": {"start_s": 23, "end_s": 33},
  "pause": {"start_s": 33, "end_s": 43},
  "away": {"start_s": 0, "end_s": 10, "source": "file:empty-seat.mp4"}
}
```

Save the manifest above as `data/local/calibration-manifest.json`. Relative video paths in the manifest are resolved against the manifest's directory; a relative `--source` on the command line is resolved against the current directory. You can also pass a source configuration with `--sources-config` and reference its file source IDs. When every segment has a source, `--source` on the command line can be omitted.

```sh
uv run --locked --extra perception python -m perception.target_calibration \
  --source file:data/local/calibration.mp4 --manifest data/local/calibration-manifest.json
```

Manifest mode automatically collects at least three qualifying single-face samples, with no window, key presses or countdown. Pose features and quality checks are the same as in interactive calibration. In manifest mode, the `screen_typing` stage marks recent keyboard/mouse activity, and `computer_signal_origin` in the calibration file is `manifest`. The output keeps `source_id` and `source_kind`. With several videos, the enrollment segment's source is the reference for runtime comparison against the calibration source. A failure names the stage and the reason, exits with a non-zero status and keeps the existing calibration file. The program saves no frames. To verify the output, use the headless mode below: add the video source as `perception.main --source file:PATH` and use the control interface to enroll and evaluate in that running process.

## Startup and file input

```sh
mkdir -p data/local
uv run --locked --extra perception python -m perception.main --camera 0 \
  --state-path data/local/perception.json
```

After each start, press `E` in the window to enroll yourself; the enrollment only lasts for the current process. `R` clears the enrollment, `1` to `6` start an evaluation, `0` stops it and `Q` quits. The snapshot path comes from `--state-path` first, then the environment variable `STUDYMATE_PERCEPTION_STATE_PATH`, and defaults to `perception/state.json`. Create the parent directory of a custom path first.

To connect to the service, set the following fields in the local service configuration and start as in [Quick start](../README.md#quick-start). Relative paths are resolved against each process's working directory.

```toml
perception_managed = false
personal_source = "file"
perception_file = "data/local/perception.json"
```

## Local video preview and headless operation

Add `--preview-port 8766` to open the MJPEG stream `http://127.0.0.1:8766/preview.mjpg` for the dev panel. It shows the same frame as the OpenCV window. Frames are encoded and sent only in memory, and the stream is off by default. With `--no-window`, window keys are unavailable; press Ctrl+C to quit. Headless mode requires either `--preview-port` or the control-only `--control-port`. Control requests are accepted only from direct local connections or same-origin browser calls; the dev panel can forward them through the service's same-origin proxy.

```sh
uv run --locked --extra perception python -m perception.main --no-window --preview-port 8766 \
  --state-path data/local/perception.json
```

While perception runs, send control requests from another terminal.

```sh
curl -fsS -X POST http://127.0.0.1:8766/control/enroll
curl -fsS -X POST http://127.0.0.1:8766/control/reset
curl -fsS -X POST http://127.0.0.1:8766/control/evaluation/1
curl -fsS -X POST http://127.0.0.1:8766/control/evaluation/stop
```

Evaluation numbers `1` to `6` correspond to reading the screen only, keyboard/mouse use, paper study, pause, away and occlusion. HTTP `202` means the command is queued. Starting an evaluation still requires self-enrollment first.

## Labeled evaluation and expression thresholds

The perception process has built-in labeled evaluation. Each evaluation gives 8 seconds to get ready, then samples for 30 seconds; `--eval-prep` and `--eval-duration` adjust these. In the default `--eval-mode activity`, numbers `1` to `6` correspond to the six activity scenarios in the previous section. In `--eval-mode expression`, numbers `1` to `4` correspond to neutral, smile, frown and open mouth. Records are written to `perception/evaluation_logs/`, which Git ignores, and the summary command prints per-class results:

```sh
uv run --locked --extra perception python -m perception.evaluate
```

Expression classification uses three thresholds, for smile, open mouth and frown, which can be fitted to you. Set `TRAIN_LOG` and `VAL_LOG` to expression evaluation records from different runs in `perception/evaluation_logs/`, for training and validation respectively. Their trial IDs must not overlap:

```sh
uv run --locked --extra perception python -m perception.fit_expression \
  --train "$TRAIN_LOG" --validation "$VAL_LOG" \
  --output data/local/expression-profile.json
```

Fitting searches thresholds on the training records and compares the four-class mean accuracy against the default thresholds on the validation records. The threshold file is written only when the validation result is better, and the output gives both sets of results and a per-sample confusion. Load it with `--expression-profile data/local/expression-profile.json` when starting standalone perception. [Perception design in Architecture](architecture.md#local-perception-and-self-enrollment)
