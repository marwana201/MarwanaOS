"""Safe local persistence helpers for MarwanaOS user-created content."""
import json
import shutil
from pathlib import Path
from uuid import uuid4

from core.config import APP_DATA_DIR, data_root
from core.storage import atomic_write, read_json as storage_read_json, write_json as storage_write_json

# Sentinel for the import-time binding.  A reassigned ``APP_DATA_DIR``
# (the long-standing test/embedding override seam) wins; otherwise the
# root follows ``MARWANAOS_DATA_DIR`` at call time.
_IMPORT_APP_DATA_DIR = APP_DATA_DIR


def _root() -> Path:
    if APP_DATA_DIR != _IMPORT_APP_DATA_DIR:
        return Path(APP_DATA_DIR)
    return data_root()


def data_dir(name):
    path = _root() / name
    path.mkdir(parents=True, exist_ok=True)
    return path


def read_json(name, fallback):
    path = data_dir("data") / name
    return storage_read_json(path, default=fallback)


def write_json(name, value):
    path = data_dir("data") / name
    return storage_write_json(path, value, indent=2)


def copy_wallpaper(source):
    source = Path(source)
    destination = data_dir("wallpapers") / f"{uuid4().hex}{source.suffix.lower()}"
    shutil.copy2(source, destination)
    return destination
