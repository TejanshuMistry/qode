
"""
Data cleaning and normalization utilities.
"""

import re
import pandas as pd
from typing import Tuple
from .config import CONF
from .logging_utils import setup_logging

logger = setup_logging(CONF.log_dir, "processing")

MENTION_RE = re.compile(r"@([A-Za-z0-9_]{1,15})")
HASHTAG_RE = re.compile(r"#([^\s#]+)")

def clean_text(s: str) -> str:
    if not isinstance(s, str):
        return ""
    # Normalize whitespace, remove zero-widths, keep Indic scripts intact
    s = s.replace("\u200b", "").replace("\u200c", "").replace("\u200d", "")
    s = re.sub(r"\s+", " ", s).strip()
    return s

def normalize_parquet(in_path: str, out_path: str):
    df = pd.read_parquet(in_path, engine="pyarrow")
    # Basic normalization
    df["content"] = df["content"].map(clean_text)
    df["timestamp_utc"] = pd.to_datetime(df["timestamp_utc"], errors="coerce")
    df["scraped_at_utc"] = pd.to_datetime(df["scraped_at_utc"], errors="coerce")
    # Ensure lists
    df["mentions"] = df["mentions"].map(lambda x: x if isinstance(x, list) else [])
    df["hashtags_in_text"] = df["hashtags_in_text"].map(lambda x: x if isinstance(x, list) else [])
    # Re-extract for safety
    df["mentions"] = df["content"].map(lambda t: MENTION_RE.findall(t))
    df["hashtags_in_text"] = df["content"].map(lambda t: [h.lstrip("#") for h in HASHTAG_RE.findall(t)])
    # Drop empty content rows
    df = df[df["content"].str.len() > 0]
    df.to_parquet(out_path, index=False)
    logger.info("Normalized data written to %s (rows=%d)", out_path, len(df))
