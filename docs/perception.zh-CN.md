[English](perception.md) · 简体中文

# 摄像头、登记与状态感知

感知在本机运行，读取摄像头画面和键鼠空闲时长，输出稳定的学习状态快照。本文说明模型下载、本人登记、校准、视频来源和评估。设计理由见 [架构](architecture.zh-CN.md#本机感知与本人登记)。

## 服务托管与登记

本机服务托管感知子进程，默认来源为 `camera:0`。在开发面板的「视频和感知」区块确认画面中只有本人后点「登记本人」。感知或服务重启后会自动加载同一模型版本的本机登记。重新登记成功后覆盖原特征。服务运行时可用 `uv run --locked sm perception clear` 清除登记。未校准时可用粗粒度识别。关闭托管感知及个人状态输入时，在服务启动参数中加 `--no-perception`。 [快速开始](../README.zh-CN.md#快速开始)

下面独立运行示例使用感知端口 8766，服务和面板使用 8710。

## 视频来源与切换

`--source camera:1` 与 `--camera 1` 等价。macOS 列举摄像头时不打开设备，清单同时显示名称与 OpenCV 序号。名称顺序仅供参考，以实际画面为准。

托管模式用服务配置中的 `perception_source` 选择起始源，如 `perception_source = "camera:1"`。用 `perception_port` 修改预览和控制共用的端口。托管时服务会设置快照路径和两条回环地址，配置中显式冲突的值会导致启动报错。

可用 `--source file:./session.mp4` 播放已有视频，或用 `--source http:https://stream.example/live` 读取 HTTP(S) 流。需要通过面板在多个来源之间切换时，可把它们写入 `--sources-config` 指定的 TOML 文件，再用 `--source clip` 等 ID 指定起始来源。相对文件路径以 TOML 文件所在目录为基准。

```toml
loop_file = true

[[sources]]
id = "clip"
kind = "file"
value = "session.mp4"
label = "回放"

[[sources]]
id = "stream"
kind = "http"
value = "https://stream.example/live"
label = "网络流"
```

文件源按原帧率循环播放，帧率未知时按 30 FPS。将 `loop_file` 设为 `false` 可在片尾停止播放，仍可切换来源。回放画面显示 `REPLAY`，使用回放的决策与会话记录带 `contains_replay_data` 标记，回放不能作为画像证据。

独立运行感知时，在感知命令加 `--preview-port 8766`，并在服务配置中设置 `perception_control_port = 8766`。要在面板查看预览，再设置 `video_preview_url = "http://127.0.0.1:8766/preview.mjpg"`。只需要控制时，感知可用 `--no-window --control-port 8766`。面板按来源 ID 切换。HTTP(S) 地址在清单中只显示主机、可选端口和路径。机位切换后请核对校准。

摄像头板连接后可在面板选择 `device-camera`。「视频和感知」中的 XIAO 预览与采用该来源的感知进程共享服务的同一路板端连接，分别接收相同的 JPEG 帧。 [共享转发接口](dashboard-service-contract.zh-CN.md#xiao-视频预览)

## 下载和安装感知模型

在仓库根目录安装额外依赖并下载模型。下载脚本验证每个文件的字节数和 SHA-256，验证通过才将文件放入 `perception/models/`。

```sh
uv sync --locked --extra perception
uv run --locked --extra perception python -m perception.download_models
```

| 模型文件 | 字节数 | 官方来源 |
| --- | ---: | --- |
| `pose_landmarker_lite.task` | 5,777,746 | [MediaPipe Pose Landmarker Lite](https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task) |
| `face_landmarker.task` | 3,758,596 | [MediaPipe Face Landmarker](https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/1/face_landmarker.task) |
| `face_detection_yunet_2023mar.onnx` | 232,589 | [OpenCV Zoo YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) |
| `face_recognition_sface_2021dec.onnx` | 38,696,353 | [OpenCV Zoo SFace](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface) |

在 macOS 首次打开摄像头时，给启动感知的终端应用授予摄像头权限。若权限已被拒绝，可在「系统设置 → 隐私与安全性 → 摄像头」开启后重启该应用。下列命令使用摄像头编号 `0`，使用其他摄像头时，对校准和主程序传入同一个编号，并保持镜头位置一致。Mac 上的电脑信号来自系统空闲时长 `HIDIdleTime`，读取失败时标为无效。 [Apple 的摄像头权限说明](https://support.apple.com/en-gb/guide/mac-help/mchlf6d108da/26/mac/26)

## 登记与校准

```sh
uv run --locked --extra perception python -m perception.target_calibration --camera 0
```

1. 在登记窗口保持画面中只有自己的脸，脸框最短边至少 80 像素。每按一次 `E` 采一份参考，至少登记三份后按空格继续。`R` 清空登记，`Q` 取消。
2. 每个阶段按空格后有 8 秒准备时间，随后采样 10 秒。依次完成只读屏幕、使用键鼠、读纸或写字、坐着暂停、离开座位。
3. 四个坐姿阶段分别需要有效姿态比例至少 60% 和有效电脑信号比例至少 80%。离座阶段不能出现已验证或持续跟踪的本人。通过后生成主程序读取的 `perception/target_calibration_profile.json`。

校准文件缺失时仍可启动预览、切换来源和登记。实时来源缺校准时默认按本人是否在画面中和键鼠活动粗略区分屏幕学习、暂停及离座。可在服务配置里用 `perception_uncalibrated_idle_seconds` 调整默认 20 秒的键鼠阈值，或将 `perception_uncalibrated_fallback` 设为 `false`，让缺校准时保持 `unknown`。独立感知进程可用 `--uncalibrated-idle-seconds` 和 `--no-uncalibrated-fallback`。文件回放的键鼠信号为无效，缺校准时保持 `unknown`。

也可以用视频自动登记、校准并核对各阶段的质量。准备一份 JSON 清单，为登记和五个阶段填写视频内的起止秒数，区间为 `[start_s, end_s)`。用 `--source` 设置默认视频，某段使用另一份视频时在该段加 `source`。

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

将上面的清单保存为 `data/local/calibration-manifest.json`。清单内的相对视频路径以清单所在目录为准，命令行 `--source` 的相对路径以当前目录为准。也可用 `--sources-config` 指定来源配置并引用其中的文件来源 ID。每段都填了来源时可省略命令行的 `--source`。

```sh
uv run --locked --extra perception python -m perception.target_calibration \
  --source file:data/local/calibration.mp4 --manifest data/local/calibration-manifest.json
```

清单模式自动采集至少三份合格的单人脸样本，无需窗口、按键或倒计时。姿态特征和质量检查与交互校准相同。清单模式的 `screen_typing` 阶段会标记近期键鼠活动，校准文件中的 `computer_signal_origin` 为 `manifest`。输出保留 `source_id` 和 `source_kind`。用多段视频时以登记段的来源作为运行时校准来源比对的基准。失败会指出阶段和原因，以非零状态退出，保留现有校准文件。程序不保存画面。可用下面的无窗口运行方式验证输出，把视频来源加进 `perception.main --source file:路径`，并使用控制接口完成该运行进程的登记和评估。

## 启动与文件接入

```sh
mkdir -p data/local
uv run --locked --extra perception python -m perception.main --camera 0 \
  --state-path data/local/perception.json
```

每次启动后在窗口按 `E` 登记本人，登记仅在当前进程内有效。`R` 清空登记，`1` 至 `6` 开始评估，`0` 停止评估，`Q` 退出。快照路径优先取 `--state-path`，其次取环境变量 `STUDYMATE_PERCEPTION_STATE_PATH`，默认是 `perception/state.json`。自定义路径的父目录需先创建。

接入服务时，在本机服务配置中设定以下字段，按 [快速开始](../README.zh-CN.md#快速开始) 启动。相对路径以各进程的工作目录为准。

```toml
perception_managed = false
personal_source = "file"
perception_file = "data/local/perception.json"
```

## 本机视频预览与无窗口运行

加 `--preview-port 8766` 开启开发面板用的 MJPEG 视频流 `http://127.0.0.1:8766/preview.mjpg`。画面与 OpenCV 窗口相同，帧只在内存中编码和发送，默认关闭。加 `--no-window` 后窗口按键不可用，可按 Ctrl+C 退出。无窗口模式必须选择 `--preview-port` 或仅开放控制的 `--control-port`。控制请求只能本机直连或浏览器同源调用，开发面板可经服务的同源代理转发。

```sh
uv run --locked --extra perception python -m perception.main --no-window --preview-port 8766 \
  --state-path data/local/perception.json
```

感知运行期间，在另一个终端发送控制请求。

```sh
curl -fsS -X POST http://127.0.0.1:8766/control/enroll
curl -fsS -X POST http://127.0.0.1:8766/control/reset
curl -fsS -X POST http://127.0.0.1:8766/control/evaluation/1
curl -fsS -X POST http://127.0.0.1:8766/control/evaluation/stop
```

评估编号 `1` 至 `6` 对应只读屏幕、键鼠操作、纸面学习、暂停、离座、遮挡。HTTP `202` 表示命令已排队，开始评估仍需要先完成本人登记。

## 带标签评估与表情阈值

感知进程内置带标签评估。每段评估先有 8 秒准备时间，再采样 30 秒，可用 `--eval-prep` 和 `--eval-duration` 调整。默认 `--eval-mode activity` 的编号 `1` 至 `6` 对应上一节的六种活动场景。`--eval-mode expression` 的编号 `1` 至 `4` 对应平静、微笑、皱眉和张嘴。记录写入被 Git 忽略的 `perception/evaluation_logs/`，汇总命令输出逐类结果：

```sh
uv run --locked --extra perception python -m perception.evaluate
```

表情判定使用微笑、张嘴和皱眉三个阈值，可按本人拟合。把 `TRAIN_LOG` 和 `VAL_LOG` 设为 `perception/evaluation_logs/` 中不同次的表情评估记录，分别用于训练和验证，两者的试次 ID 不能重叠：

```sh
uv run --locked --extra perception python -m perception.fit_expression \
  --train "$TRAIN_LOG" --validation "$VAL_LOG" \
  --output data/local/expression-profile.json
```

拟合在训练记录上搜索阈值，在验证记录上与默认阈值比较四类平均准确率。验证结果更好时才写出阈值文件，输出同时给出两组结果和逐样本混淆。启动独立感知时用 `--expression-profile data/local/expression-profile.json` 加载。 [架构中的感知设计](architecture.zh-CN.md#本机感知与本人登记)
