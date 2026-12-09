[English](baseline-collection.md) · 简体中文

# 基线采集

在基线模式下，服务记录影子决策，不发送自动板端提醒。使用单独的数据库保存采集记录。在仓库根目录运行以下命令，先按 [快速开始](../README.zh-CN.md#快速开始) 准备设备、感知和日常服务配置。

```sh
uv run --locked --extra model --extra perception --extra voice sm --db data/local/baseline.sqlite3 \
  serve --service-config data/local/voice-service.toml --mode baseline
```

在开发面板的「当前会话」开始和结束会话。「决策和反馈」区块显示决策结果。需要提示前自评时，在本机配置的 `[agent.probes]` 中设置 `count = 2`。探针安排在目标时长的 20%–80%，两次至少间隔 8 分钟。参与者可以回答活动、精力和当时是否适合提醒，也可以跳过。汇总时，`sessions.shadow_suggestions` 计入符合间隔和段内配额的影子建议。

基线服务运行期间可按日期导出。日期按会话的本地时区和开始时间选择。

```sh
uv run --locked sm export --service-config data/local/voice-service.toml --day YYYY-MM-DD -o data/local/baseline-records.json
```

[输入接口与面板开发](development.zh-CN.md) · [架构](architecture.zh-CN.md)
