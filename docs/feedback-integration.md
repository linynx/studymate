# 环境感知与反馈

Feather 采集真实 CO₂、温湿度和拍打事件，本机服务结合学习状态与会话信息生成提醒。正式使用沿用标准配置，不注入模拟读数，不缩短学习与冷却时间。

## 功能代码

| 功能 | 入口 | 行为 |
| --- | --- | --- |
| 环境采集 | `firmware/main/main.py`、`scd4x.py` | SCD4x 周期采集与 CRC 校验；断连后重试；新版驱动的停测等待由主循环调度。 |
| 拍打 | `firmware/main/adxl345.py`、`src/studymate/agent/taps.py` | 单击进入／退出对话，双击切换模式；运动和声音期间抑制拍打，避免自身动作误触发。 |
| 显示仲裁 | `firmware/main/actuators.py`、`oled_eyes.py` | 提醒／监听优先于 AI 表情，AI 表情优先于环境页；采集和网络持续运行。 |
| 动作输出 | `firmware/main/actuators.py`、`src/studymate/agent/actions.py` | 鉴权、去重与真实回执；OLED、舵机、提示音和语音按配置执行。 |
| 学习节奏 | `src/studymate/agent/fast_decisions.py`、`service.py` | XGBoost 与规则结合；校验停顿、数据新鲜度、冷却和建议上限。 |
| 反馈与恢复 | `src/studymate/agent/service.py`、`service_store.py` | 接受／暂缓与具体建议关联；接受通风建议后跟踪有效读数并处理恢复提示。 |
| 跨电脑接入 | `tools/perception_relay.py` | 认证转发状态摘要，保留采样时间和来源；拒绝过期或乱序输入，不转发原始画面。 |

普通学习会话使用托管感知发布的状态选择 OLED 表情。日常服务和独立感知工具共用表情映射。

### 显示与机械参数

主板在 `/status` 上报告 `background_expressions: true` 后，live 会话从最近 3 秒内的真实摄像头状态选择表情，经日常动作队列发送。状态稳定时每 5 秒续租；旧固件、离座、文件回放和过期数据均跳过自动表情。后台动画只在输出空闲时刷新，前台提醒、监听、PWM 运动和 I²S 播放优先。

`source: "perception"` 的新有效显示请求续租 15 秒。新表情可替换正在播放的 AI 动画；提醒／监听结束后恢复租约内的最新表情。没有新请求则租约到期，环境页恢复。重复动作 ID 不续租；高优先级显示或运动／音频忙时返回 `busy / display_priority`，同时缓存新的 AI 表情。

支持 `blink`、`happy`、`tired`、`listening`、`focus`、`buddy` 以及 `supportive`、`surprised`、`thinking`、`relaxed`、`reminder`、`standby`。`reminder` 仅走普通显示通道；`standby` 可走 AI 租约。六种新增图案和最新 AI 动画替换、standby 行为来自 Muyun 的 `dev/perception` 分支，对应 `44ede15` 与 `c58b56e`。

保留本玩偶已确认的机械行程：回位 1500 μs、抬手 2200 μs。一次正式动作的保持时间由配置决定，不包含拍摄时的八次循环挥手。更换机械装配时需重新确认行程。[接线与供电](hardware.md) · [动作协议和表情依赖](../firmware/README.md)

## 正式启动

按 [快速开始](../README.md#接入硬件) 部署两块板，使用 `sm devices find` 登记地址和口令。使用标准配置示例准备本机配置，并按 [语音配置](voice.md) 安装模型和构建播报。

```sh
cp -n examples/mvp-service.toml data/local/voice-service.toml
uv run --locked --extra model --extra perception --extra voice sm serve --service-config data/local/voice-service.toml --mode live
```

正式流程读取真实设备数据和感知状态。标准模式的动作映射沿用主干默认值，Focus 的自动建议只使用 OLED，Buddy 按动作映射启用其他通道。通风组默认不增加举手；需要时可以在正式本机配置中显式设置，不依赖拍摄配置。

### 感知在另一台电脑上

接收电脑创建私密配对文件，地址替换为接收电脑在同一网络中的地址：

```sh
uv run python tools/perception_relay.py init --url http://YOUR_MAC_IP:8712/perception
uv run python tools/perception_relay.py receive
```

将转发脚本和生成的 `data/local/perception-relay-client.json` 私下交给感知负责人，在运行感知程序的电脑上执行：

```sh
python perception_relay.py send --state-path perception/state.json --config perception-relay-client.json
```

接收电脑在现有本机服务配置中设置以下字段，然后按正式启动命令重启服务：

```toml
perception_managed = false
personal_source = "file"
perception_file = "data/local/perception-from-teammate.json"
environment_source = "device"
```

转发仅公开认证的 `/perception` 状态接收端点，不提供主板动作接口，也不使用主板动作口令。两台电脑时钟需同步。超过 20 秒没有新状态，服务按未知状态处理；不会用旧状态继续提醒。配对文件、设备口令、本人登记和数据库放在 Git 忽略的本地目录中。

## 设备维护工具

维护工具不参与正常服务启动，也不注入学习状态或环境数值。

- `tools/feather_display_files.py`：USB 备份、暂存编译与哈希校验、文件替换与失败回滚。需 pyserial，并显式提供端口。
- `tools/check_oled_priority.py`：实板显示租约、抢占、恢复和采样连续性检查，会短时更改 OLED，不控制电机或声音。

首次安装或升级日常固件时，按[完整主板部署步骤](../firmware/README.md)一并更新 `action_http.py` 和驱动。以下命令用于已部署匹配版本的主板，单独维护采集与显示文件。备份和部署须使用相同的文件列表。

```sh
uv run --with pyserial python tools/feather_display_files.py backup --port YOUR_PORT --files main.py scd4x.py actuators.py oled_eyes.py
uv run --with pyserial python tools/feather_display_files.py deploy --port YOUR_PORT --files main.py scd4x.py actuators.py oled_eyes.py
```

表情依赖须先按固件文档准备。工具不会更换 Wi-Fi 配置和动作口令，也不会在推送 GitHub 时自动部署实体主板。

## 与拍摄代码的边界

本次主干整理不引入 `co2_filming.py/html`、`reminder_rehearsal.py`、`live_feedback.py`、呼气实验采集／作图工具或媒体素材。这些代码和未提交的拍摄测试保留在原工作目录／演示分支中。它们的模拟数值、固定台词、倒计时、低音量和演示专用等待时间不进入正式服务。

自动测试中的模拟输入和模拟主板用于离线验证鉴权、失效处理、模式策略与硬件协议，属于回归测试，不参与运行。主干已有的显式演示示例与录屏页面保持独立，正式部署不使用它们的参数。
