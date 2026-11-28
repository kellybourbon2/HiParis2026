"""Compare a method's predictions with the team's human annotations.

The present code is developed during a contest called « HI!CKATHON » organized at the request
of HEC Paris and Institut Polytechnique de Paris, in the context of the Hi ! PARIS Center.

Why: before spending a leaderboard submission, check whether a method ranks texts the way
humans do. On our first submissions, the correlation with human ratings was a good guide to
the real score (arousal: 0.65 with humans -> about 0.605 real correlation with the target).

⚠️ PREDICTIONS MUST BE ON THE TRAIN SET (not the test set): our annotated texts come from the
train set (ids 0 to 869,895). Run your method on x_train_final, at least on the 420 annotated
texts (list: `python compare_submission.py --ids`).

Usage:
    python compare_submission.py my_train_predictions.csv
    python compare_submission.py my_train_predictions.csv --valence my_v_col --arousal my_a_col
    python compare_submission.py --ids        # writes the list of the 420 annotated ids

Expected file: an `id` column + a valence and/or an arousal column (by default, the columns
whose name contains "valence" / "arousal").

Annotation sets (not versioned, shared privately within the team):
- data/annotation/       : development set, 300 texts (160 representative + 140 extremes);
- data/annotation_test/  : independent test set, 120 representative texts.
-> The reference figure is the INDEPENDENT TEST SET (or the representative part of the dev set).

Reading: look at the PEARSON CORRELATION (ranking quality). The CCC against human ratings is
meaningless: annotators do not use the target's scale.
"""
from __future__ import annotations

import argparse
import shutil
import tempfile
from pathlib import Path

import numpy as np
import pandas as pd

ANNOT = {"independent_test": Path("data/annotation_test"), "development": Path("data/annotation")}
N_TRAIN = 869_896  # train ids: 0 to 869,895; test ids start at 869,896

# Benchmarks (Pearson with the human mean, independent test set, 120 texts)
REFERENCES = {
    "NRC baseline":                  {"valence": 0.335, "arousal": 0.270},
    "Unsupervised v2":               {"valence": 0.494, "arousal": 0.355},
    "Composite v2 (A submitted 0.58)": {"valence": 0.518, "arousal": 0.651},
    "v3 (ML)":                       {"valence": 0.654, "arousal": 0.766},
}
TARGET_MEAN = 0.5
TARGET_SD = {"arousal": 0.080, "valence": None}  # valence: not calibrated yet


# ---------------------------------------------------------------- reading
def read_excel_safe(path: Path) -> pd.DataFrame:
    """Reads an .xlsx file even if it is open in Excel (temporary copy)."""
    try:
        return pd.read_excel(path)
    except PermissionError:
        tmp = Path(tempfile.mkdtemp()) / path.name
        shutil.copy(path, tmp)
        return pd.read_excel(tmp)


def human_scores() -> dict[str, pd.DataFrame]:
    """Mean annotator rating per text, converted from 1-9 to 0-1, for each set."""
    out = {}
    for name, folder in ANNOT.items():
        sheets = sorted(folder.glob("annotateur_*.xlsx"))
        if not sheets:
            continue
        per = [read_excel_safe(f).groupby("id")[["valence_1a9", "arousal_1a9"]].mean() for f in sheets]
        m = (pd.concat(per).groupby(level=0).mean() - 1) / 8
        m = m.rename(columns={"valence_1a9": "valence", "arousal_1a9": "arousal"}).reset_index()
        sel = pd.read_csv(folder / "selection.csv", encoding="utf-8-sig")
        out[name] = m.merge(sel[["id", "source", "strate"]], on="id")
    if not out:
        raise SystemExit("No annotations found in data/annotation/ or data/annotation_test/.")
    return out


def read_train_baseline() -> pd.DataFrame:
    """NRC baseline (provided features) used as a reference point."""
    cols = ["id", "nrc_V_mean", "nrc_A_mean"]
    for p in (Path("data/processed/x_train_final.parquet"), Path("data/processed/x_train_final.pkl"),
              Path("data/raw/x_train_final.csv"), Path("data/x_train_final.csv"), Path("x_train_final.csv")):
        if p.exists():
            if p.suffix == ".parquet":
                return pd.read_parquet(p, columns=cols)
            if p.suffix == ".pkl":
                return pd.read_pickle(p)[cols]
            return pd.read_csv(p, usecols=cols)
    raise SystemExit("x_train_final not found (data/, data/raw/ or data/processed/).")


def pick_column(df: pd.DataFrame, key: str, forced: str | None) -> str | None:
    if forced:
        return forced
    cands = [c for c in df.columns if key in c.lower()]
    return cands[0] if cands else None


# ---------------------------------------------------------------- statistics
def boot(x: np.ndarray, y: np.ndarray, base: np.ndarray, n: int = 2000, seed: int = 0):
    """Pearson, 95% CI, and paired difference with the NRC baseline + its 95% CI."""
    rng = np.random.default_rng(seed)
    rs, ds = [], []
    for _ in range(n):
        i = rng.integers(0, len(x), len(x))
        r = np.corrcoef(x[i], y[i])[0, 1]
        rs.append(r)
        ds.append(r - np.corrcoef(base[i], y[i])[0, 1])
    return np.corrcoef(x, y)[0, 1], np.percentile(rs, [2.5, 97.5]), np.percentile(ds, [2.5, 97.5])


def scale_report(pred: pd.Series, target: str) -> None:
    mu, sd = pred.mean(), pred.std()
    print(f"   scale of your predictions: mean {mu:.3f}, sd {sd:.3f}", end="")
    known = TARGET_SD[target]
    if known:
        k, d = sd / known, (mu - TARGET_MEAN) / known
        print(f" -> on the leaderboard, CCC ≈ {2 * k / (1 + k ** 2 + d ** 2):.2f} × real correlation "
              f"(target: mean 0.5, sd {known})")
    else:
        print(" (sd of the valence target not known yet)")
    if abs(mu - TARGET_MEAN) > 0.01:
        print("   ⚠️ mean ≠ 0.5: re-center before submitting (the CCC penalizes a mean offset)")


# ---------------------------------------------------------------- program
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", type=Path, nargs="?")
    ap.add_argument("--valence", default=None, help="name of the valence column")
    ap.add_argument("--arousal", default=None, help="name of the arousal column")
    ap.add_argument("--ids", action="store_true", help="write the list of annotated ids (to predict)")
    args = ap.parse_args()

    hum = human_scores()
    annotated = sorted(set().union(*[set(h["id"]) for h in hum.values()]))
    if args.ids:
        out = Path("data/annotation_ids_to_predict.csv")
        pd.DataFrame({"id": annotated}).to_csv(out, index=False)
        print(f"{len(annotated)} annotated ids (all in the TRAIN set) -> {out}")
        return
    if args.file is None:
        raise SystemExit("Give a predictions file (or --ids).")

    sub = pd.read_csv(args.file)
    sub.columns = [c.strip() for c in sub.columns]
    targets = {t: pick_column(sub, t, getattr(args, t)) for t in ("valence", "arousal")}
    targets = {t: c for t, c in targets.items() if c}
    if "id" not in sub or not targets:
        raise SystemExit("The file needs an `id` column and at least one valence or arousal column.")

    present = set(sub["id"])
    missing = [i for i in annotated if i not in present]
    if missing:
        msg = [f"\n❌ {len(missing)} of the {len(annotated)} annotated texts are missing from the file."]
        if (sub["id"] >= N_TRAIN).mean() > 0.5:
            msg.append("   This file contains predictions on the TEST set (ids ≥ 869,896).")
        msg.append("   The annotations are on TRAIN texts: run your method on x_train_final")
        msg.append("   (all of it, or at least the ids listed by `python compare_submission.py --ids`).")
        raise SystemExit("\n".join(msg))

    print(f"File: {args.file} — {len(sub):,} rows; evaluated columns: {targets}\n")
    preds = sub.drop_duplicates("id").set_index("id")
    base = read_train_baseline().set_index("id")

    for t, col in targets.items():
        print("=" * 80)
        print(f"{t.upper()}  (column '{col}')")
        scale_report(sub[col], t)
        nrc = "nrc_V_mean" if t == "valence" else "nrc_A_mean"
        for name, h in hum.items():
            subsets = [("all", h)]
            if (h["strate"] == "representatif").any():
                subsets = [("representative", h[h["strate"] == "representatif"]), ("all", h)]
            for label, hh in subsets:
                x = preds.loc[hh["id"], col].to_numpy(float)
                y = hh[t].to_numpy(float)
                b = base.loc[hh["id"], nrc].to_numpy(float)
                r, ci, d = boot(x, y, b)
                verdict = ("better than NRC baseline" if d[0] > 0 else "worse than NRC baseline" if d[1] < 0
                           else "≈ NRC baseline (difference not significant)")
                print(f"   {name:16s} {label:14s} n={len(hh):3d}  Pearson = {r:.3f}  95% CI [{ci[0]:.2f} ; {ci[1]:.2f}]"
                      f"  | vs NRC [{d[0]:+.2f} ; {d[1]:+.2f}] -> {verdict}")
            if name == "independent_test":
                m = h.assign(p=preds.loc[h["id"], col].to_numpy(float))
                per = {k: round(float(g[t].corr(g["p"])), 2) for k, g in m.groupby("source")}
                print(f"   {'':16s} by parliament: {per}")
        print("   benchmarks (independent test): " + " ; ".join(f"{k} {v[t]:.2f}" for k, v in REFERENCES.items()))
    print("=" * 80)
    print("Key figure: 'independent_test'. Pearson against humans = ranking quality.")
    print("For the composite v2, the real (arousal) score was ≈ 0.93 × its correlation with humans.")


if __name__ == "__main__":
    main()
