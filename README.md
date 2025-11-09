
# Qode Technical Assignment — Real-time Market Intelligence (Twitter/X)

This repository provides a **production‑ready**, end‑to‑end pipeline to: **collect**, **process**, **store**, and **analyze** Indian stock‑market tweets from X (Twitter) **without paid APIs**, using **Selenium**. It is designed for **scalability, robustness, and low memory**, and produces **Parquet** datasets and **quantitative trading signals** from text.

> Targets the hashtags: `#nifty50`, `#sensex`, `#intraday`, `#banknifty`. Collects ≥2000 tweets from the **last 24 hours** (configurable).

---

## Features

- **Headless Selenium** scraper for X (no paid API), with:
  - Randomized **user‑agents**, human‑like scroll & jitter, **backoff** and retry.
  - **Shadow‑DOM‑safe** locators and resilient parsing for username, timestamp, content, and engagement (likes, reposts).
  - **Unicode/Indic** text handling, hashtag & mention extraction.
- **Streaming write to Parquet** (`pyarrow`), schema‑enforced, **deduplication** by `tweet_id`.
- **Text → Signal** (TF‑IDF + optional VADER sentiment) and **signal aggregation** with a simple confidence interval.
- **Low‑memory plotting** via sampling/downcasting.
- **Structured logs** and robust error handling.
- **Scalable** structure ready for 10x data.

---

## Quick Start

### 1) Python & Chrome

- Python 3.10+ recommended.
- Install **Google Chrome** (or Chromium).  
  The scraper uses Selenium with the bundled driver (via `undetected-chromedriver`) — no manual driver download required.

### 2) Create a virtual environment

```bash
python -m venv .venv
source .venv/bin/activate  # on Windows: .venv\Scripts\activate
pip install --upgrade pip
pip install -r requirements.txt
```

### 3) (Optional) Configure `.env`

Create a `.env` file in the project root if you want to override defaults:
```
# Hashtags to scrape (comma separated, without #)
HASHTAGS=nifty50,sensex,intraday,banknifty
# Minimum tweets to collect across all searches
MIN_TWEETS=2200
# Max runtime for scraping, in minutes (safety valve)
SCRAPE_MAX_MINUTES=45
# Output folder
DATA_DIR=./data
# Headless browser
HEADLESS=true
```

### 4) Run the pipeline

```bash
python -m src.main scrape
# then
python -m src.main process
# then
python -m src.main analyze
```

Or run **all stages** sequentially:

```bash
python -m src.main all
```

Artifacts:
- Parquet dataset: `data/tweets.parquet`
- Cleaned & deduped Parquet: `data/tweets_clean.parquet`
- Analysis & plots in `data/analysis/`

---

## Project Structure

```
qode-assignment/
├── data/
├── logs/
├── src/
│   ├── __init__.py
│   ├── config.py
│   ├── logging_utils.py
│   ├── scraper.py
│   ├── processing.py
│   ├── storage.py
│   ├── analysis.py
│   └── main.py
├── requirements.txt
├── README.md
└── .env            (optional)
```

---

## Notes on Anti‑bot & Rate Limits

- **Randomized waits**, **scroll bursts**, staggered hashtag queries.
- Exponential **backoff** on page stalls or content lock.
- Supports optional **HTTP/SOCKS proxy** via environment variables (see `config.py`).

> Scraping X may change as the site evolves. CSS/XPath locators are implemented defensively and consolidated in one place to ease maintenance.

---

## Evaluation Mapping

- Data Collection: Selenium scraper, ≥2000 tweets/24h.  
- Technical Implementation: Backoff, robust locators, structured logging, docstrings.
- Processing & Storage: Cleaning, Unicode safety, Parquet schema, dedup.
- Analysis & Insights: TF‑IDF vectors, simple sentiment signal, aggregation + CI.
- Performance Optimization: Chunking, streaming to Parquet, downcasting, vectorized ops.

---

## License

For evaluation use.
