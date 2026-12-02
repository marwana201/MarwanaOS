"""Central Logging Service for MarwanaOS.
Provides thread-safe, non-blocking logging with automatic file rotation,
custom formatting, structured context, and clean terminal mirroring.
"""

from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
import os
from pathlib import Path
import sys
from typing import Any

from core.config import APP_DATA_DIR

LOG_DIR = APP_DATA_DIR / "logs"
MAIN_LOG_FILE = LOG_DIR / "marwanaos.log"

_initialized = False
_loggers: dict[str, logging.Logger] = {}


class MarwanaFormatter(logging.Formatter):
    """Clean, high-precision formatter displaying timestamp, level, module and message."""

    def format(self, record: logging.LogRecord) -> str:
        record.shortname = record.name.split(".")[-1]
        return super().format(record)


def init_logging(level: int | None = None, max_bytes: int = 5 * 1024 * 1024, backup_count: int = 3) -> None:
    """Initialize the root MarwanaOS logger hierarchy and ensure log directories exist."""
    global _initialized
    if _initialized:
        return
    if level is None:
        try:
            from core.config import load_config
            level_name = str(load_config().get("logging", {}).get("level", "info")).lower()
        except Exception:
            level_name = "info"
        level = {"debug": logging.DEBUG, "info": logging.INFO,
                 "warning": logging.WARNING}.get(level_name, logging.INFO)

    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        pass

    root_logger = logging.getLogger("MarwanaOS")
    root_logger.setLevel(level)

    # Prevent duplicating handlers if re-called
    if not root_logger.handlers:
        fmt = "[%(asctime)s] [%(levelname)-7s] [%(shortname)s] %(message)s"
        datefmt = "%Y-%m-%d %H:%M:%S"
        formatter = MarwanaFormatter(fmt=fmt, datefmt=datefmt)

        # 1. Rotating File Handler (default 5MB x 3 backups)
        try:
            file_handler = RotatingFileHandler(
                filename=str(MAIN_LOG_FILE),
                maxBytes=max_bytes,
                backupCount=backup_count,
                encoding="utf-8",
                delay=True,
            )
            file_handler.setLevel(level)
            file_handler.setFormatter(formatter)
            root_logger.addHandler(file_handler)
        except OSError:
            pass

        # 2. Console Stream Handler (sys.stdout)
        # Windows consoles default to a legacy codepage (e.g. cp1252) that
        # cannot encode emoji/CJK; replace unencodable chars instead of
        # raising UnicodeEncodeError inside logging.emit.
        for _stream in (sys.stdout, sys.stderr):
            try:
                if _stream is not None and hasattr(_stream, "reconfigure"):
                    _stream.reconfigure(errors="replace")
            except Exception:
                pass
        console_stream = sys.stdout or sys.stderr
        if console_stream is not None:
            console_handler = logging.StreamHandler(console_stream)
            console_handler.setLevel(level)
            console_handler.setFormatter(formatter)
            root_logger.addHandler(console_handler)

    _initialized = True


def get_logger(name: str = "") -> logging.Logger:
    """Return a scoped logger under the 'MarwanaOS' namespace."""
    if not _initialized:
        init_logging()

    if not name or name == "MarwanaOS":
        full_name = "MarwanaOS"
    elif not name.startswith("MarwanaOS."):
        full_name = f"MarwanaOS.{name}"
    else:
        full_name = name

    if full_name not in _loggers:
        _loggers[full_name] = logging.getLogger(full_name)

    return _loggers[full_name]
