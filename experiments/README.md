# Experiments

Two experiments on the information-type classifier, the model whose predictions the tool asks people to confirm.

## Setup

The scripts read three environment variables. No data or model is stored in this folder.

| Variable | Meaning |
|---|---|
| `PIT_TRAIN_CSV` | Training file of the classifier |
| `PIT_TEST_CSV` | Held-out test file |
| `PIT_MODEL_DIR` | Directory of the deployed classifier (config, weights, `label_mapping.json`) |

Both CSV files need the columns `selected_text` (the span) and `label` (its information type).

```bash
cd experiments
../.venv/bin/python exp_a.py     # about 10 seconds
../.venv/bin/python exp_b.py     # about 30 minutes on a laptop GPU
```

Each script prints its results and writes them to `exp_a.json` / `exp_b.json`. The files in this folder are the results of our own runs.

## Experiment A: are errors concentrated in low-confidence predictions?

`exp_a.py` runs the deployed model on the test set (2,696 spans, accuracy 82.3%) and relates correctness to the model's confidence.

| Confidence | Rows | Share | Accuracy |
|---|---|---|---|
| below 0.50 | 18 | 0.7% | 50.0% |
| 0.50 – 0.70 | 231 | 8.6% | 67.1% |
| 0.70 – 0.85 | 68 | 2.5% | 54.4% |
| 0.85 – 0.95 | 709 | 26.3% | 74.3% |
| 0.95 and above | 1,670 | 61.9% | 89.3% |

| Least-confident share reviewed | Share of all errors found | Accuracy if those are corrected |
|---|---|---|
| 10% | 20.3% | 85.9% |
| 20% | 35.0% | 88.5% |
| 30% | 55.6% | 92.1% |

Reviewing by confidence finds errors about twice as fast as reviewing at random. It does not find all of them: 179 of the 477 errors are made with confidence of 0.95 or more.

## Experiment B: does feedback on low-confidence predictions improve the model?

`exp_b.py` simulates the feedback loop. The unique test spans are split in half: a pool that stands in for new policies, and an evaluation set the model never trains on. The deployed model predicts the pool, `k` spans are shown to simulated users, the model is fine-tuned on their answers together with 1,000 examples replayed from the original training data, and it is evaluated on the other half. The split is repeated three times.

Two things vary:

- **Selection**: the `k` least-confident predictions, or `k` at random.
- **Answer type**: the correct type (`label`), or only whether the model's guess is right (`yesno`).

Change in accuracy against the deployed model, in percentage points, mean of three splits (the three values in brackets):

| k | Selection | Correct type | Yes / no only |
|---|---|---|---|
| 50 | least confident | +0.4 (−0.4, +0.4, +1.3) | +0.2 (−0.8, +0.1, +1.5) |
| 50 | random | −0.5 (−1.3, −1.1, +0.8) | −0.8 (−1.6, −1.4, +0.4) |
| 100 | least confident | +2.0 (+1.3, +1.1, +3.6) | +0.6 (+0.3, +0.7, +0.8) |
| 100 | random | +0.4 (−0.8, +0.3, +1.6) | −0.1 (−0.5, −1.1, +1.5) |
| 200 | least confident | +2.2 (+1.3, +1.5, +3.7) | −0.5 (+0.2, −0.8, −0.9) |
| 200 | random | +1.4 (+1.1, 0.0, +3.1) | −0.1 (−0.5, 0.0, +0.1) |

Fine-tuning on the replayed training data alone, with no feedback, changes accuracy by −1.6 points on average.

Selecting by confidence and collecting the correct type is the only combination that helps in all three splits at k = 100 and k = 200. Yes / no answers alone do not help, which is why the quiz asks a follow-up question after a "no".

## Limitations

- The gains are small and each configuration was run once per split, so the spread across splits is of the same size as the effect.
- Simulated users always answer correctly.
- The evaluation sets hold about 450 unique spans each, and training settings were not tuned.
- Half of the test rows have a span text that also occurs in the training file.
- Some spans carry different labels in different rows of the test set, which caps the accuracy any model can reach from the span text alone at 94.0%.
