# Compare a method with our human annotations

> The present code is developed during a contest called « HI!CKATHON » organized at the request of HEC Paris and Institut Polytechnique de Paris, in the context of the Hi ! PARIS Center.

A small tool to check, **before spending a leaderboard submission**, whether a method ranks parliamentary speeches the way humans do.

Two team members independently rated a sample of texts for valence and arousal (1–9 scale). On our first submissions, the correlation with these human ratings was a good guide to the real score: for arousal, a method correlated at 0.65 with humans reached a real correlation of about 0.605 with the hidden target.

## ⚠️ Rule n°1: predict on the TRAIN set
All 420 annotated texts come from the **train set** (ids 0 to 869,895). A leaderboard submission file (test ids ≥ 869,896) **cannot** be compared, and the script will refuse it.

→ Run your method on `x_train_final`, all of it or at least the 420 annotated texts. It is usually one extra line, such as `model.predict(x_train)`.

Why not annotate the test set? It would be a grey zone of the competition rules (art. 7bis v: do not reconstruct the test labels), and it would add nothing: the test set is a random draw from the same corpus.

## 1. What you need
- Python with `pandas`, `numpy`, `openpyxl` (`pip install -r requirements.txt`).
- The annotations, **shared privately** within the team (never on a public repository):
  - `data/annotation/` (development set: 300 texts, 160 representative + 140 deliberately extreme);
  - `data/annotation_test/` (independent test set: 120 representative texts);
  - each folder contains `annotateur_*.xlsx` (one sheet per annotator) and `selection.csv`.
- `x_train_final` in `data/` (or `data/raw/`, or `data/processed/` as parquet), used for the NRC baseline.

## 2. The file to provide
A CSV with an **`id`** column (train ids) and a **valence** and/or **arousal** column. By default, the script picks the columns whose name contains "valence" or "arousal".

```
id,valence_chunks_weighted_mean,arousal_chunks_weighted_mean
0,0.512,0.488
1,0.471,0.530
...
```

To predict only the minimum, get the list of the 420 annotated ids:
```
python compare_submission.py --ids      # -> data/annotation_ids_to_predict.csv
```

## 3. Run it
```
python compare_submission.py my_train_predictions.csv
python compare_submission.py my_train_predictions.csv --valence my_v_col --arousal my_a_col
```

## 4. Read the report
For each target:
- **`independent_test`** (120 texts never used to design our methods): **this is the key figure**.
- `development representative` (160 texts): a second, comparable opinion.
- `development all` (300 texts): includes 140 deliberately extreme texts, which inflates correlations. Do not compare it with the other rows.
- **Pearson** with its 95% confidence interval: with 120 texts, expect about ±0.15. Two methods 0.05 apart are not really separated.
- **vs NRC**: the paired difference with the baseline (provided `nrc_*_mean` features) on the same texts. If the whole interval is above 0, the method is genuinely better.
- **by parliament**: 30 texts each, so very noisy. Only useful to spot a parliament where a method collapses.
- **benchmarks**: our reference methods on the same set.
- **scale**: checks that the mean is 0.5 and estimates what your standard deviation will cost on the CCC (the arousal target has a standard deviation of about 0.080; the valence one is not known yet).

| Benchmark (independent test set) | Valence | Arousal |
|---|---|---|
| NRC baseline | 0.34 | 0.27 |
| Unsupervised v2 | 0.49 | 0.36 |
| Composite v2 (arousal submitted: 0.58) | 0.52 | 0.65 |
| v3 (ML on annotations) | 0.65 | 0.77 |

## Why Pearson and not the CCC?
Annotators do not use the target's scale (mean human arousal 0.27, versus 0.5 for the target). A CCC against human ratings would mostly measure this scale gap. **Pearson measures the ranking**, the part that transfers to the leaderboard; the scale is tuned separately on the leaderboard (mean 0.5, standard deviation estimated from two submissions of the same ranking).

## Confidentiality
The annotations and the data are competition data: **never commit them to a public repository** (`data/` is git-ignored).
