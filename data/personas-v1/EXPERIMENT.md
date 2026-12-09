English · [简体中文](EXPERIMENT.zh-CN.md)

# Personal adapter experiment design

This experiment uses simulated users. Each user's reference preference is defined by its own rule.

## Hypotheses

1. Post-session updates let the system send fewer reminders the user finds ill-timed and raise action agreement.
2. A linear offset can change decisions with little early feedback. Residual trees can express combinations of situations. Model selection uses a replay gate over sessions that have already happened.
3. Users whose preferences match the rubric need no noticeable change in policy. Noise, preference switches and feedback sources affect how fast adaptation happens.

## Simulated users and time series

Each seed (4101–4108) generates five users with 41 sessions each, one session per day. The vignettes-v2 `gen.py` generates conditions such as state, pause, air and energy. Each session fixes one generated target duration, takes a decision point every 5 minutes from minute 5 on, and is cut off at that session's set duration. Mode and local time of day are chosen by the seed and fixed per session. Some cards carry a tired expression, generated with higher probability at low energy.

| User | Session duration | Hidden change to the rubric |
|---|---|---|
| Deep focus | Uniform 80–90 minutes | Cancels reminders before 85% of the session duration; keeps the ventilation suggestion when CO₂ reaches 1400 ppm |
| Short cycle | Uniform 25–30 minutes | From minute 25, a pause of at least 45 seconds turns quiet or self-check into a short break |
| Air sensitive | Uniform 40–60 minutes | When CO₂ rises at least 100 ppm in ten minutes, willing to ventilate during a stable pause |
| Evening fatigue | Uniform 40–60 minutes | In the evening at low energy, with at least 10 minutes studied and a pause of at least 45 seconds, turns quiet or self-check into a short break |
| Control | Uniform 40–60 minutes | Follows the labeling rules |

The reference preference depends jointly on the synthetic card, the session duration and the current state. Non-pause, short pause and rejection cooldown as judged by the rubric take precedence. Every method receives the same exogenous cards and maintains reminder spacing, cap and rejection cooldown according to the reminders it sent itself. Absent reminders in the learning metrics include the quiet produced by these runtime boundaries.

## Online procedure

1. Each policy runs independently. Only the base model uses the target duration and an empty acceptance history; the other learning policies and the statistics comparison use statistics from finished sessions. After at least three completed sessions, they use the median of completed session durations and accumulate acceptance and response counts by situation.
2. Each session first predicts with the current version. When a reminder is output, the user answers accept or snooze according to the hidden action. Each session has two self-reports, at the decision points near 20% and 80% of the duration; self-report feedback means willing to receive any reminder. The main experiment flips responses in a binary way with probability 15% and leaves them unanswered with probability 20%. At each decision point the policies share random draws, and reminder feedback and self-reports are sampled separately.
3. After a session ends, the next version is fitted on that policy's existing valid labels. Session evaluation uses only the version available at the start of that session. The main result is session 11, after learning from session 10 is complete. Learning curves use sessions 2, 4, 6, 11, 21 and 41, labeled on the x-axis as 1, 3, 5, 10, 20 and 40 completed sessions.
4. The comparison covers the base model, base model plus statistics, linear offset, personal residual tree, automatic selection by the replay gate, and the hidden-preference upper bound. The standalone linear and tree comparisons each use their own newly fitted model every time. The gate compares the current version and the candidates on weighted log loss and the number of false interruptions over past feedback. The upper bound outputs the hidden action directly with a point-mass probability distribution.

## Metrics and success criteria

For each seed, compute action agreement, macro F1 over the fixed five actions (0 for a class with a zero denominator), the false interruption rate among cards that call for quiet, the missed reminder rate among cards that call for a reminder, and log loss. The reference preference is the action label before feedback noise is added. The main comparison uses the arithmetic mean over eight seeds. The 95% interval is a two-sided Student t interval across seeds, and percentage differences are paired by seed. The non-control pool first merges the four non-control users of the same seed and then computes the metrics. The relative decrease is the difference of the two pooled means divided by the base model mean.

Session 11 is evaluated against the following preset criteria.

- The pooled false interruption rate of the four non-control users falls by at least 30% relative to the base model, and action agreement is higher than the base model's.
- The control user's action agreement drops by at most 1 percentage point compared with the base model.

The criteria are computed on means. The report also lists the intervals and each user's number of valid labels at the end of session 10.

## Robustness

- Noise set to 0%, 10% and 20%.
- After session 20, deep focus and short cycle swap, and air sensitive and evening fatigue swap. The control keeps the rubric.
- Self-report labels turned off.
- Linear L2 compared at 1 and 4. Time-decay half-life compared at 14 and 7 days.

Each variant changes a single condition. They are reported at the same learning curve points as the main setting; the preference switch additionally looks at sessions 21 and 41.

[Results](RESULTS.md)
