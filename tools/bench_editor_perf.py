"""Editor performance benchmark for MarwanaOS text inputs.

Measures real Tk widget behavior at 10k/50k/100k/500k/1M chars:
paste insert, keystroke cost, validate_text, notes-store JSON write
(the autosave path), and counter update. Prints a table; exits non-zero
on errors. Run:  python tools/bench_editor_perf.py
"""

import json
import statistics
import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import text_limits  # noqa: E402
from core.storage import atomic_write  # noqa: E402

SIZES = [10_000, 50_000, 100_000, 500_000, 1_000_000]


def bench_insert(text_widget, payload):
    "(Time to insert `payload` into an empty tk.Text, plus a get() read.)"
    t0 = time.perf_counter()
    text_widget.insert("1.0", payload)
    t_insert = time.perf_counter() - t0
    t0 = time.perf_counter()
    text_widget.get("1.0", "end-1c")
    t_get = time.perf_counter() - t0
    return t_insert, t_get


def bench_keystroke(text_widget, n=200):
    "Average cost of a single-char insert+delete pair (typing proxy)."
    samples = []
    for _ in range(n):
        t0 = time.perf_counter()
        text_widget.insert("end", "x")
        text_widget.delete("end-1c", "end")
        samples.append(time.perf_counter() - t0)
    return statistics.mean(samples) * 1000  # ms


def bench_notes_write(payload, tmpdir):
    """Simulate notes autosave: json.dumps + atomic write of a store
    containing one note with `payload` body."""
    store = [{"id": "1", "title": "bench", "body": payload,
              "updated": "2025-01-01T00:00", "favorite": False}]
    path = Path(tmpdir) / "notes.json"
    t0 = time.perf_counter()
    serialized = json.dumps(store, ensure_ascii=False, indent=2)
    t_dump = time.perf_counter() - t0
    t0 = time.perf_counter()
    atomic_write(path, serialized, encoding="utf-8")
    t_write = time.perf_counter() - t0
    return t_dump, t_write


def main():
    root = tk.Tk()
    root.withdraw()
    w = tk.Text(root)
    w.pack()
    label = tk.Label(root, text="")

    print(f"{'chars':>9} | {'paste_ins':>9} | {'get()':>8} | "
          f"{'key_ms':>8} | {'valid_ms':>9} | {'json_ms':>8} | {'wr_ms':>8}")
    print("-" * 78)

    tmpdir = tempfile.mkdtemp(prefix="marwana_bench_")
    payload_cache = {}
    for size in SIZES:
        payload = payload_cache.get(size)
        if payload is None:
            payload = ("The quick brown fox jumps over the lazy dog. "
                       "0123456789\n") * (size // 56 + 1)
            payload = payload[:size]
            payload_cache[size] = payload

        # fresh widget per size for a clean insert measurement
        tw = tk.Text(root)
        t_ins, t_get = bench_insert(tw, payload)
        t_key = bench_keystroke(tw)
        tw.destroy()

        t0 = time.perf_counter()
        text_limits.validate_text(payload, "long_document")
        t_valid = (time.perf_counter() - t0) * 1000

        t_dump, t_wr = bench_notes_write(payload, tmpdir)
        print(f"{size:>9,} | {t_ins:>8.3f}s | {t_get:>7.3f}s | "
              f"{t_key:>7.3f} | {t_valid:>8.3f} | {t_dump*1000:>7.1f} | "
              f"{t_wr*1000:>7.1f}")
        root.update()

    root.destroy()
    print("\nNotes: paste_ins/get are tk.Text costs; json_ms+wr_ms is the "
          "autosave serialization+atomic write now running off-GUI-thread "
          "in apps/notes.py (_persist_now).")


if __name__ == "__main__":
    main()
