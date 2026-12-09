English · [简体中文](README.zh-CN.md)

# StudyMate camera board

On power-up, the Seeed XIAO ESP32-S3 Sense joins Wi‑Fi and publishes `studymate-camera.local` and `studymate-xiao.local`. It reconnects when Wi‑Fi drops. The local service pulls the stream over HTTP. The board keeps only the frames and audio chunks needed for sending, in RAM.

## Build and flash

Run from the repository root. Without the Arduino CLI, first run `brew install arduino-cli`. The script pins Arduino-ESP32 3.3.13, including ESP_I2S, ESPmDNS, Preferences and WiFi at the same version, and the esp32-camera and ESP-IDF HTTP server shipped with the board package. The board is XIAO ESP32-S3, with OPI PSRAM and hardware USB CDC enabled.

```sh
firmware/camera/arduino.sh build
```

Compiling can use the example configuration in the repository. Before flashing, create the local configuration with `install -m 600 firmware/camera/camera_secrets.example.h firmware/camera/camera_secrets.h` and fill in the Wi‑Fi name, password and action token. Reuse the main board action token already in `data/local/devices.toml`. The token can also be configured with the USB commands below. Build output and the board toolchain are in `data/local/camera-arduino/`, which Git ignores; the flash images also contain the credentials of that build.

After backing up the existing firmware, set `CAMERA_USB` to the camera board's serial device and run:

```sh
firmware/camera/arduino.sh upload "$CAMERA_USB"
```

## HTTP and USB

| Request | Behavior |
| --- | --- |
| `GET /status`, 8080 | Returns device, video, microphone and thermal protection status. `chip_temp_c` is the chip's internal temperature, and `stream_seconds` is how long the current video connection has lasted, 0 when idle. `last_stream_end` is why the last video connection ended, and `reset_reason` is the reset reason of this boot. Both device states are `null` before the first capture attempt. Frame counts and audio byte counts accumulate within this boot. |
| `GET /stream`, 8080 | MJPEG stream of native JPEG, 320×240 by default, capped at 10 frames per second. Single viewer; when busy, returns HTTP 503 and `stream_busy`. After the connection ends, the camera clock stops, and the OV3660 and OV5640 also enter software standby. During audio-only capture, the camera stays stopped. |
| `GET /audio`, port from `/status` (default 8081) | HTTP chunked transfer of 16 kHz, 16-bit, mono, little-endian signed PCM. Response headers are `X-Audio-Format: pcm_s16le`, `X-Audio-Sample-Rate: 16000`, `X-Audio-Channels: 1`. A missing or invalid `X-StudyMate-Token` returns HTTP 401. Single listener; when busy, returns HTTP 503 and `busy`. The microphone is released after the connection ends. |

The camera driver initializes on the first stream. Later connections reuse the driver's DMA channel. When idle, the board stops capture, cuts the sensor clock and discards queued frames, so the next viewer does not receive frames from the previous connection.

Change `cameraFrameSize` and `videoMaxFps` in [camera_settings.h](camera_settings.h) to adjust the video resolution and frame rate cap. Change `microphoneGain` to adjust the fixed digital gain, 1.0× by default; samples beyond the 16-bit range are clipped. The PDM microphone uses GPIO42 for the clock and GPIO41 for data. [Seeed camera example](https://wiki.seeedstudio.com/xiao_esp32s3_camera_usage/) · [Seeed microphone example](https://wiki.seeedstudio.com/xiao_esp32s3_sense_mic/) · [Arduino I2S API](https://docs.espressif.com/projects/arduino-esp32/en/latest/api/i2s.html)

Protection constants live in the same header as the camera configuration. Each video connection lasts at most `videoMaxSeconds` (default 300 seconds). At the limit the response ends and `last_stream_end` is `max_duration`. When the chip reaches `videoStopTempC` (default 75°C), the board ends video on its own and records `over_temp`. After either protection triggers, the board cools down for at least `videoCooldownSeconds` (default 30 seconds); after overheating, it must also drop below `videoResumeTempC` (default 65°C). During cooldown it returns HTTP 503 with `error: cooling`, `remaining_seconds`, `thermal_hold` and `Retry-After`. If the temperature has not dropped below the resume threshold when the fixed cooldown ends, `remaining_seconds` is 0 and `thermal_hold` is `true`. Rebuild and reflash after changing these constants.

The firmware uses the ESP-IDF temperature interface in the Arduino board package, which covers the protection thresholds. On the ESP32-S3, the −10 to 80°C range has a nominal error below 1°C. When the temperature cannot be read, `chip_temp_c` is `null` and video pauses. The main loop and the audio and video tasks are monitored by the board package's task watchdog. The internal reading is used for chip temperature protection. [Espressif temperature sensor notes](https://docs.espressif.com/projects/esp-idf/en/v5.2.5/esp32s3/api-reference/peripherals/temp_sensor.html)

After power-up and networking, `uv run sm devices find` queries the camera board's current address and ports and syncs the action token. The token is written to the board's NVS over USB, persists across restarts and takes precedence over the build-time default. USB CDC runs at 115200 baud. `STUDYMATE_INFO` queries both HTTP ports and the current address. `STUDYMATE_TOKEN <hex>` writes a hex-encoded token and returns a confirmation. Both end with a newline, and the running Arduino camera board needs no restart.

## Flash backup and restore

Put the camera board into ROM download mode. If the software console cannot switch it, disconnect the camera board's USB, hold BOOT, reconnect USB and release BOOT. After it re-enumerates, set `CAMERA_USB` to the USB Serial/JTAG port. Read the whole flash with the esptool installed by the build script, and stay in download mode for verification. The backup includes the board's local configuration. [Seeed download mode notes](https://wiki.seeedstudio.com/noport_upload_fails/)

```sh
ESPTOOL=data/local/camera-arduino/toolchain/packages/esp32/tools/esptool_py/5.3.1/esptool
CAMERA_BACKUP=data/local/hardware-backups/camera-flash.bin
umask 077
mkdir -p data/local/hardware-backups
"$ESPTOOL" --chip esp32s3 --port "$CAMERA_USB" --baud 115200 --before no-reset --after no-reset read-flash 0 ALL "$CAMERA_BACKUP"
wc -c < "$CAMERA_BACKUP"
shasum -a 256 "$CAMERA_BACKUP" > "$CAMERA_BACKUP.sha256"
"$ESPTOOL" --chip esp32s3 --port "$CAMERA_USB" --baud 115200 --before no-reset --after no-reset verify-flash 0 "$CAMERA_BACKUP"
```

If a large USB read is interrupted, read the whole range in segments with esptool, then run `verify-flash` on the concatenated full backup.

While the board stays in ROM download mode, esptool can flash the four images produced by the Arduino CLI:

```sh
BUILD=data/local/camera-arduino/build
"$ESPTOOL" --chip esp32s3 --port "$CAMERA_USB" --baud 115200 --before no-reset --after hard-reset write-flash \
  --flash-mode keep --flash-freq keep --flash-size keep \
  0x0 "$BUILD/camera.ino.bootloader.bin" 0x8000 "$BUILD/camera.ino.partitions.bin" \
  0xe000 "$BUILD/boot_app0.bin" 0x10000 "$BUILD/camera.ino.bin"
```

To restore, put the camera board into ROM download mode and set `CAMERA_USB`. Verify the backup, then write it back from address 0.

```sh
shasum -a 256 -c "$CAMERA_BACKUP.sha256"
"$ESPTOOL" --chip esp32s3 --port "$CAMERA_USB" --baud 115200 --before no-reset --after hard-reset write-flash --flash-mode keep --flash-freq keep --flash-size keep 0 "$CAMERA_BACKUP"
```
