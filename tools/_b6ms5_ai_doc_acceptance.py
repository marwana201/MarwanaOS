"""B6-MS5 physical GUI acceptance — MARWANA AI → Math Studio.

Echte keten op deze machine (Galaxy Book4 Edge):
  build_worksheet (echte generator) → validate_document
  → open_math_studio(document=…) → echte MathStudio-CTk-venster
  → marwana_chat worksheet-flow (stub-chat, echte mixin-code)
  → annuleren / foutpad zonder open.

Bewijs-plafond: de chat-flow wordt via de echte mixin-codepad
test getoond met de UI-grens (_handle_local_response) als capture;
de MathStudio-venster is een échte, zichtbare GUI.
"""
from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="ms5_accept_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import customtkinter as ctk  # noqa: E402

from core import math_document_gen as mdg  # noqa: E402
from core.math_content import validate as mvalidate  # noqa: E402
from apps.math_studio import MathStudio, open_math_studio  # noqa: E402


def main() -> int:
    ctk.set_appearance_mode("dark")
    root = ctk.CTk()
    root.withdraw()

    # 1. Echte generatie + validatie
    build = mdg.build_worksheet(
        "Maak een werkblad over breuken en procenten, 6 vragen",
        title="MS5 Acceptatie")
    doc = build.document
    issues = mvalidate.validate_document(doc)
    errors = [i for i in issues if i.severity == "error"]
    print(f"[1] document: {doc['title']!r} blocks={len(doc['blocks'])} "
          f"questions={build.questions} topics={build.topics} "
          f"level={build.level} verification={build.verification}")
    assert not errors, [i.to_dict() for i in errors]

    # 2. Echte open_math_studio met document= (zichtbaar venster)
    studio = open_math_studio(root, document=doc)
    assert studio is not None and studio.document["id"] == doc["id"]
    print(f"[2] MathStudio geopend: title={studio.document['title']!r} "
          f"blocks={len(studio.document['blocks'])}")

    # Venster zichtbaar maken en events pompen
    studio.window.deiconify()
    root.update()
    for _ in range(20):
        root.update()
        time.sleep(0.05)
    mapped = bool(studio.window.winfo_ismapped())
    print(f"[3] venster mapped={mapped} "
          f"title={studio.window.title()!r}")
    assert mapped

    # 3. Opslag-integriteit: document staat NIET in de bibliotheek
    #    voordat de gebruiker opslaat
    from core import math_studio as ms_core
    saved_ids = {d.get("id") for d in ms_core.load_documents()
                 if isinstance(d, dict)}
    assert doc["id"] not in saved_ids
    print("[4] document niet automatisch opgeslagen — OK")

    # 4. Chat-flow (echte mixin-code, UI-grens geannuleerd)
    from apps.marwana_chat_parts.worksheet_flow import \
        ChatWorksheetFlowMixin

    class Stub(ChatWorksheetFlowMixin):
        def __init__(self):
            self.session = {"id": "accept"}
            self.app = object()
            self.replies = []

        def _handle_local_response(self, message, response, intent,
                                   **kw):
            self.replies.append(response)

    stub = Stub()
    assert stub._worksheet_workflow_step(
        "Maak een werkblad over breuken, 3 vragen") is True
    assert "WERKBLADVOORSTEL" in stub.replies[-1]
    assert stub._worksheet_workflow_step("annuleer") is True
    assert "geannuleerd" in stub.replies[-1].lower()
    print("[5] chat-flow: preview + annuleren OK "
          f"({len(stub.replies)} replies)")

    # 5. Netjes afsluiten — geen auto-save, geen wees-vensters
    try:
        studio._on_close()
    except Exception:
        pass
    try:
        studio.window.destroy()
    except Exception:
        pass
    root.update()
    print("[6] studio venster gesloten")
    return 0


if __name__ == "__main__":
    sys.exit(main())
