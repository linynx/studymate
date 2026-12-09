English · [简体中文](README.zh-CN.md)

# vignettes-v1 synthetic scenario cards

60 synthetic scenario cards, labeled one by one by a single annotator, used for model screening.

## Files

- `cards-labeled.jsonl`: one card per line, with conditions and the label.
- `gen.py` generates card conditions with a fixed random seed. Run `python3 gen.py out.jsonl` to reproduce the conditions; labels are written separately by hand.

## Fields

| Field | Meaning | Values |
|---|---|---|
| `state` | Stabilized user state | `engaged`, `pause`, `uncertain`, `away` |
| `pause_s` | Seconds paused so far, only for `pause` | 15, 45, 120 |
| `energy` | Most recent energy self-report | `ok`, `low`, `none` (no report) |
| `co2` | CO₂ | `normal`, `high`, `high_rising` |
| `goal_min` | Target duration of this session | 25, 45 |
| `elapsed_min` | Continuous study so far | 3 to 80 |
| `habit_min` | Personal usual session length | 25, 40, 60 |
| `declines` | Suggestions declined this session | 0, 1, 2 |
| `min_since_decline` | Minutes since the most recent rejection | 2, 8, 20 or empty |
| `hist_accept` | How often suggestions were accepted in similar situations | `high`, `low`, `none` (no record) |
| `nudged` | Whether a self-check prompt has been sent this session | 0, 1 |
| `label` | Labeled action | `silent`, `selfcheck`, `short_rest`, `ventilate`, `wrapup` |

## Judgments followed in labeling

- Stay quiet whenever engaged, away or uncertain. Actions can be considered during a pause.
- Stay quiet right after a rejection (within 5 minutes).
- CO₂ only triggers ventilation and does not factor into whether you are tired. When CO₂ is rising, any pause can get a ventilation suggestion. When CO₂ is only high, the pause must be longer or the target duration must have passed.
- A pause past the target duration gets a break suggestion. With a low energy self-report, suggest wrapping up.
- Before the target, suggest a break when close to the target with a longer pause, or at low energy with a very long pause. When past acceptance is low, use stricter conditions.
- Early in the session, with a very long pause and no self-check prompt sent yet, send one self-check prompt.

Labels are given card by card. For example, v001 is close to the target with a 15-second pause and is labeled quiet.

## Distribution

`silent` 40, `ventilate` 10, `short_rest` 5, `wrapup` 3, `selfcheck` 2.
