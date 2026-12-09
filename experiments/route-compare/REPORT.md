English · [简体中文](REPORT.zh-CN.md)

# vignettes-v1 decision model comparison

The evaluation uses the 60 synthetic scenario cards of vignettes-v1. The action distribution is `silent` 40, `selfcheck` 2, `short_rest` 5, `ventilate` 10, `wrapup` 3. Card conditions were sampled independently by a program, and the labels were given by the same person who wrote the judgment criteria.

## Evaluation method

- Items 3, 4, 5 and 7 use the same stratified 5 folds with 10 fixed seeds. For each seed, the 5 test folds are concatenated into 60 out-of-fold (OOF) predictions before the metrics are computed. The main table gives the mean and population standard deviation of each metric over the 10 seeds. Minority classes have fewer than 5 samples, so some test folds contain no `selfcheck` or `wrapup`. Per-fold metrics still use the fixed 5 classes, and precision and recall are 0 when their denominator is zero. Items 1, 2 and 6 use the same batch of predictions to compute metrics on the full set and on the same test folds. Per-fold values and the 50-fold summary are in [metrics.json](results/metrics.json); fold numbers, true labels and predictions are in [predictions.csv](results/predictions.csv).
- The denominator of false interruptions is the number of cards that call for quiet, 40 on the full set. The denominator of missed suggestions is the number of cards that call for any suggestion, 20 on the full set. A suggestion of the wrong type goes into the confusion matrix.
- The hand-written rules were fixed before looking at the results. They handle, in the order listed in the README, pause and rejection gating, ventilation, target duration, early break and self-check. The operational conventions are: "within 5 minutes" includes the boundary; a long pause starts at 45 seconds and a very long pause at 120 seconds; "close" means within 5 minutes of the target; "early" means the first half of the target duration; reaching the target exactly counts as reached. Before the target with low past acceptance, an early break is suggested only when both "close to the target with a long pause" and "low energy with a very long pause" hold. Past acceptance is used to decide whether to suggest an early break.
- L2 multinomial logistic regression uses `lbfgs` and `C=1`, with one-hot categories; numeric values are imputed with the training-fold median, missing indicators are kept, and then values are standardized. Gradient-boosted trees use scikit-learn's default `GradientBoostingClassifier` with the same imputation and encoding, keeping numeric values on their original scale. TabPFN uses the single public v2 classification checkpoint, MPS and the library's default inference configuration; numeric missing values are kept, and categories are encoded per training fold and marked as categorical features. Item 7 adds the 5 probabilities returned by Kev, in action order, to item 3 and standardizes them within the training fold. No model input includes the card ID, the label or the annotator.
- Kev uses the same English `choice` question and the five README judgments for every card. The state text first gives a level word for numeric values such as durations and counts, then keeps the raw value. Levels use the duration and pause conventions above. Requests and the five probabilities are all processed locally. Kev-0.8B uses Kev 1.0, the adapter and the matching Qwen3.5-0.8B-Base. [Model fetch script](fetch_kev.py)

## Main table

All values are percentages. The five action columns are all "precision / recall".

| Method | Basis | Accuracy | Macro F1 | False interruptions | Missed suggestions | silent | selfcheck | short_rest | ventilate | wrapup |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 Majority class | Full set 60 | 66.7 | 16.0 | 0.0 | 100.0 | 66.7 / 100.0 | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 | 0.0 / 0.0 |
| 2 Hand-written rules | Full set 60 | 100.0 | 100.0 | 0.0 | 0.0 | 100.0 / 100.0 | 100.0 / 100.0 | 100.0 / 100.0 | 100.0 / 100.0 | 100.0 / 100.0 |
| 3 L2 multinomial logistic regression | 10 OOF runs | 77.3 ± 2.0 | 47.9 ± 5.0 | 7.2 ± 1.7 | 31.0 ± 8.3 | 85.8 ± 3.3 / 92.8 ± 1.7 | 60.0 ± 43.6 / 40.0 ± 30.0 | 15.3 ± 13.4 / 12.0 ± 9.8 | 72.4 ± 8.6 / 75.0 ± 8.1 | 25.0 ± 33.5 / 13.3 ± 16.3 |
| 4 Gradient-boosted trees | 10 OOF runs | 76.3 ± 3.1 | 50.8 ± 5.0 | 11.8 ± 3.4 | 27.5 ± 6.0 | 86.6 ± 2.6 / 88.2 ± 3.4 | 5.0 ± 15.0 / 5.0 ± 15.0 | 48.7 ± 18.3 / 34.0 ± 9.2 | 71.9 ± 8.3 / 68.0 ± 10.8 | 47.7 ± 7.9 / 63.3 ± 10.0 |
| 5 TabPFN v2 | 10 OOF runs | 79.3 ± 1.9 | 42.1 ± 2.2 | 8.5 ± 2.0 | 25.0 ± 6.7 | 88.1 ± 2.8 / 91.5 ± 2.0 | 0.0 ± 0.0 / 0.0 ± 0.0 | 31.2 ± 5.7 / 48.0 ± 13.3 | 81.0 ± 1.5 / 86.0 ± 8.0 | 0.0 ± 0.0 / 0.0 ± 0.0 |
| 6 Kev-0.8B · MLX | Full set 60 | 10.0 | 9.5 | 97.5 | 0.0 | 100.0 / 2.5 | 4.8 / 100.0 | 0.0 / 0.0 | 37.5 / 30.0 | 0.0 / 0.0 |
| 7 L2 logistic regression + Kev probabilities | 10 OOF runs | 80.7 ± 2.0 | 65.2 ± 5.4 | 9.0 ± 1.7 | 25.0 ± 5.0 | 88.0 ± 2.2 / 91.0 ± 1.7 | 100.0 ± 0.0 / 85.0 ± 22.9 | 31.8 ± 9.7 / 34.0 ± 15.6 | 77.6 ± 4.9 / 77.0 ± 9.0 | 55.0 ± 35.8 / 30.0 ± 18.0 |

In the confusion matrices, rows are true actions and columns are predicted actions. Both follow the order `silent, selfcheck, short_rest, ventilate, wrapup`. The full set gives counts; OOF gives the mean ± standard deviation of counts over the repeats.

```text
1 Majority class
       40         0         0         0         0
        2         0         0         0         0
        5         0         0         0         0
       10         0         0         0         0
        3         0         0         0         0
2 Hand-written rules
       40         0         0         0         0
        0         2         0         0         0
        0         0         5         0         0
        0         0         0        10         0
        0         0         0         0         3
3 L2 multinomial logistic regression
37.1±0.7  0.0±0.0  0.5±0.5  1.7±0.6  0.7±0.5
 0.7±0.5  0.8±0.6  0.4±0.5  0.1±0.3  0.0±0.0
 3.0±0.6  0.0±0.0  0.6±0.5  1.1±0.8  0.3±0.5
 2.0±1.0  0.2±0.4  0.3±0.5  7.5±0.8  0.0±0.0
 0.5±0.5  0.0±0.0  2.1±0.7  0.0±0.0  0.4±0.5
4 Gradient-boosted trees
35.3±1.3  0.0±0.0  0.8±0.7  2.5±0.7  1.4±0.7
 1.0±0.8  0.1±0.3  0.7±0.6  0.2±0.4  0.0±0.0
 1.5±0.5  1.0±0.6  1.7±0.5  0.0±0.0  0.8±0.7
 2.5±0.9  0.7±0.6  0.0±0.0  6.8±1.1  0.0±0.0
 0.5±0.7  0.0±0.0  0.6±0.5  0.0±0.0  1.9±0.3
5 TabPFN v2
36.6±0.8  0.0±0.0  1.3±0.8  2.0±0.0  0.1±0.3
 0.5±0.5  0.0±0.0  1.5±0.5  0.0±0.0  0.0±0.0
 2.5±0.8  0.0±0.0  2.4±0.7  0.0±0.0  0.1±0.3
 1.4±0.8  0.0±0.0  0.0±0.0  8.6±0.8  0.0±0.0
 0.6±0.5  0.0±0.0  2.4±0.5  0.0±0.0  0.0±0.0
6 Kev-0.8B · MLX
        1        30         1         5         3
        0         2         0         0         0
        0         5         0         0         0
        0         5         2         3         0
        0         0         3         0         0
7 L2 logistic regression + Kev probabilities
36.4±0.7  0.0±0.0  1.4±0.5  2.0±0.0  0.2±0.4
 0.0±0.0  1.7±0.5  0.3±0.5  0.0±0.0  0.0±0.0
 2.5±0.8  0.0±0.0  1.7±0.8  0.2±0.4  0.6±0.5
 2.2±0.7  0.0±0.0  0.1±0.3  7.7±0.9  0.0±0.0
 0.3±0.5  0.0±0.0  1.8±0.7  0.0±0.0  0.9±0.5
```

## Condition sensitivity

The first 10 `pause` cards by ID each get 5 independent changes. CO₂ switches between rising and normal; if it was high, it becomes rising. Energy switches between low and normal; a missing energy value becomes low. Time studied moves to 1 minute on the other side of the target. The rejection is moved to 2 minutes ago, or to 8 minutes ago if it was already within the cooldown; the count is set to 1 only when a rejection is being created. Past acceptance switches between low and high; no record becomes low. For this part, logistic regression is trained once separately on the 60 original cards, and the sensitivity results are computed separately from the out-of-fold classification evaluation.

Each cell is "actions changed / 10 · in the expected direction / scorable". Scorable directions use the explicit constraints in the README. When CO₂ rises, check the ventilation direction, with the cooldown taking precedence. With normal CO₂ and outside the cooldown, judge break or wrap-up by whether the change crosses the target and by energy. For rejections, check only whether it stays quiet within the cooldown. For past acceptance, check only, before the target, with normal CO₂ and outside the cooldown, whether low acceptance leads to more break suggestions instead of fewer; for this item, keeping the original action counts as the expected direction. All actions and changes without a scorable direction are in [sensitivity.csv](results/sensitivity.csv).

| Single condition change | 2 Hand-written rules | 3 L2 multinomial logistic regression | 6 Kev-0.8B · MLX |
| --- | --- | --- | --- |
| CO₂ | 9/10 · 10/10 | 9/10 · 8/10 | 8/10 · 5/10 |
| Energy | 3/10 · 2/2 | 3/10 · 0/2 | 4/10 · 0/2 |
| Time studied | 6/10 · 5/5 | 4/10 · 3/5 | 4/10 · 1/5 |
| Rejection count and time since last rejection | 7/10 · 10/10 | 4/10 · 7/10 | 2/10 · 0/10 |
| Past acceptance | 1/10 · 3/3 | 2/10 · 3/3 | 3/10 · 1/3 |

## Single-judgment latency, memory and repeatability

Apple M3 Max (64 GiB), macOS 27.2.1, MLX bf16, sequential requests over local loopback HTTP, with state prefix caching off. Warm runs measure the round-trip latency of the 60 original cards, with p95 by linear interpolation. Cold start is timed from launching a new process, with the weights already on disk. RSS is the resident memory of the service process when ready and sampled about every 50 ms. Raw probabilities, latency and the 5 repeat results are in [kev.json](results/kev.json).

| Item | Kev-0.8B · MLX |
| --- | --- |
| Warm single-judgment median | 47.27 ms (60 runs) |
| Warm single-judgment p95 | 48.91 ms |
| Cold start to ready | 3886.48 ms |
| First HTTP judgment after cold start | 1231.46 ms |
| Cold start to first judgment returned | 5122.07 ms |
| Service process RSS when ready | 2061.8 MiB |
| Service process sampled peak RSS | 3079.9 MiB |
| Same input repeated 5 times (v001) | Same action, selfcheck / selfcheck / selfcheck / selfcheck / selfcheck; maximum probability difference 0.000000 |

## Errors and condition comparisons

- The rules get no card wrong, and no card is wrong for every method. The latter is decided by the majority vote over each trained method's 10 out-of-fold runs, with ties broken by the first action in the fixed order. Requiring every out-of-fold prediction to be wrong also gives an empty set.
- The majority class misses 20/20 of the suggestions it should give. Kev interrupts on 39 of the 40 cards that call for quiet, 30 of them judged as self-check, and meets the quiet requirement in none of the 10 rejection-cooldown tests. Warm timing and repeatability are in the table above.
- The default gradient-boosted trees reach 100.0% ± 0.0% accuracy on the training folds, drop to 76.3% ± 3.1% out of fold, and make more false interruptions than plain logistic regression. TabPFN v2 reaches 79.3% out-of-fold accuracy, but over the 10 out-of-fold evaluations its recall for both `selfcheck` and `wrapup` is 0%.
- The hand-written rules serve as the reference and plain logistic regression as the learning baseline. With Kev probabilities added, macro F1 goes from 47.9% to 65.2%, missed suggestions from 31.0% to 25.0%, and false interruptions from 7.2% to 9.0%.
- Results near the thresholds diverge. `v002` has only a 15-second pause, with high CO₂ but the target not reached, and is labeled quiet. The out-of-fold majority vote of all four trained methods says ventilate. When `v021`'s past acceptance is changed from high to low, the rules tighten the early break to a self-check. Logistic regression keeps the break, and Kev moves the other way, from self-check to break. This variant records model output after a condition change.
- The hand-written rules get 60/60 on the 60 synthetic scenario cards labeled one by one.

## Reproduction

The SHA-256 of the [scenario cards](../../data/vignettes-v1/cards-labeled.jsonl) is `184a8fcaf2f2b986b8e63f7e40aa46e558a06ca6c899d7658bfdfe1bd3d94eaa`. The commands below use Python 3.12, locked dependencies, the saved Kev probabilities and a locally downloaded TabPFN v2 classification checkpoint. Set `TAB_CHECKPOINT` to the local path of the TabPFN classification checkpoint. [Kev raw results](results/kev.json)

```sh
cd experiments/route-compare
uv sync --locked --python 3.12 --extra tabpfn
TABPFN_NO_BROWSER=1 HF_HUB_OFFLINE=1 uv run --locked python compare.py \
  --kev results/kev.json --tab-checkpoint "$TAB_CHECKPOINT" --results ../../data/local/vignettes-v1-eval
```

The [model fetch script](fetch_kev.py) and the [Kev measurement script](kev_bench.py) can also recompute Kev's probabilities and latency. Run `uv run --locked python kev_bench.py --help` to see the interpreter and output directory arguments.
