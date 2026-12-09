[English](testing.md) · 简体中文

# 测试与验证

StudyMate 的验证分四层：自动测试覆盖服务、感知、固件逻辑和开发面板；接口契约约束服务与面板、服务与板端之间的字段和状态码；设备检查在实体板上核对输出和收音；离线评估用固定数据集衡量决策模型、个人适配器、语音意图和感知。模块关系见 [架构](architecture.zh-CN.md)。

## 自动测试

从仓库根目录执行。

```sh
uv run --locked pytest -q
uv run --locked --extra model --extra perception --extra voice pytest -q
npm --prefix web ci
npm --prefix web run typecheck
npm --prefix web test
npm --prefix web run build
```

[`tests/`](../tests/) 有 34 个 Python 测试模块，开发面板在 [`web/src/`](../web/src/) 下有 48 个测试文件。

| 范围 | 覆盖内容 |
| --- | --- |
| 事件和会话 | 接入校验、去重、时间推进、影子与正式决策、探针、会话记录与重算 |
| 决策与记忆 | 特征、规则、个人适配器、回放闸门、版本切换、画像依据 |
| 感知 | 感知托管、登记持久化、校准、视频源切换和共享转发、跨电脑转发 |
| 设备与固件 | 主板读数与动作固件、OLED 表情与显示优先级、三轴加速度、拍打与交互模式、动作回执 |
| 语音与对话 | 采集、语音活动检测、提醒回应、按住说话、连续对话、意图、唤醒、声线和变声 |
| 开发面板 | 状态、实时事件续接、手动控制、会话与画像 |

## 接口契约

[服务契约](dashboard-service-contract.zh-CN.md) 规定开发面板使用的 HTTP 接口、SSE 事件、空值、返回码、幂等键和断线续接规则。[固件文档](../firmware/README.zh-CN.md#主板动作) 规定板端动作、回执状态和鉴权。

## 设备检查

按 [硬件](hardware.zh-CN.md) 与 [语音](voice.zh-CN.md) 文档连接两块板并启动服务。

1. 在开发面板「连接和设备」核对两块板的在线状态、固件版本、动作就绪和收音状态。
2. 在「传感器汇总」查看环境读数与三轴加速度，在「视频和感知」检查视频预览和本人登记。
3. 分别触发 OLED、舵机和提示音，确认每个动作的回执。
4. 运行语音自检，主板播放两条固定测试语音，摄像头板收音，本机识别并报告意图、词数和耗时。 [语音自检](voice.zh-CN.md#固定播报与收音)

## 离线评估

| 评估 | 数据 | 指标 | 入口 |
| --- | --- | --- | --- |
| 决策模型 | vignettes-v2 合成情景卡，四个固定测试集 | 准确率、宏 F1、逐类召回、误打扰、漏建议、耗时 | [模型选型](model-selection.zh-CN.md) |
| 决策路线初筛 | vignettes-v1 的 60 张合成情景卡 | 10 个种子的折外指标、条件敏感性、延迟与内存 | [vignettes-v1 路线比较](../experiments/route-compare/REPORT.zh-CN.md) |
| 个人适配器 | 合成用户模拟，8 个种子 | 动作一致率、宏 F1、误打扰、漏提醒、对数损失、学习曲线 | [个人适配器结果](../data/personas-v1/RESULTS.zh-CN.md) |
| 语音意图 | [`voice-intent-holdout.json`](../tests/data/voice-intent-holdout.json)，120 句英文 | 指令准确率、闲聊误触发率、分路径耗时 | [英文语音意图模型](voice.zh-CN.md#英文语音意图模型) |
| 感知状态与表情 | 本机采集的带标签片段 | 各状态与表情的逐类结果 | [感知评估](perception.zh-CN.md#本机视频预览与无窗口运行) |

语音意图评估集覆盖十个指令意图各 10 句和 20 句闲聊。评估脚本在运行前检查评估句与训练示例没有重复。
