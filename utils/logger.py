"""
utils/logger.py
Centralized logging setup for the ETF trading bot.
Writes to both console and a rotating log file.
"""

import logging
import os
from logging.handlers import RotatingFileHandler


def setup_logger(
    name: str = "etf_bot",
    log_file: str = "data/etf_bot.log",
    level: int = logging.INFO,
) -> logging.Logger:
    os.makedirs(os.path.dirname(log_file), exist_ok=True)

    logger = logging.getLogger(name)
    logger.setLevel(level)

    if not logger.handlers:
        fmt = logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        # Console
        ch = logging.StreamHandler()
        ch.setFormatter(fmt)
        logger.addHandler(ch)

        # Rotating file (5 MB × 5 backups)
        fh = RotatingFileHandler(log_file, maxBytes=5 * 1024 * 1024, backupCount=5)
        fh.setFormatter(fmt)
        logger.addHandler(fh)

    return logger
