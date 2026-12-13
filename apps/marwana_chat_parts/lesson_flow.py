"""ChatLessonFlowMixin — MarwanaChat-deelinterface.

G4.7.5 lesworkflow-stappen en tool-confirmatie.
Geëxtraheerd uit apps/marwana_chat.py (M6-2); methoden zijn
ongewijzigd verplaatst — alle state blijft op de MarwanaChat-
instantie (self.*).
"""

from __future__ import annotations

from __future__ import annotations
from core.i18n import tr

import re
import threading
import time
import unicodedata
from pathlib import Path
from queue import Empty, Queue
from tkinter import filedialog, messagebox, simpledialog
import tkinter as tk
import customtkinter as ctk

from core.ai_lab import (available_model_modes, latest_chat_diagnostics, ollama_chat_stream,
                         ollama_status, resolve_model_mode)
from core.chat_sessions import (archive_session, cleanup_empty_sessions, delete_session,
                                delete_sessions, duplicate_session, export_session_advanced,
                                get_session, import_session, new_session, pin_session,
                                save_session, session_preview, sessions)
from core.config import load_config, save_config
from core.window_manager import (clear_window_content, maximize_window,
                                 register_window)
from ui.chat_formatting import configure_tags, render_messages, render_transcript
from ui.design import BG, BG_ALT, BG_DEEPEST, CYAN, DANGER, DANGER_SOFT, MUTED, NAVY, PANEL, PANEL_ACTIVE, primary, TEXT



class ChatLessonFlowMixin:

    # ---------------- G4.7.5: lesworkflow ----------------

    def _lesson_workflows(self) -> dict:
        wfs = getattr(self, "_lesson_wf_map", None)
        if wfs is None:
            wfs = self._lesson_wf_map = {}
        return wfs

    # ---------------- G8.x: AI-spec stap ----------------

    def _lesson_ai_start(self, message: str, sid: str,
                         wfs: dict) -> None:
        """AI-spec extractie (async) → canoniek lesverzoek →
        deterministische ``lesson_workflow.start``.

        De AI herschrijft alleen de *spec* (onderwerp/niveau/
        duur/pagina's) naar een canonieke request; de lescontent
        zelf wordt altijd deterministisch gegenereerd. Bij elke
        AI-fout of ongeldig resultaat valt de worker terug op het
        originele verzoek — de workflow blijft offline bruikbaar."""
        from core import lesson_workflow as lw

        pend = getattr(self, "_lesson_pending", None)
        if pend is None:
            pend = self._lesson_pending = {}
        token = object()
        pend[sid] = token
        self._handle_local_response(
            message, tr("marwanai.engine.thinking_lesson"),
            "les", echo_user=True)

        def _worker():
            wf = clarify = None
            try:
                from core import ai_spec_extract as ase
                canonical = ase.extract_lesson_request(message)
                try:
                    wf = lw.start(canonical or message)
                except lw.WorkflowClarify:
                    if canonical:
                        # AI-request faalde → deterministische retry
                        try:
                            wf = lw.start(message)
                        except lw.WorkflowClarify as c2:
                            clarify = str(c2)
                    else:
                        raise
                if wf is not None:
                    # G8.y: AI vult placeholder-secties met échte
                    # inhoud — verified engine-content blijft.
                    wf = self._lesson_ai_fill(wf)
            except lw.WorkflowClarify as c:
                clarify = str(c)
            except Exception as e:  # noqa: BLE001
                clarify = tr("marwanai.engine.lesson_build_failed", err=type(e).__name__)
            try:
                self.window.after(
                    0, lambda: self._lesson_ai_done(
                        sid, token, wf, clarify, message, wfs))
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True,
                         name="lesson-spec").start()

    def _lesson_context_text(self, max_chars: int = 5000) -> str:
        """Recente gesprekscontext als bron voor AI-lescontent —
        geplakte leerdoelen/examenstof uit eerdere beurten."""
        msgs = (self.session or {}).get("messages", []) or []
        parts = []
        total = 0
        for m in reversed(msgs[-8:]):
            role = m.get("role")
            if role not in ("user", "assistant"):
                continue
            text = str(m.get("content", "") or "").strip()
            if not text:
                continue
            who = "Gebruiker" if role == "user" else "MarwanAI"
            chunk = f"{who}: {text[:1200]}"
            parts.append(chunk)
            total += len(chunk)
            if total >= max_chars:
                break
        parts.reverse()
        return "\n\n".join(parts)[:max_chars]

    def _lesson_ai_fill(self, wf):
        """Vul placeholder-secties van de les met AI-inhoud.

        Merge-regel: geverifieerde engine-items (oefeningen,
        worked examples, grafieken) blijven; AI-items vervangen de
        generieke placeholder-tekst. Bij elke fout → origineel
        workflow-object onaangeroerd."""
        try:
            from core import lesson_ai_content as lac
            from core import lesson_content as lc
            from core import lesson_whiteboard as lwb
            from core import lesson_workflow as lw
            content = lac.ai_fill_content(
                wf.content,
                context_text=self._lesson_context_text(),
                goal=str(getattr(wf.plan, "goal", "") or ""))
            if content is None:
                return wf
            spec = lwb.content_to_lesson_spec(content)
            problems = lw.validate_lesson_spec(spec)
            if problems:
                return wf
            wf.content = content
            wf.spec = spec
            wf.preview = lc.render_preview(content)
            return wf
        except Exception:
            return wf

    def _lesson_ai_done(self, sid: str, token, wf, clarify,
                        message: str, wfs: dict) -> None:
        """UI-thread afhandeling van de async spec/build."""
        from core import lesson_workflow as lw

        pend = getattr(self, "_lesson_pending", None) or {}
        if pend.get(sid) is not token:
            return  # een nieuwer request heeft deze voor
        pend.pop(sid, None)

        if clarify is not None or wf is None:
            wfs.pop(sid, None)
            self._handle_local_response(
                message,
                clarify or tr("marwanai.engine.lesson_build_failed2"),
                "les-clarificatie", echo_user=False)
            return
        # begrens geheugengebruik: max 8 workflows; evict de
        # oudste ANDERE sessie — nooit de huidige preview
        if len(wfs) >= 8:
            for k in list(wfs):
                if k != sid:
                    wfs.pop(k, None)
                    break
        wfs[sid] = wf
        self._handle_local_response(
            message, lw.preview_message(wf), "les-voorbeeld",
            echo_user=False)

    def _lesson_workflow_step(self, message: str) -> bool:
        """Verwerk een bericht binnen de lesworkflow.

        Retourneert True als het bericht is afgehandeld (preview,
        bevestiging, annulering of leswijziging). De plaatsing loopt
        via ``whiteboard.add_lesson`` — dezelfde G4.6
        ConfirmationBroker/policy-laag als andere muterende tools.
        """
        from core import lesson_workflow as lw

        sid = self.session.get("id") if self.session else "?"
        wfs = self._lesson_workflows()
        wf = wfs.get(sid)

        # Nieuw lesverzoek → altijd een verse workflow (vervangt
        # een eventuele lopende; de/topic-expliciete asks winnen).
        # G8.x: eerst AI-spec-extractie (async); bij elke AI-fout
        # valt de worker terug op het originele deterministische
        # verzoek.
        if lw.is_request(message):
            self._lesson_ai_start(message, sid, wfs)
            return True

        if wf is None:
            return False

        # Verlopen preview → niet meer bevestigbaar; vraag opnieuw.
        if lw.is_expired(wf):
            wfs.pop(sid, None)
            self._handle_local_response(
                message,
                tr("marwanai.engine.lesson_preview_expired"),
                "les")
            return True

        action = lw.classify(message)
        if action == "other":
            # Onverwacht bericht — workflow blijft bewaard,-ga
            # door naar de normale chatroute.
            return False

        if action == "cancel":
            if wf.status == "done":
                reply = tr("marwanai.engine.lesson_placed_cant_cancel")
            elif wf.status == "placing":
                # M6-4: de plaatsing loopt al asynchroon — het document
                # kan niet meer worden tegengehouden. Eerlijk melden
                # i.p.v. de workflow te laten 'verdwijnen' terwijl de
                # mutatie alsnog doorgaat.
                reply = tr("marwanai.engine.lesson_placing_cant_cancel")
            else:
                wfs.pop(sid, None)
                reply = tr("marwanai.engine.lesson_cancelled")
            self._handle_local_response(message, reply, "les")
            return True

        if action == "edit":
            ok, note = lw.apply_edit(wf, message)
            if ok:
                reply = (tr("marwanai.engine.lesson_edited")
                         + note + "\n\n" + lw.preview_message(wf))
            else:
                reply = note
            self._handle_local_response(message, reply, "les-bewerking")
            return True

        # confirm
        if wf.status == "done":
            self._handle_local_response(
                message,
                tr("marwanai.engine.lesson_already_placed", doc=(wf.placed or {}).get("document_id", "")),
                "les")
            return True
        if wf.status == "placing":
            self._handle_local_response(
                message,
                tr("marwanai.engine.lesson_placing_busy"),
                "les")
            return True
        if wf.status != "preview":
            self._handle_local_response(
                message, tr("marwanai.engine.lesson_wf_inactive"),
                "les")
            return True

        # Plaatsing via de bestaande tool-laag: policy + confirmation
        # + idempotency + audit identiek aan elke andere L2-tool.
        req = lw.to_tool_request(wf)
        if getattr(self, "_tool_executor", None) is None:
            try:
                from core.ai_tools.catalog import build_catalog
                from core.ai_tools.executor import ToolExecutor
                self._tool_executor = ToolExecutor(build_catalog({
                    "app_registry":
                        getattr(getattr(self, "app", None),
                                "registry", None)}))
            except Exception as e:
                self._handle_local_response(
                    message,
                    tr("marwanai.engine.tool_layer_failed", err=type(e).__name__) + ".",
                    "les")
                return True
        # status-invariant: placing is niet onderhandelbaar — een
        # edit of tweede confirm tijdens executie kan niet
        # interfereren. M6-4: de executie draait asynchroon zodat de
        # chat responsief blijft tijdens de (tot ~45s durende)
        # whiteboard-IPC; bevestiging en resultaat worden via
        # window.after terug op de UI-thread gebracht.
        wf.status = "placing"
        self._handle_local_response(
            message,
            tr("marwanai.engine.lesson_placing"),
            "les")
        self._lesson_place_async(wf, req, sid)
        return True

    # ---------------- M6-4: asynchrone lesplaatsing ----------------
    #
    # Tkinter is NIET thread-safe: ``window.after`` en alle widget-
    # calls moeten op de UI-thread gebeuren. Daarom:
    # - de worker-thread doet alleen ``executor.execute`` en communiceert
    #   via een thread-safe ``queue.Queue``;
    # - een UI-side poller (``_lesson_place_poll``, zelf via after()
    #   gescheduled) drain de queue en doet alle Tk-interactie;
    # - de bevestigingsdialoog wordt door de poller aangeroepen en het
    #   antwoord gaat via een ``threading.Event`` terug naar de worker.

    def _confirm_tool_request_async(self, tool, request,
                                    queue: Queue) -> bool:
        """Bevestiging voor de worker-thread: vraag de UI-side poller
        de dialoog te tonen en wacht op het antwoord. Semantiek is
        identiek aan de modale dialog (single-use, geen omzeiling).
        Na 180s zonder antwoord wordt conservatief geweigerd."""
        done = threading.Event()
        queue.put(("confirm", tool, request, done))
        done.wait(timeout=180)
        return bool(getattr(done, "approved", False))

    def _lesson_place_async(self, wf, req, sid: str) -> None:
        """Draai ``ToolExecutor.execute`` af op een daemon-thread.
        Communicatie loopt via ``queue.Queue``; de UI-poller
        ``_lesson_place_poll`` levert bevestigingen en het eindresultaat
        op de UI-thread af."""
        executor = self._tool_executor
        queue: Queue = Queue()

        def _worker():
            res = err = None
            try:
                res = executor.execute(
                    req,
                    on_confirm=lambda t, r: self._confirm_tool_request_async(
                        t, r, queue))
            except Exception as e:  # noqa: BLE001
                err = e
            try:
                queue.put(("done", res, err))
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True,
                         name="lesson-place").start()
        # UI-side poller starten (120ms cadence — dialog/polls zijn
        # rechttijdse events, geen busy-loop).
        try:
            self.window.after(120, self._lesson_place_poll,
                              queue, wf, sid)
        except Exception:
            pass

    def _lesson_place_poll(self, queue: Queue, wf, sid: str) -> None:
        """UI-thread poller: drain de worker-queue. Bevestigings-
        requests worden hier getoond; ``done`` roep
        ``_lesson_place_done`` aan. Loopt door zolang de workflow
        ``placing`` is en niet is afgerond."""
        items = []
        try:
            while True:
                items.append(queue.get_nowait())
        except Empty:
            pass

        for it in items:
            kind = it[0] if it else None
            if kind == "confirm":
                _, tool, request, done = it
                try:
                    ok = bool(self._confirm_tool_request(tool, request))
                except Exception:
                    ok = False
                done.approved = ok
                done.set()
            elif kind == "done":
                _, res, err = it
                self._lesson_place_done(sid, wf, res, err)

        # doorlopen zolang de plaatsing loopt en niet is afgerond
        try:
            if wf.status == "placing" and not wf.place_done:
                self.window.after(120, self._lesson_place_poll,
                                  queue, wf, sid)
        except Exception:
            pass  # venster weg — worker is daemon en sterft mee af

    def _lesson_place_done(self, sid: str, wf, res, err) -> None:
        """UI-thread-afhandeling van een asynchronous placement."""
        from core import lesson_workflow as lw

        # ``_place_done`` dekt een dubbele delivery. De map-membership
        # is bewust GEEN harde gate: als de workflow intussen is
        # vervangen, is het document alsnog aangemaakt en verdient de
        # gebruiker een eerlijke follow-up (state wordt sowieso
        # bijgewerkt; de reply gaat alleen naar dezelfde sessie).
        if wf.place_done:
            return
        wf.place_done = True

        current_sid = self.session.get("id") if self.session else None
        same_session = current_sid == sid

        if err is not None or res is None:
            wf.status = "preview"
            reply = ("Plaatsing afgebroken door een onverwachte fout "
                     f"({type(err).__name__ if err else '?'}). "
                     "De preview blijft bewaard.")
        else:
            out = res.output if isinstance(res.output, dict) else {}
            if res.status == "completed" and out.get("ok"):
                wf.status = "done"
                wf.placed = out
                reply = lw.placement_message(out)
            elif res.status == "completed":
                # Tool "slaagde" maar payload says ok:false — nooit
                # rapporteren als geslaagd. Status terug naar preview:
                # een mislukte plaatsing mag nooit als voltooid gelden,
                # maar retry op dezelfde spec-versie is veilig
                # (idempotente request_id + webapp-dedup).
                wf.status = "preview"
                reply = lw.placement_message(
                    out if out else {"ok": False,
                                     "error": "onverwacht_resultaat"})
            elif res.status == "confirmation_required":
                wf.status = "preview"
                reply = ("Plaatsing geannuleerd — er is geen document "
                         "aangemaakt. De preview blijft bewaard.")
            elif res.status == "denied":
                wf.status = "preview"
                reply = ("De plaatsing is geweigerd door het "
                         "beveiligingsbeleid: "
                         + (res.error or "onbekende reden") + ".")
            else:
                wf.status = "preview"
                reply = (f"Plaatsing mislukt ({res.status}"
                         + (f": {res.error}" if res.error else "")
                         + "). " + lw.placement_message(
                             {"ok": False, "error": res.status}))

        if same_session:
            # user-bericht is al aan het begin van de placement
            # weergaven — alleen de assistant-followup posten.
            self._handle_local_response("", reply, "les",
                                        echo_user=False)
        else:
            # sessie gewisseld: de workflow-state is wel bijgewerkt;
            # de reply hoort in de oorspronkelijke sessie en wordt
            # daar niet neergezet — de state is de bron van waarheid.
            self.refresh_sessions()

    def _confirm_tool_request(self, tool, request) -> bool:
        """G4.6 — compacte bevestigingsdialog voor muterende
        toolacties. Toont exacte tool, argumenten en perm-level;
        Bevestigen/Annuleren is single-use (de broker additionally
        bindt aan request_id)."""
        result = {"ok": False}
        try:
            dlg = ctk.CTkToplevel(self.window)
            dlg.title("MarwanAI — Toolbevestiging")
            dlg.geometry("460x240")
            dlg.configure(fg_color=NAVY)
            dlg.transient(self.window)
            dlg.grab_set()
            # Zorg dat de dialog BOVEN de chat staat — een modal
            # grab op een onzichtbare/onderliggende window blokkeert
            # alle invoer ("kan niet typen").
            def _raise():
                try:
                    dlg.lift()
                    dlg.attributes("-topmost", True)
                    dlg.focus_force()
                    self.window.after(
                        400, lambda: dlg.attributes(
                            "-topmost", False))
                except Exception:
                    pass
            dlg.after(30, _raise)
            lvl = getattr(tool, "permission_level", 0)
            args = getattr(request, "arguments", {}) or {}
            arg_txt = ", ".join(
                f"{k}={str(v)[:60]}" for k, v in
                list(args.items())[:6]) or "(geen argumenten)"
            ctk.CTkLabel(
                dlg, text=tr("marwana_chat.action_confirm_title"),
                font=("Segoe UI", 13, "bold"),
                text_color=TEXT).pack(pady=(16, 4))
            ctk.CTkLabel(
                dlg, text=f"Tool: {tool.tool_id}",
                font=("Consolas", 11), text_color=MUTED,
                justify="left").pack(anchor="w", padx=20)
            ctk.CTkLabel(
                dlg, text=f"Permissie: niveau {lvl}"
                          + (" (muteert document)"
                             if lvl >= 2 else ""),
                font=("Consolas", 10), text_color="#FBBF24",
                justify="left").pack(anchor="w", padx=20)
            ctk.CTkLabel(
                dlg, text=f"Argumenten: {arg_txt[:220]}",
                font=("Consolas", 10), text_color=MUTED,
                justify="left", wraplength=420).pack(
                    anchor="w", padx=20, pady=(4, 0))
            btns = ctk.CTkFrame(dlg, fg_color="transparent")
            btns.pack(pady=14)

            def _ok():
                result["ok"] = True
                dlg.destroy()

            def _no():
                dlg.destroy()

            ctk.CTkButton(btns, text=tr("marwana_chat.confirm"), width=110,
                          fg_color="#2563EB",
                          command=_ok).pack(side="left", padx=8)
            ctk.CTkButton(btns, text=tr("marwana_chat.cancel"), width=110,
                          fg_color=DANGER_SOFT,
                          command=_no).pack(side="left", padx=8)
            dlg.protocol("WM_DELETE_WINDOW", _no)
            dlg.wait_window()
        except Exception:
            result["ok"] = False
        return bool(result["ok"])
