# StudyMate

StudyMate 是 Columbia EECS 4764 的桌面学习助理。本机感知和决策服务结合学习状态、会话记录与环境读数，在适当的停顿提供短休、通风或收尾建议。

```mermaid
flowchart LR
  Webcam["本机摄像头与键鼠活动"] --> Perception["本机感知"]
  Camera["XIAO ESP32-S3 Sense"] -->|MJPEG| Relay["本机共享视频转发"]
  Relay --> Perception
  Relay --> Panel["开发面板"]
  Camera -->|麦克风 PCM| Service["本机服务"]
  Perception -->|状态快照| Service
  Main["Feather ESP32 V2"] -->|环境读数、加速度、拍打| Service
  Service -->|OLED、舵机、提示音、语音| Main
  Service <-->|API 与实时事件| Panel
  Service <-->|会话、反馈、画像与适配器| DB["本机 SQLite"]
```

## 功能

| 功能 | 实现 |
| --- | --- |
| 桌面设备 | Feather 主板连接 SCD4x、ADXL345、OLED、舵机和扬声器。XIAO 摄像头板提供视频和麦克风输入。 |
| 感知与视频 | 本机摄像头与键鼠空闲信号提供学习状态。开发面板与感知可共享 XIAO 的一路视频转发。本人登记持久化，服务重启后自动加载。 |
| 交互模式 | 单次拍打开始或结束连续对话，双次拍打在专注（Focus）和陪伴（Buddy）之间切换。专注的自动提醒使用 OLED 文字和表情，陪伴按配置使用 OLED、舵机、提示音与语音。 |
| 本机连续语音 | Silero 分段、Parakeet 识别、Ollama 处理对话。本地句向量与 Ollama 识别英文指令，可开始、暂停或继续学习、切换模式及查询会话统计。 |
| 本机决策与记忆 | XGBoost 底座结合硬规则生成建议。段后整理使用有效反馈拟合个人适配器，通过历史回放检查后热更新。结构化会话、文字小结与有依据的画像保存在本机。 |
| 开发面板 | 显示感知、设备、三轴加速度、决策、实时回执、会话和画像，支持手动触发设备动作及选择声线。 |

## 快速开始

准备 uv、Python 3.12 或更高版本、Node.js 20 或更高版本和 FFmpeg。macOS 上运行 XGBoost 需要 `libomp`。以下命令在仓库根目录执行。

1. 按接线表部署主板和摄像头板固件，将电脑和两块板接入同一网络。用 USB 连接两块板，运行 `uv run --locked sm devices find` 登记设备并配置鉴权。 [硬件接线](docs/hardware.md) · [固件部署](firmware/README.md)
2. 运行 `npm --prefix web ci && npm --prefix web run build` 构建面板，再运行 `uv run --locked --extra perception python -m perception.download_models` 下载感知模型。 [感知与登记](docs/perception.md)
3. 把 [日常服务配置](examples/mvp-service.toml) 复制到 `data/local/voice-service.toml`。该配置从电脑摄像头获取学习状态，从主板读取环境数据，并在首次有效自然停顿询问精力。按语音文档安装识别模型、Ollama 和语音合成后端，配置声线并构建固定播报。只用面板和 OLED 时，在本机配置中设置 `voice_enabled = false` 和 `voice_input = "none"`。 [语音配置](docs/voice.md)

```sh
uv run --locked --extra model --extra perception --extra voice sm serve --service-config data/local/voice-service.toml
```

打开 [开发面板](http://127.0.0.1:8710/)，在「视频和感知」区块确认画面并点击「登记本人」，在「连接和设备」核对设备状态。在顶栏打开「对话」，选择「连续对话」并开启「对话模式」，也可以单次拍打开始对话。 [环境采集与设备反馈](docs/feedback-integration.md)

## 评估

- 决策模型使用带派生比值特征的 XGBoost。它在 vignettes-v2 的 2,000 张同分布合成情景卡上取得对比中最高的 99.70% 准确率，误打扰率为 0.44%，漏建议率为 0%。 [模型评估](docs/model-selection.md)
- 在八个种子的合成用户模拟中，适配器使用前十段会话学习，在第十一段将四类非对照用户的平均误打扰率由 7.99% 降至 3.51%，动作一致率由 79.33% 升至 82.06%。 [实验设计](data/personas-v1/EXPERIMENT.md) · [结果和学习曲线](data/personas-v1/RESULTS.md)

## 数据与隐私

摄像头画面、人脸裁剪和语音录音在内存中处理。本人登记只保存特征向量与登记元数据，文件权限为 `0600`。学习事件、会话记录、画像、适配器、对话转写和已播放的回复可写入本机 SQLite。选择可选的云端语音配置时，转写或音频与必要的对话上下文按配置发送到语音服务。 [语音配置](docs/voice.md)

生成会后小结、画像提议和文字回复时，`codex_cli` 后端通过 Codex CLI 将任务所需的会话记录及上下文发送给云端模型。

## 开发与部署

| 目录 | 内容 |
| --- | --- |
| `src/studymate/agent/` | 本机服务、决策、会话、记忆与语音 |
| `perception/` | 本机感知、身份登记、校准与预览 |
| `firmware/` | 主板 MicroPython 固件与摄像头板 Arduino 固件 |
| `web/` | React、TypeScript 和 Vite 开发面板 |
| `data/`、`experiments/` | 合成数据、实验设计与评估 |

[服务与开发](docs/development.md) · [服务契约](docs/dashboard-service-contract.md) · [测试](docs/testing.md) · [基线采集](docs/baseline-collection.md)
