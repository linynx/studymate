English · [简体中文](REPORT.zh-CN.md)

# vignettes-v2 decision model comparison

The experiment uses the vignettes-v2 synthetic scenario cards. Fixed rules generate the labels, and evaluation covers four test sets: in-distribution, boundary, distribution shift and rare actions.

StudyMate uses XGBoost with derived ratio features as its decision base model. On the in-distribution set, this configuration has the highest accuracy in the table, 99.70% (1,994/2,000), a false interruption rate of 0.44% (6/1,363) and a missed suggestion rate of 0% (0/637). Accuracy on the boundary, distribution-shift and rare-action sets is 96.35%, 99.45% and 97.17%. Self-check recall on the rare-action set is 284/300 (94.67%). [Model selection](../../docs/model-selection.md)

## Main table

Each test set cell is accuracy / macro F1. P / R give the numerator/denominator of precision and recall. "Ratios" includes the two duration ratios and whether the target is reached. Per-class precision, recall and confusion matrices on all four sets, and full counts of false interruptions and missed suggestions for each method, are in the details. [Per-class metrics and gap decomposition](results/DETAILS.md)

<!-- outcomes -->

| Method | Features | val accuracy | test | test_boundary | test_shift | test_rare | test lowest recall | test self-check recall | rare self-check P / R | test false interruptions | test missed suggestions |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Majority class | Raw | 66.83% | 68.15% / 0.1621 | 52.40% / 0.1375 | 58.25% / 0.1472 | 28.50% / 0.0887 | 0.00% | 0/11 | 0/0 / 0/300 | 0.00% | 100.00% |
| Majority class | Ratios | 66.83% | 68.15% / 0.1621 | 52.40% / 0.1375 | 58.25% / 0.1472 | 28.50% / 0.0887 | 0.00% | 0/11 | 0/0 / 0/300 | 0.00% | 100.00% |
| Single tree, unlimited depth | Raw | 96.58% | 97.50% / 0.9450 | 91.65% / 0.8720 | 89.70% / 0.8360 | 95.67% / 0.7631 | 81.82% | 9/11 | 281/285 / 281/300 | 1.54% | 3.61% |
| Single tree, unlimited depth | Ratios | 99.33% | 99.15% / 0.9910 | 95.80% / 0.9578 | 98.85% / 0.9829 | 96.50% / 0.7676 | 96.49% | 11/11 | 282/282 / 282/300 | 0.51% | 1.57% |
| Single tree, limited depth | Raw | 96.67% | 96.75% / 0.9389 | 91.40% / 0.8683 | 89.85% / 0.8383 | 95.33% / 0.7601 | 81.82% | 9/11 | 281/285 / 281/300 | 2.20% | 4.55% |
| Single tree, limited depth | Ratios | 99.33% | 99.15% / 0.9910 | 95.80% / 0.9578 | 98.85% / 0.9829 | 96.50% / 0.7676 | 96.49% | 11/11 | 282/282 / 282/300 | 0.51% | 1.57% |
| Random forest | Raw | 97.75% | 98.15% / 0.9750 | 93.25% / 0.9040 | 89.95% / 0.8472 | 93.17% / 0.7413 | 95.83% | 11/11 | 264/264 / 264/300 | 1.54% | 1.88% |
| Random forest | Ratios | 99.25% | 99.10% / 0.9890 | 96.45% / 0.9546 | 98.15% / 0.9770 | 96.83% / 0.7693 | 98.25% | 11/11 | 285/286 / 285/300 | 0.88% | 0.94% |
| XGBoost | Raw | 99.00% | 99.35% / 0.9926 | 95.05% / 0.8973 | 91.85% / 0.8855 | 95.17% / 0.7737 | 98.25% | 11/11 | 272/273 / 272/300 | 0.59% | 0.63% |
| XGBoost | Ratios | 99.83% | 99.70% / 0.9972 | 96.35% / 0.9143 | 99.45% / 0.9957 | 97.17% / 0.7839 | 99.56% | 11/11 | 284/285 / 284/300 | 0.44% | 0.00% |
| HistGradientBoosting | Raw | 99.08% | 99.35% / 0.9653 | 97.35% / 0.9119 | 92.10% / 0.8645 | 88.17% / 0.7386 | 81.82% | 9/11 | 232/235 / 232/300 | 0.59% | 0.63% |
| HistGradientBoosting | Ratios | 99.33% | 99.60% / 0.9658 | 97.85% / 0.8823 | 99.40% / 0.9691 | 91.33% / 0.7502 | 72.73% | 8/11 | 251/253 / 251/300 | 0.29% | 0.63% |
| L2 logistic regression | Raw | 84.92% | 86.65% / 0.7761 | 76.05% / 0.6274 | 81.60% / 0.7354 | 69.33% / 0.4732 | 63.64% | 7/11 | 180/187 / 180/300 | 7.85% | 18.84% |
| L2 logistic regression | Ratios | 86.92% | 89.20% / 0.8258 | 79.30% / 0.6798 | 84.60% / 0.7742 | 70.33% / 0.4876 | 63.64% | 7/11 | 183/190 / 183/300 | 6.38% | 17.43% |
| L2 + bins | Raw | 92.58% | 92.50% / 0.8575 | 83.40% / 0.7646 | 87.15% / 0.8297 | 83.00% / 0.5731 | 72.73% | 8/11 | 230/233 / 230/300 | 5.06% | 9.73% |
| L2 + bins | Ratios | 93.92% | 94.40% / 0.9143 | 86.80% / 0.8223 | 92.10% / 0.8973 | 86.33% / 0.6248 | 81.82% | 9/11 | 242/244 / 242/300 | 3.45% | 9.42% |
| L2 + bins + interactions | Raw | 90.58% | 90.10% / 0.8114 | 77.60% / 0.6128 | 84.50% / 0.7868 | 69.17% / 0.5469 | 63.64% | 7/11 | 153/160 / 153/300 | 6.02% | 13.97% |
| L2 + bins + interactions | Ratios | 93.25% | 92.80% / 0.8451 | 84.30% / 0.7653 | 90.35% / 0.8866 | 72.33% / 0.5837 | 63.64% | 7/11 | 169/179 / 169/300 | 4.33% | 12.87% |
| MLP | Raw | 93.83% | 94.90% / 0.8831 | 87.50% / 0.7929 | 90.95% / 0.8544 | 85.67% / 0.6914 | 81.82% | 9/11 | 229/234 / 229/300 | 2.71% | 8.63% |
| MLP | Ratios | 95.50% | 95.55% / 0.9009 | 88.75% / 0.7968 | 93.05% / 0.8862 | 83.83% / 0.6808 | 72.73% | 8/11 | 219/224 / 219/300 | 3.08% | 6.59% |

<!-- /outcomes -->

### Boundary and value shifts

- For random forest with ratios, the boundary set is 2.65 percentage points below the in-distribution test. After correcting for label shares, the change in within-class recall still contributes −2.69 percentage points. False interruptions on quiet cards rise from 12/1,363 (0.88%) to 49/1,048 (4.68%). Of the 71 boundary errors, 15 are at most two steps from the 15-minute cooldown boundary, 12 at most two steps from the target duration boundary, and 11 at most two steps from the CO₂ slope boundary of 100 ppm/10 minutes. The boundary set deliberately concentrates these turning points, and the change in class composition explains only a small part of the gap. XGBoost with ratios also loses 3.35 percentage points of accuracy on the boundary set, with self-check recall going from 11/11 to 7/12.
- When duration values and state shares shift together, random forest, XGBoost, both single trees and HistGradientBoosting on raw features all drop by about 7 to 8 percentage points. Taking raw random forest as an example, of the −8.20 percentage point gap, class shares contribute −0.15 and within-class recall −8.05. Short break and wrap-up recall fall by 19.2 and 24.2 percentage points. Both clauses compare durations directly. With ratios, random forest rises from 89.95% to 98.15% on the same shifted set, and XGBoost from 91.85% to 99.45%. On the same distribution-shift set, the paired results of the two feature sets show that explicit duration ratios improve accuracy.
- Adding bins to logistic regression raises `test` accuracy for both feature sets. Adding pairwise interactions on top lowers it for both. With ratio features, the three logistic regressions reach 89.20%, 94.40% and 92.80%. Quantile cut points may straddle clause thresholds, and interaction coefficients must be fitted from a limited number of rare samples.
- Each per-method gap above 2 percentage points comes with a decomposition into class shares and per-class recall. The majority-class baseline's gap comes entirely from the change in the share of quiet labels. For the other routes, the explanation can be checked directly against per-class recall and confusion. [Gap decomposition](results/DETAILS.md#combinations-with-an-accuracy-gap-of-more-than-2-percentage-points-relative-to-test)

## Learning curves

Columns are fixed-order prefixes of `train`, and each cell is `val` accuracy / macro F1. Hyperparameters are selected on `val` with 4,800 training cards. The five training prefixes contain 0, 2, 7, 13 and 27 self-check samples.

<!-- learning -->

| Method | Features | 200 | 500 | 1000 | 2000 | 4800 | First point ≥99% |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Single tree, unlimited depth | Raw | 83.00% / 0.5764 | 87.75% / 0.6703 | 91.25% / 0.7772 | 93.83% / 0.8653 | 96.58% / 0.9198 | Not reached |
| Single tree, unlimited depth | Ratios | 86.83% / 0.6267 | 94.00% / 0.7753 | 96.00% / 0.8654 | 96.67% / 0.9122 | 99.33% / 0.9765 | 4800 |
| Single tree, limited depth | Raw | 83.00% / 0.5764 | 87.75% / 0.6703 | 91.25% / 0.7772 | 93.58% / 0.8656 | 96.67% / 0.9209 | Not reached |
| Single tree, limited depth | Ratios | 86.83% / 0.6267 | 94.00% / 0.7753 | 96.00% / 0.8654 | 96.67% / 0.9122 | 99.33% / 0.9765 | 4800 |
| XGBoost | Raw | 86.33% / 0.6319 | 90.25% / 0.6924 | 95.00% / 0.8446 | 97.08% / 0.9013 | 99.00% / 0.9703 | 4800 |
| XGBoost | Ratios | 87.92% / 0.6581 | 92.83% / 0.7314 | 96.92% / 0.8509 | 99.25% / 0.9589 | 99.83% / 0.9983 | 2000 |
| L2 logistic regression | Raw | 82.17% / 0.5833 | 84.92% / 0.6739 | 84.33% / 0.6756 | 85.08% / 0.7320 | 84.92% / 0.7439 | Not reached |
| L2 logistic regression | Ratios | 85.00% / 0.6515 | 86.33% / 0.7171 | 86.58% / 0.7279 | 87.08% / 0.7622 | 86.92% / 0.8026 | Not reached |
| L2 + bins + interactions | Raw | 80.58% / 0.5006 | 84.42% / 0.5933 | 85.42% / 0.6313 | 87.83% / 0.7689 | 90.58% / 0.8466 | Not reached |
| L2 + bins + interactions | Ratios | 81.92% / 0.5738 | 89.17% / 0.6860 | 89.92% / 0.7434 | 91.00% / 0.7765 | 93.25% / 0.8796 | Not reached |

<!-- /learning -->

XGBoost with ratios reaches 96.92% validation accuracy with 1,000 training cards and 99.25% with 2,000. XGBoost on raw features and both single trees with ratios reach 99% at the 4,800-card point.

## Five-seed robustness

The main table uses seed 42. The results below fit random forest and XGBoost with seeds 43–47 and report the mean and population standard deviation of accuracy on each test set. [Main evaluation record](results/evaluation.json) · [Five-seed record](results/robustness.json)

<!-- robustness -->

| Method | Features | test | test_boundary | test_shift | test_rare |
| --- | --- | --- | --- | --- | --- |
| Random forest | Ratios | 99.230% ± 0.024 pp | 96.260% ± 0.244 pp | 98.510% ± 0.097 pp | 97.233% ± 0.501 pp |
| XGBoost | Ratios | 99.700% ± 0.000 pp | 96.350% ± 0.000 pp | 99.450% ± 0.000 pp | 97.167% ± 0.000 pp |

<!-- /robustness -->

## Deployment size, latency and fit time

Apple M3 Max, macOS 27.2.1, Python 3.12.11, with the compute libraries and estimators limited to a single thread. One dictionary card is passed per call, including preprocessing and model prediction and excluding file reads, model loading and serialization. The first 100 validation cards are used in rotation: 50 warm-up calls, then the median of 501 calls. Model size is the uncompressed joblib file including preprocessing. Training time counts only one final fit on 6,000 cards, not the hyperparameter search.

<!-- costs -->

| Method | Features | Model (bytes) | Median latency (µs) | Final fit (s) |
| --- | --- | --- | --- | --- |
| Majority class | Raw | 816 | 16.58 | 0.0035 |
| Majority class | Ratios | 816 | 16.83 | 0.0053 |
| Single tree, unlimited depth | Raw | 37,347 | 572.08 | 0.0209 |
| Single tree, unlimited depth | Ratios | 19,491 | 575.71 | 0.0266 |
| Single tree, limited depth | Raw | 33,603 | 570.25 | 0.0210 |
| Single tree, limited depth | Ratios | 19,491 | 574.71 | 0.0267 |
| Random forest | Raw | 3,139,466 | 2319.71 | 0.6534 |
| Random forest | Ratios | 1,484,650 | 2331.58 | 0.7364 |
| XGBoost | Raw | 2,565,816 | 728.46 | 0.5043 |
| XGBoost | Ratios | 583,563 | 626.62 | 0.1431 |
| HistGradientBoosting | Raw | 1,051,673 | 2159.04 | 0.5561 |
| HistGradientBoosting | Ratios | 822,921 | 2177.96 | 0.5502 |
| L2 logistic regression | Raw | 4,938 | 718.42 | 0.0718 |
| L2 logistic regression | Ratios | 5,162 | 722.92 | 0.0608 |
| L2 + bins | Raw | 7,649 | 516.21 | 0.0964 |
| L2 + bins | Ratios | 8,977 | 524.71 | 0.0944 |
| L2 + bins + interactions | Raw | 84,369 | 614.83 | 0.2471 |
| L2 + bins + interactions | Ratios | 127,201 | 621.08 | 0.2124 |
| MLP | Raw | 77,962 | 740.08 | 2.4721 |
| MLP | Ratios | 52,474 | 744.62 | 2.0144 |

<!-- /costs -->

Random forest with ratio features has **100 trees, a maximum depth of 14 and 13,830 nodes in total**. It has been exported as a standard-library Python decision function that includes preprocessing: 14,076 lines, 455,183 bytes. Compared item by item on the same 2,000 `test` cards, 2,000/2,000 outputs match the original model. The function's median single-card latency on this machine is 48.08 µs, against 2,331.58 µs for the original scikit-learn pipeline. [Pure Python decision function](results/exported_tree.py)

## Random forest errors

The reference labeling program is used to examine random forest errors on the in-distribution and boundary test sets. For each candidate numeric threshold, one field is set on either side of the boundary. Boundaries that can flip between the original label and the predicted label are kept, and errors are grouped by the fewest field steps needed to cross. Field ranges are in data units: the step for engaged share is 0.01, and the step for integer seconds, minutes and ppm is 1. Within two steps counts as "near"; the rest are kept as "far". This reflects one condition in the clause counterfactuals that can explain the label difference. Candidates that involve several clauses, card IDs and raw fields are all attached to the records. [Per-card errors and thresholds](results/error_analysis.jsonl)

<!-- errors -->

| Error group | test | test_boundary |
| --- | --- | --- |
| Far · R1b 15-minute cooldown | 9 | 11 |
| Far · R2 10-second pause | 1 | 1 |
| Far · R3/R4/R5a target duration reached | 1 | 4 |
| Far · R5b 1.5× usual duration | 1 | 0 |
| Far · R5c/R5d 90-second pause | 1 | 0 |
| Far · R5d 10 minutes studied | 0 | 2 |
| Near · R1b 15-minute cooldown | 0 | 15 |
| Near · R2 10-second pause | 0 | 1 |
| Near · R3/R4/R5a target duration reached | 3 | 12 |
| Near · R4 CO₂ 1400 ppm | 0 | 4 |
| Near · R4 CO₂ slope 100 ppm/10 min | 1 | 11 |
| Near · R4/R5b/R5c 45-second pause | 0 | 2 |
| Near · R5c 85% of target duration | 0 | 2 |
| Near · R5c/R5d 90-second pause | 0 | 4 |
| Near · R5d 10 minutes studied | 1 | 1 |
| Near · R6 120-second pause | 0 | 1 |
| Total | 18 | 71 |

<!-- /errors -->

Among the in-distribution errors, 9 can connect the two labels by crossing the R1b cooldown boundary, but all are several steps from it. For example, `e00462` is only 10 minutes past two rejections; the program labels it quiet and the model gives a short break. On the R1b condition, the boundary set has 15 near errors and 11 far errors. The grouping is based on the clause output after the condition changes.

## Data and execution conventions

- Follows the [experiment design](../../data/vignettes-v2/EXPERIMENT.md). Fixed 4,800 `train` cards, 1,200 `val` cards, and four test sets of 2,000 / 2,000 / 2,000 / 600 cards. Training and parameter selection use `train` and `val`.
- Each method is fitted on the fixed `train` and compared on `val`. The configuration with the smallest total validation shortfall is chosen, with ties broken by macro F1 and then accuracy. The shortfall is the sum of positive gaps: accuracy below 99%, any class recall below 95%, self-check precision and recall below 95%, and false interruptions above 1%; the self-check metrics use `val` self-check as a proxy. All search ranges are fixed in the code. Per feature set: majority class 1, the two single trees 2 and 12, random forest 12, XGBoost 18, HistGradientBoosting 12, raw logistic regression 6, bins 15, bins and interactions 15, MLP 12 configurations. No method has more than 36 configurations in total. [Search ranges](compare.py) · [All validation comparisons](results/tuning.csv) · [Locked configurations](results/selection.json)
- Missing numeric values are represented by the training median and a missing indicator; unbinned numeric values for logistic regression and the MLP are then standardized. Binning uses only candidates of 5, 10 and 20 equal-frequency quantiles of the non-missing values in the fitting subset, with a separate indicator for missing values and duplicate cut points merged. Interactions are pairwise products of the one-hot and binned columns, keeping main effects. All categorical fields are one-hot encoded. Both feature sets use the default five-class decision, with no separately tuned probability thresholds. Training and feature construction do not use the labeling program.
- Each configuration is refitted on `train + val` and makes one main prediction on each of the four test sets. Retraining robustness and the exported function's agreement are computed separately. The denominator of false interruptions is true quiet, and the denominator of missed suggestions is true suggestions. Macro F1 is always averaged over five classes. A single metric with a zero denominator is marked undefined in the per-class tables, and the class F1 counts as 0 in the average. The self-check set has no true wrap-up samples.
- Both MLPs are reported with an iteration cap of 500. The other gradient boosting method is scikit-learn HistGradientBoosting.

The SHA-256 checksums of the fixed data and labeling rules are below.

```text
f592bab353e2a12c62e4d171489f7cad0ab46c3d001976738df361d2938dd360  test.jsonl
14cc4b6f9cc58c8954e2d0f46ed43a67b39b9e84d5f3e5f502c69f755b09a8aa  test_boundary.jsonl
7db15341837e313e2094cd55b4bea7dc3012622b3d3e9af806838f727a3a6037  test_rare.jsonl
265e59253ddb86e215c3e5bd6cd0b2e40543dcf42eb7051824f03f1dd6025470  test_shift.jsonl
bd34587a296f3f6231bee42b1f87e9b506e362457d243e614969cd7c6f6efd02  train.jsonl
53f6be83255cea6a12482d5be14d978ecfa0e132e76e9327066e0dfabfca44df  val.jsonl
974d35a8a82738c3e4653cfbcf7f15d2dfcfb5fb2adb5c6f15bce49fa21e99ce  rubric.py
```

## Reproduction

Use Python 3.12 and uv. On macOS, XGBoost needs `libomp`. Run the following commands from the repository root. They rebuild the same data splits in `.scratch/` in the experiment directory and generate a checksum list for this input.

```sh
cd experiments/route-compare-v2
SOURCE='../../data/vignettes-v2'
DATA='.scratch/vignettes-v2'
OUT='.scratch/replay'
MODELS='.scratch/replay-models'
uv sync --locked
mkdir -p "$DATA"
uv run --locked python "$SOURCE/gen.py" "$DATA"
cp "$SOURCE/gen.py" "$SOURCE/rubric.py" "$DATA/"
(cd "$DATA" && shasum -a 256 *.jsonl rubric.py gen.py > SHA256SUMS)
uv run --locked python compare.py train --data "$DATA" --results "$OUT" --models "$MODELS"
uv run --locked python compare.py evaluate --data "$DATA" --results "$OUT" --models "$MODELS"
uv run --locked python compare.py robustness --data "$DATA" --results "$OUT" --models "$MODELS"
uv run --locked python analyze_errors.py --data "$DATA" --results "$OUT"
```
