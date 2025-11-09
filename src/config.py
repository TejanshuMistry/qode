
"""
Configuration helpers for the pipeline.

Reads environment variables (optionally from `.env`) and exposes a typed `Config`.
"""

from dataclasses import dataclass, field
from typing import List, Optional
import os
from dotenv import load_dotenv

load_dotenv()

def _bool(x: str, default: bool) -> bool:
    if x is None:
        return default
    return str(x).strip().lower() in {"1", "true", "yes", "y"}

@dataclass
class Config:
    hashtags: List[str] = field(default_factory=lambda: [
        h.strip().lstrip("#") for h in os.getenv("HASHTAGS", "nifty50,sensex,intraday,banknifty").split(",") if h.strip()
    ])
    min_tweets: int = int(os.getenv("MIN_TWEETS", "2000"))
    scrape_max_minutes: int = int(os.getenv("SCRAPE_MAX_MINUTES", "45"))
    data_dir: str = os.getenv("DATA_DIR", "./data")
    headless: bool = _bool(os.getenv("HEADLESS", "true"), True)
    proxy: Optional[str] = os.getenv("HTTP_PROXY") or os.getenv("HTTPS_PROXY") or os.getenv("PROXY")
    log_dir: str = os.getenv("LOG_DIR", "./logs")
    tfidf_max_features: int = int(os.getenv("TFIDF_MAX_FEATURES", "20000"))
    sample_plot_rows: int = int(os.getenv("SAMPLE_PLOT_ROWS", "50000"))

CONF = Config()
