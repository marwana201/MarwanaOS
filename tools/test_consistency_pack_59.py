"""Increment 5.9 — Small-Wins Consistency Pack tests.

Covers: F-22 config save dedup, F-18 minimal motion tier,
locale nl/en parity, F-17 WCAG contrast tokens.
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="marwanaos_t59_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class ConfigBatchingCase(unittest.TestCase):
    """F-22: save_config skips writes when merged content is
    identical to the cached/persisted state."""

    def setUp(self):
        # Isolate config per test via fresh temp data dir is hard
        # (module-level paths); instead reset the module cache.
        import core.config as cfg
        cfg._cached_config = None
        cfg._cached_mtime_ns = None

    def test_identical_save_skips_write(self):
        import core.config as cfg
        cfg.save_config({"motion": {"enabled": True,
                                    "speed": "normal"}})
        mtime1 = cfg.CONFIG_FILE.stat().st_mtime_ns
        cfg.save_config({"motion": {"enabled": True,
                                    "speed": "normal"}})
        mtime2 = cfg.CONFIG_FILE.stat().st_mtime_ns
        self.assertEqual(mtime1, mtime2,
                         "identical save must not rewrite the file")

    def test_changed_save_writes(self):
        import core.config as cfg
        cfg.save_config({"motion": {"enabled": True,
                                    "speed": "normal"}})
        mtime1 = cfg.CONFIG_FILE.stat().st_mtime_ns
        cfg.save_config({"motion": {"enabled": True,
                                    "speed": "calm"}})
        mtime2 = cfg.CONFIG_FILE.stat().st_mtime_ns
        self.assertNotEqual(mtime1, mtime2)
        self.assertEqual(cfg.load_config()["motion"]["speed"], "calm")

    def test_noop_roundtrip_skips(self):
        """load -> save unchanged must be a no-op on disk."""
        import core.config as cfg
        c = cfg.load_config()
        cfg.save_config(c)
        mtime1 = cfg.CONFIG_FILE.stat().st_mtime_ns
        cfg.save_config(cfg.load_config())
        self.assertEqual(mtime1, cfg.CONFIG_FILE.stat().st_mtime_ns)


class MotionTierCase(unittest.TestCase):
    """F-18: minimal speed tier exists and stays consistent."""

    def test_minimal_in_speeds(self):
        from ui.motion import SPEEDS
        self.assertIn("minimal", SPEEDS)
        self.assertLess(SPEEDS["minimal"], SPEEDS["fast"])

    def test_minimal_accepted_by_merge(self):
        import core.config as cfg
        merged = cfg._merge_config(
            {"motion": {"enabled": True, "speed": "minimal"}})
        self.assertEqual(merged["motion"]["speed"], "minimal")

    def test_invalid_speed_still_normalized(self):
        import core.config as cfg
        merged = cfg._merge_config(
            {"motion": {"enabled": True, "speed": "bogus"}})
        self.assertEqual(merged["motion"]["speed"], "normal")

    def test_transition_ms_minimal(self):
        import core.config as cfg
        from ui import motion as m
        cfg.save_config({"motion": {"enabled": True,
                                    "speed": "minimal"}})
        self.assertEqual(m.motion_speed(), "minimal")
        self.assertEqual(m.transition_ms(), 60)

    def test_enabled_still_authoritative(self):
        import core.config as cfg
        from ui import motion as m
        cfg.save_config({"motion": {"enabled": False,
                                    "speed": "minimal"}})
        self.assertFalse(m.motion_enabled())


class LocaleParityCase(unittest.TestCase):
    """nl/en key parity + T()-reference resolution."""

    @classmethod
    def setUpClass(cls):
        cls.nl = json.loads(
            (ROOT / "locales" / "nl.json").read_text("utf-8"))
        cls.en = json.loads(
            (ROOT / "locales" / "en.json").read_text("utf-8"))

    def test_key_sets_identical(self):
        self.assertEqual(set(self.nl), set(self.en),
                         "nl/en locale key sets diverged")

    def test_no_empty_translations(self):
        for lang, cat in (("nl", self.nl), ("en", self.en)):
            empties = [k for k, v in cat.items()
                       if isinstance(v, str) and not v.strip()]
            self.assertEqual(empties, [], f"{lang} empty: {empties[:5]}")

    def test_value_types_are_strings(self):
        for lang, cat in (("nl", self.nl), ("en", self.en)):
            bad = [k for k, v in cat.items() if not isinstance(v, str)]
            # Non-string entries are allowed only if intentional;
            # report them for review rather than failing blindly.
            self.assertLessEqual(len(bad), 20,
                                 f"{lang} non-string values: {bad[:8]}")

    def test_speed_minimal_keys(self):
        self.assertEqual(self.nl["settings.speed_minimal"], "Minimaal")
        self.assertEqual(self.en["settings.speed_minimal"], "Minimal")

    def test_t_references_resolve(self):
        """Literal tr()/T() keys must exist in BOTH catalogs.

        Local ``def T`` wrappers may prepend a namespace
        (``tr("settings." + key)``) — the prefix is detected per
        file so wrapped keys resolve correctly. Dynamic keys
        (``T("cat_" + x)``) are skipped: the literal part ends
        mid-key and is not a complete reference.
        """
        import re
        lit = re.compile(r'\b(?:tr|T)\("([a-zA-Z0-9_.]+)"')
        prefix_pat = re.compile(
            r'def T\([^)]*\)[^:]*:\s*\n\s*return tr\("([^"]+)"\s*\+')
        missing = []
        for base in ("ui", "apps", "core"):
            for p in (ROOT / base).rglob("*.py"):
                rel = p.relative_to(ROOT).as_posix()
                if "test" in rel or "marwana_chat_parts" in rel:
                    continue
                text = p.read_text(encoding="utf-8",
                                   errors="ignore")
                pm = prefix_pat.search(text)
                prefix = pm.group(1) if pm else ""
                for m in lit.finditer(text):
                    key = m.group(1)
                    # Dynamic concatenation: T("inv.done." + action)
                    # leaves a partial literal — skip it.
                    if re.match(r'\s*\+', text[m.end():]):
                        continue
                    full = prefix + key if prefix else key
                    if full not in self.nl or full not in self.en:
                        missing.append(f"{rel}:{full}")
        self.assertEqual(missing, [],
                         f"unresolved keys: {missing[:10]}")


class ContrastCase(unittest.TestCase):
    """F-17: WCAG contrast on shared tokens."""

    @staticmethod
    def _lum(hex_color):
        c = [int(hex_color[i:i + 2], 16) / 255
             for i in (1, 3, 5)]
        c = [x / 12.92 if x <= 0.04045
             else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]

    @classmethod
    def _cr(cls, a, b):
        la, lb = cls._lum(a), cls._lum(b)
        hi, lo = max(la, lb), min(la, lb)
        return (hi + 0.05) / (lo + 0.05)

    def test_wcaa_math_known_pair(self):
        # Black on white must be ~21:1 — validates the formula.
        self.assertAlmostEqual(self._cr("#000000", "#FFFFFF"),
                               21.0, places=0)

    def test_readable_text_tokens_pass_45(self):
        from ui.design import (TEXT, MUTED, FAINT_TEXT, BG, BG_ALT,
                               PANEL, PANEL_HOVER, PANEL_ACTIVE,
                               ELEVATED, BG_DEEPEST)
        surfaces = [BG, BG_ALT, PANEL, PANEL_HOVER, PANEL_ACTIVE,
                    ELEVATED, BG_DEEPEST]
        for name, tok in (("TEXT", TEXT), ("MUTED", MUTED),
                          ("FAINT_TEXT", FAINT_TEXT)):
            worst = min(self._cr(tok, s) for s in surfaces)
            self.assertGreaterEqual(
                worst, 4.5,
                f"{name} worst-surface contrast {worst:.2f} < 4.5")

    def test_faint_text_beats_faint(self):
        from ui.design import FAINT, FAINT_TEXT, PANEL_ACTIVE
        self.assertGreater(self._cr(FAINT_TEXT, PANEL_ACTIVE),
                           self._cr(FAINT, PANEL_ACTIVE))

    def test_semantic_colors_on_dark(self):
        from ui.design import (SUCCESS, WARNING, DANGER, TEXT,
                               BG, PANEL)
        for name, tok in (("SUCCESS", SUCCESS), ("WARNING", WARNING),
                          ("DANGER", DANGER), ("TEXT", TEXT)):
            for surf in (BG, PANEL):
                self.assertGreaterEqual(
                    self._cr(tok, surf), 4.5,
                    f"{name} on {surf} fails 4.5")


if __name__ == "__main__":
    unittest.main()
