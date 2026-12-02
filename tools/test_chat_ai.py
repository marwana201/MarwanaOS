"""Tests for core.connected.chat_ai — MarwanAI chat bridge."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.connected import chat_ai


class StripMentionTests(unittest.TestCase):
    def test_plain_message_not_ai(self):
        is_ai, prompt = chat_ai.strip_mention("hello there")
        self.assertFalse(is_ai)
        self.assertEqual(prompt, "hello there")

    def test_mention_detected(self):
        is_ai, prompt = chat_ai.strip_mention(
            "@MarwanAI, explain photosynthesis")
        self.assertTrue(is_ai)
        self.assertEqual(prompt, "explain photosynthesis")

    def test_mention_case_insensitive(self):
        is_ai, prompt = chat_ai.strip_mention("@marwanai help")
        self.assertTrue(is_ai)
        self.assertEqual(prompt, "help")

    def test_legacy_mention_still_works(self):
        is_ai, prompt = chat_ai.strip_mention(
            "@Marwana AI, explain photosynthesis")
        self.assertTrue(is_ai)
        self.assertEqual(prompt, "explain photosynthesis")

    def test_mid_sentence_mention_not_triggered(self):
        is_ai, _ = chat_ai.strip_mention("tell @MarwanAI hello")
        self.assertFalse(is_ai)

    def test_empty_after_mention(self):
        is_ai, prompt = chat_ai.strip_mention("@MarwanAI")
        self.assertTrue(is_ai)
        self.assertEqual(prompt, "")


class HistoryMappingTests(unittest.TestCase):
    def _msg(self, mid, sender_id, content, **kw):
        m = {"id": mid, "content": content, "type": "text",
             "sender": {"id": sender_id}, "deleted": False}
        m.update(kw)
        return m

    def test_roles_mapped_by_sender(self):
        msgs = [
            self._msg("1", "me", "question?"),
            self._msg("2", "peer", "an answer"),
        ]
        hist = chat_ai.chat_history_from_messages(msgs, "me")
        self.assertEqual(hist[0]["role"], "user")
        self.assertEqual(hist[1]["role"], "assistant")

    def test_ai_and_deleted_skipped(self):
        msgs = [
            self._msg("1", "me", "q"),
            self._msg("2", "peer", "old ai", ai=True),
            self._msg("3", "peer", "gone", deleted=True),
            self._msg("4", "peer", "sys", type="system"),
            self._msg("5", "peer", "real"),
        ]
        hist = chat_ai.chat_history_from_messages(msgs, "me")
        self.assertEqual([h["content"] for h in hist], ["q", "real"])

    def test_context_bounded(self):
        msgs = [self._msg(str(i), "peer", "x" * 100)
                for i in range(200)]
        hist = chat_ai.chat_history_from_messages(msgs, "me")
        self.assertLessEqual(len(hist), chat_ai.MAX_CONTEXT_MESSAGES)
        self.assertLessEqual(
            sum(len(h["content"]) for h in hist),
            chat_ai.MAX_CONTEXT_CHARS + 4000)


if __name__ == "__main__":
    unittest.main()
