[English](README.md) · 简体中文

# vignettes-v1 合成情景卡

60 张合成情景卡片由同一人逐张标注，用于模型初筛。

## 文件

- `cards-labeled.jsonl`：每行一张卡片，含条件和标注。
- `gen.py` 使用固定随机种子生成卡片条件。运行 `python3 gen.py out.jsonl` 可重现条件，标注另由人工写入。

## 字段

| 字段 | 含义 | 取值 |
|---|---|---|
| `state` | 稳定后的用户状态 | `engaged`、`pause`、`uncertain`、`away` |
| `pause_s` | 已停顿秒数，仅 `pause` 有 | 15、45、120 |
| `energy` | 最近一次精力自评 | `ok`、`low`、`none`（没有） |
| `co2` | CO₂ | `normal`、`high`、`high_rising` |
| `goal_min` | 本段目标时长 | 25、45 |
| `elapsed_min` | 已连续学习 | 3 到 80 |
| `habit_min` | 个人惯常的一段时长 | 25、40、60 |
| `declines` | 本段已拒绝建议次数 | 0、1、2 |
| `min_since_decline` | 距最近一次拒绝的分钟数 | 2、8、20 或空 |
| `hist_accept` | 过去在类似情境下接受建议的多少 | `high`、`low`、`none`（无记录） |
| `nudged` | 本段是否已发过自查提示 | 0、1 |
| `label` | 标注的动作 | `silent`、`selfcheck`、`short_rest`、`ventilate`、`wrapup` |

## 标注时遵循的判断

- 投入、离座、不确定时一律保持安静。停顿时可考虑动作。
- 刚被拒绝（5 分钟内）保持安静。
- CO₂ 只触发「通风」，不参与判断累不累。CO₂ 在上升时，任何停顿都可以建议通风。CO₂ 仅偏高时，要停顿较长或已过目标时长。
- 已过目标时长的停顿建议休息。精力自评为低时建议收尾。
- 未到目标时，在接近目标且停顿较长，或精力低且停顿很长时建议休息。过去接受得少时采用更严格的条件。
- 本段早期、停顿很长、还没发过自查提示时，发一次自查提示。

标注按卡片逐张给出。例如 v001 接近目标且停顿 15 秒，标为安静。

## 分布

`silent` 40，`ventilate` 10，`short_rest` 5，`wrapup` 3，`selfcheck` 2。
