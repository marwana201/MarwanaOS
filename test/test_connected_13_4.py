"""WP-Connected-13.4 — conversation-list search & filtering.

Covers the pure helpers in ``ui.connected_common`` (haystack, filter
matching, combined query+filter) and the pane-level state methods that
are safe without a Tk display. Widget rendering itself stays covered by
the headless constraint documented in the 13.1 report.
"""

import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ui import connected_chat as cc  # noqa: E402
from ui.connected_common import (  # noqa: E402
    CONV_FILTERS, _conv_filter_match, _conv_search_text, _conv_unread,
    _filter_conversations)


def _conv(cid, type_="direct", title=None, other=None, unread=0,
          preview=None, **kw):
    c = {"id": cid, "type": type_, "title": title, "unread": unread,
         "other_user": other, "member_count": 2,
         "last_message": ({"preview": preview}
                          if preview is not None else None)}
    c.update(kw)
    return c


DM_ANNA = _conv("c1", other={"display_name": "Anna de Vries",
                            "username": "anna"}, unread=3,
                preview="see you at 14:00")
DM_BOB = _conv("c2", other={"display_name": "Bob", "username": "bob"},
               preview="lunch?")
GRP = _conv("c3", type_="group", title="Math Dept",
            unread=0, preview="minutes attached")
GRP2 = _conv("c4", type_="group", title="Exam prep",
             unread=7)
CONVS = [DM_ANNA, DM_BOB, GRP, GRP2]


class TestSearchText(unittest.TestCase):
    def test_title_match(self):
        self.assertIn("math dept", _conv_search_text(GRP))

    def test_display_title_fallback_for_dm(self):
        # DM without title resolves to the counterpart's name.
        self.assertIn("anna de vries", _conv_search_text(DM_ANNA))

    def test_username_match(self):
        self.assertIn("anna", _conv_search_text(DM_ANNA))
        self.assertIn("bob", _conv_search_text(DM_BOB))

    def test_last_message_preview_match(self):
        self.assertIn("lunch?", _conv_search_text(DM_BOB))
        self.assertIn("minutes attached", _conv_search_text(GRP))

    def test_casefolded(self):
        self.assertIn("ANNA", _conv_search_text(DM_ANNA).upper())


class TestFilterConversations(unittest.TestCase):
    def test_empty_query_returns_all(self):
        self.assertEqual(_filter_conversations(CONVS), CONVS)
        self.assertEqual(_filter_conversations(CONVS, "  "), CONVS)
        self.assertEqual(_filter_conversations(CONVS, "", "all"),
                         CONVS)

    def test_search_by_name(self):
        out = _filter_conversations(CONVS, "anna")
        self.assertEqual([c["id"] for c in out], ["c1"])

    def test_search_by_group_title(self):
        out = _filter_conversations(CONVS, "exam")
        self.assertEqual([c["id"] for c in out], ["c4"])

    def test_search_case_insensitive(self):
        out = _filter_conversations(CONVS, "MATH")
        self.assertEqual([c["id"] for c in out], ["c3"])

    def test_search_no_results(self):
        self.assertEqual(_filter_conversations(CONVS, "zzz"), [])

    def test_search_by_preview(self):
        out = _filter_conversations(CONVS, "lunch")
        self.assertEqual([c["id"] for c in out], ["c2"])

    def test_unread_filter(self):
        out = _filter_conversations(CONVS, "", "unread")
        self.assertEqual({c["id"] for c in out}, {"c1", "c4"})

    def test_direct_filter(self):
        out = _filter_conversations(CONVS, "", "direct")
        self.assertEqual({c["id"] for c in out}, {"c1", "c2"})

    def test_group_filter(self):
        out = _filter_conversations(CONVS, "", "group")
        self.assertEqual({c["id"] for c in out}, {"c3", "c4"})

    def test_combined_query_and_filter(self):
        # "prep" matches only the group title; unread narrows further
        # to the unread one.
        out = _filter_conversations(CONVS, "prep", "unread")
        self.assertEqual([c["id"] for c in out], ["c4"])
        out = _filter_conversations(CONVS, "anna", "group")
        self.assertEqual(out, [])

    def test_unknown_filter_treated_as_all(self):
        self.assertEqual(_filter_conversations(CONVS, "", "bogus"),
                         CONVS)

    def test_unread_count_spellings(self):
        self.assertEqual(_conv_unread({"unread": 2}), 2)
        self.assertEqual(_conv_unread({"unread_count": 5}), 5)
        self.assertEqual(_conv_unread({}), 0)
        self.assertEqual(_conv_unread({"unread": "x"}), 0)

    def test_large_list(self):
        big = [_conv(f"c{i}", other={"username": f"u{i}"},
                     unread=i % 3) for i in range(500)]
        out = _filter_conversations(big, "u499")
        self.assertEqual([c["id"] for c in out], ["c499"])
        out = _filter_conversations(big, "", "unread")
        self.assertEqual(len(out), sum(1 for i in range(500)
                                       if i % 3))

    def test_non_dict_entries_skipped(self):
        self.assertEqual(_filter_conversations([None, "x", DM_ANNA]),
                         [DM_ANNA])

    def test_none_convs(self):
        self.assertEqual(_filter_conversations(None), [])


class TestPaneFilterState(unittest.TestCase):
    """Pane methods safe without Tk: no conv_list widget -> render_list
    early-returns, so these exercise state transitions only."""

    def _pane(self):
        h = SimpleNamespace(_closed=False, _convs=list(CONVS),
                            _active_conv=None)
        return cc.ConversationPane(h), h

    def test_default_filter_is_all(self):
        p, _ = self._pane()
        self.assertEqual(p._conv_filter, "all")

    def test_set_conv_filter_updates_state(self):
        p, _ = self._pane()
        for key in CONV_FILTERS:
            p._set_conv_filter(key)
            self.assertEqual(p._conv_filter, key)

    def test_set_conv_filter_rejects_unknown(self):
        p, _ = self._pane()
        p._set_conv_filter("bogus")
        self.assertEqual(p._conv_filter, "all")

    def test_clear_conv_search_noop_without_var(self):
        p, _ = self._pane()
        p._clear_conv_search()  # no conv_search_var -> no-op

    def test_clear_conv_search_clears_var(self):
        p, _ = self._pane()
        var = SimpleNamespace(v="anna", get=lambda: var.v,
                              set=lambda s: setattr(var, "v", s))
        p.conv_search_var = var
        var.v = "anna"
        p._clear_conv_search()
        self.assertEqual(var.v, "")


class TestI18nParity(unittest.TestCase):
    NEW_KEYS = ["connected.conv_filter_all", "connected.conv_filter_direct",
                "connected.conv_filter_group",
                "connected.conv_filter_unread", "connected.conv_no_results"]

    def _load(self, lang):
        return json.loads(
            (ROOT / "locales" / f"{lang}.json").read_text("utf-8"))

    def test_new_keys_present_both_locales(self):
        for lang in ("en", "nl"):
            d = self._load(lang)
            for k in self.NEW_KEYS:
                self.assertTrue(d.get(k), f"{lang}:{k} missing")

    def test_connected_parity(self):
        en = {k for k in self._load("en") if k.startswith("connected.")}
        nl = {k for k in self._load("nl") if k.startswith("connected.")}
        self.assertEqual(en, nl)


if __name__ == "__main__":
    unittest.main()
