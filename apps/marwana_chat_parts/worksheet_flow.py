"""ChatWorksheetFlowMixin — MarwanaChat-deelinterface.

B6-MS5: MARWANA AI → Math Studio worksheet-workflow.

Detecteert verzoeken om een werkblad/toets/oefenblad, bouwt via
``core.math_document_gen.build_worksheet`` een gevalideerd
Math-Studio-document (deterministisch, geen LLM-content) en toont
een preview. Bij bevestiging opent ``open_math_studio`` het document
als NIEUW, nog-niet-opgeslagen document — de gebruiker beslist over
aanpassen en opslaan. Annuleren en foutpaden zijn expliciet.

 zelfde patroon als ChatLessonFlowMixin: state per sessie,
classify() voor cancel/confirm/edit, ``_handle_local_response``
voor alle feedback.
"""

from __future__ import annotations

import re
import threading
import time
import uuid
from dataclasses import dataclass, field

from core.i18n import tr


# Detectie: expliciete document-aanvragen. Lesverzoeken worden al
# eerder door de lesworkflow afgehandeld; hier blijft werkblad-
#/toets-taal over. Conservatief: doublonen van "les over ..." vallen
# hier niet onder (les-detector wint altijd).
# "toets" alleen als document-request ("toets over/vrof X") —
# "voor mijn toets" of "mijn economie toets" is examencontext,
# geen werkblad-opdracht.
_REQUEST_RE = re.compile(
    r"\b(?:werkblad|oefenblad|opdrachtenblad|rekenblad|"
    r"oefenreeks|reeks\s+oefeningen|sommenblad|oefentoets|"
    r"proefwerk|instaptoets|"
    r"toets\s+(?:\S+\s+)?(?:over|van|voor|met|in|rond|"
    r"aansluitend))\b", re.I)
_VERB_RE = re.compile(
    r"\b(?:maak|genereer|stel|ontwerp|creëer|creeer|geef|wil|"
    r"heb|kun\s+je|kan\s+je|kun\s+jij|kunt\s+u|zou\s+je|"
    r"maak\s+mij|zet\s+mijn)\b", re.I)
_CONFIRM_RE = re.compile(
    r"^\s*(ja|jo|joo|ok|okay|oke|bevestig\w*|akkoord|prima|doe\s+maar|"
    r"ga\s+door|doorvoeren|open\s+(?:in\s+)?math\s*studio|"
    r"zet\s+(?:het\s+)?(?:in|op)\s+math\s*studio)\b", re.I)
_CANCEL_RE = re.compile(
    r"\b(annuleer\w*|niet\s+doen|nee\b|nee\s+geen|stop\b|afbreken|"
    r"laat\s+maar|vergeet\s+het|cancel)\b", re.I)

WORKFLOW_TTL_S = 1800.0


@dataclass
class _WorksheetFlow:
    request_id: str
    request_text: str
    build: object               # core.math_document_gen.WorksheetBuild
    status: str = "preview"     # preview|opened|cancelled
    created: float = field(default_factory=time.monotonic)

    def expired(self) -> bool:
        return (time.monotonic() - self.created) > WORKFLOW_TTL_S


def is_request(message: str) -> bool:
    """True bij een concrete werkblad/toets-aanvraag."""
    msg = (message or "").strip()
    if not msg:
        return False
    if not _REQUEST_RE.search(msg):
        return False
    # "een werkblad over breuken" zonder werkwoord telt ook mee;
    # een kale vraag over het concept niet.
    return bool(_VERB_RE.search(msg)
                or re.search(r"\b(?:een|het|mijn)\s+(?:werkblad|"
                             r"oefenblad|oefentoets|proefwerk)\b[^.]{0,50}"
                             r"\b(?:over|van|voor|met|in)\b", msg, re.I))


class ChatWorksheetFlowMixin:

    # ---------------- B6-MS5: worksheet-workflow ----------------

    def _worksheet_flows(self) -> dict:
        wfs = getattr(self, "_ws_wf_map", None)
        if wfs is None:
            wfs = self._ws_wf_map = {}
        return wfs

    # ---------------- G8.x: AI-spec stap ----------------

    def _worksheet_ai_start(self, message: str, sid: str,
                            wfs: dict) -> None:
        """AI Spec-extractie (async) → deterministische build.

        De AI leidt alleen de spec af (onderwerpen/niveau/aantal);
        ``build_worksheet`` produceert het verifieerbare document.
        Bij elke AI-fout valt de worker terug op de pure
        deterministische parser — de workflow blijft dus altijd
        bruikbaar, ook offline of zonder provider."""
        pend = getattr(self, "_ws_pending", None)
        if pend is None:
            pend = self._ws_pending = {}
        token = object()
        pend[sid] = token
        # usage ping voor de provider-badge
        self._handle_local_response(
            message, tr("marwanai.engine.thinking_ws"),
            "werkblad", echo_user=True)

        def _worker():
            from core import ai_spec_extract as ase
            from core import math_document_gen as _mdg
            build = err = None
            try:
                spec = ase.extract_worksheet_spec(message)
                if spec:
                    build = _mdg.build_worksheet(
                        message,
                        topics=spec.get("topics"),
                        level=spec.get("level"),
                        amount=spec.get("amount"),
                        kind=spec.get("kind"),
                        title=spec.get("title"))
            except Exception:
                build = None
            if build is None:
                try:
                    build = _mdg.build_worksheet(message)
                except Exception as e:  # noqa: BLE001
                    err = e
            try:
                self.window.after(
                    0, lambda: self._worksheet_ai_done(
                        sid, token, build, err, message, wfs))
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True,
                         name="ws-spec").start()

    def _worksheet_ai_done(self, sid: str, token, build, err,
                           message: str, wfs: dict) -> None:
        """UI-thread afhandeling van de async spec/build."""
        pend = getattr(self, "_ws_pending", None) or {}
        if pend.get(sid) is not token:
            return  # een nieuwer request heeft deze voor
        pend.pop(sid, None)
        from core import math_document_gen as mdg

        if err is not None:
            if isinstance(err, mdg.WorksheetSpecError):
                reply, kind = str(err), "werkblad-clarificatie"
            else:
                reply = tr("marwanai.engine.ws_build_failed", err=type(err).__name__)
                kind = "werkblad"
            wfs.pop(sid, None)
            self._handle_local_response(
                message, reply, kind, echo_user=False)
            return
        if build is None:
            self._handle_local_response(
                message,
                tr("marwanai.engine.ws_build_failed2"),
                "werkblad", echo_user=False)
            return
        # begrens geheugengebruik zoals de lesworkflow
        if len(wfs) >= 8:
            for k in list(wfs):
                if k != sid:
                    wfs.pop(k, None)
                    break
        wf = _WorksheetFlow(
            request_id="ws-" + uuid.uuid4().hex[:12],
            request_text=message, build=build)
        wfs[sid] = wf
        self._handle_local_response(
            message, mdg.preview_text(build), "werkblad-voorbeeld",
            echo_user=False)

    def _worksheet_workflow_step(self, message: str) -> bool:
        """Verwerk een bericht binnen de worksheet-workflow.

        Retourneert True als het bericht is afgehandeld (nieuw
        voorstel, bevestiging of annulering). De eigenlijke opening
        van Math Studio gebeurt pas na expliciete bevestiging.
        """
        sid = self.session.get("id") if self.session else "?"
        wfs = self._worksheet_flows()
        wf = wfs.get(sid)

        # Nieuw verzoek → verse flow (vervangt lopende preview).
        # G8.x: eerst AI-spec-extractie (async); bij elke AI-fout
        # valt de worker terug op de deterministische parser.
        if is_request(message):
            self._worksheet_ai_start(message, sid, wfs)
            return True

        if wf is None:
            return False

        if wf.expired():
            wfs.pop(sid, None)
            self._handle_local_response(
                message,
                tr("marwanai.engine.ws_preview_expired"),
                "werkblad")
            return True

        if _CANCEL_RE.search(message or ""):
            if wf.status == "opened":
                reply = tr("marwanai.engine.ws_opened_cant_cancel")
            else:
                wfs.pop(sid, None)
                reply = tr("marwanai.engine.ws_cancelled")
            self._handle_local_response(message, reply, "werkblad")
            return True

        if _CONFIRM_RE.search(message or ""):
            if wf.status == "opened":
                self._handle_local_response(
                    message,
                    tr("marwanai.engine.ws_already_opened"),
                    "werkblad")
                return True
            try:
                from apps.math_studio import open_math_studio
                open_math_studio(self.app, document=wf.build.document)
            except Exception as e:
                self._handle_local_response(
                    message,
                    tr("marwanai.engine.ws_open_failed", err=type(e).__name__),
                    "werkblad")
                return True
            wf.status = "opened"
            wfs.pop(sid, None)
            self._handle_local_response(
                message,
                tr("marwanai.engine.ws_opened", title=wf.build.title),
                "werkblad")
            return True

        # Onverwacht bericht — flow blijft bewaard, ga door naar de
        # normale chatroute.
        return False
