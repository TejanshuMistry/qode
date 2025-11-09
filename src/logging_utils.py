
"""
Structured logging setup.
"""

import logging
import os
from logging.handlers import RotatingFileHandler

def setup_logging(log_dir: str, name: str = "qode") -> logging.Logger:
    os.makedirs(log_dir, exist_ok=True)
    logger = logging.getLogger(name)
    if logger.handlers:
        return logger
    logger.setLevel(logging.INFO)
    fmt = logging.Formatter('%(asctime)s | %(levelname)s | %(name)s | %(message)s')
    # Console
    ch = logging.StreamHandler()
    ch.setFormatter(fmt)
    logger.addHandler(ch)
    # Rotating file
    fh = RotatingFileHandler(os.path.join(log_dir, f"{name}.log"), maxBytes=5_000_000, backupCount=4)
    fh.setFormatter(fmt)
    logger.addHandler(fh)
    return logger
