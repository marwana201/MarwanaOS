"""Atomic Storage and Safe Persistence Service for MarwanaOS.
Prevents JSON file corruption from incomplete writes, crashes, or abrupt termination.
Guarantees:
- Atomic file replacement via os.replace
- Safe directory creation
- Flush and fsync to underlying storage
- Clean exception handling with descriptive error logging
- Fallback preservation on decode errors
"""

from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
from typing import Any, Callable

from core.logger import get_logger

logger = get_logger("Storage")


def atomic_write(path: str | Path, content: str | bytes, encoding: str = "utf-8") -> bool:
    """Atomically write text or binary data to target path.
    Writes first to a sibling temporary file, flushes/syncs, and uses os.replace.
    """
    target = Path(path).resolve()

    # Temporary file in the same directory to ensure same filesystem partition for atomic rename
    temp_file = None
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        is_binary = isinstance(content, bytes)
        mode = "wb" if is_binary else "w"
        
        # Create temp file in target's directory
        with tempfile.NamedTemporaryFile(
            mode=mode,
            dir=str(target.parent),
            prefix=f".{target.stem}_",
            suffix=".tmp",
            delete=False,
            encoding=None if is_binary else encoding,
        ) as tf:
            temp_file = Path(tf.name)
            tf.write(content)
            tf.flush()
            os.fsync(tf.fileno())

        # Atomic replacement
        os.replace(temp_file, target)
        return True
    except Exception as err:
        logger.error("Atomic write failed for %s: %s", target, err, exc_info=True)
        if temp_file and temp_file.exists():
            try:
                temp_file.unlink(missing_ok=True)
            except OSError:
                pass
        return False


def read_json(path: str | Path, default: Any = None) -> Any:
    """Safely read and parse a JSON file, returning `default` if missing or corrupted."""
    target = Path(path).resolve()
    if not target.is_file():
        return default

    try:
        with open(target, "r", encoding="utf-8") as f:
            return json.load(f)
    except (json.JSONDecodeError, UnicodeDecodeError) as err:
        logger.warning("JSON decode error in %s: %s. Returning fallback.", target, err)
        return default
    except OSError as err:
        logger.error("Failed to read file %s: %s", target, err)
        return default


def write_json(path: str | Path, data: Any, indent: int = 2) -> bool:
    """Serialize data to JSON and atomically write to target path."""
    target = Path(path).resolve()
    try:
        serialized = json.dumps(data, ensure_ascii=False, indent=indent)
    except (TypeError, ValueError) as err:
        logger.error("JSON serialization failed for %s: %s", target, err)
        return False

    return atomic_write(target, serialized, encoding="utf-8")


def safe_modify_json(path: str | Path, modifier_fn: Callable[[Any], Any], default: Any = None) -> bool:
    """Read JSON, apply modifier callback, and atomically save the result."""
    current = read_json(path, default=default)
    modified = modifier_fn(current)
    return write_json(path, modified)
