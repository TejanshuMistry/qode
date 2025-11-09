
"""
Storage layer: streaming writes to Parquet and deduplication.
"""

from typing import Iterable, Dict
import os
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
from .config import CONF
from .logging_utils import setup_logging

logger = setup_logging(CONF.log_dir, "storage")

SCHEMA = pa.schema([
    pa.field("tweet_id", pa.string()),
    pa.field("hashtag", pa.string()),
    pa.field("username", pa.string()),
    pa.field("handle", pa.string()),
    pa.field("timestamp_utc", pa.string()),
    pa.field("content", pa.string()),
    pa.field("likes", pa.int32()),
    pa.field("reposts", pa.int32()),
    pa.field("replies", pa.int32()),
    pa.field("mentions", pa.list_(pa.string())),
    pa.field("hashtags_in_text", pa.list_(pa.string())),
    pa.field("permalink", pa.string()),
    pa.field("scraped_at_utc", pa.string()),
])

def write_stream(rows: Iterable[Dict], out_path: str):
    """Append-optimized streaming write to Parquet."""
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    writer = None
    batch = []
    BATCH_SIZE = 200
    total = 0
    try:
        for row in rows:
            # enforce minimal types / downcast
            row["likes"] = int(row.get("likes") or 0)
            row["reposts"] = int(row.get("reposts") or 0)
            row["replies"] = int(row.get("replies") or 0)
            batch.append(row)
            if len(batch) >= BATCH_SIZE:
                table = pa.Table.from_pylist(batch, schema=SCHEMA, preserve_index=False)
                if writer is None:
                    writer = pq.ParquetWriter(out_path, SCHEMA, compression="zstd")
                writer.write_table(table)
                total += len(batch)
                batch.clear()
        if batch:
            table = pa.Table.from_pylist(batch, schema=SCHEMA, preserve_index=False)
            if writer is None:
                writer = pq.ParquetWriter(out_path, SCHEMA, compression="zstd")
            writer.write_table(table)
            total += len(batch)
        logger.info("Wrote %d rows to %s", total, out_path)
    finally:
        if writer:
            writer.close()

def deduplicate(in_path: str, out_path: str, subset=("tweet_id",)):
    """Deduplicate Parquet by subset keys, preserving latest `scraped_at_utc`."""
    df = pd.read_parquet(in_path, engine="pyarrow")
    df["scraped_at_utc"] = pd.to_datetime(df["scraped_at_utc"], errors="coerce")
    df = df.sort_values(["tweet_id", "scraped_at_utc"]).drop_duplicates(subset=list(subset), keep="last")
    df.to_parquet(out_path, index=False)
    logger.info("Deduped %d -> %d rows into %s", len(df), len(df.drop_duplicates(subset=list(subset))), out_path)
