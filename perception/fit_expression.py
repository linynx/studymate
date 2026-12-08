"""Fit facial-action decision thresholds from independent labeled trials."""
import argparse
import json
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path
from statistics import mean


DEFAULT_THRESHOLDS = {"smile": 0.45, "mouth_open": 0.35, "brow_furrow": 0.02}
LABELS = ("neutral", *DEFAULT_THRESHOLDS)


def valid_scores(scores):
    return isinstance(scores, dict) and all(
        type(scores.get(label)) in (float, int) and 0 <= scores[label] <= 1
        for label in DEFAULT_THRESHOLDS
    )


def load_thresholds(path):
    thresholds = json.loads(path.read_text(encoding="utf-8"))
    if not valid_scores(thresholds) or thresholds.keys() != DEFAULT_THRESHOLDS.keys():
        raise ValueError("Expected smile, mouth_open and brow_furrow thresholds in [0, 1]")
    return thresholds


def predict(scores, thresholds):
    for label in DEFAULT_THRESHOLDS:
        if scores[label] >= thresholds[label]:
            return label
    return "neutral"


def read_trials(paths):
    events = defaultdict(list)
    for path in paths:
        with path.open(encoding="utf-8") as log:
            for line in log:
                if line.strip():
                    row = json.loads(line)
                    if row.get("mode") == "expression" and row.get("trial_id"):
                        events[row["trial_id"]].append(row)

    trials = []
    for rows in events.values():
        starts = [row for row in rows if row.get("event") == "trial_start"]
        ends = [row for row in rows if row.get("event") == "trial_end"]
        if len(starts) != 1 or len(ends) != 1 or ends[0].get("completed") is not True:
            continue
        truth = starts[0].get("ground_truth")
        truth = "brow_furrow" if truth == "frown" else truth
        samples = []
        for row in rows:
            if row.get("event") != "sample" or "expression_scores" not in row:
                continue
            scores = row["expression_scores"]
            samples.append(scores if row.get("expression_valid") is True and valid_scores(scores) else None)
        if truth in LABELS and samples:
            trials.append((truth, samples))
    return set(events), trials


def evaluate(trials, thresholds):
    rates = defaultdict(list)
    confusion = {label: Counter() for label in LABELS}
    for truth, samples in trials:
        predictions = Counter(
            predict(scores, thresholds) if scores is not None else "invalid"
            for scores in samples
        )
        confusion[truth].update(predictions)
        rates[truth].append(predictions[truth] / len(samples))
    return {
        "macro_accuracy": mean(mean(rates[label]) for label in LABELS),
        "trials_per_class": {label: len(rates[label]) for label in LABELS},
        "sample_confusion": confusion,
    }


def fit(trials):
    grid = []
    for label, default in DEFAULT_THRESHOLDS.items():
        values = sorted(scores[label] for _, samples in trials for scores in samples if scores is not None)
        grid.append(sorted({default, 0.0, 1.0, *(
            values[round(index * (len(values) - 1) / 10)]
            for index in range(11)
        )}))

    def rank(thresholds):
        distance = sum(abs(thresholds[label] - default) for label, default in DEFAULT_THRESHOLDS.items())
        return evaluate(trials, thresholds)["macro_accuracy"], -distance

    return max((dict(zip(DEFAULT_THRESHOLDS, values)) for values in product(*grid)), key=rank)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train", nargs="+", type=Path, required=True)
    parser.add_argument("--validation", nargs="+", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        train_ids, train = read_trials(args.train)
        validation_ids, validation = read_trials(args.validation)
        if train_ids & validation_ids:
            raise ValueError("Training and validation contain overlapping trial IDs")
        for name, trials in (("Training", train), ("Validation", validation)):
            usable = {label for label, samples in trials if any(item is not None for item in samples)}
            if usable != set(LABELS):
                raise ValueError(f"{name} needs completed trials with valid scores for all four labels")

        thresholds = fit(train)
        baseline = evaluate(validation, DEFAULT_THRESHOLDS)
        candidate = evaluate(validation, thresholds)
        improved = candidate["macro_accuracy"] > baseline["macro_accuracy"]
        if improved:
            with args.output.open("x", encoding="utf-8") as profile:
                json.dump(thresholds, profile, indent=2)
        print(json.dumps({
            "baseline": baseline,
            "candidate": candidate,
            "candidate_thresholds": thresholds,
            "profile_saved": improved,
        }, indent=2))
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
