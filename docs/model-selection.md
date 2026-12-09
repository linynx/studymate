English · [简体中文](model-selection.zh-CN.md)

# Real-time decision model

This document covers the problem definition, features, candidate models, experiment design, results and the reasons for the choice of the real-time decision model, along with the design and evaluation of the personal adapter. The service uses an XGBoost base model with derived ratio features, plus a personal adapter that goes live through a replay gate. Its place in the system is in [Architecture](architecture.md).

## Problem definition

At a pause in a study session, the service makes one five-class decision: stay quiet, ventilate, short break, wrap up or self-check. The input is a structured scenario card: stable state, pause length, engaged share over the last 10 minutes, energy self-report, CO₂ and its 10-minute change, target duration, time studied, usual duration, rejections this session and minutes since the last rejection, past acceptance, and whether a self-check prompt has been sent this session. Field definitions are in the [vignettes-v2 data description](../data/vignettes-v2/README.md#fields).

The two kinds of error cost differently. A false interruption is a suggestion when the card calls for quiet, which interrupts study. A missed suggestion is quiet when the card calls for a reminder. Evaluation reports both. The denominator of the false interruption rate is the cards that call for quiet; the denominator of the missed suggestion rate is the cards that call for a reminder.

The decision path must also meet three conditions: it runs locally on the laptop, the same input gives the same output, and it outputs class probabilities for logging, replay and the personal adapter.

## Data

The model is trained and evaluated on the vignettes-v2 synthetic scenario cards. Cards are produced by the fixed-seed generator [`gen.py`](../data/vignettes-v2/gen.py), and labels come from the ordered rules R0–R7 in [`rubric.py`](../data/vignettes-v2/rubric.py). The fixed splits are below. No two sets share a card with identical conditions. [Experiment design](../data/vignettes-v2/EXPERIMENT.md)

| Set | Cards | Use |
| --- | ---: | --- |
| `train` | 4,800 | Fitting |
| `val` | 1,200 | Tuning and feature comparison |
| `test` | 2,000 | In-distribution holdout, reports the main result |
| `test_boundary` | 2,000 | Adjacent conditions on both sides of rule thresholds |
| `test_shift` | 2,000 | Shifted target and usual duration values and state ratios |
| `test_rare` | 600 | 300 self-check scenarios and 300 similar non-self-check scenarios |

Of the 6,000 training and validation cards, only 38 are self-check, about 0.6%. The rare-action set compares self-check precision and recall specifically.

## Features

Each method is evaluated with two feature sets, forming a paired comparison.

- Raw set: card fields, one-hot categories and missing indicators.
- With derived ratios: adds the ratio of time studied to target duration, the ratio of time studied to usual duration, and whether the target is reached.

Feature construction does not import the labeling rules. Binning cut points come from training-data quantiles, independent of the rule thresholds.

## Candidate models and experiment design

Candidates are a majority-class baseline, a single decision tree (unlimited and limited depth), random forest, XGBoost, HistGradientBoosting, L2 logistic regression, logistic regression with quantile binning, the same plus pairwise interactions, and a small multilayer perceptron.

1. Fit on `train` and select hyperparameters on `val`. The search ranges are written in advance in [`compare.py`](../experiments/route-compare-v2/compare.py), with at most 18 configurations per method per feature set, so that no method wins by more tuning.
2. After selection, refit once on `train` plus `val`.
3. Evaluate each final model once on each of the four test sets.
4. Learning curves fit on the first 200, 500, 1,000, 2,000 and 4,800 cards of `train` and report only on `val`.
5. Robustness: refit random forest and XGBoost with ratios on 5 extra seeds each.
6. Cost: record model file size, the median per-card preprocessing and prediction time, and the final fit time.

## Results

The table below shows the seven main candidates with derived ratio features. The false interruption rate is from the in-distribution test set. Accuracy, macro F1, per-class metrics and confusion matrices for all 20 configurations are in the [full comparison report](../experiments/route-compare-v2/REPORT.md) and the [per-class details](../experiments/route-compare-v2/results/DETAILS.md).

| Model | In-distribution test | Boundary test | Distribution-shift test | Rare-action self-check recall | False interruption rate |
|---|---|---|---|---|---|
| XGBoost | 99.70% | 96.35% | 99.45% | 284/300 | 0.44% |
| Random forest | 99.10% | 96.45% | 98.15% | 285/300 | 0.88% |
| Single decision tree | 99.15% | 95.80% | 98.85% | 282/300 | 0.51% |
| Histogram gradient boosting | 99.60% | 97.85% | 99.40% | 251/300 | 0.29% |
| Small multilayer perceptron | 95.55% | 88.75% | 93.05% | 219/300 | 3.08% |
| Logistic regression with binning | 94.40% | 86.80% | 92.10% | 242/300 | 3.45% |
| Logistic regression | 89.20% | 79.30% | 84.60% | 183/300 | 6.38% |

![Accuracy of each model on vignettes-v2 synthetic scenarios](figures/fig1_accuracy_by_testset.png)

![False interruption and missed suggestion rates on the vignettes-v2 in-distribution synthetic test set](figures/fig4_error_rates.png)

![XGBoost confusion matrices on the vignettes-v2 in-distribution and boundary synthetic test sets](figures/fig5_confusion_xgboost.png)

### Paired evaluation of derived ratio features

Swapping feature sets for the same method makes the largest difference on the distribution-shift set. The short break and wrap-up clauses compare durations directly. When duration values change, tree models on raw features must relearn where the thresholds sit, while ratio features give this relationship directly.

| Method | Raw features | With derived ratios |
| --- | ---: | ---: |
| XGBoost | 91.85% | 99.45% |
| Random forest | 89.95% | 98.15% |

![Paired evaluation of the two feature sets on vignettes-v2 synthetic scenarios](figures/fig2_ratio_features.png)

### Learning curves

XGBoost with ratios reaches 96.92% validation accuracy with 1,000 training cards and 99.25% with 2,000, the earliest of the ten configurations in the learning curve comparison to reach 99%. XGBoost on raw features and both single trees with ratios reach 99% at 4,800 cards.

![Validation learning curves on vignettes-v2 synthetic scenarios](figures/fig3_learning_curve.png)

### Robustness, size and latency

Refit with seeds 43–47, XGBoost with ratios has the same accuracy as the main result on all four test sets, with a standard deviation of 0. Under the same conditions, random forest's in-distribution accuracy is 99.230% ± 0.024 pp.

On an Apple M3 Max with Python 3.12.11 and a single thread, one card is passed per call, including preprocessing and model prediction. After 50 warm-up calls, the median of 501 calls is taken.

| Method (with ratios) | Model file (bytes) | Median per card (µs) | Final fit (s) |
| --- | ---: | ---: | ---: |
| XGBoost | 583,563 | 626.62 | 0.1431 |
| Random forest | 1,484,650 | 2,331.58 | 0.7364 |
| Histogram gradient boosting | 822,921 | 2,177.96 | 0.5502 |

## Why XGBoost

The service uses XGBoost with derived ratio features as the base model for the reasons below. All numbers come from the vignettes-v2 synthetic scenario cards.

- In-distribution accuracy is 99.70% (1,994/2,000), the highest of seven candidates.
- Distribution-shift accuracy is 99.45%, the highest of seven candidates.
- In-distribution missed suggestions are 0/637. False interruptions are 6/1,363 (0.44%).
- On the rare-action set, self-check recall is 284/300 and self-check precision is 284/285.
- Results on five extra seeds match the main result.
- The model file is 583,563 bytes, the median per-card time is 626.62 µs and the final fit takes 0.14 seconds, which suits running resident on the laptop and retraining locally.

The service's model uses a maximum depth of 3, 120 trees and a learning rate of 0.12. The class order and feature order are recorded in the [model card](../models/decision/xgboost-mvp-card.json), which also records the SHA-256 of the training data.

### Comparison with the language-model route

On the 60 synthetic scenario cards of vignettes-v1, a screening compared hand-written rules, logistic regression, gradient-boosted trees, TabPFN v2 and the local 0.8B language-model judge Kev-0.8B. Kev-0.8B reaches 10.0% accuracy, makes false interruptions on 39 of the 40 cards that call for quiet (97.5%), and stays quiet in none of the 10 rejection-cooldown condition tests. Its median warm single judgment takes 47.27 ms, and the service process holds 2,061.8 MiB of resident memory once ready. These results support using a small structured model for real-time decisions and language models for open text tasks. [vignettes-v1 route comparison](../experiments/route-compare/REPORT.md)

## Personal adapter

### Design

With the base model frozen, the personal adapter adds offsets to the logits of the base model's five actions. Features are progress relative to the usual duration, CO₂ state, energy, interaction mode, tired expression and time of day. After each session, the service fits two candidates:

- Linear offset: L2 coefficient 1.0, each coefficient clipped to ±2.0.
- Residual tree: XGBoost, depth 2, 8 rounds, learning rate 0.15.

Sample weights decay with a 14-day half-life. Both candidates and the current version are replayed on the same set of past feedback. A candidate passes the replay gate only if neither its weighted log loss nor its number of false interruptions is higher than the current version's, and among passing candidates, the one with the lowest log loss goes live. The implementation is in [`personal_adapter.py`](../src/studymate/agent/personal_adapter.py). Version, comparison and rollback endpoints are in the [service contract](dashboard-service-contract.md#personal-decision-model-versions).

### Simulated users

The adapter is evaluated with simulated users. Each seed (4101–4108) generates five users: deep focus, short cycle, air sensitive, evening fatigue, and a control user who follows the labeling rules. Each user has 41 sessions. Responses flip with probability 15% and are missing with probability 20%. The comparison covers the base model, base model plus statistics, linear offset, residual tree, the replay gate and a hidden-preference upper bound. The main result is session 11, after learning from 10 sessions. [Experiment design](../data/personas-v1/EXPERIMENT.md)

Pooled over the four non-control user types, mean over 8 seeds with 95% confidence intervals:

| Method | Action agreement | False interruption rate | Log loss |
|---|---:|---:|---:|
| Base model | 79.33% [74.97, 83.69] | 7.99% [6.29, 9.69] | 4.827 |
| Linear offset | 82.06% [77.75, 86.36] | 3.51% [1.41, 5.61] | 3.463 |
| Residual tree | 79.33% [74.97, 83.69] | 7.99% [6.29, 9.69] | 4.750 |
| Replay gate | 82.06% [77.75, 86.36] | 3.51% [1.41, 5.61] | 3.669 |

The replay gate policy lowers the false interruption rate by 56.03% [36.49, 75.56] relative to the base model and raises action agreement by 2.73 percentage points. The control user's action agreement changes by 0.00 percentage points. The experiment set two criteria in advance: the non-control false interruption rate falls by at least 30% relative with agreement above the base model, and the control user's agreement drops by at most 1 percentage point. Both are met.

![Five learning curves from the simulated users](../data/personas-v1/learning-curves.png)

Full tables, control user results and notes on the learning curves are in [Personal adapter results](../data/personas-v1/RESULTS.md).

## Reproduction

Run from the repository root. On macOS, XGBoost needs `libomp`.

| Goal | Command |
| --- | --- |
| Train the service base model | `uv run --locked --extra model sm model train` |
| Rebuild the figures on this page | `uv run --project experiments/route-compare-v2 --locked --extra plots python experiments/route-compare-v2/plots.py` |
| Rerun the model comparison | See [the reproduction section of the full comparison report](../experiments/route-compare-v2/REPORT.md#reproduction) |
| Rerun the simulated users | `uv run --locked --extra model --extra plots python data/personas-v1/run.py` |

[Training and versions](development.md#model-training)
