"""Non-network checks for MarwanAI Lab's storage and safety boundaries."""
from pathlib import Path
import sys
import tempfile
import json

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import core.ai_lab as lab


def main():
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        originals = {name: getattr(lab, name) for name in ("AI_LAB_DIR", "RESEARCH_DIR", "DOWNLOAD_DIR", "EXPERIMENT_DIR", "LOG_FILE", "CATALOG_FILE", "RESULT_FILE", "CHAT_FILE", "IDENTITY_FILE", "_identity_cache", "ollama_status", "urlopen")}
        try:
            lab.AI_LAB_DIR = root; lab.RESEARCH_DIR = root / "research"; lab.DOWNLOAD_DIR = root / "downloads"; lab.EXPERIMENT_DIR = root / "experiments"
            lab.LOG_FILE = root / "log.jsonl"; lab.CATALOG_FILE = lab.RESEARCH_DIR / "catalog.json"; lab.RESULT_FILE = lab.EXPERIMENT_DIR / "evaluations.json"; lab.CHAT_FILE = root / "chat_history.json"; lab.IDENTITY_FILE = root / "MARWANA_AI.txt"; lab._identity_cache = {"mtime": None, "content": lab.DEFAULT_IDENTITY, "runtime": lab.RUNTIME_IDENTITY}
            candidate = lab.Candidate("github", "owner/project", "project", "test", "https://github.com/owner/project", "MIT")
            lab.save_candidate(candidate)
            try: lab.stage_download(candidate.identifier, candidate.url)
            except PermissionError: pass
            else: raise AssertionError("download must require explicit approval")
            lab.approve_candidate(candidate.identifier)
            manifest = lab.stage_download(candidate.identifier, candidate.url)
            assert manifest.exists() and "awaiting_explicit_download_approval" in manifest.read_text(encoding="utf-8")
            lab.record_evaluation({"candidate": candidate.identifier, "correctness": 0.8, "error_rate": 0.2, "latency_ms": 10, "memory_mb": 100, "hardware_compatible": True})
            assert len(lab.evaluation_results()) == 1
            history = [{"role": "user", "content": "Hallo"}, {"role": "assistant", "content": "Hoi"}]
            lab.save_chat_history(history)
            assert lab.load_chat_history() == history
            class FakeResponse:
                def read(self): return json.dumps({"message": {"content": "Lokaal antwoord"}}).encode()
                def __iter__(self):
                    yield b'{"message":{"content":"Live "},"done":false}\n'
                    yield b'{"message":{"content":"antwoord"},"done":true}\n'
                def close(self): pass
                def __enter__(self): return self
                def __exit__(self, *_args): return False
            lab.ollama_status = lambda: (True, [{"name": "test-model"}], "beschikbaar")
            lab.urlopen = lambda _request, timeout=0: FakeResponse()
            assert lab.ollama_chat("test-model", history, "Test") == "Lokaal antwoord"
            assert "".join(lab.ollama_chat_stream("test-model", history, "Test")) == "Live antwoord"
            long_history = [{"role": "user", "content": "u" * 400}, {"role": "assistant", "content": "a" * 400}] * 30
            profile = lab.prompt_profile(long_history, "Nieuwe vraag", context_size=2048)
            assert profile["history_messages"] < len(long_history)
            # prompt_profile bumps undersized windows to 4096 when the prompt
            # would otherwise be truncated; the user's configured size is
            # still recorded separately.
            assert profile["context_size"] >= 2048
            assert profile["configured_context_size"] == 2048
            assert "MarwanAI" in lab.load_ai_identity()
            assert "MARWANA AI" not in lab.load_ai_identity()
            try: lab.ollama_chat("missing", history, "Test")
            except RuntimeError: pass
            else: raise AssertionError("uninstalled model must be rejected")
        finally:
            for name, value in originals.items(): setattr(lab, name, value)
    print("MarwanAI Lab safety tests passed")


if __name__ == "__main__":
    main()
