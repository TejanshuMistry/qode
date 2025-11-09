
"""
CLI entrypoints for all stages:

- scrape  : run Selenium scraper and write `data/tweets.parquet`
- process : normalize + dedup -> `data/tweets_clean.parquet`
- analyze : compute signals and plots -> `data/analysis/*`
- all     : run everything sequentially
"""

import argparse
import os
from .config import CONF
from .logging_utils import setup_logging
from .scraper import scrape_all
from .storage import write_stream, deduplicate
from .processing import normalize_parquet
from .analysis import run_analysis

logger = setup_logging(CONF.log_dir, "main")

def cmd_scrape():
    out = os.path.join(CONF.data_dir, "tweets.parquet")
    rows = scrape_all()
    write_stream(rows, out)

def cmd_process():
    raw = os.path.join(CONF.data_dir, "tweets.parquet")
    norm = os.path.join(CONF.data_dir, "tweets_norm.parquet")
    clean = os.path.join(CONF.data_dir, "tweets_clean.parquet")
    normalize_parquet(raw, norm)
    deduplicate(norm, clean, subset=("tweet_id",))

def cmd_analyze():
    clean = os.path.join(CONF.data_dir, "tweets_clean.parquet")
    run_analysis(clean, CONF.data_dir)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("stage", choices=["scrape","process","analyze","all"], help="Pipeline stage to run")
    args = ap.parse_args()
    if args.stage == "scrape":
        cmd_scrape()
    elif args.stage == "process":
        cmd_process()
    elif args.stage == "analyze":
        cmd_analyze()
    else:
        cmd_scrape()
        cmd_process()
        cmd_analyze()

if __name__ == "__main__":
    main()
