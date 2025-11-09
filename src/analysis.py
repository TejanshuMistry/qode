
"""
Analysis: Text->Signal (TF-IDF + sentiment), aggregation and memory-efficient plots.
"""

import os
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.base import BaseEstimator, TransformerMixin
import matplotlib.pyplot as plt
from typing import Tuple
from .config import CONF
from .logging_utils import setup_logging

logger = setup_logging(CONF.log_dir, "analysis")

class HeuristicSentiment(BaseEstimator, TransformerMixin):
    """
    Very light-weight sentiment proxy (no external models).
    Produces a single scalar per text using a small lexicon.
    """
    POS = {"bull", "buy", "up", "breakout", "green", "rally", "long", "support"}
    NEG = {"bear", "sell", "down", "breakdown", "red", "fall", "short", "resistance"}

    def fit(self, X, y=None):
        return self

    def transform(self, X):
        def score(text: str) -> float:
            if not isinstance(text, str):
                return 0.0
            t = text.lower()
            p = sum(1 for w in self.POS if w in t)
            n = sum(1 for w in self.NEG if w in t)
            return float(p - n)
        return np.array([score(x) for x in X]).reshape(-1, 1)

def build_vectorizer(max_features: int) -> TfidfVectorizer:
    return TfidfVectorizer(
        max_features=max_features,
        ngram_range=(1,2),
        min_df=2,
        dtype=np.float32,
        strip_accents=None,
    )

def compute_signals(parquet_path: str) -> pd.DataFrame:
    df = pd.read_parquet(parquet_path, engine="pyarrow")
    # Downcast counts
    for c in ["likes","reposts","replies"]:
        df[c] = pd.to_numeric(df[c], downcast="integer", errors="coerce").fillna(0).astype("int32")
    df["content"] = df["content"].astype(str)

    # Text -> vector (TF-IDF) and a tiny sentiment feature
    vec = build_vectorizer(CONF.tfidf_max_features)
    X_tfidf = vec.fit_transform(df["content"])
    X_sent = HeuristicSentiment().fit_transform(df["content"])

    # Combine into a simple linear model to produce a scalar "signal"
    # Here, we regress engagement proxy to learn weights, falling back to TF-IDF norms.
    y_eng = (df["likes"] * 2 + df["reposts"] * 3 + df["replies"]).astype(np.float32)
    model = Ridge(alpha=1.0, random_state=0)
    # For speed/memory, use the TF-IDF L2 norm as one feature + sentiment
    tfidf_norm = np.sqrt((X_tfidf.power(2)).sum(axis=1)).A1.astype(np.float32)
    X = np.vstack([tfidf_norm, X_sent.ravel()]).T
    model.fit(X, y_eng)
    raw_signal = model.predict(X).astype(np.float32)
    # Normalize to z-score
    z = (raw_signal - raw_signal.mean()) / (raw_signal.std() + 1e-6)
    df["signal"] = z.astype(np.float32)
    return df

def aggregate_signals(df: pd.DataFrame) -> pd.DataFrame:
    g = df.copy()
    g["minute"] = g["timestamp_utc"].dt.floor("min")
    out = (g.groupby(["hashtag","minute"])["signal"]
           .agg(["mean","count","std"])
           .rename(columns={"mean":"signal_mean","count":"n","std":"signal_std"})
           .reset_index())
    out["ci95_low"] = out["signal_mean"] - 1.96 * (out["signal_std"] / np.sqrt(out["n"].clip(lower=1)))
    out["ci95_high"]= out["signal_mean"] + 1.96 * (out["signal_std"] / np.sqrt(out["n"].clip(lower=1)))
    return out

def plot_signals(agg: pd.DataFrame, out_dir: str):
    os.makedirs(out_dir, exist_ok=True)
    # Sample to keep plots lightweight
    tags = sorted(agg["hashtag"].unique())
    for tag in tags:
        sub = agg[agg["hashtag"]==tag]
        if len(sub) > CONF.sample_plot_rows:
            sub = sub.sample(CONF.sample_plot_rows, random_state=0).sort_values("minute")
        plt.figure()
        plt.plot(sub["minute"], sub["signal_mean"], label=f"{tag} signal")
        # Avoid specifying colors/styles per instructions
        plt.fill_between(sub["minute"], sub["ci95_low"], sub["ci95_high"], alpha=0.2)
        plt.title(f"Signal over time — #{tag}")
        plt.xlabel("Time")
        plt.ylabel("Signal (z)")
        plt.legend()
        out_path = os.path.join(out_dir, f"signal_{tag}.png")
        plt.savefig(out_path, dpi=140, bbox_inches="tight")
        plt.close()

def run_analysis(clean_path: str, out_dir: str):
    df = compute_signals(clean_path)
    agg = aggregate_signals(df)
    out_dir = os.path.join(out_dir, "analysis")
    os.makedirs(out_dir, exist_ok=True)
    df.to_parquet(os.path.join(out_dir, "tweets_with_signals.parquet"), index=False)
    agg.to_parquet(os.path.join(out_dir, "signal_agg.parquet"), index=False)
    plot_signals(agg, out_dir)
    logger.info("Analysis artifacts written to %s", out_dir)
