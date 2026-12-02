"""Non-GUI tests for MARWANA CHAT's local session and mode foundations."""
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import core.ai_lab as lab
import core.chat_sessions as chat
import core.ai_runtime as runtime


def main():
    assert lab.resolve_model_mode("Potato Mode", [{"name": "qwen2.5-coder:0.5b"}])["available"]
    assert not lab.resolve_model_mode("Ultra Mode", [{"name": "qwen2.5-coder:0.5b"}])["available"]
    assert [item["name"] for item in lab.available_model_modes([])] == [
        "Potato Mode", "Balanced Mode", "Balanced+ Mode", "Ultra Mode",
        "Vision (snel)", "Vision (kwaliteit)"]
    with tempfile.TemporaryDirectory() as temporary:
        original_dir, original_file, original_legacy = chat.AI_LAB_DIR, chat.SESSIONS_FILE, chat.CHAT_FILE
        try:
            chat.AI_LAB_DIR = Path(temporary); chat.SESSIONS_FILE = chat.AI_LAB_DIR / "sessions.json"; chat.CHAT_FILE = chat.AI_LAB_DIR / "legacy.json"
            first = chat.new_session("Les 1")
            first["messages"] = [{"role": "user", "content": "Hallo"}, {"role": "assistant", "content": "Hoi"}]
            chat.save_session(first)
            assert chat.get_session(first["id"])["messages"][0]["content"] == "Hallo"
            assert len(chat.sessions("hoi")) == 1
            first["favorite"] = True; chat.save_session(first)
            target = chat.AI_LAB_DIR / "les.md"; chat.export_session(first, target, markdown=True)
            assert target.exists() and "Hallo" in target.read_text(encoding="utf-8")
            assert chat.delete_session(first["id"])
        finally:
            chat.AI_LAB_DIR, chat.SESSIONS_FILE, chat.CHAT_FILE = original_dir, original_file, original_legacy
    manager = runtime.AIRuntimeManager()
    original_status = runtime.ollama_status
    try:
        runtime.ollama_status = lambda: (True, [], "API bereikbaar")
        assert manager.ensure_running(timeout=0.01)
        assert not manager.started_by_marwana
    finally:
        runtime.ollama_status = original_status
    print("MARWANA CHAT foundation tests passed")


if __name__ == "__main__":
    main()
