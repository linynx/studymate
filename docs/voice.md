English · [简体中文](voice.zh-CN.md)

# Spoken prompts, microphones and conversation

The voice pipeline runs on the laptop by default. Silero VAD segments speech, Parakeet transcribes it, sentence embeddings match English commands, and Ollama handles low-confidence intents and free replies. This document covers configuration for spoken prompts, audio capture, conversation, intents and voices. The design rationale is in [Architecture](architecture.md#local-voice-pipeline).

## Fixed prompts and audio capture

Install FFmpeg. The example configuration uses local conversation and VoiceStudio. First copy the example configuration to `data/local/voice-service.toml`. Then save the voice you want in VoiceStudio and set `voice_name` in the local configuration to its name. Use the same configuration to build the fixed prompts and to start the service.

```sh
mkdir -p data/local
cp -n examples/mvp-service.toml data/local/voice-service.toml
```

After editing `voice_name`, run:

```sh
uv run --locked sm voice build --provider voicestudio --service-config data/local/voice-service.toml
```

The fixed voice cache lives in `data/local/voice/`, which Git ignores, with one directory per engine and voice. After changing the text or the voice, rerun the build; unchanged sentences reuse the cache. At runtime, the [voice interface](dashboard-service-contract.md#voices-and-preview) can select a voice saved in VoiceStudio or an installed Kokoro English voice. The selection is stored in the current service database and takes precedence over the default in the file at startup.

To use OpenAI, set `OPENAI_API_KEY` in the terminal environment for the build and the service, and build the fixed prompts with `sm voice build --provider openai`. This optional engine sends the fixed text to the configured realtime model to read aloud. The default is `voice_realtime_voice = "marin"`. Other presets are `cedar`, `alloy`, `ash`, `ballad`, `coral`, `echo`, `sage`, `shimmer` and `verse`. [Voices for the optional OpenAI Realtime configuration](https://developers.openai.com/api/docs/guides/realtime-conversations#voice-options)

`voice_enabled` is off by default and controls spoken prompts. `voice_volume` defaults to `0.6` and `chime_volume` to `0.2`, both in the range 0 to 1. A chime `volume` set in the action map takes precedence over the global value. Audio capture needs the optional dependency group `voice`. `voice_input` defaults to `"none"`; the options are `"board"` and `"mac"`. To use the camera board, first deploy the Arduino firmware and run `sm devices find` over USB to provision the same action token as the main board.

Reminder responses, automatic follow-up and the self-test share sherpa-onnx's Silero VAD. The model is downloaded once; the official file is 643,854 bytes. `voice_vad_model` can point to an existing local copy. [Official sherpa-onnx VAD example](https://github.com/k2-fsa/sherpa-onnx/blob/master/python-api-examples/vad-with-non-streaming-asr.py)

```sh
mkdir -p data/local/voice/models
curl --fail --location https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/silero_vad.onnx \
  --output data/local/voice/models/silero_vad.onnx
```

```sh
uv run --locked --extra model --extra perception --extra voice sm serve --mode live --service-config data/local/voice-service.toml
```

The example configuration turns on spoken prompts and camera board audio capture. In formal mode, the configured microphone stays connected, and the service keeps about the last 600 ms in memory for judging the environment before a listening window opens. When the board input is busy or offline, that capture fails. English responses after a reminder, local conversation and the reminder self-test need the `csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8` model in the local Hugging Face cache; the service does not download it automatically. With Mac capture, microphone permission belongs to the terminal or host app that starts `sm serve`, and can be checked under System Settings → Privacy & Security → Microphone. Responses after a reminder are always recognized locally, and audio is processed only in memory. [Voice events and health status](dashboard-service-contract.md#spoken-prompts-and-responses)

When the main board is online, the current microphone and recognizer are ready and no session is in progress, you can run the acoustic pipeline self-test by hand. First prepare the self-test phrases with `sm voice build --provider voicestudio`. **The self-test makes the main board speaker actually play two test phrases**, at a default volume of `0.15`.

```sh
uv run --locked sm voice selftest --service-config data/local/voice-service.toml --volume 0.15
```

The self-test only reports whether the intent was correct, the word count, the speech duration, the time after the playback receipt and volume metrics. It writes no feedback or transcripts.

Free voice conversation and fixed prompts are controlled by `voice_llm` and `voice_provider` respectively.

- **Optional OpenAI configuration**: `voice_llm = "openai_realtime"`, `voice_provider = "openai"`. `voice_realtime_input` defaults to `"audio"`, which sends the question audio to OpenAI. With `"text"`, local Parakeet transcribes the question and the text is sent. Both modes use the realtime API to generate `marin` speech, and up to six recent local conversation messages and tool results as needed are also sent. Audio is not written to disk. Transcripts and replies that were played are stored in the local conversation record.
- **Local setup**: `voice_llm = "ollama"`, `voice_provider = "voicestudio"`. Prepare Ollama as in Quick start, install VoiceStudio and save a voice, then run `sm voice build --provider voicestudio --service-config data/local/voice-service.toml`. The default model is `qwen3.5:9b` at the loopback address `http://127.0.0.1:11434`. Dynamic replies use `voice_name` and `voice_dialogue_steps` (default 8) from the local configuration; fixed sentences use `voice_steps` (default 16). The service starts the VoiceStudio back end in isolation and shuts it down on exit. [Quick start](../README.md#quick-start)

Hold to talk in the panel, or start recording from the terminal.

```sh
uv run --locked sm voice talk --service-config data/local/voice-service.toml
```

After the terminal command starts recording, press Enter to finish. You can also call `sm voice start` and `sm voice stop` separately. Conversation can be opened in both baseline and formal mode. [Voice conversation contract](dashboard-service-contract.md#free-voice-conversation)

### Ending a session

When you end study by voice, the reply reads out the effective study time and breaks from the statistics. Ending the session from the panel reads out the same recap in live mode when voice is enabled and the main board is available. After the last sentence plays successfully, the main board raises the arm, waves back and forth three times and resets. This works in both Focus and Buddy modes. The session record separately stores the model-generated post-session summary. [Session summary contract](dashboard-service-contract.md#session-summaries-and-profile-proposals)

## Configuration

| Setting | Example value |
| --- | --- |
| `voice_input` | `"board"` |
| `voice_llm` | `"ollama"` |
| `voice_realtime_input` | `"audio"` |
| `voice_wake` | `"none"` |
| `voice_conversation_engine` | `"local"` (can be switched to `"openai_realtime"`) |
| `voice_intent_model_dir` | `data/local/voice/models/all-MiniLM-L6-v2` |
| `voice_intent_threshold` | `0.72` (minimum similarity) |
| `voice_intent_margin` | `0.12` (minimum similarity gap to the second-best intent) |
| `voice_conversation_history_max_chars` | `8000` (cap on the text of recent complete turns the local engine sends) |
| `voice_conversation_voicestudio_steps` | Synthesis steps for local continuous voice. When omitted, `voice_dialogue_steps` is used |
| `voice_conversation_first_sentence_words` | Asks the model to limit the first sentence of local free replies to this many words. Omitted by default; when set, 1–15 |
| `voice_conversation_idle_s` | `60` (auto end without speech, seconds) |
| `voice_conversation_max_s` | `600` (cap per conversation, seconds) |
| `voice_conversation_echo_guard_ms` | `400` (capture guard after speaker playback, milliseconds) |
| `voice_conversation_preroll_ms` | `600` (audio kept before the speech trigger in local continuous conversation, milliseconds) |
| `voice_conversation_vad_silence_ms` | `700` (Silero endpoint silence in local continuous conversation, milliseconds) |
| `voice_conversation_tail_ms` | `200` (extra audio sent to the recognizer after the endpoint in local continuous conversation, milliseconds) |

Continuous voice conversation uses local Silero, Parakeet, `voice_llm_model` and VoiceStudio by default, with the configured `voice_name` and `voice_dialogue_steps`. `voice_provider = "kokoro"` switches to local Kokoro. The local Ollama model must support tool calling. The optional OpenAI Realtime configuration uses `voice_realtime_model` and `voice_realtime_voice`. Interface and states are in the [continuous voice conversation contract](dashboard-service-contract.md#continuous-voice-conversation).

The text back end follows `voice_llm_model` and `voice_llm_url` by default and can be configured separately. Turning voice off does not affect the text back end. [Text back-end configuration](development.md#text-back-ends)

The optional `voice_voicestudio_words_per_second` estimates a target duration for VoiceStudio from the English word count, clamped to 1 to 8 seconds. It applies to local dynamic replies and the offline prompt cache. When omitted, VoiceStudio decides the duration. After changing it, rerun `sm voice build --provider voicestudio` with the same service configuration.

### Main board voice effect

`voice_effect_preset` defaults to `"off"`. When enabled, speech is processed sentence by sentence on the laptop before it goes to the main board; chimes and self-test phrases stay unchanged. Processed audio is not written to the fixed prompt cache.

| Preset | Pitch up (semitones) | Formant frequency ratio |
| --- | ---: | ---: |
| `light` | 2 | 1.04 |
| `medium` | 4 | 1.08 |
| `strong` | 6 | 1.12 |

With a preset enabled, `voice_effect_pitch_semitones` and `voice_effect_formant_ratio` can override the table values. `voice_effect_speed` defaults to `1.0` and can be set up to `1.15`. The effect is installed with the `voice` dependency group. Segments without a measurable fundamental frequency keep the original audio. [Praat processing parameters](https://praat.org/manual/Sound__Change_gender___.html)

## English voice intent model

384-dimensional all-MiniLM-L6-v2 sentence embeddings compare against English examples on the CPU. The model is about 23 MB and the tokenizer about 0.47 MB. Low-confidence cases are decided by local Ollama at `voice_llm_url`. Examples and templates are installed with the Python package. The commands below install the Apple Silicon model. On Intel/AMD CPUs, replace the downloaded file with `model_quint8_avx2.onnx`. [Upstream model and ONNX versions](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/main/onnx)

```sh
uv sync --locked --extra voice
mkdir -p data/local/voice/models/all-MiniLM-L6-v2
curl -fL https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/main/onnx/model_qint8_arm64.onnx \
  -o data/local/voice/models/all-MiniLM-L6-v2/model.onnx
curl -fL https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/resolve/main/tokenizer.json \
  -o data/local/voice/models/all-MiniLM-L6-v2/tokenizer.json
uv run --locked --extra voice python scripts/evaluate_voice_intents.py
```

The English evaluation set `tests/data/voice-intent-holdout.json` has 120 sentences: 10 for each of ten command intents and 20 chit-chat sentences. The script first checks that no evaluation sentence duplicates a training example. It then reports overall accuracy, command accuracy, chit-chat false trigger rate, and the median and p95 latency of each of the two paths, direct classification and Ollama judgment.

## Installing Kokoro-82M

`voice_provider = "kokoro"` uses Kokoro v1.0's `af_heart`, an American English female voice. The `voice` extra provides `sherpa-onnx` and eSpeak phonemization. PCM generated sentence by sentence is converted in memory to the 16 kHz two-channel format the main board needs. Run the following commands to prepare the model and the fixed prompts. [Upstream voice list](https://huggingface.co/hexgrad/Kokoro-82M/blob/main/VOICES.md)

```sh
uv sync --locked --extra voice
mkdir -p data/local/voice/models
curl -fL https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/kokoro-multi-lang-v1_0.tar.bz2 \
  -o data/local/voice/models/kokoro-multi-lang-v1_0.tar.bz2
tar -xjf data/local/voice/models/kokoro-multi-lang-v1_0.tar.bz2 -C data/local/voice/models
uv run --locked --extra voice sm voice build --provider kokoro --service-config data/local/voice-service.toml
```

The archive is about 350 MB, and the extracted `model.onnx` is about 326 MB. At runtime the engine also reads `voices.bin`, `tokens.txt` and `lexicon-us-en.txt`. `voice_kokoro_model_dir` defaults to `data/local/voice/models/kokoro-multi-lang-v1_0` and can be set to the extracted directory. The archive can be removed after extraction. [sherpa-onnx model notes](https://k2-fsa.github.io/sherpa/onnx/tts/pretrained_models/kokoro.html)

## Recognition model cache on a new machine

Parakeet loads from the standard Hugging Face cache. Download the four model files with the Hugging Face CLI.

```sh
uvx --from huggingface-hub hf download csukuangfj/sherpa-onnx-nemo-parakeet-tdt-0.6b-v3-int8 \
  --include encoder.int8.onnx --include decoder.int8.onnx --include joiner.int8.onnx --include tokens.txt
```

Silero defaults to a threshold of 0.25, a minimum speech length of 32 ms and a minimum silence of 480 ms. The model lives in the local cache directory and can be overridden with `voice_vad_model`. Detection and status fields are in the [voice interface contract](dashboard-service-contract.md#spoken-prompts-and-responses).
