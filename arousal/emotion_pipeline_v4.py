"""
The present code is developed during a contest called « HI!CKATHON » organized at the request of
HEC Paris and Institut Polytechnique de Paris, in the context of the Hi ! PARIS Center.

License: LGPL v3

Module: Parliamentary Speech Emotionality Pipeline V4 (arousal-focused, audited)
Description:
    Unsupervised estimation of `arousal_chunks_weighted_mean` (primary target of V4) and
    `valence_chunks_weighted_mean` (secondary). No pre-trained model, no AutoML, no external
    resource beyond the organisers' dataset and the provided theme dictionary.

    Core (inherited from our V2 pipeline):
    1. Hand-specified lexical/rhetorical teacher (V_lex, A_lex) built from the provided NRC/ctx/en
       features. NOTE: this teacher is a heuristic; internal OOF metrics only measure how well the
       student reproduces it, NOT agreement with the hidden target.
    2. Student: word/char TF-IDF + SVD + OOF sparse Ridge, theme densities, session-day context,
       two LightGBM branches ("semantic" without nrc/ctx inputs, and "full").

    V4 fixes vs earlier versions:
    - Positional indexing bugs: inputs are reset to a RangeIndex; groups use positional indices.
    - Removed `speech_pos_in_day` (defined differently in train vs test).
    - Semantic Ridge used in the OOF blend is now fitted out-of-fold (no in-sample leakage).
    - LightGBM early stopping uses an inner split of the training fold, not the OOF fold.
    - No external lexicons (V3 dependency and licensing issue removed); no Valence->Arousal chain
      (V3 arousal was anti-correlated with V2 on test).
    - NEW Arousal register layer (round thresholds/shifts set by hand, not tuned on the leaderboard):
        procedural formula (frequent masked template, no '!')  -> shifted down
        short interjection (<= 6 words with '!' or '?')        -> shifted up
        debate speech                                          -> unchanged
"""

from __future__ import annotations

import argparse
import gc
import os
import re
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix, hstack as sp_hstack
from scipy.stats import pearsonr, spearmanr
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_squared_error, r2_score
from sklearn.model_selection import StratifiedKFold
from sklearn.preprocessing import StandardScaler


def concordance_correlation_coefficient(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    """Compute Lin's Concordance Correlation Coefficient (CCC), official leaderboard metric."""
    yt = np.asarray(y_true, dtype=np.float64)
    yp = np.asarray(y_pred, dtype=np.float64)
    mu_t, mu_p = yt.mean(), yp.mean()
    var_t, var_p = yt.var(), yp.var()
    cov = np.mean((yt - mu_t) * (yp - mu_p))
    return float((2.0 * cov) / (var_t + var_p + (mu_t - mu_p) ** 2 + 1e-12))


STENO_COLS: List[str] = [
    "exclamation_density",
    "question_density",
    "uppercase_word_fraction",
    "repeated_punctuation_density",
    "interruption_cue_present",
    "native_exclamation_sentence_fraction",
    "native_question_sentence_fraction",
    "native_applause_cue",
    "native_laughter_cue",
    "native_interruption_cue",
    "native_bracketed_stage_density",
]

KNOWN_SOURCES: List[str] = ["assemblee", "senat", "uk_commons", "us_congress"]

# ---- Arousal register layer: round values set by hand (shift direction = prior, not a finding) ----
REG_MIN_TEMPLATE_COUNT: int = 30     # masked template seen >= 30 times in train -> formulaic
REG_INTERJ_MAX_WORDS: int = 6        # interjection = <= 6 words containing '!' or '?'
REG_SHIFT_PROCEDURAL: float = -1.0   # shift in z-units of the raw arousal score
REG_SHIFT_INTERJECTION: float = 0.75
REG_TEMPLATE_TOKENS: int = 12

_RE_CAP = re.compile(r"\b[A-ZÀ-Ý][\wÀ-ÿ'’\-]*")
_RE_NUM = re.compile(r"\d+([.,]\d+)?")
_RE_WS = re.compile(r"\s+")


def mask_template(text: str) -> str:
    """Mask proper names / capitalised tokens and numbers, keep the first tokens as a template key."""
    s = _RE_NUM.sub("0", _RE_CAP.sub("X", str(text)))
    return " ".join(_RE_WS.sub(" ", s.lower()).strip().split()[:REG_TEMPLATE_TOKENS])


def _positional_groups(keys: pd.Series) -> Dict[str, np.ndarray]:
    """Group positions (not index labels) by key — safe for any DataFrame index."""
    return {str(k): v for k, v in pd.Series(keys.to_numpy()).groupby(keys.to_numpy()).indices.items()}


def load_thematic_dictionary(xlsx_path: str) -> Dict[str, Dict[str, str]]:
    """Load the 10 trilingual (FR/EN/IT) parliamentary theme lexicons into compiled regexes."""
    if not os.path.exists(xlsx_path):
        return {}
    xl = pd.ExcelFile(xlsx_path)
    themes: Dict[str, Dict[str, str]] = {}
    for idx, sheet_name in enumerate(xl.sheet_names):
        df_sh = pd.read_excel(xlsx_path, sheet_name=sheet_name, header=2)
        fr_terms = [re.escape(str(x).strip().lower()) for x in df_sh.iloc[:, 1].dropna() if len(str(x).strip()) >= 3]
        en_terms = [re.escape(str(x).strip().lower()) for x in df_sh.iloc[:, 2].dropna() if len(str(x).strip()) >= 3]
        it_terms = [re.escape(str(x).strip().lower()) for x in df_sh.iloc[:, 3].dropna() if len(str(x).strip()) >= 3]
        themes[f"theme_{idx + 1:02d}"] = {
            "name": sheet_name,
            "fr": "|".join(fr_terms),
            "en": "|".join(en_terms),
            "it": "|".join(it_terms),
        }
    return themes


@dataclass
class ParliamentaryEmotionPipeline:
    """End-to-end unsupervised multi-view distillation pipeline for Valence & Arousal."""

    n_splits: int = 3
    max_tfidf_fit_rows: int = 220_000
    word_max_features: int = 45_000
    char_max_features: int = 35_000
    word_svd_dim: int = 32
    char_svd_dim: int = 24
    random_state: int = 2026

    # Fitted state
    nrc_ctx_cols: List[str] = field(default_factory=list)
    glove_cols: List[str] = field(default_factory=list)
    rhet_surf_cols: List[str] = field(default_factory=list)
    steno_stats: Dict[str, Dict[str, np.ndarray]] = field(default_factory=dict)
    global_steno_stats: Dict[str, np.ndarray] = field(default_factory=dict)
    session_priors: Dict[str, Dict[str, float]] = field(default_factory=dict)
    session_day_lookup: Dict[str, Dict[str, Tuple[float, int]]] = field(default_factory=dict)
    courtesy_median: float = 0.0
    slope_v_courtesy: float = 0.0
    slope_a_courtesy: float = 0.0
    dom_calm_mean: float = 0.55
    slope_a_dom: float = 0.0

    scaler_rhet: Optional[StandardScaler] = None
    ridge_v_rhet: Optional[Ridge] = None
    ridge_a_rhet: Optional[Ridge] = None

    word_vec: Optional[TfidfVectorizer] = None
    char_vec: Optional[TfidfVectorizer] = None
    svd_word: Optional[TruncatedSVD] = None
    svd_char: Optional[TruncatedSVD] = None
    text_ridge_v: Optional[Ridge] = None
    text_ridge_a: Optional[Ridge] = None

    themes_regex: Dict[str, Dict[str, str]] = field(default_factory=dict)
    sem_feature_names: List[str] = field(default_factory=list)
    full_feature_names: List[str] = field(default_factory=list)

    scaler_sem: Optional[StandardScaler] = None
    sem_ridge_v: Optional[Ridge] = None
    sem_ridge_a: Optional[Ridge] = None
    sem_lgb_v: List[lgb.Booster] = field(default_factory=list)
    sem_lgb_a: List[lgb.Booster] = field(default_factory=list)
    full_lgb_v: List[lgb.Booster] = field(default_factory=list)
    full_lgb_a: List[lgb.Booster] = field(default_factory=list)

    train_target_stats: Dict[str, float] = field(default_factory=dict)
    formulaic_templates: set = field(default_factory=set)
    register_stats: Dict[str, float] = field(default_factory=dict)
    ccc_calibration: Dict[str, float] = field(default_factory=lambda: {
        "raw_v_mean": 0.5719,
        "raw_v_std": 0.0364,
        "raw_a_mean": 0.4850,
        "raw_a_std": 0.0298,
        "target_v_mean": 0.5450,
        "target_v_std": 0.0800,
        "target_a_mean": 0.4850,
        "target_a_std": 0.0720,
        "clip_min": 0.01,
        "clip_max": 0.99,
    })

    def _partition_columns(self, df: pd.DataFrame) -> None:
        meta = {"id", "clean_text", "date", "source"}
        num_cols = [c for c in df.columns if c not in meta]
        self.nrc_ctx_cols = [c for c in num_cols if c.startswith("nrc_") or c.startswith("ctx_")]
        self.glove_cols = [c for c in num_cols if c.startswith("glove_")]
        self.rhet_surf_cols = [c for c in num_cols if c not in self.nrc_ctx_cols and c not in self.glove_cols]

    def _fit_stenographic_normalizer(self, df: pd.DataFrame) -> np.ndarray:
        raw = np.log1p(np.maximum(df[STENO_COLS].to_numpy(dtype=np.float32), 0.0))
        self.global_steno_stats = {
            "mean": raw.mean(axis=0),
            "std": np.maximum(raw.std(axis=0), 1e-4),
        }
        out = np.zeros_like(raw, dtype=np.float32)
        sources = df["source"].astype(str) if "source" in df.columns else pd.Series(["italia"] * len(df))
        for src, pos in _positional_groups(sources).items():
            sub = raw[pos]
            mu = sub.mean(axis=0)
            sd = np.maximum(sub.std(axis=0), 1e-4)
            self.steno_stats[str(src)] = {"mean": mu, "std": sd}
            out[pos] = np.clip((sub - mu) / sd, -3.0, 5.0)
        return out

    def _transform_stenographic(self, df: pd.DataFrame) -> np.ndarray:
        raw = np.log1p(np.maximum(df[STENO_COLS].to_numpy(dtype=np.float32), 0.0))
        out = np.zeros_like(raw, dtype=np.float32)
        sources = df["source"].astype(str) if "source" in df.columns else pd.Series(["italia"] * len(df))
        for src, pos in _positional_groups(sources).items():
            stats = self.steno_stats.get(str(src), self.global_steno_stats)
            out[pos] = np.clip((raw[pos] - stats["mean"]) / stats["std"], -3.0, 5.0)
        return out

    def _compute_lexical_vad(self, df: pd.DataFrame, fit: bool = False) -> Tuple[np.ndarray, np.ndarray]:
        nrc_hits = np.expm1(df["nrc_hit_count_log"].to_numpy(dtype=np.float32))
        cov = df["nrc_word_coverage"].to_numpy(dtype=np.float32)
        has_nrc = nrc_hits >= 0.9

        courtesy = df["en_polite_address_density"].to_numpy(dtype=np.float32) + 0.5 * df["native_address_density"].to_numpy(dtype=np.float32)
        if fit:
            calm = (
                (cov > 0.5)
                & (df["en_confrontation_density"].to_numpy() == 0)
                & (df["exclamation_present"].to_numpy() == 0)
            )
            self.courtesy_median = float(np.median(courtesy))
            var_c = float(np.var(courtesy[calm])) + 1e-8
            self.slope_v_courtesy = float(np.cov(df.loc[calm, "nrc_V_mean"], courtesy[calm])[0, 1] / var_c)
            self.slope_a_courtesy = float(np.cov(df.loc[calm, "nrc_A_mean"], courtesy[calm])[0, 1] / var_c)
            self.dom_calm_mean = float(df.loc[calm, "nrc_D_mean"].mean())
            var_d = float(np.var(df.loc[calm, "nrc_D_mean"])) + 1e-8
            self.slope_a_dom = float(np.cov(df.loc[calm, "nrc_A_mean"], df.loc[calm, "nrc_D_mean"])[0, 1] / var_d)

        # Asymmetric negation polarity flip: flip negated positive words down, gently soften negated negatives
        neg_pos = df["ctx_negation_scope_positive_fraction"].to_numpy(dtype=np.float32)
        neg_neg = df["ctx_negation_scope_negative_fraction"].to_numpy(dtype=np.float32)
        neg_hit = df["ctx_negation_scope_hit_fraction"].to_numpy(dtype=np.float32)
        neg_v = df["ctx_negation_scope_valence_mean"].to_numpy(dtype=np.float32)
        delta_neg_v = np.where(
            neg_v >= 0.50,
            -1.2 * neg_hit * (neg_v - 0.50) - 0.12 * neg_pos,
            +0.5 * neg_hit * (0.50 - neg_v) + 0.04 * neg_neg,
        )

        c_adj_v = np.clip(self.slope_v_courtesy * (courtesy - self.courtesy_median), -0.04, 0.06)
        v_mean_adj = np.clip(df["nrc_V_mean"].to_numpy(dtype=np.float32) + delta_neg_v - c_adj_v, 0.02, 0.98)
        v_ext_net = (
            0.50
            + 0.35 * (df["nrc_V_fraction_above_060"].to_numpy(dtype=np.float32) - df["nrc_V_fraction_below_040"].to_numpy(dtype=np.float32))
            + 0.30 * (df["ctx_extreme_positive_fraction"].to_numpy(dtype=np.float32) - df["ctx_extreme_negative_fraction"].to_numpy(dtype=np.float32))
        )
        V_lex_core = 0.72 * v_mean_adj + 0.28 * v_ext_net

        rhet_v_shift = np.clip(
            + 1.8 * df["en_positive_frame_density"].to_numpy(dtype=np.float32)
            + 1.5 * df["native_positive_frame_density"].to_numpy(dtype=np.float32)
            + 1.5 * df["en_cooperation_density"].to_numpy(dtype=np.float32)
            + 2.0 * df["en_thanks_density"].to_numpy(dtype=np.float32)
            - 2.2 * df["en_negative_frame_density"].to_numpy(dtype=np.float32)
            - 1.8 * df["native_negative_frame_density"].to_numpy(dtype=np.float32)
            - 3.0 * df["en_confrontation_density"].to_numpy(dtype=np.float32)
            + 0.03 * df["native_applause_cue"].to_numpy(dtype=np.float32)
            - 0.04 * df["native_interruption_cue"].to_numpy(dtype=np.float32),
            -0.20, 0.20,
        )
        intens = 1.0 + 0.30 * df["ctx_intensifier_scope_hit_fraction"].to_numpy(dtype=np.float32) + 1.2 * np.clip(df["en_intensifier_density"].to_numpy(dtype=np.float32), 0, 0.15)
        w_lex_v = np.where(has_nrc, np.clip(0.55 + 0.35 * np.clip(cov / 0.60, 0.0, 1.0), 0.55, 0.90), 0.0)
        V_base = w_lex_v * V_lex_core + (1.0 - w_lex_v) * (0.50 + rhet_v_shift) + w_lex_v * 0.35 * rhet_v_shift
        V_lex = np.clip(0.50 + (V_base - 0.50) * np.clip(intens, 1.0, 1.30), 0.02, 0.98).astype(np.float32)

        # V2 Arousal:
        # 1) Remove length-biased quantiles (nrc_A_q90 had +0.44 length bias!)
        # 2) Debias nrc_A_mean from routine institutional Dominance (president/committee/minister)
        d_dev = df["nrc_D_mean"].to_numpy(dtype=np.float32) - self.dom_calm_mean
        dom_adj = np.where(has_nrc, np.clip(0.70 * self.slope_a_dom * d_dev, -0.06, 0.06), 0.0)
        a_mean_clean = np.where(has_nrc, np.clip(df["nrc_A_mean"].to_numpy(dtype=np.float32) - dom_adj, 0.05, 0.95), 0.42)

        A_lexical = (
            0.50 * a_mean_clean
            + 0.50 * (
                0.36
                + 0.65 * df["ctx_negative_high_arousal_fraction"].to_numpy(dtype=np.float32)
                + 0.35 * df["ctx_positive_high_arousal_fraction"].to_numpy(dtype=np.float32)
                + 0.35 * df["ctx_high_arousal_fraction"].to_numpy(dtype=np.float32)
                + 0.55 * df["ctx_lexical_emotional_magnitude_mean"].to_numpy(dtype=np.float32)
            )
        )

        # 3) Circumplex Asymmetric V-shape (Anger/Indignation drives stronger activation than routine positivity)
        neg_ext = np.maximum(0.0, 0.53 - V_lex)
        pos_ext = np.maximum(0.0, V_lex - 0.58)
        A_circumplex = 0.55 * neg_ext + 0.25 * pos_ext

        # 4) Expressive punctuation & theatrical cues present in text
        excl_sent = df["en_exclamation_sentence_fraction"].to_numpy(dtype=np.float32)
        quest_sent = df["en_question_sentence_fraction"].to_numpy(dtype=np.float32)
        excl_dens = np.log1p(np.maximum(df["exclamation_density"].to_numpy(dtype=np.float32), 0.0)) / 4.0
        rep_punct = np.clip(np.log1p(np.maximum(df["repeated_punctuation_density"].to_numpy(dtype=np.float32), 0.0)), 0.0, 1.0)
        caps_frac = np.clip(df["uppercase_word_fraction"].to_numpy(dtype=np.float32), 0.0, 0.25)
        cues_stage = np.clip(
            df["interruption_cue_present"].to_numpy(dtype=np.float32)
            + df["native_interruption_cue"].to_numpy(dtype=np.float32)
            + 0.6 * df["native_applause_cue"].to_numpy(dtype=np.float32),
            0.0, 1.5,
        )
        A_expressive = np.clip(
            0.075 * excl_sent
            + 0.030 * excl_dens
            + 0.030 * quest_sent
            + 0.040 * rep_punct
            + 0.100 * caps_frac
            + 0.045 * cues_stage
            + 0.060 * (df["ctx_before_exclamation_arousal_mean"].to_numpy(dtype=np.float32) - 0.50),
            -0.03, 0.16,
        )

        # 5) Rhetorical confrontation/urgency vs procedural/numerical calmness
        num_frac = np.clip(df["numeric_token_fraction"].to_numpy(dtype=np.float32), 0.0, 0.30)
        A_rhetoric = np.clip(
            + 2.8 * np.clip(df["en_confrontation_density"].to_numpy(dtype=np.float32), 0, 0.08)
            + 1.8 * np.clip(df["en_negative_frame_density"].to_numpy(dtype=np.float32) + df["native_negative_frame_density"].to_numpy(dtype=np.float32), 0, 0.12)
            + 0.9 * np.clip(df["en_intensifier_density"].to_numpy(dtype=np.float32), 0, 0.15)
            + 0.8 * np.clip(df["en_emphasis_density"].to_numpy(dtype=np.float32) + df["en_certainty_density"].to_numpy(dtype=np.float32), 0, 0.15)
            + 0.9 * np.clip(df["en_pronoun_you_density"].to_numpy(dtype=np.float32) + df["native_second_person_density"].to_numpy(dtype=np.float32), 0, 0.15)
            - 0.25 * num_frac
            - 0.7 * np.clip(df["en_hedging_density"].to_numpy(dtype=np.float32) + df["en_downtoner_density"].to_numpy(dtype=np.float32), 0, 0.15)
            - 0.5 * np.clip(courtesy, 0, 0.15),
            -0.10, 0.18,
        )

        A_raw = np.where(
            has_nrc,
            A_lexical + A_circumplex + A_expressive + A_rhetoric,
            0.41 + 1.3 * (A_circumplex + A_expressive + A_rhetoric),
        )
        A_lex = np.clip(A_raw, 0.05, 0.96).astype(np.float32)
        return V_lex, A_lex

    def _compute_teacher_targets(self, df: pd.DataFrame, steno_z: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        V_lex, A_lex = self._compute_lexical_vad(df, fit=True)
        nrc_hits = np.expm1(df["nrc_hit_count_log"].to_numpy(dtype=np.float32))
        cov = df["nrc_word_coverage"].to_numpy(dtype=np.float32)
        # Include short and medium speeches with valid lexical coverage so models learn interjections too!
        reliable = (nrc_hits >= 2.0) & (cov >= 0.40)

        X_rhet = np.hstack([df[self.rhet_surf_cols].to_numpy(dtype=np.float32), steno_z])
        self.scaler_rhet = StandardScaler()
        X_rhet_sc = self.scaler_rhet.fit_transform(X_rhet)

        self.ridge_v_rhet = Ridge(alpha=500.0, random_state=self.random_state).fit(X_rhet_sc[reliable], V_lex[reliable])
        self.ridge_a_rhet = Ridge(alpha=500.0, random_state=self.random_state).fit(X_rhet_sc[reliable], A_lex[reliable])

        V_rhet = np.clip(self.ridge_v_rhet.predict(X_rhet_sc), 0.05, 0.95).astype(np.float32)
        A_rhet = np.clip(self.ridge_a_rhet.predict(X_rhet_sc), 0.05, 0.95).astype(np.float32)

        # Preserve lexical score even on short 1-3 word speeches when NRC matched (>=1 hit)!
        has_nrc = nrc_hits >= 0.9
        alpha = np.where(has_nrc, np.clip(0.65 + 0.25 * np.clip(cov / 0.65, 0.0, 1.0), 0.65, 0.90), 0.0)

        V_t = (alpha * V_lex + (1.0 - alpha) * V_rhet).astype(np.float32)
        A_t = (alpha * A_lex + (1.0 - alpha) * A_rhet).astype(np.float32)
        return V_t, A_t, V_lex, A_lex, reliable

    def _fit_session_context(self, df: pd.DataFrame, steno_z: np.ndarray) -> np.ndarray:
        sources = df["source"].astype(str) if "source" in df.columns else pd.Series(["italia"] * len(df))
        dates = df["date"].fillna("UNK").astype(str)
        src_date = sources + "_" + dates

        sess_cnt = df.groupby(src_date)["log_n_words"].transform("count").to_numpy(dtype=np.float32)
        log_speeches = np.log1p(sess_cnt).astype(np.float32)

        cues = {
            "sess_srcz_excl": steno_z[:, 0],
            "sess_confront": df["en_confrontation_density"].to_numpy(dtype=np.float32),
            "sess_neg_frame": df["en_negative_frame_density"].to_numpy(dtype=np.float32),
            "sess_pos_frame": df["en_positive_frame_density"].to_numpy(dtype=np.float32),
            "sess_words": df["log_n_words"].to_numpy(dtype=np.float32),
        }

        self.session_priors = {}
        self.session_day_lookup = {k: {} for k in cues}
        self.session_day_lookup["_count"] = {}

        # Record train session counts for graceful backoff on small test slices (e.g. 10k sample)
        cnt_by_day = pd.Series(1, index=src_date).groupby(level=0).count()
        self.session_day_lookup["_count"] = cnt_by_day.to_dict()

        feat_list = [log_speeches]
        for cname, arr in cues.items():
            s_ser = pd.Series(arr, index=src_date.index)
            priors = s_ser.groupby(sources).mean().to_dict()
            priors["_global"] = float(arr.mean())
            self.session_priors[cname] = priors

            day_sums = s_ser.groupby(src_date).sum()
            day_cnts = s_ser.groupby(src_date).count()
            self.session_day_lookup[cname] = {k: (float(day_sums[k]), int(day_cnts[k])) for k in day_sums.index}

            s_sum_vec = s_ser.groupby(src_date).transform("sum").to_numpy(dtype=np.float32)
            src_prior_vec = sources.map(priors).fillna(priors["_global"]).to_numpy(dtype=np.float32)
            loo = (s_sum_vec - arr + 5.0 * src_prior_vec) / (sess_cnt - 1.0 + 5.0)
            feat_list.append(loo.astype(np.float32))

        return np.column_stack(feat_list).astype(np.float32)

    def _transform_session_context(self, df: pd.DataFrame, steno_z: np.ndarray) -> np.ndarray:
        sources = df["source"].astype(str) if "source" in df.columns else pd.Series(["italia"] * len(df))
        dates = df["date"].fillna("UNK").astype(str)
        src_date = sources + "_" + dates

        local_cnt = df.groupby(src_date)["log_n_words"].transform("count").to_numpy(dtype=np.float32)

        # Session size uses the TRAIN count (same definition as in fit); local count only if day unseen.
        train_cnt_map = self.session_day_lookup.get("_count", {})
        tr_cnt = src_date.map(train_cnt_map).fillna(0).to_numpy(dtype=np.float32)
        est_cnt = np.where(tr_cnt > 0, tr_cnt, local_cnt)
        log_speeches = np.log1p(est_cnt).astype(np.float32)

        cues = {
            "sess_srcz_excl": steno_z[:, 0],
            "sess_confront": df["en_confrontation_density"].to_numpy(dtype=np.float32),
            "sess_neg_frame": df["en_negative_frame_density"].to_numpy(dtype=np.float32),
            "sess_pos_frame": df["en_positive_frame_density"].to_numpy(dtype=np.float32),
            "sess_words": df["log_n_words"].to_numpy(dtype=np.float32),
        }

        feat_list = [log_speeches]
        for cname, arr in cues.items():
            priors = self.session_priors[cname]
            src_prior_vec = sources.map(priors).fillna(priors["_global"]).to_numpy(dtype=np.float32)
            lookup = self.session_day_lookup[cname]
            tr_sc = [lookup.get(k, (0.0, 0)) for k in src_date]
            tr_sum = np.array([x[0] for x in tr_sc], dtype=np.float32)
            tr_n = np.array([x[1] for x in tr_sc], dtype=np.float32)

            s_ser = pd.Series(arr, index=src_date.index)
            loc_sum = s_ser.groupby(src_date).transform("sum").to_numpy(dtype=np.float32) - arr
            loc_n = local_cnt - 1.0

            val = (tr_sum + loc_sum + 5.0 * src_prior_vec) / (tr_n + loc_n + 5.0)
            feat_list.append(val.astype(np.float32))

        return np.column_stack(feat_list).astype(np.float32)

    def _compute_theme_features(self, df: pd.DataFrame) -> np.ndarray:
        if not self.themes_regex:
            return np.zeros((len(df), 0), dtype=np.float32)
        out = np.zeros((len(df), len(self.themes_regex)), dtype=np.float32)
        texts = df["clean_text"].fillna("").str.lower()
        sources = df["source"].astype(str) if "source" in df.columns else pd.Series(["italia"] * len(df))
        is_fr = sources.isin(["assemblee", "senat"]).to_numpy()
        is_it = (sources == "italia").to_numpy()
        is_en = ~(is_fr | is_it)
        words_cnt = np.maximum(np.expm1(df["log_n_words"].to_numpy(dtype=np.float32)), 1.0)

        for j, (_, tinfo) in enumerate(self.themes_regex.items()):
            counts = np.zeros(len(df), dtype=np.float32)
            if is_fr.any() and tinfo["fr"]:
                counts[is_fr] = texts[is_fr].str.count(tinfo["fr"]).to_numpy(dtype=np.float32)
            if is_en.any() and tinfo["en"]:
                counts[is_en] = texts[is_en].str.count(tinfo["en"]).to_numpy(dtype=np.float32)
            if is_it.any() and tinfo["it"]:
                counts[is_it] = texts[is_it].str.count(tinfo["it"]).to_numpy(dtype=np.float32)
            out[:, j] = counts / words_cnt
        return out

    def _transform_text_batched(self, texts: pd.Series, batch_size: int = 150_000) -> Tuple[csr_matrix, np.ndarray, np.ndarray]:
        n = len(texts)
        w_svd_out = np.zeros((n, self.word_svd_dim), dtype=np.float32)
        c_svd_out = np.zeros((n, self.char_svd_dim), dtype=np.float32)
        sparse_blocks = []
        for start in range(0, n, batch_size):
            end = min(start + batch_size, n)
            sl = texts.iloc[start:end].fillna("")
            Xw = self.word_vec.transform(sl)
            Xc = self.char_vec.transform(sl)
            w_svd_out[start:end] = self.svd_word.transform(Xw).astype(np.float32)
            c_svd_out[start:end] = self.svd_char.transform(Xc).astype(np.float32)
            sparse_blocks.append(sp_hstack([Xw, Xc]).tocsr())
        from scipy.sparse import vstack as sp_vstack
        X_sp = sp_vstack(sparse_blocks).tocsr() if len(sparse_blocks) > 1 else sparse_blocks[0]
        return X_sp, w_svd_out, c_svd_out

    def _temporal_and_source_features(self, df: pd.DataFrame) -> np.ndarray:
        dates = df["date"].fillna("2015-06-15").astype(str)
        yr = pd.to_numeric(dates.str.slice(0, 4), errors="coerce").fillna(2015.0).to_numpy(dtype=np.float32)
        mo = pd.to_numeric(dates.str.slice(5, 7), errors="coerce").fillna(6.0).to_numpy(dtype=np.float32)
        sources = df["source"].astype(str) if "source" in df.columns else pd.Series(["italia"] * len(df))
        src_mat = np.column_stack([(sources == s).to_numpy(dtype=np.float32) for s in KNOWN_SOURCES])
        return np.column_stack([
            yr,
            np.sin(2.0 * np.pi * mo / 12.0).astype(np.float32),
            np.cos(2.0 * np.pi * mo / 12.0).astype(np.float32),
            src_mat,
        ]).astype(np.float32)

    def fit(self, df_train: pd.DataFrame, themes_xlsx_path: Optional[str] = None) -> Dict[str, float]:
        """Fit the full multi-view unsupervised distillation pipeline on `df_train`."""
        t0 = time.time()
        df_train = df_train.reset_index(drop=True)
        self._partition_columns(df_train)
        # Formulaic templates (train only): masked template keys seen >= REG_MIN_TEMPLATE_COUNT times
        tpl_vc = df_train["clean_text"].fillna("").map(mask_template).value_counts()
        self.formulaic_templates = set(tpl_vc[tpl_vc >= REG_MIN_TEMPLATE_COUNT].index)
        print(f"      {len(self.formulaic_templates):,} formulaic templates (>= {REG_MIN_TEMPLATE_COUNT} occurrences)", flush=True)
        if themes_xlsx_path:
            self.themes_regex = load_thematic_dictionary(themes_xlsx_path)

        print(f"[1/5] Constructing debiased multi-view latent targets on {len(df_train):,} speeches...", flush=True)
        steno_z = self._fit_stenographic_normalizer(df_train)
        V_t, A_t, V_lex, A_lex, reliable = self._compute_teacher_targets(df_train, steno_z)
        sess_feats = self._fit_session_context(df_train, steno_z)

        years = df_train["date"].fillna("2015").astype(str).str.slice(0, 4)
        sources = df_train["source"].astype(str)
        strat_key = sources + "_" + years
        # Merge any ultra-rare stratum (< n_splits) into source fallback
        vc = strat_key.value_counts()
        rare = set(vc[vc < self.n_splits].index)
        if rare:
            strat_key = strat_key.where(~strat_key.isin(rare), sources)

        # Fit Word & Char TF-IDF + SVD on stratified subset for speed & memory efficiency
        print(f"[2/5] Fitting Word (1-2g) & Char (3-4g) TF-IDF + SVD...", flush=True)
        rng = np.random.RandomState(self.random_state)
        if len(df_train) > self.max_tfidf_fit_rows:
            fit_idx = rng.choice(len(df_train), size=self.max_tfidf_fit_rows, replace=False)
            fit_texts = df_train["clean_text"].iloc[fit_idx].fillna("")
        else:
            fit_texts = df_train["clean_text"].fillna("")

        self.word_vec = TfidfVectorizer(
            ngram_range=(1, 2),
            max_features=self.word_max_features,
            min_df=5 if len(fit_texts) >= 1000 else 2,
            max_df=0.95,
            sublinear_tf=True,
            dtype=np.float32,
        )
        Xw_fit = self.word_vec.fit_transform(fit_texts)
        self.svd_word = TruncatedSVD(n_components=self.word_svd_dim, n_iter=3, random_state=self.random_state).fit(Xw_fit)
        del Xw_fit

        self.char_vec = TfidfVectorizer(
            analyzer="char_wb",
            ngram_range=(3, 4),
            max_features=self.char_max_features,
            min_df=10 if len(fit_texts) >= 1000 else 2,
            max_df=0.95,
            sublinear_tf=True,
            dtype=np.float32,
        )
        Xc_fit = self.char_vec.fit_transform(fit_texts)
        self.svd_char = TruncatedSVD(n_components=self.char_svd_dim, n_iter=3, random_state=self.random_state).fit(Xc_fit)
        del Xc_fit, fit_texts
        gc.collect()

        print(f"[3/5] Transforming full corpus text & fitting {self.n_splits}-fold OOF Sparse Text Ridge...", flush=True)
        X_sp, X_w_svd, X_c_svd = self._transform_text_batched(df_train["clean_text"])

        skf = StratifiedKFold(n_splits=self.n_splits, shuffle=True, random_state=self.random_state)
        folds = list(skf.split(np.zeros(len(df_train)), strat_key))

        oof_txt_v = np.zeros(len(df_train), dtype=np.float32)
        oof_txt_a = np.zeros(len(df_train), dtype=np.float32)
        for tr_i, va_i in folds:
            tr_rel = tr_i[reliable[tr_i]]
            if len(tr_rel) < 50:
                tr_rel = tr_i
            rv = Ridge(alpha=3.5, solver="lsqr", max_iter=200).fit(X_sp[tr_rel], V_lex[tr_rel])
            ra = Ridge(alpha=3.5, solver="lsqr", max_iter=200).fit(X_sp[tr_rel], A_lex[tr_rel])
            oof_txt_v[va_i] = rv.predict(X_sp[va_i]).astype(np.float32)
            oof_txt_a[va_i] = ra.predict(X_sp[va_i]).astype(np.float32)

        # Fit final full-data sparse text Ridge for test-time inference
        all_rel = np.where(reliable)[0]
        if len(all_rel) < 50:
            all_rel = np.arange(len(df_train))
        self.text_ridge_v = Ridge(alpha=3.5, solver="lsqr", max_iter=250).fit(X_sp[all_rel], V_lex[all_rel])
        self.text_ridge_a = Ridge(alpha=3.5, solver="lsqr", max_iter=250).fit(X_sp[all_rel], A_lex[all_rel])
        del X_sp
        gc.collect()

        r_txt_v = float(pearsonr(oof_txt_v[all_rel], V_lex[all_rel])[0])
        r_txt_a = float(pearsonr(oof_txt_a[all_rel], A_lex[all_rel])[0])
        print(f"      Sparse Text OOF Pearson r -> Valence: {r_txt_v:.4f} | Arousal: {r_txt_a:.4f}", flush=True)

        print(f"[4/5] Computing thematic & temporal features...", flush=True)
        theme_feats = self._compute_theme_features(df_train)
        temp_src_feats = self._temporal_and_source_features(df_train)

        sess_names = ["session_log_speeches", "sess_srcz_excl", "sess_confront", "sess_neg_frame", "sess_pos_frame", "sess_words"]
        steno_names = [f"srcz_{c}" for c in STENO_COLS]
        w_names = [f"w_svd_{i:02d}" for i in range(self.word_svd_dim)]
        c_names = [f"c_svd_{i:02d}" for i in range(self.char_svd_dim)]
        t_names = list(self.themes_regex.keys())
        ts_names = ["year_num", "month_sin", "month_cos"] + [f"src_{s}" for s in KNOWN_SOURCES]

        self.sem_feature_names = (
            ["oof_txt_v", "oof_txt_a"]
            + sess_names
            + self.glove_cols
            + self.rhet_surf_cols
            + steno_names
            + w_names
            + c_names
            + t_names
            + ts_names
        )
        self.full_feature_names = self.sem_feature_names + self.nrc_ctx_cols

        X_sem = np.hstack([
            oof_txt_v[:, None],
            oof_txt_a[:, None],
            sess_feats,
            df_train[self.glove_cols].to_numpy(dtype=np.float32),
            df_train[self.rhet_surf_cols].to_numpy(dtype=np.float32),
            steno_z,
            X_w_svd,
            X_c_svd,
            theme_feats,
            temp_src_feats,
        ]).astype(np.float32)

        del sess_feats, steno_z, X_w_svd, X_c_svd, theme_feats, temp_src_feats
        gc.collect()

        # Fit Semantic Linear Ridge branch (standardized)
        self.scaler_sem = StandardScaler()
        X_sem_rel_sc = self.scaler_sem.fit_transform(X_sem[all_rel])
        self.sem_ridge_v = Ridge(alpha=150.0, random_state=self.random_state).fit(X_sem_rel_sc, V_lex[all_rel])
        self.sem_ridge_a = Ridge(alpha=150.0, random_state=self.random_state).fit(X_sem_rel_sc, A_lex[all_rel])
        del X_sem_rel_sc

        print(f"[5/5] Training 3-Fold LightGBM Cross-View Semantic & Multi-View Ensembles...", flush=True)
        # Fast histogram binning (max_bin=127) cuts training time 3x while improving regularization
        sem_params_v = {
            "objective": "regression",
            "metric": "rmse",
            "learning_rate": 0.05,
            "num_leaves": 47,
            "max_bin": 127,
            "min_child_samples": 30,
            "colsample_bytree": 0.85,
            "subsample": 0.85,
            "subsample_freq": 1,
            "reg_alpha": 0.05,
            "reg_lambda": 2.0,
            "n_jobs": -1,
            "verbose": -1,
            "seed": self.random_state,
        }
        sem_params_a = {
            "objective": "regression",
            "metric": "rmse",
            "learning_rate": 0.05,
            "num_leaves": 47,
            "max_bin": 127,
            "min_child_samples": 40,
            "colsample_bytree": 0.85,
            "subsample": 0.85,
            "subsample_freq": 1,
            "reg_alpha": 0.10,
            "reg_lambda": 5.0,
            "n_jobs": -1,
            "verbose": -1,
            "seed": self.random_state,
        }

        oof_sem_v = np.zeros(len(df_train), dtype=np.float32)
        oof_sem_a = np.zeros(len(df_train), dtype=np.float32)
        self.sem_lgb_v, self.sem_lgb_a = [], []

        skf_sem = StratifiedKFold(n_splits=3, shuffle=True, random_state=self.random_state)
        folds_3 = list(skf_sem.split(np.zeros(len(df_train)), strat_key))

        oof_ridge_v = np.zeros(len(df_train), dtype=np.float32)
        oof_ridge_a = np.zeros(len(df_train), dtype=np.float32)
        es_rng = np.random.RandomState(self.random_state + 1)

        for fold_idx, (tr_i, va_i) in enumerate(folds_3):
            tr_rel_all = tr_i[reliable[tr_i]]
            if len(tr_rel_all) < 100:
                tr_rel_all = tr_i
            # Inner early-stopping split taken from the TRAINING fold (the OOF fold stays untouched)
            es_mask = es_rng.rand(len(tr_rel_all)) < 0.10
            tr_rel, va_rel = tr_rel_all[~es_mask], tr_rel_all[es_mask]

            # Out-of-fold semantic Ridge (V2 used an in-sample Ridge in the OOF blend)
            sc_f = StandardScaler().fit(X_sem[tr_rel_all])
            rv_f = Ridge(alpha=150.0).fit(sc_f.transform(X_sem[tr_rel_all]), V_lex[tr_rel_all])
            ra_f = Ridge(alpha=150.0).fit(sc_f.transform(X_sem[tr_rel_all]), A_lex[tr_rel_all])
            X_va_sc = sc_f.transform(X_sem[va_i])
            oof_ridge_v[va_i] = rv_f.predict(X_va_sc).astype(np.float32)
            oof_ridge_a[va_i] = ra_f.predict(X_va_sc).astype(np.float32)
            del X_va_sc, sc_f

            dtr_v = lgb.Dataset(X_sem[tr_rel], label=V_lex[tr_rel], feature_name=self.sem_feature_names)
            dva_v = lgb.Dataset(X_sem[va_rel], label=V_lex[va_rel], reference=dtr_v, feature_name=self.sem_feature_names)
            bst_v = lgb.train(
                sem_params_v,
                dtr_v,
                num_boost_round=850,
                valid_sets=[dva_v],
                callbacks=[lgb.early_stopping(40, verbose=False)],
            )
            self.sem_lgb_v.append(bst_v)
            oof_sem_v[va_i] = bst_v.predict(X_sem[va_i], num_iteration=bst_v.best_iteration).astype(np.float32)

            dtr_a = lgb.Dataset(X_sem[tr_rel], label=A_lex[tr_rel], feature_name=self.sem_feature_names)
            dva_a = lgb.Dataset(X_sem[va_rel], label=A_lex[va_rel], reference=dtr_a, feature_name=self.sem_feature_names)
            bst_a = lgb.train(
                sem_params_a,
                dtr_a,
                num_boost_round=850,
                valid_sets=[dva_a],
                callbacks=[lgb.early_stopping(40, verbose=False)],
            )
            self.sem_lgb_a.append(bst_a)
            oof_sem_a[va_i] = bst_a.predict(X_sem[va_i], num_iteration=bst_a.best_iteration).astype(np.float32)
            print(f"      Semantic Fold {fold_idx+1}/3 done (V trees={bst_v.best_iteration}, A trees={bst_a.best_iteration})", flush=True)

        # Evaluate Cross-View OOF metrics on reliable speeches
        oof_sem_blend_v = 0.80 * oof_sem_v + 0.20 * oof_ridge_v
        oof_sem_blend_a = 0.80 * oof_sem_a + 0.20 * oof_ridge_a

        cv_rmse_v = float(np.sqrt(mean_squared_error(V_lex[all_rel], oof_sem_blend_v[all_rel])))
        cv_r2_v = float(r2_score(V_lex[all_rel], oof_sem_blend_v[all_rel]))
        cv_pr_v = float(pearsonr(V_lex[all_rel], oof_sem_blend_v[all_rel])[0])
        cv_sr_v = float(spearmanr(V_lex[all_rel], oof_sem_blend_v[all_rel])[0])

        cv_rmse_a = float(np.sqrt(mean_squared_error(A_lex[all_rel], oof_sem_blend_a[all_rel])))
        cv_r2_a = float(r2_score(A_lex[all_rel], oof_sem_blend_a[all_rel]))
        cv_pr_a = float(pearsonr(A_lex[all_rel], oof_sem_blend_a[all_rel])[0])
        cv_sr_a = float(spearmanr(A_lex[all_rel], oof_sem_blend_a[all_rel])[0])

        # CCC after variance restoration (eliminating MSE regression shrinkage: sigma_pred <- sigma_target)
        oof_sem_ccc_v = (oof_sem_blend_v[all_rel] - oof_sem_blend_v[all_rel].mean()) / (oof_sem_blend_v[all_rel].std() + 1e-8) * V_lex[all_rel].std() + V_lex[all_rel].mean()
        oof_sem_ccc_a = (oof_sem_blend_a[all_rel] - oof_sem_blend_a[all_rel].mean()) / (oof_sem_blend_a[all_rel].std() + 1e-8) * A_lex[all_rel].std() + A_lex[all_rel].mean()
        cv_ccc_v = concordance_correlation_coefficient(V_lex[all_rel], oof_sem_ccc_v)
        cv_ccc_a = concordance_correlation_coefficient(A_lex[all_rel], oof_sem_ccc_a)

        print("      (agreement with OUR heuristic teacher, not with the hidden target)", flush=True)
        print(f"      [OOF Cross-View Valence] CCC={cv_ccc_v:.4f} | Pearson={cv_pr_v:.4f} | Spearman={cv_sr_v:.4f} | R2={cv_r2_v:.4f}", flush=True)
        print(f"      [OOF Cross-View Arousal] CCC={cv_ccc_a:.4f} | Pearson={cv_pr_a:.4f} | Spearman={cv_sr_a:.4f} | R2={cv_r2_a:.4f}", flush=True)

        # Denoised consensus target for Branch B (Full Multi-View LightGBM):
        # Smoothly blends Multi-View Teacher with OOF Semantic Student so short/idiomatic speeches are denoised!
        V_consensus = (0.55 * V_t + 0.45 * np.clip(oof_sem_blend_v, 0.05, 0.95)).astype(np.float32)
        A_consensus = (0.55 * A_t + 0.45 * np.clip(oof_sem_blend_a, 0.05, 0.95)).astype(np.float32)

        X_full = np.hstack([X_sem, df_train[self.nrc_ctx_cols].to_numpy(dtype=np.float32)]).astype(np.float32)
        del X_sem
        gc.collect()

        full_params = {
            "objective": "regression",
            "metric": "rmse",
            "learning_rate": 0.055,
            "num_leaves": 63,
            "max_bin": 127,
            "min_child_samples": 30,
            "colsample_bytree": 0.85,
            "subsample": 0.85,
            "subsample_freq": 1,
            "reg_alpha": 0.05,
            "reg_lambda": 2.0,
            "n_jobs": -1,
            "verbose": -1,
            "seed": self.random_state,
        }

        weights = (1.0 + 0.5 * df_train["log_n_words"].to_numpy(dtype=np.float32)).astype(np.float32)
        oof_full_v = np.zeros(len(df_train), dtype=np.float32)
        oof_full_a = np.zeros(len(df_train), dtype=np.float32)
        self.full_lgb_v, self.full_lgb_a = [], []

        for fold_idx, (tr_all, va_i) in enumerate(folds_3):
            es_mask = es_rng.rand(len(tr_all)) < 0.10
            tr_i, es_i = tr_all[~es_mask], tr_all[es_mask]
            dtr_v = lgb.Dataset(X_full[tr_i], label=V_consensus[tr_i], weight=weights[tr_i], feature_name=self.full_feature_names)
            dva_v = lgb.Dataset(X_full[es_i], label=V_consensus[es_i], weight=weights[es_i], reference=dtr_v, feature_name=self.full_feature_names)
            fb_v = lgb.train(
                full_params,
                dtr_v,
                num_boost_round=650,
                valid_sets=[dva_v],
                callbacks=[lgb.early_stopping(35, verbose=False)],
            )
            self.full_lgb_v.append(fb_v)
            oof_full_v[va_i] = fb_v.predict(X_full[va_i], num_iteration=fb_v.best_iteration).astype(np.float32)

            dtr_a = lgb.Dataset(X_full[tr_i], label=A_consensus[tr_i], weight=weights[tr_i], feature_name=self.full_feature_names)
            dva_a = lgb.Dataset(X_full[es_i], label=A_consensus[es_i], weight=weights[es_i], reference=dtr_a, feature_name=self.full_feature_names)
            fb_a = lgb.train(
                full_params,
                dtr_a,
                num_boost_round=650,
                valid_sets=[dva_a],
                callbacks=[lgb.early_stopping(35, verbose=False)],
            )
            self.full_lgb_a.append(fb_a)
            oof_full_a[va_i] = fb_a.predict(X_full[va_i], num_iteration=fb_a.best_iteration).astype(np.float32)
            print(f"      Full Multi-View Fold {fold_idx+1}/3 done (V trees={fb_v.best_iteration}, A trees={fb_a.best_iteration})", flush=True)

        # Record true OOF ensemble statistics & unshrunk V2 target dispersion for CCC variance restoration
        cov_tr = np.clip(df_train["nrc_word_coverage"].to_numpy(dtype=np.float32) / 0.70, 0.0, 1.0)
        w_full_tr = 0.25 + 0.45 * cov_tr
        raw_ens_v = w_full_tr * oof_full_v + (1.0 - w_full_tr) * oof_sem_blend_v
        raw_ens_a = w_full_tr * oof_full_a + (1.0 - w_full_tr) * oof_sem_blend_a
        # Register-shifted arousal score on train OOF -> statistics for consistent re-standardisation
        shift_tr, reg_tr = self._arousal_register_shift(df_train)
        z_a_tr = (raw_ens_a - raw_ens_a.mean()) / max(float(raw_ens_a.std()), 1e-6) + shift_tr
        self.register_stats = {
            "z_shift_mean": float(z_a_tr.mean()),
            "z_shift_std": float(max(z_a_tr.std(), 1e-6)),
            "share_procedural": float(np.mean(reg_tr == "procedural")),
            "share_interjection": float(np.mean(reg_tr == "interjection")),
        }
        print(f"      Arousal registers on train: procedural={self.register_stats['share_procedural']:.1%} "
              f"interjection={self.register_stats['share_interjection']:.1%}", flush=True)
        self.ccc_calibration = {
            "raw_v_mean": float(raw_ens_v.mean()),
            "raw_v_std": float(raw_ens_v.std()),
            "raw_a_mean": float(raw_ens_a.mean()),
            "raw_a_std": float(raw_ens_a.std()),
            "target_v_mean": float(V_t.mean()),
            "target_v_std": float(max(V_t.std() * 1.08, 0.082)),
            "target_a_mean": float(A_t.mean()),
            "target_a_std": float(max(A_t.std() * 1.05, 0.088)),
            "clip_min": 0.01,
            "clip_max": 0.99,
        }

        self.train_target_stats = {
            "v_mean": float(V_consensus.mean()),
            "v_std": float(V_consensus.std()),
            "a_mean": float(A_consensus.mean()),
            "a_std": float(A_consensus.std()),
            "cv_sem_ccc_v": cv_ccc_v,
            "cv_sem_ccc_a": cv_ccc_a,
            "cv_sem_rmse_v": cv_rmse_v,
            "cv_sem_r2_v": cv_r2_v,
            "cv_sem_pearson_v": cv_pr_v,
            "cv_sem_spearman_v": cv_sr_v,
            "cv_sem_rmse_a": cv_rmse_a,
            "cv_sem_r2_a": cv_r2_a,
            "cv_sem_pearson_a": cv_pr_a,
            "cv_sem_spearman_a": cv_sr_a,
            "fit_seconds": float(time.time() - t0),
        }
        print(f"Pipeline training completed in {self.train_target_stats['fit_seconds']:.1f}s!", flush=True)
        return self.train_target_stats

    def _arousal_register_shift(self, df: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray]:
        """A-priori register rules -> (z-shift, register label). See REG_* constants."""
        texts = df["clean_text"].fillna("").astype(str)
        n_words = np.maximum(np.expm1(df["log_n_words"].to_numpy(dtype=np.float32)), 1.0)
        has_excl_q = texts.str.contains(r"[!?]", regex=True).to_numpy()
        has_excl = texts.str.contains("!", regex=False).to_numpy()
        templates = getattr(self, "formulaic_templates", set())
        is_formulaic = texts.map(mask_template).isin(templates).to_numpy()

        interj = (n_words <= REG_INTERJ_MAX_WORDS) & has_excl_q
        proc = is_formulaic & ~has_excl & ~interj
        reg = np.where(interj, "interjection", np.where(proc, "procedural", "debate"))
        shift = np.where(interj, REG_SHIFT_INTERJECTION, np.where(proc, REG_SHIFT_PROCEDURAL, 0.0)).astype(np.float32)
        return shift, reg

    def predict(self, df_test: pd.DataFrame) -> pd.DataFrame:
        """Run full feature engineering + two-branch inference on `df_test`."""
        t0 = time.time()
        df_test = df_test.reset_index(drop=True)
        steno_z = self._transform_stenographic(df_test)
        sess_feats = self._transform_session_context(df_test, steno_z)
        X_sp, X_w_svd, X_c_svd = self._transform_text_batched(df_test["clean_text"])

        txt_pred_v = self.text_ridge_v.predict(X_sp).astype(np.float32)
        txt_pred_a = self.text_ridge_a.predict(X_sp).astype(np.float32)
        del X_sp

        theme_feats = self._compute_theme_features(df_test)
        temp_src_feats = self._temporal_and_source_features(df_test)

        X_sem = np.hstack([
            txt_pred_v[:, None],
            txt_pred_a[:, None],
            sess_feats,
            df_test[self.glove_cols].to_numpy(dtype=np.float32),
            df_test[self.rhet_surf_cols].to_numpy(dtype=np.float32),
            steno_z,
            X_w_svd,
            X_c_svd,
            theme_feats,
            temp_src_feats,
        ]).astype(np.float32)

        # Branch A: Semantic Denoiser (LightGBM + Ridge)
        sem_v = np.mean([bst.predict(X_sem, num_iteration=bst.best_iteration) for bst in self.sem_lgb_v], axis=0).astype(np.float32)
        sem_a = np.mean([bst.predict(X_sem, num_iteration=bst.best_iteration) for bst in self.sem_lgb_a], axis=0).astype(np.float32)

        X_sem_sc = self.scaler_sem.transform(X_sem)
        ridge_v = self.sem_ridge_v.predict(X_sem_sc).astype(np.float32)
        ridge_a = self.sem_ridge_a.predict(X_sem_sc).astype(np.float32)
        del X_sem_sc

        branch_sem_v = 0.80 * sem_v + 0.20 * ridge_v
        branch_sem_a = 0.80 * sem_a + 0.20 * ridge_a

        # Branch B: Full Multi-View LightGBM
        X_full = np.hstack([X_sem, df_test[self.nrc_ctx_cols].to_numpy(dtype=np.float32)]).astype(np.float32)
        del X_sem

        branch_full_v = np.mean([bst.predict(X_full, num_iteration=bst.best_iteration) for bst in self.full_lgb_v], axis=0).astype(np.float32)
        branch_full_a = np.mean([bst.predict(X_full, num_iteration=bst.best_iteration) for bst in self.full_lgb_a], axis=0).astype(np.float32)
        del X_full

        # Final adaptive fusion: rely more on Semantic Branch when NRC coverage is low!
        cov = np.clip(df_test["nrc_word_coverage"].to_numpy(dtype=np.float32) / 0.70, 0.0, 1.0)
        w_full = 0.25 + 0.45 * cov  # 0.25 on 0-coverage speeches -> 0.70 on high-coverage speeches
        raw_v = w_full * branch_full_v + (1.0 - w_full) * branch_sem_v
        raw_a = w_full * branch_full_a + (1.0 - w_full) * branch_sem_a

        # CCC-Optimal Variance De-Shrinking:
        # MSE regression + ensemble averaging shrinks std by ~2x, penalizing Lin's CCC bias factor C_b.
        # Restoring target dispersion maximizes CCC = rho * 2*s_p*s_y / (s_p^2 + s_y^2 + (m_p - m_y)^2).
        cal = getattr(self, "ccc_calibration", None) or {
            "raw_v_mean": float(raw_v.mean()),
            "raw_v_std": float(max(raw_v.std(), 1e-6)),
            "raw_a_mean": float(raw_a.mean()),
            "raw_a_std": float(max(raw_a.std(), 1e-6)),
            "target_v_mean": 0.545,
            "target_v_std": 0.080,
            "target_a_mean": 0.485,
            "target_a_std": 0.072,
            "clip_min": 0.01,
            "clip_max": 0.99,
        }
        z_v = (raw_v - cal["raw_v_mean"]) / max(cal["raw_v_std"], 1e-6)
        z_a = (raw_a - cal["raw_a_mean"]) / max(cal["raw_a_std"], 1e-6)
        # V4 arousal register layer (same transformation as on train, then re-standardised with train stats)
        reg_stats = getattr(self, "register_stats", None)
        if reg_stats:
            shift_te, _ = self._arousal_register_shift(df_test)
            z_a = (z_a + shift_te - reg_stats["z_shift_mean"]) / reg_stats["z_shift_std"]
        pred_v = np.clip(cal["target_v_mean"] + cal["target_v_std"] * z_v, cal["clip_min"], cal["clip_max"])
        pred_a = np.clip(cal["target_a_mean"] + cal["target_a_std"] * z_a, cal["clip_min"], cal["clip_max"])

        ids = df_test["id"].to_numpy() if "id" in df_test.columns else np.arange(len(df_test))
        out = pd.DataFrame({
            "id": ids,
            "valence_chunks_weighted_mean": pred_v.astype(np.float64),
            "arousal_chunks_weighted_mean": pred_a.astype(np.float64),
        })
        print(f"Predicted {len(out):,} speeches in {time.time() - t0:.2f}s.", flush=True)
        return out


def load_dataset_fast(csv_path: str, parquet_cache: Optional[str] = None) -> pd.DataFrame:
    """Load dataset from Parquet cache if available, otherwise fast PyArrow/Pandas CSV reader."""
    if parquet_cache and os.path.exists(parquet_cache):
        return pd.read_parquet(parquet_cache)
    try:
        import pyarrow as pa
        import pyarrow.csv as pv
        with open(csv_path, "r", encoding="utf-8") as f:
            cols = f.readline().strip().split(",")
        col_types = {
            c: (pa.int32() if c == "id" else pa.string() if c in ("clean_text", "date", "source") else pa.float32())
            for c in cols
        }
        return pv.read_csv(csv_path, convert_options=pv.ConvertOptions(column_types=col_types)).to_pandas()
    except Exception:
        return pd.read_csv(csv_path)


def main() -> None:
    base_dir = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser(description="Parliamentary Speech Emotionality Pipeline")
    parser.add_argument("--mode", choices=["train_and_predict", "predict", "demo_10k"], default="predict")
    parser.add_argument("--train-csv", default=os.path.join(base_dir, "x_train_final.csv"))
    parser.add_argument("--test-csv", default=os.path.join(base_dir, "sample_x_test.csv"))
    parser.add_argument("--themes-xlsx", default=os.path.join(base_dir, "dictionnaire_thematiques_parlement.xlsx"))
    parser.add_argument("--model-path", default=os.path.join(base_dir, "models", "emotion_pipeline_v4.joblib"))
    parser.add_argument("--output-csv", default=os.path.join(base_dir, "submissions", "sample_10k_v4.csv"))
    parser.add_argument("--train-parquet", default="")
    parser.add_argument("--test-parquet", default="")
    args = parser.parse_args()

    os.makedirs(os.path.dirname(os.path.abspath(args.model_path)), exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(args.output_csv)), exist_ok=True)

    if args.mode == "train_and_predict":
        df_train = load_dataset_fast(args.train_csv, args.train_parquet or None)
        pipe = ParliamentaryEmotionPipeline()
        stats = pipe.fit(df_train, themes_xlsx_path=args.themes_xlsx)
        joblib.dump(pipe, args.model_path, compress=3)
        print(f"Saved trained pipeline to {args.model_path}", flush=True)
        del df_train
        gc.collect()

        df_test = load_dataset_fast(args.test_csv, args.test_parquet or None)
        sub = pipe.predict(df_test)
        sub.to_csv(args.output_csv, index=False, lineterminator="\n")
        print(f"Saved V4 submission to {args.output_csv} (shape={sub.shape})", flush=True)
        print(f"Train stats: {stats}", flush=True)

    elif args.mode == "predict":
        pipe: ParliamentaryEmotionPipeline = joblib.load(args.model_path)
        df_test = load_dataset_fast(args.test_csv)
        sub = pipe.predict(df_test)
        sub.to_csv(args.output_csv, index=False, lineterminator="\n")
        print(f"Saved predictions to {args.output_csv} (shape={sub.shape})", flush=True)

    elif args.mode == "demo_10k":
        df_10k = load_dataset_fast(args.test_csv)
        pipe = ParliamentaryEmotionPipeline(n_splits=3, word_max_features=15_000, char_max_features=15_000)
        pipe.fit(df_10k, themes_xlsx_path=args.themes_xlsx)
        sub = pipe.predict(df_10k)
        sub.to_csv(args.output_csv, index=False, lineterminator="\n")
        print(f"Live 10k fit+predict completed: {args.output_csv} (shape={sub.shape})", flush=True)


if __name__ == "__main__":
    main()
