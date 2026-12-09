[English](development.md) · 简体中文

# 服务、模型和开发面板

本文说明服务的启动、输入方式、模型训练、会话记录和开发面板开发。模块划分见 [架构](architecture.zh-CN.md)。

## 启动服务和对话

按 [快速开始](../README.zh-CN.md#快速开始) 部署日常服务。服务监听回环地址 `127.0.0.1:8710`，使用启用 WAL 的本地 SQLite。可用 `--port` 或服务配置中的 `port` 调整监听端口。在运行服务时用 HTTP 管理会话和记录。

```sh
uv run --locked sm chat
```

若服务使用其他端口，给 `sm chat` 传入相同的 `--port`。回复期间按 Ctrl+C 可取消当轮。开始会话省略目标时使用 `default_goal_minutes`（默认 45），记录的 `goal_source` 为 `default`。

### 文字后端

`text_backend` 默认为 `"ollama"`，用于会后小结、画像提议和文字对话。省略 `text_ollama_model` 和 `text_ollama_url` 时，分别沿用 `voice_llm_model` 和 `voice_llm_url`（默认 `qwen3.5:9b` 和 `http://127.0.0.1:11434`）。模型与地址可分别覆盖。文字对话要求 Ollama 模型支持工具调用。

设置 `text_backend = "codex_cli"` 使用已安装并登录的 Codex CLI。`model` 省略时使用 CLI 默认模型，`reasoning_effort` 默认为 `low`。`model`、`reasoning_effort` 和 `model_stderr_lines` 仅用于 Codex CLI。`model_timeout_seconds` 默认为 120，分别限制每次 Codex 或 Ollama 调用。Codex 在启动时不可用或单次调用失败时，由本机 Ollama 接续，回退调用有自己的超时。小结与聊天分别报告模型错误。 [状态和错误码](dashboard-service-contract.zh-CN.md#文字对话)

## 输入与运行模式

日常配置使用托管感知和设备轮询。外部采集程序可以使用 `personal_source = "http"` 或 `environment_source = "http"`，向 `POST /events` 或 `POST /events/batch` 提交事件。每次采样使用唯一的 `event_id`，并提供采样时的 Unix 毫秒时间戳 `ts_ms`。外部感知也可用 `personal_source = "file"` 和 `perception_file` 读取快照。 [感知快照示例](../examples/camera-board-perception-snapshot.json) · [PersonSignal 示例](../examples/camera-board-person-signal.json) · [EnvReading 示例](../examples/environment-board-env-reading.json)

`live` 模式可发送自动提醒，决策事件的 `emitted` 字段标记建议是否发出。`baseline` 模式记录影子决策。服务配置使用 `--service-config`，决策参数可通过全局 `--config` 或服务配置的 `[agent]` 表设置。 [决策参数](../src/studymate/agent/default.toml) · [基线采集](baseline-collection.zh-CN.md) · [接口契约](dashboard-service-contract.zh-CN.md)

## 模型训练

快循环加载 XGBoost 底座，依赖或模型不可用时使用规则评分。`GET /health` 的 `decision_backend`、`decision_model_version` 和 `decision_fallback_reason` 显示实际后端。决策记录包含规则命中、输入向量和模型概率。历史接受率默认按是否达到目标分组（`history_context_fields = ["at_goal"]`）。 [XGBoost 模型卡](../models/decision/xgboost-mvp-card.json)

```sh
uv run --locked --extra model sm model train
```

`sm model train` 使用 vignettes-v2 的训练集、验证集和实验中选定的参数。默认版本 `mvp` 决定模型和模型卡的文件名。用 `--version` 和 `--output` 可单独保存其他版本。

## 会话记录

`SessionRecord` 包含起止时间和时区、学习与休息时间、稳定状态、环境读数、建议及回应、自评、画像提议结果和数据质量。稳定状态占比使用有效学习时长 `time.state_denominator_ms`，来源在线比例使用整段会话时长 `quality.online_denominator_ms`。会话有效学习满 5 分钟时默认生成小结。日期查询按会话的开始日期和所记录的时区归档。

```sh
uv run --locked sm export --day YYYY-MM-DD -o records.json
uv run --locked sm export --session-id SESSION_ID
uv run --locked sm recompute SESSION_ID
uv run --locked sm rebuild-profile
```

`sm recompute` 从保存的输入及决策重算结构化数据，并复用已有小结。`sm rebuild-profile` 从现有依据重建画像。以上命令通过正在运行的服务读写记录。如服务自定义了端口，使用相同的 `--port` 或 `--service-config`。 [会话和画像接口](dashboard-service-contract.zh-CN.md#会话小结与画像提议)

## 开发面板

服务从根路径提供 `web/dist` 中的单页应用。前端开发时可单独启动 Vite，默认监听 5173，将 API 代理到本机服务。用 `STUDYMATE_SERVICE` 可指定服务地址。

```sh
npm --prefix web ci
STUDYMATE_SERVICE=http://127.0.0.1:8710 npm --prefix web run dev
npm --prefix web test
```

视频预览由 `GET /dashboard/config` 提供配置。SSE 空闲时默认每 15 秒发送心跳，可用 `stream_heartbeat_seconds` 调整。页面首次以 `after=latest` 订阅实时事件，并从查询接口加载已有状态、决策、对话、待答探针和待回应建议。断线后按最后收到的序号续接，环境曲线通过 `GET /events/environment` 补载历史。 [开发面板服务契约](dashboard-service-contract.zh-CN.md)
