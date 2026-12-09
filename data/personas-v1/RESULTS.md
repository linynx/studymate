English · [简体中文](RESULTS.zh-CN.md)

# Personal adapter results

**Simulated users.** Numbers are means over 8 seeds with 95% Student t confidence intervals. Each seed contains four non-control user types and one control user type.

## Main result

After 10 sessions, the gate policy lowers the non-control false interruption rate by 56.03 [36.49, 75.56]% relative to the base model (the interval for the ratio is estimated with the delta method over paired seeds). The false interruption rate falls by 4.47 [3.23, 5.72] percentage points, non-control agreement changes by 2.73 [0.14, 5.32] percentage points, and control agreement changes by 0.00 [0.00, 0.00] percentage points.

## Session 11 predictions

### Four non-control user types, pooled

| Method | Accuracy (%) | Macro F1 (%) | False interruptions (%) | Missed reminders (%) | Log loss |
|---|---:|---:|---:|---:|---:|
| Base | 79.33 [74.97, 83.69] | 45.49 [39.56, 51.41] | 7.99 [6.29, 9.69] | 45.97 [38.68, 53.27] | 4.827 [3.295, 6.358] |
| Base + statistics | 79.33 [74.97, 83.69] | 45.49 [39.56, 51.41] | 7.99 [6.29, 9.69] | 45.97 [38.68, 53.27] | 4.825 [3.292, 6.357] |
| Linear | 82.06 [77.75, 86.36] | 48.75 [41.57, 55.93] | 3.51 [1.41, 5.61] | 47.54 [40.00, 55.08] | 3.463 [2.063, 4.862] |
| Residual trees | 79.33 [74.97, 83.69] | 45.49 [39.56, 51.41] | 7.99 [6.29, 9.69] | 45.97 [38.68, 53.27] | 4.750 [3.210, 6.289] |
| Replay gate | 82.06 [77.75, 86.36] | 49.17 [42.44, 55.91] | 3.51 [1.41, 5.61] | 47.54 [40.00, 55.08] | 3.669 [2.058, 5.280] |
| Oracle | 100.00 [100.00, 100.00] | 77.50 [66.78, 88.22] | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] | 0.000 [0.000, 0.000] |

### Control user

| Method | Accuracy (%) | Macro F1 (%) | False interruptions (%) | Missed reminders (%) | Log loss |
|---|---:|---:|---:|---:|---:|
| Base | 83.66 [75.66, 91.66] | 44.03 [33.77, 54.30] | 2.50 [-3.41, 8.41] | 33.75 [19.84, 47.66] | 5.206 [3.073, 7.338] |
| Base + statistics | 83.66 [75.66, 91.66] | 44.03 [33.77, 54.30] | 2.50 [-3.41, 8.41] | 33.75 [19.84, 47.66] | 5.206 [3.074, 7.338] |
| Linear | 83.66 [75.66, 91.66] | 44.03 [33.77, 54.30] | 2.50 [-3.41, 8.41] | 33.75 [19.84, 47.66] | 5.216 [3.111, 7.322] |
| Residual trees | 83.66 [75.66, 91.66] | 44.03 [33.77, 54.30] | 2.50 [-3.41, 8.41] | 33.75 [19.84, 47.66] | 5.206 [3.078, 7.333] |
| Replay gate | 83.66 [75.66, 91.66] | 44.03 [33.77, 54.30] | 2.50 [-3.41, 8.41] | 33.75 [19.84, 47.66] | 5.218 [3.103, 7.333] |
| Oracle | 100.00 [100.00, 100.00] | 57.50 [43.55, 71.45] | 0.00 [0.00, 0.00] | 0.00 [0.00, 0.00] | 0.000 [0.000, 0.000] |

## Learning curves

![Five learning curves from the simulated users](learning-curves.png)

The curves pool the four non-control user types, and the shading is the 95% confidence interval across seeds. Where the hard rules forbid inference, log loss is computed with a point-mass distribution on the quiet that was actually output.

## Reproduction

From the repository root, run `uv run --locked --extra model --extra plots python data/personas-v1/run.py`. Details and learning curves of the simulated users are written to `data/local/personas-v1/`.
