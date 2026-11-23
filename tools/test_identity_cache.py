"""Verify that load_ai_identity() always returns the compact runtime identity.

This test catches the cache-invalidation bug where a second call returned the
full 8 KB document instead of the compact runtime identity (~600 tokens).
"""
from pathlib import Path
import os
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import core.ai_lab as lab


def main():
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        originals = {
            "IDENTITY_FILE": lab.IDENTITY_FILE,
            "_identity_cache": lab._identity_cache,
        }
        try:
            lab.IDENTITY_FILE = root / "MARWANA_AI.txt"
            lab._identity_cache = {"mtime": None, "content": lab.DEFAULT_IDENTITY,
                                   "runtime": lab.RUNTIME_IDENTITY}

            # Write the full identity document (simulating the user's 8 KB file).
            lab.IDENTITY_FILE.write_text(lab.DEFAULT_IDENTITY, encoding="utf-8")

            # First call: reads from disk, populates cache.
            first = lab.load_ai_identity()
            assert "MARWANA AI" in first, "identity must mention MARWANA AI"
            first_len = len(first)

            # Second call: must hit cache and return the *same* compact result.
            second = lab.load_ai_identity()
            assert second == first, (
                f"cache returned a different value on second call "
                f"(first={first_len} chars, second={len(second)} chars)"
            )

            # Third call: still identical.
            third = lab.load_ai_identity()
            assert third == first, "third call diverged from first"

            # The returned identity must be the compact runtime variant.
            # With the default identity document, the runtime identity is the
            # optimised RUNTIME_IDENTITY constant (which may be slightly longer
            # than the very short DEFAULT_IDENTITY but much shorter than the
            # real user's 8 KB document).
            assert first == lab.RUNTIME_IDENTITY, (
                "when the identity file matches DEFAULT_IDENTITY, "
                "load_ai_identity must return RUNTIME_IDENTITY exactly"
            )

            # After modifying the file, the cache must refresh.
            # The supplement path takes the first 1200 chars of the document
            # as a bounded user supplement, so our custom note must appear
            # early in the document to show up in the runtime identity.
            custom = "## CUSTOM\nExtra user notes.\n\n" + lab.DEFAULT_IDENTITY
            padding = "\n".join(f"Sectie {i}: " + "x" * 200 for i in range(30))
            custom += "\n" + padding
            lab.IDENTITY_FILE.write_text(custom, encoding="utf-8")
            # Filesystems/VMs with coarse timestamp granularity can give the
            # rapid second write the same st_mtime_ns; force a distinct mtime
            # so the cache-invalidation path is actually exercised.
            st = lab.IDENTITY_FILE.stat()
            os.utime(lab.IDENTITY_FILE, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))
            refreshed = lab.load_ai_identity()
            assert "CUSTOM" not in first, "first call must not contain CUSTOM"
            # The refreshed identity must contain the user supplement.
            assert "USER NOTES" in refreshed, \
                "refreshed identity must include the USER NOTES header"
            assert "Extra user notes" in refreshed, \
                "refreshed identity must reflect the custom notes from the updated file"
            # It must still be compact relative to the large document.
            assert len(refreshed) < len(custom), (
                f"refreshed identity ({len(refreshed)} chars) must be shorter than "
                f"the full document ({len(custom)} chars)"
            )

            # Repeated calls after refresh must remain stable.
            stable = lab.load_ai_identity()
            assert stable == refreshed, "post-refresh cache is unstable"

            print(f"Identity cache test passed  "
                  f"(compact={first_len} chars, custom_full={len(custom)} chars, "
                  f"refreshed={len(refreshed)} chars)")

        finally:
            for name, value in originals.items():
                setattr(lab, name, value)


if __name__ == "__main__":
    main()
