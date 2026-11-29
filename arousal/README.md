# Parliamentary Speech Arousal — V4 (Hi!ckathon #7, AI & Democracy)

> The present code is developed during a contest called « HI!CKATHON » organized at the request of
> HEC Paris and Institut Polytechnique de Paris, in the context of the Hi ! PARIS Center.
> License: **LGPL v3**.

Unsupervised estimation of speech **arousal** (`arousal_chunks_weighted_mean`) for the French National
Assembly and Senate, the UK House of Commons and the US Congress, **without any training label and
without pre-trained models**. Leaderboard CCC (arousal): **0.62**.

## Method in one paragraph
A hand-specified lexical–rhetorical **teacher** (NRC activation debiased for institutional dominance,
expressivity normalised per chamber, confrontational rhetoric) produces pseudo-labels. A **student**
(word/character TF-IDF on the original text, out-of-fold Ridge, smoothed session context, two LightGBM
branches) distils and generalises them. An unsupervised **speech-register layer** then corrects the
level of procedural formulas (frequent masked templates, shifted down) and short interjections
(≤ 6 words with “!”/“?”, shifted up). The output is finally re-standardised for the CCC metric.

## Repository layout
```
emotion_pipeline_v4.py   # full pipeline (training + inference), single file
requirements.txt         # pinned library versions
models/                  # trained model (emotion_pipeline_v4.joblib) — see "Model file" below
```
The competition data are **not** included (Hi!ckathon rules forbid redistributing the dataset).

## Installation
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    |   Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
```
Python 3.12 was used. Pinned versions matter for reloading the saved model (scikit-learn / LightGBM pickles).

## 1) Inference on new data WITHOUT retraining (recommended, ~5–15 s for 10,000 rows)
Requirements:
- the trained model file `models/emotion_pipeline_v4.joblib`;
- an input CSV with **the same 218 columns as the competition files** (`id`, `clean_text`, `date`,
  `source`, plus the organisers' pre-computed features `nrc_*`, `ctx_*`, `en_*`, `native_*`, `glove_*`, …).
  Raw text alone is **not** enough: the model uses these features.

```bash
python emotion_pipeline_v4.py --mode predict \
    --model-path models/emotion_pipeline_v4.joblib \
    --test-csv path/to/new_10000_rows.csv \
    --output-csv predictions_new.csv
```
Output: `id, valence_chunks_weighted_mean, arousal_chunks_weighted_mean` (same format as the
competition template, LF line endings), rows in the same order as the input. **Use the arousal column**
(the valence column of V4 is a by-product; our valence model is a separate pipeline).

## 2) Live demo: train AND predict from scratch on 10,000 rows (~40 s)
```bash
python emotion_pipeline_v4.py --mode demo_10k \
    --test-csv path/to/10000_rows.csv --output-csv demo_out.csv \
    --themes-xlsx path/to/dictionnaire_thematiques_parlement.xlsx
```
The model is fitted on those 10,000 rows only (smaller vocabularies), so scores differ from the full model.

## 3) Full training (≈ 40 min on CPU, > 10 GB RAM) + prediction
```bash
python emotion_pipeline_v4.py --mode train_and_predict \
    --train-csv path/to/x_train_final.csv --test-csv path/to/x_test_final.csv \
    --themes-xlsx path/to/dictionnaire_thematiques_parlement.xlsx \
    --model-path models/emotion_pipeline_v4.joblib --output-csv submission_v4.csv
```

If arguments are omitted, the script looks for the files **next to itself**
(`x_train_final.csv`, `sample_x_test.csv`, `dictionnaire_thematiques_parlement.xlsx`, `models/…`).

## Model file
`models/emotion_pipeline_v4.joblib` (≈ 34 MB, below GitHub's 100 MB limit). It is a pickled
`ParliamentaryEmotionPipeline` object; reload it only with the pinned library versions. Always run
inference through `emotion_pipeline_v4.py --mode predict` (the script registers the class needed by the pickle).

## Frugality and robustness
CPU only; open-source libraries without pre-trained weights; strictly out-of-fold stacking; early
stopping on a held-out part of the training fold; positional indexing robust to any DataFrame index;
fixed random seed (2026). Internal CCC (~0.95) measures agreement with our own heuristic teacher only,
not with the hidden target.

## Known limitations
Hand-set teacher weights and output scale (teacher dispersion + 5 %); register shifts encode a prior;
lexical features come from the English translation; polite irony in the House of Commons is poorly
captured; Italian and German parliaments are not covered.
