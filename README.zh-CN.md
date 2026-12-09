<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/hero-dark.gif">
    <img src="docs/readme/hero-light.gif" alt="StudyMate，守护注意力的学习伙伴" width="100%">
  </picture>
</p>

<p align="center">
  <a href="README.md">English</a> · <b>简体中文</b>
</p>

<p align="center">
  <a href="#视频">视频</a> ·
  <a href="#工作方式">工作方式</a> ·
  <a href="#评估结果">评估结果</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="#文档">文档</a>
</p>

# StudyMate

**守护注意力的学习伙伴。它知道什么时候开口，也知道什么时候安静。**

StudyMate 由桌上的一个玩偶和电脑上的一个本机服务组成。它从电脑摄像头和键鼠活动读取学习状态，从 CO₂ 传感器读取空气，并对照目标时长记录已学时长。在自然停顿时，它决定建议短休、开窗通风、收尾，或者保持安静。实时决策在电脑本机完成。每段会话结束后，个人适配器从你的回应中学习，只有在历史回放中打扰更少时才上线。

## 视频

<p align="center">
  <a href="https://www.youtube.com/watch?v=rjbqR2Djkjc"><img src="docs/readme/film.png" alt="观看视频（2:56）" width="100%"></a>
</p>

<p align="center"><a href="https://www.youtube.com/watch?v=rjbqR2Djkjc">观看视频（2:56）</a></p>

## 一次学习会话

<p align="center">
  <a href="https://www.youtube.com/watch?v=rjbqR2Djkjc">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="docs/readme/moments-dark.png">
      <img src="docs/readme/moments-light.png" alt="一次学习会话的五个时刻：倾听，安静地陪着，察觉空气，记得你，知道何时停下。" width="100%">
    </picture>
  </a>
</p>

| 时刻 | | 发生了什么 |
| --- | --- | --- |
| 01 · 开始 | It listens. | 说出科目和时长，语音开始会话。 |
| 02 · 专注 | It watches, and stays quiet. | 本机感知认出你并跟踪专注状态。硬规则让所有提醒等到停顿。 |
| 03 · 休息 | It reads the air. | CO₂ 升高时，在下一次停顿建议开窗。 |
| 04 · 回顾 | It remembers. | 问它今天学了多久，它从你自己的会话记录回答。 |
| 05 · 收尾 | It knows when to stop. | 到达目标后，可在下一次停顿建议收尾。用语音或面板结束会话后，本段会话存入学习记录。日常使用中，语音可播放时会播报本次小结，最后一句播完后，玩偶在专注和陪伴模式下都会挥手三次告别。 |

## 核心能力

- **决策在本机完成。** 每次决策先过硬规则，再由 XGBoost 底座为五类动作打分。模型文件 583,563 字节。 [模型选型](docs/model-selection.zh-CN.md)
- **个人适配器经回放闸门上线。** 每段会话结束后，服务用有效反馈拟合线性偏移和残差树。候选在你的历史反馈上回放，加权对数损失和误打扰次数都不增加时才上线。每个版本都可以对照和回滚。 [架构](docs/architecture.zh-CN.md#个人适配器与回放闸门)
- **本机感知，认得是你。** MediaPipe 姿态和人脸关键点给出活动状态，YuNet 和 SFace 核对身份。登记只保存一份人脸特征向量，以 `0600` 权限原子写入。 [感知](docs/perception.zh-CN.md)
- **本机语音链路。** Silero VAD 分段，Parakeet 识别，句向量把英文指令匹配到意图。低置信度意图和自由回复交给本机 Ollama 模型。自由回复只能使用只读工具，会话状态只由明确的指令改变。 [语音](docs/voice.zh-CN.md)
- **设备输出有鉴权、有回执、可幂等。** 每个板端动作都带令牌和动作 ID。主板对近期 ID 去重并为每个动作报告回执。服务按 ID 恢复丢失的请求，主板一次只驱动一种输出。 [固件](firmware/README.zh-CN.md#主板动作)
- **实时事件可续接。** 输入按 `event_id` 去重。每条实时事件带 `epoch` 和严格递增的 `seq`。面板断线后从最后的 `seq` 续接，携带过期 `epoch` 时返回 HTTP 409，面板据此重建快照。 [服务契约](docs/dashboard-service-contract.zh-CN.md#探针和心跳)
- **隐私由结构保证。** 摄像头画面、人脸裁剪和麦克风音频只在内存中处理。数据库不保存画面、录音、屏幕内容、按键内容和窗口标题。 [隐私](#隐私)

## 工作方式

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/system-dark.png">
    <img src="docs/readme/system-light.png" alt="桌上一个玩偶，旁边一台电脑。" width="100%">
  </picture>
</p>

<details>
<summary>系统图的文字版</summary>

```mermaid
flowchart LR
  Webcam["电脑摄像头与键鼠活动"] --> Perception["本机感知"]
  Camera["XIAO ESP32-S3 Sense"] -->|MJPEG| Relay["共享视频转发"]
  Relay --> Perception
  Relay --> Panel["开发面板"]
  Camera -->|麦克风 PCM| Service["本机服务"]
  Perception -->|状态快照| Service
  Main["Feather ESP32 V2"] -->|环境读数、加速度、拍打| Service
  Service -->|OLED、舵机、提示音、语音| Main
  Service <-->|API 与实时事件| Panel
  Service <-->|会话、反馈、画像与适配器| DB["本机 SQLite"]
```

</details>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/decide-dark.png">
    <img src="docs/readme/decide-light.png" alt="它知道什么时候开口，也知道什么时候安静。" width="100%">
  </picture>
</p>

两种交互模式共用同一套决策。专注（Focus）模式的提醒只用 OLED 文字和眼睛。陪伴（Buddy）模式还可以使用手臂、提示音和语音。双击玩偶切换模式，单击开始或结束对话。每次决策都记录输入、命中的规则和类别概率。 [架构](docs/architecture.zh-CN.md)

## 评估结果

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/readme/results-dark.png">
    <img src="docs/readme/results-light.png" alt="七个模型，一套基准。再加一层学习你的适配器。" width="100%">
  </picture>
</p>

- **底座模型。** 在 vignettes-v2 的 2,000 张同分布合成情景卡上，带时长比值特征的 XGBoost 准确率为 99.70%，是七个候选中最高的。分布偏移集上为 99.45%，同样最高。漏建议为 0（0/637），在应安静的卡片上误打扰 0.44%（6/1,363）。 [模型选型](docs/model-selection.zh-CN.md)
- **个人适配器。** 在 8 个种子的合成用户模拟中，适配器用前 10 段会话学习。第 11 段时，四类非对照用户的误打扰率由 7.99% 降至 3.51%，动作一致率由 79.33% 升至 82.06%。对照用户不变。 [实验设计](data/personas-v1/EXPERIMENT.zh-CN.md) · [结果和学习曲线](data/personas-v1/RESULTS.zh-CN.md)

## 快速开始

准备 uv、Python 3.12 或更高版本、Node.js 20 或更高版本、FFmpeg 和 Ollama。启动 Ollama 后运行 `ollama pull qwen3.5:9b`。macOS 上运行 XGBoost 需要 `libomp`。以下 StudyMate 命令在仓库根目录执行。

1. 按接线表连接两块板并部署固件，把电脑和两块板接入同一 Wi-Fi。用 USB 连接两块板并登记，这一步同时配置动作和麦克风令牌。 [硬件](docs/hardware.zh-CN.md) · [固件](firmware/README.zh-CN.md)

   ```sh
   uv run --locked sm devices find
   ```

2. 构建开发面板，下载感知模型。 [感知](docs/perception.zh-CN.md)

   ```sh
   npm --prefix web ci && npm --prefix web run build
   uv run --locked --extra perception python -m perception.download_models
   ```

3. 复制日常配置，再安装识别模型和语音合成后端，构建固定播报。 [语音](docs/voice.zh-CN.md)

   ```sh
   mkdir -p data/local
   cp -n examples/mvp-service.toml data/local/voice-service.toml
   ```

4. 启动服务。

   ```sh
   uv run --locked --extra model --extra perception --extra voice sm serve --service-config data/local/voice-service.toml
   ```

打开 [开发面板](http://127.0.0.1:8710/)，在「视频和感知」区块确认画面并点击「登记本人」，在「连接和设备」核对板子状态。单击玩偶即可开始对话，也可以在顶栏打开「对话」并开启连续对话。 [环境采集与设备反馈](docs/feedback-integration.zh-CN.md)

## 硬件

| 硬件 | 作用 |
| --- | --- |
| Adafruit Feather ESP32 V2 | 主板，MicroPython。采集空气读数，驱动输出 |
| SCD4x | CO₂、温度和湿度 |
| ADXL345 | 三轴加速度和拍打检测 |
| OLED FeatherWing 128×32 | 眼睛、读数和短文字 |
| MS18 微型舵机 | 手臂 |
| MAX98357A + 4 Ω 喇叭 | 提示音和语音 |
| Seeed XIAO ESP32-S3 Sense | 摄像头板，Arduino。MJPEG 视频和麦克风 PCM |

完整清单、逐引脚接线和供电见 [硬件](docs/hardware.zh-CN.md)。

## 仓库结构

| 目录 | 内容 |
| --- | --- |
| [`src/studymate/agent/`](src/studymate/agent/) | 本机服务：事件接入、会话状态、硬规则与决策、个人适配器、记忆、设备动作、语音、HTTP 接口和命令行 `sm` |
| [`perception/`](perception/) | 本机感知：视频来源、姿态与人脸关键点、身份登记、校准、表情、预览和带标签评估 |
| [`firmware/`](firmware/) | 主板 MicroPython 固件和摄像头板 Arduino 固件 |
| [`web/`](web/) | React、TypeScript 和 Vite 开发面板 |
| [`models/`](models/) | 训练好的 XGBoost 底座及模型卡 |
| [`data/`](data/) | 合成情景卡（vignettes-v1、vignettes-v2）和合成用户模拟实验（personas-v1） |
| [`experiments/`](experiments/) | 决策模型比较的报告、结果和复现脚本 |
| [`examples/`](examples/) | 服务配置和输入事件示例 |
| [`scripts/`](scripts/) | 语音意图评估 |
| [`tools/`](tools/) | 跨电脑感知转发、主板文件维护、OLED 优先级检查 |
| [`tests/`](tests/) | Python 测试和语音意图评估集 |
| [`docs/`](docs/) | 文档和 README 配图 |

## 文档

| 文档 | 内容 |
| --- | --- |
| [架构](docs/architecture.zh-CN.md) | 模块、数据流、状态、决策、适配器、关键设计决策和默认参数 |
| [模型选型](docs/model-selection.zh-CN.md) | 问题定义、特征、候选模型、实验设计、结果和适配器评估 |
| [硬件](docs/hardware.zh-CN.md) | 硬件清单、接线、设备发现和鉴权 |
| [固件](firmware/README.zh-CN.md) | 主板部署、动作与回执、OLED 表情；[摄像头板](firmware/camera/README.zh-CN.md) |
| [感知](docs/perception.zh-CN.md) | 模型、登记、校准、视频来源、表情阈值 |
| [语音](docs/voice.zh-CN.md) | 播报、收音、识别、意图、对话和声线 |
| [环境采集与设备反馈](docs/feedback-integration.zh-CN.md) | 拍打、交互模式、OLED 优先级、跨电脑感知 |
| [服务与开发](docs/development.zh-CN.md) | 服务、输入、模型训练、会话记录和开发面板 |
| [服务契约](docs/dashboard-service-contract.zh-CN.md) | 服务与开发面板之间的 HTTP 和 SSE 接口 |
| [测试与验证](docs/testing.zh-CN.md) | 自动测试、设备检查和离线评估 |
| [基线采集](docs/baseline-collection.zh-CN.md) | 不发送板端提醒的影子决策采集 |

## 隐私

摄像头画面、人脸裁剪和麦克风音频只在内存中处理。本人登记只保存一份人脸特征向量和登记元数据，文件权限为 `0600`。学习事件、会话记录、画像、适配器版本、对话转写和已播放的回复可写入本机 SQLite，画面、录音、屏幕内容、按键内容和窗口标题不写入。

会后小结、画像提议和文字对话默认由本机 Ollama 运行，数据留在电脑本机。两种可选配置会向外部发送数据。

- 文字任务选用 Codex CLI 时，该后端把任务所需的会话记录和上下文发送给云端模型。 [文字后端](docs/development.zh-CN.md#文字后端)
- 可选的 OpenAI 语音配置把问句音频或其转写以及近期对话上下文发送给实时接口。默认的本机语音配置不外发。 [语音](docs/voice.zh-CN.md)

决策、感知、身份核对和默认语音链路都留在电脑本机。

## 团队与致谢

Columbia EECS 4764 (AIoT) Fall 2026 · Group 8：Yuxuan Lin、Muyun Yang、Jinglin Xie。

StudyMate 使用了 MediaPipe、OpenCV Zoo（YuNet、SFace）、sherpa-onnx（Silero VAD、Parakeet）、all-MiniLM-L6-v2、Ollama、Kokoro-82M 和 XGBoost，各自遵循其许可证。OLED 眼睛使用 [MicroPython RoboEyes](https://github.com/mchobby/micropython-roboeyes)（GPL-3.0）和 FBGFX 的 `fbutil.py`，部署时从上游下载，不包含在本仓库中。

玩偶外形为小黄人（Minions），形象版权归 Universal Pictures / Illumination。

## 许可证

[MIT](LICENSE) © 2026 Yuxuan Lin, Muyun Yang, Jinglin Xie。第三方组件遵循各自的许可证。
