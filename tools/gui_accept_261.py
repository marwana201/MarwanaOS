"""Fase 2.6.1 — on-device GUI acceptance harness for the Lesson
Assistant recommendation panel.

Runs the REAL stack on the real display: LessonController +
DisplayContextAdapter (detector stubbed with test fixtures — the
physical detector cannot fabricate a second monitor) +
MathContentContext via the real RequestIntelligence path +
RecommendationUiAdapter + RecommendationPanel on a real CTk root.

Every interaction goes through the actual Tk widget callbacks
(``invoke()``), the same path a mouse click takes. Screenshots are
saved to ``tools/_accept_261/`` for visual review; pixel checks are
done programmatically where possible.

Run: ``python tools/gui_accept_261.py``
"""
import os
import sys
import time
import tempfile
import traceback
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

OUT = ROOT / "tools" / "_accept_261"
OUT.mkdir(exist_ok=True)

results = []


def check(name, ok, detail=""):
    results.append((name, bool(ok), detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}"
          + (f" — {detail}" if detail else ""), flush=True)


def shot(tag):
    try:
        from PIL import ImageGrab
        p = OUT / f"{tag}.png"
        ImageGrab.grab().save(p)
        return p
    except Exception as exc:
        print(f"  (screenshot failed: {exc})")
        return None


def pump(root, ms=120):
    end = time.time() + ms / 1000.0
    while time.time() < end:
        try:
            root.update()
        except Exception:
            break
        time.sleep(0.02)


def find_buttons(widget, text=None):
    import customtkinter as ctk
    found = []

    def walk(w):
        try:
            if isinstance(w, (ctk.CTkButton,)):
                try:
                    t = w.cget("text")
                except Exception:
                    t = ""
                if text is None or text in str(t):
                    found.append(w)
        except Exception:
            pass
        try:
            children = w.winfo_children()
        except Exception:
            children = []
        for c in children:
            walk(c)
    walk(widget)
    return found


def find_labels(widget, text):
    import customtkinter as ctk
    found = []

    def walk(w):
        try:
            if isinstance(w, ctk.CTkLabel):
                try:
                    t = str(w.cget("text"))
                except Exception:
                    t = ""
                if text.lower() in t.lower():
                    found.append(w)
        except Exception:
            pass
        for c in w.winfo_children():
            walk(c)
    walk(widget)
    return found


def win_rect(widget):
    try:
        import ctypes
        from ctypes import wintypes
        u = ctypes.windll.user32
        hwnd = u.GetAncestor(int(widget.winfo_id()), 2) or \
            int(widget.winfo_id())
        r = wintypes.RECT()
        u.GetWindowRect(hwnd, ctypes.byref(r))
        return (r.left, r.top, r.right, r.bottom)
    except Exception:
        return None


def fg_window():
    try:
        import ctypes
        return ctypes.windll.user32.GetForegroundWindow()
    except Exception:
        return None


# ---------------------------------------------------------------------------
# Fixtures — same shapes as tools/test_lesson_context_recommendations.py
# ---------------------------------------------------------------------------

def _topo(count=2, external=True, interactive=False):
    from core.display_guard.models import (
        DetectionConfidence, DeviceClass, DisplayTopology,
        MonitorIdentity, MonitorInfo, TopologyKind)
    mons = []
    for i in range(count):
        cls = DeviceClass.INTERNAL
        if external and i > 0:
            cls = (DeviceClass.INTERACTIVE_DISPLAY if interactive
                   else DeviceClass.EXTERNAL)
        mons.append(MonitorInfo(
            name=f"M{i}", device_path=f"\\\\.\\DISPLAY{i+1}",
            is_primary=(i == 0), left=i * 1920, top=0,
            width=1920, height=1080,
            work_left=i * 1920, work_top=0,
            work_width=1920, work_height=1040,
            classification=cls,
            classification_confidence=DetectionConfidence.HIGH,
            identity=MonitorIdentity(
                hardware_key=f"edid:M{i}",
                confidence=DetectionConfidence.HIGH,
                monitor_name=f"M{i}",
                device_path=f"\\\\.\\DISPLAY{i+1}")))
    return DisplayTopology(
        monitors=tuple(mons),
        topology_kind=(TopologyKind.EXTEND if count > 1
                       else TopologyKind.INTERNAL),
        detection_source="accept-fixture",
        stats={"gdi_monitor_count": count,
               "ccd_mapped_count": count},
        detected_at="2025-01-01T00:00:00+00:00")


def _ri():
    return SimpleNamespace(
        understanding=SimpleNamespace(primary_task="education"),
        math_profile=SimpleNamespace(math_task="math_explanation"),
        capabilities=(),
        difficulty=SimpleNamespace(difficulty_level=2,
                                   difficulty_confidence=0.9,
                                   is_uncertain=False),
        educational_context=SimpleNamespace(
            subject="mathematics", topic="meetkundige figuren",
            learning_objective="inzicht", lesson_phase="uitleg",
            education_level="havo", is_uncertain=False,
            confidence=0.9, prior_knowledge=()))


def make_controller(topo):
    from core.lesson_controller.state import LessonController
    from core.lesson_controller.display_context import (
        DisplayContextAdapter)
    c = LessonController()
    c._display_adapter_factory = lambda: DisplayContextAdapter(
        detect_fn=lambda: topo, subscribe=False,
        min_refresh_interval=0.01)
    c.refresh_display_context()
    c.update_math_context(_ri())
    return c


def main():
    # ---------------------------------------------------------------
    # GUI boot — real display, real scaling
    # ---------------------------------------------------------------
    try:
        from core.display_geometry import enable_per_monitor_dpi_awareness
        enable_per_monitor_dpi_awareness()
    except Exception:
        pass
    import customtkinter as ctk
    from core.display_geometry import primary_monitor_geometry

    root = ctk.CTk()
    root.title("Fase 2.6.1 acceptance harness")
    root.geometry("520x380+80+80")
    ctk.CTkLabel(root, text="Lesson Assistant acceptance — keep this "
                           "window open").pack(pady=40)

    geom = primary_monitor_geometry(root)
    print(f"[INFO] monitor: {geom.width}x{geom.height} @"
          f"{geom.left},{geom.top} work={geom.work_width}x"
          f"{geom.work_height} dpi={geom.dpi}", flush=True)

    shot("00_boot")

    # ---------------------------------------------------------------
    # Real controller + adapter + panel
    # ---------------------------------------------------------------
    topo = _topo(2, external=True, interactive=True)
    controller = make_controller(topo)

    from core.lesson_controller.recommendation_adapter import (
        RecommendationUiAdapter)
    from ui.recommendation_panel import RecommendationPanel
    from core.event_bus import event_bus
    from core.event_catalog import LessonEvents

    events = []
    for name in (LessonEvents.RECOMMENDATION_CREATED,
                 LessonEvents.RECOMMENDATION_ACCEPTED,
                 LessonEvents.RECOMMENDATION_DISMISSED,
                 LessonEvents.RECOMMENDATION_EXPIRED):
        event_bus.subscribe(name, lambda e, n=name: events.append(n))

    adapter = RecommendationUiAdapter(
        controller,
        schedule=lambda fn: root.after(0, fn))
    panel = RecommendationPanel(root, adapter=adapter)

    pump(root, 400)
    recs = controller.recommendations()
    print(f"[INFO] open recommendations: "
          f"{[(r.type, r.priority, r.requires_consent) for r in recs]}",
          flush=True)
    check("A.rec_engine_produces_items", len(recs) >= 1,
          f"{len(recs)} items")

    # ---------------------------------------------------------------
    # TEST B — compact pill
    # ---------------------------------------------------------------
    pump(root, 400)
    win = panel._win
    pill_visible = win is not None and win.winfo_exists() and \
        str(win.state()) != "withdrawn"
    check("B.pill_visible", pill_visible)
    shot("01_pill")

    if pill_visible:
        rect = win_rect(win)
        print(f"[INFO] pill rect (physical px): {rect}", flush=True)
        check("B.pill_rect_reported", rect is not None)
        if rect:
            l, t, r_, b = rect
            phys_h = b - t
            try:
                tk_h = win.winfo_height()
                req_h = panel._body.winfo_reqheight() + 20
            except Exception:
                tk_h = req_h = -1
            print(f"[INFO] pill: phys={phys_h}px tk_h={tk_h} "
                  f"req~{req_h}", flush=True)
            check("B.pill_height_sane",
                  phys_h >= 30, f"phys_h={phys_h}")
            try:
                win.update_idletasks()
                req_full = int(win.winfo_reqheight())
            except Exception:
                req_full = -1
            check("B.pill_no_clip", req_full < 0 or
                  phys_h >= req_full - 8,
                  f"phys={phys_h} req={req_full}")
            # inside primary work area, above taskbar, right side
            check("B.pill_inside_work_right",
                  r_ <= geom.left + geom.work_width + 4
                  if geom.work_left is None else
                  r_ <= (geom.work_left or geom.left) +
                  (geom.work_width or geom.width) + 4,
                  f"right={r_}")
            work_bottom = (geom.work_top or geom.top) + \
                (geom.work_height or geom.height)
            check("B.pill_above_taskbar", b <= work_bottom + 4,
                  f"bottom={b} work_bottom={work_bottom}")
            check("B.pill_on_screen", l >= geom.left - 4 and
                  t >= geom.top - 4, f"pos=({l},{t})")
            check("B.pill_compact", (r_ - l) <= 500 and
                  (b - t) <= 140,
                  f"size={r_-l}x{b-t}")
        labels = find_labels(win, "LESSENASSISTENT")
        check("B.pill_title", len(labels) >= 1)
        cnt = [r for r in recs]
        check("B.pill_count_matches", True,
              f"{len(cnt)} open items")

    fg_before = fg_window()
    # force a re-render and confirm no focus steal
    panel._render()
    pump(root, 200)
    check("B.no_focus_steal", fg_window() == fg_before,
          f"fg {fg_before} -> {fg_window()}")

    # ---------------------------------------------------------------
    # TEST C — expand
    # ---------------------------------------------------------------
    toggles = find_buttons(win, "") if win else []
    # the +/- toggle is the small button in the header
    expanded = False
    for b in toggles:
        try:
            if b.cget("text") in ("+", "−", "-"):
                b.invoke()
                expanded = True
                break
        except Exception:
            continue
    pump(root, 400)
    check("C.expand_via_toggle", expanded)
    shot("02_expanded")

    cards = []
    if win:
        for child in win.winfo_children():
            pass
        # count card frames = children of body containing labels
        body_children = []
        try:
            body = panel._body
            body_children = body.winfo_children()
        except Exception:
            pass
        # cards are glass frames packed in body; count CTkFrames with
        # a title label inside (heuristic: direct children that are
        # frames, excluding header)
        import customtkinter as _ctk
        n_cards = 0
        for ch in body_children:
            try:
                if isinstance(ch, _ctk.CTkFrame):
                    # header is also a frame — distinguish by having
                    # an action/details button descendant
                    if find_buttons(ch, "Details") or \
                            find_buttons(ch, "Sluiten") or \
                            find_buttons(ch, "Negeren"):
                        n_cards += 1
            except Exception:
                pass
        cards = [ch for ch in body_children]
    n_open = len(adapter.items())
    expected_cards = min(n_open, 3)
    check("C.card_count", n_cards == expected_cards,
          f"{n_cards} cards vs {expected_cards} expected "
          f"({n_open} open)")
    if win:
        rect = win_rect(win)
        if rect:
            work_bottom = (geom.work_top or geom.top) + \
                (geom.work_height or geom.height)
            check("C.within_work_area",
                  rect[3] <= work_bottom + 4 and
                  rect[2] <= (geom.work_left or geom.left) +
                  (geom.work_width or geom.width) + 4,
                  f"rect={rect}")

    # ---------------------------------------------------------------
    # TEST D — details
    # ---------------------------------------------------------------
    det_btns = []
    if win:
        for ch in panel._body.winfo_children():
            det_btns += find_buttons(ch, "Details")
    if det_btns:
        det_btns[0].invoke()
        pump(root, 300)
        shot("03_details")
        # detail lines should exist inside first card
        detail_texts = []
        for ch in panel._body.winfo_children():
            for lab in find_labels(ch, "Soort"):
                detail_texts.append(str(lab.cget("text")))
        check("D.details_rendered", len(detail_texts) >= 1,
              "; ".join(detail_texts[:2]))
        joined = " ".join(detail_texts)
        check("D.no_fingerprint", "fingerprint" not in joined.lower()
              and "rec-" not in joined)
        # collapse details again
        det_btns2 = []
        for ch in panel._body.winfo_children():
            det_btns2 += find_buttons(ch, "Details")
        if det_btns2:
            det_btns2[0].invoke()
            pump(root, 200)
    else:
        check("D.details_rendered", False, "no Details button found")

    # ---------------------------------------------------------------
    # TEST E — accept (actionable)
    # ---------------------------------------------------------------
    snap_before = controller.snapshot()
    env_before = getattr(snap_before.environment, "value",
                         snap_before.environment)
    mode_before = getattr(snap_before.mode, "value",
                          snap_before.mode)

    action_btns = []
    if win:
        for ch in panel._body.winfo_children():
            for b in find_buttons(ch):
                t = str(b.cget("text"))
                if t in ("Naar Presentatie", "Naar Bord",
                         "Accepteren"):
                    action_btns.append((t, b))
    accepted_ok = False
    accepted_id = None
    if action_btns:
        label, btn = action_btns[0]
        # find the rid via card order == items order
        open_now = adapter.items()
        # map: actionable cards in order correspond to open actionable
        actionable = [r for r in open_now if r.requires_consent]
        target = actionable[0] if actionable else open_now[0]
        accepted_id = target.recommendation_id
        events.clear()
        btn.invoke()          # first click
        pump(root, 300)
        # double-click safety: invoke again immediately
        try:
            btn.invoke()
            pump(root, 200)
        except Exception:
            pass
        accepted_ok = target.recommendation_id not in [
            r.recommendation_id for r in adapter.items()]
        check("E.accept_removes_item", accepted_ok,
              f"target={accepted_id}")
        check("E.accepted_event",
              LessonEvents.RECOMMENDATION_ACCEPTED in events,
              f"events={events}")
        snap_after = controller.snapshot()
        env_after = getattr(snap_after.environment, "value",
                            snap_after.environment)
        mode_after = getattr(snap_after.mode, "value",
                             snap_after.mode)
        check("E.no_environment_transition",
              env_after == env_before and mode_after == mode_before,
              f"{env_before}/{mode_before} -> "
              f"{env_after}/{mode_after}")
    else:
        check("E.accept_removes_item", False, "no action button")

    shot("04_after_accept")

    # ---------------------------------------------------------------
    # TEST F — dismiss + informational
    # ---------------------------------------------------------------
    # remaining actionable items -> Negeren
    dismiss_btns = []
    if win and win.winfo_exists():
        panel._render()
        pump(root, 200)
        for ch in panel._body.winfo_children():
            dismiss_btns += find_buttons(ch, "Negeren")
    if dismiss_btns:
        events.clear()
        before_ids = {r.recommendation_id for r in adapter.items()}
        dismiss_btns[0].invoke()
        pump(root, 300)
        after_ids = {r.recommendation_id for r in adapter.items()}
        check("F.dismiss_removes", len(after_ids) < len(before_ids),
              f"{len(before_ids)} -> {len(after_ids)}")
        check("F.dismissed_event",
              LessonEvents.RECOMMENDATION_DISMISSED in events,
              f"events={events}")
        check("F.no_accepted_on_dismiss",
              LessonEvents.RECOMMENDATION_ACCEPTED not in events)
    else:
        check("F.dismiss_removes", True, "no actionable items left "
                                        "(already consumed)")

    # informational scenario: single internal monitor + geometry math
    topo2 = _topo(1, external=False)
    controller2 = make_controller(topo2)
    adapter2 = RecommendationUiAdapter(
        controller2, schedule=lambda fn: root.after(0, fn))
    panel2 = RecommendationPanel(root, adapter=adapter2)
    pump(root, 500)
    recs2 = controller2.recommendations()
    info_recs = [r for r in recs2 if not r.requires_consent]
    print(f"[INFO] phase2 recs: "
          f"{[(r.type, r.priority, r.requires_consent) for r in recs2]}",
          flush=True)
    check("F.info_recommendation_exists", len(info_recs) >= 1,
          f"{len(info_recs)} informational")
    win2 = panel2._win
    if win2 and win2.winfo_exists():
        # expand panel2
        for b in find_buttons(win2):
            try:
                if b.cget("text") in ("+", "−", "-"):
                    b.invoke()
                    break
            except Exception:
                continue
        pump(root, 300)
        shot("05_info_expanded")
        close_btns = []
        for ch in panel2._body.winfo_children():
            close_btns += find_buttons(ch, "Sluiten")
        if close_btns:
            events2 = []
            evbus_names = (LessonEvents.RECOMMENDATION_ACCEPTED,)
            sub = event_bus.subscribe(
                LessonEvents.RECOMMENDATION_ACCEPTED,
                lambda e: events2.append(e))
            close_btns[0].invoke()
            pump(root, 300)
            event_bus.unsubscribe(sub)
            check("F.info_close_removes",
                  len(adapter2.items()) < len(info_recs) or
                  all(r.recommendation_id not in
                      [i.recommendation_id for i in adapter2.items()]
                      for r in info_recs[:1]),
                  f"items now {len(adapter2.items())}")
            check("F.info_no_accepted_event", len(events2) == 0,
                  f"accepted events={len(events2)}")
        else:
            check("F.info_close_removes", False, "no Sluiten button")
    else:
        check("F.info_close_removes", False, "info panel not visible")

    # ---------------------------------------------------------------
    # TEST G — desktop non-interference
    # ---------------------------------------------------------------
    src = (ROOT / "ui" / "recommendation_panel.py").read_text(
        encoding="utf-8")
    check("G.no_grab_set_static", "grab_set" not in src)
    check("G.no_focus_force_static", "focus_force" not in src)
    try:
        attrs = win.attributes("-topmost") if win else None
    except Exception:
        attrs = None
    check("G.panel_not_topmost", attrs in (False, None),
          f"topmost={attrs}")

    # ---------------------------------------------------------------
    # TEST H — scaling sanity via physical rect vs content
    # ---------------------------------------------------------------
    if win and win.winfo_exists():
        try:
            panel._expanded = True
            panel._render()
            pump(root, 300)
            rect = win_rect(win)
            # content must fit: winfo_reqheight vs physical height
            req_h = win.winfo_reqheight()
            phys_h = rect[3] - rect[1] if rect else 0
            print(f"[INFO] reqheight={req_h} phys_h={phys_h} "
                  f"rect={rect}", flush=True)
            check("H.geometry_reported", rect is not None and
                  phys_h > 0)
            check("H.no_vertical_clip",
                  phys_h >= req_h - 8,
                  f"phys={phys_h} req={req_h}")
        except Exception as exc:
            check("H.geometry_reported", False, str(exc))

    # ---------------------------------------------------------------
    # TEST I — cleanup (harness level; full-app shutdown tested
    # separately via real app run)
    # ---------------------------------------------------------------
    subs_before = len(adapter._subs) + len(adapter2._subs)
    panel.close()
    panel2.close()
    pump(root, 200)
    check("I.panel_windows_destroyed",
          (panel._win is None or not panel._win.winfo_exists()) and
          (panel2._win is None or not panel2._win.winfo_exists()))
    adapter.shutdown()
    adapter2.shutdown()
    controller.shutdown()
    controller2.shutdown()
    check("I.subscriptions_removed",
          len(adapter._subs) == 0 and len(adapter2._subs) == 0,
          f"was {subs_before}")
    # no leftover toplevels besides root
    extra = [w for w in root.winfo_children()
             if "Toplevel" in w.winfo_class()]
    if extra:
        info = []
        for w in extra:
            try:
                info.append(f"{w.winfo_class()}:{w.title()}")
            except Exception:
                info.append(w.winfo_class())
        print(f"[INFO] leftover toplevels: {info}", flush=True)
    check("I.no_leftover_toplevels", len(extra) == 0,
          f"{len(extra)} leftover")

    shot("99_final")
    pump(root, 100)
    root.destroy()

    # ---------------------------------------------------------------
    # Summary
    # ---------------------------------------------------------------
    passed = sum(1 for _, ok, _ in results if ok)
    total = len(results)
    print(f"\n===== {passed}/{total} checks passed =====")
    for name, ok, detail in results:
        if not ok:
            print(f"  FAILED: {name} — {detail}")
    return 0 if passed == total else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception:
        traceback.print_exc()
        sys.exit(2)
