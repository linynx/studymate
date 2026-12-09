[English](feedback-integration.md) · 简体中文

# 环境采集与设备反馈

Feather 读取 CO₂、温度、湿度与拍打事件。本机服务将环境读数与学习状态、会话进度和历史反馈一起用于决策。开始使用前，按 [快速开始](../README.zh-CN.md#快速开始) 完成接线、固件部署、设备发现和本人登记。决策流程见 [架构](architecture.zh-CN.md)。

## 拍打与显示

单次拍打开始或结束连续对话。双次拍打在专注（Focus）和陪伴（Buddy）之间切换。专注的自动提醒使用 OLED 文字和表情。陪伴按配置使用 OLED、舵机、提示音和语音。接受或暂缓与具体建议关联。接受通风建议后，服务根据有效 CO₂ 读数跟踪恢复。 [交互模式](dashboard-service-contract.zh-CN.md#交互模式) · [提醒与空气恢复](dashboard-service-contract.zh-CN.md#提醒与空气恢复)

自动感知表情需要主板报告 `background_expressions: true`。正式模式的活动会话从不超过 3 秒的在线实时感知快照选择表情。表情不变时每 5 秒续租。OLED 按提醒与监听、感知表情、环境读数的顺序处理显示。前台输出结束后可恢复租约有效的表情。 [主板 OLED 表情](../firmware/README.zh-CN.md#主板-oled-表情)

## 在另一台电脑上运行感知

两台电脑接入同一网络并同步系统时间。在服务端电脑的仓库根目录运行以下命令。将 `RECEIVER_IP` 换成服务端电脑的局域网地址。

```sh
uv run --locked python tools/perception_relay.py init --url http://RECEIVER_IP:8712/perception
uv run --locked python tools/perception_relay.py receive --state-path data/local/remote-perception.json
```

使用安全渠道将生成的 `data/local/perception-relay-client.json` 复制到感知电脑的仓库根目录。在该电脑启动独立感知并将快照写入 `data/local/perception.json`，再启动转发。

```sh
uv run --locked python tools/perception_relay.py send --state-path data/local/perception.json --config perception-relay-client.json
```

在服务端的本机配置中设置下列字段，再启动服务。

```toml
perception_managed = false
personal_source = "file"
perception_file = "data/local/remote-perception.json"
environment_source = "device"
```

接收端只接受通过配对鉴权的状态摘要。转发保留采样时间与来源，不传输摄像头画面。服务按个人信号有效期处理过期状态，默认 20 秒。 [独立感知](perception.zh-CN.md#启动与文件接入)

## 主板维护

用 USB 连接主板后，可备份和维护环境采集与显示模块。把 `MAIN_USB` 设为主板串口。备份和部署使用相同的文件列表。

```sh
uv run --locked --with pyserial python tools/feather_display_files.py backup --port "$MAIN_USB" --files main.py scd4x.py actuators.py oled_eyes.py
uv run --locked --with pyserial python tools/feather_display_files.py deploy --port "$MAIN_USB" --files main.py scd4x.py actuators.py oled_eyes.py
```

首次部署按 [固件文档](../firmware/README.zh-CN.md) 安装完整驱动与表情依赖。
