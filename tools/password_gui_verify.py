"""Packaged-GUI verification of ui/password_field eye toggles on the
screens NOT covered by account_gui_verify.py: Owner Console gate
passphrase and the Settings API-key field.

Same input helpers as packaged_smoke/account_gui_verify. Run:

    .venv/Scripts/python tools/password_gui_verify.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).parent))
import packaged_smoke as smoke  # noqa: E402
import win32api  # noqa: E402
from PIL import Image  # noqa: E402
import account_gui_verify as agv  # noqa: E402

EXE = Path(os.environ.get(
    "MARWANAOS_EXE",
    str(ROOT / "dist_phase5" / "MarwanaOS" / "MarwanaOS.exe")))
RESULTS: list[tuple[str, str, str]] = []


def record(name, status, note=""):
    RESULTS.append((name, status, note))
    print(f"[{status:>7}] {name}" + (f" — {note}" if note else ""),
          flush=True)


def find_color_rows(img: Image.Image, target, min_run, tol=6):
    """Bands (x0,x1,y0,y1 shot coords) containing a contiguous run of
    ``target`` colour wider than ``min_run`` px."""
    px = img.load()
    w, h = img.size
    tr, tg, tb = target
    ys = []
    for y in range(0, h, 2):
        cur = None
        best = (0, 0)
        for x in range(w):
            p = px[x, y]
            ok = abs(p[0]-tr) < tol and abs(p[1]-tg) < tol \
                and abs(p[2]-tb) < tol
            if ok and cur is None:
                cur = x
            if not ok and cur is not None:
                if x - cur > best[0]:
                    best = (x - cur, cur)
                cur = None
        if cur is not None and w - cur > best[0]:
            best = (w - cur, cur)
        if best[0] > min_run:
            ys.append((y, best[1], best[1] + best[0]))
    bands = []
    for y, s, e in ys:
        # entry rows contain horizontal gaps (eye zone / sub-pixel
        # edges) — merge fragments up to ~24px apart; real entries are
        # ~50px+ apart so they never merge
        if bands and y - bands[-1][3] <= 24:
            b = bands[-1]
            bands[-1] = (min(b[0], s), max(b[1], e), b[2], y)
        else:
            bands.append((s, e, y, y))
    return [(x0, x1, y0, y1) for x0, x1, y0, y1 in bands
            if y1 - y0 > 12]


def find_eye_point(img: Image.Image, row):
    """Shot coords of the eye-toggle icon inside an entry row.

    The canvas bg can match either the entry colour (run includes it)
    or the card colour (run stops at the entry edge) — so don't guess
    from x1. Instead scan just right of the entry run for the icon's
    drawn strokes: muted/accent pixels noticeably lighter than the
    dark field background."""
    x0, x1, y0, y1 = row
    px = img.load()
    w, h = img.size
    hits = []
    for x in range(max(0, x1 - 10), min(w, x1 + 110)):
        c = 0
        for y in range(y0, min(y1, h)):
            p = px[x, y]
            s = p[0] + p[1] + p[2]
            if 330 < s < 720:  # icon strokes, not white text/bg
                c += 1
        if c >= 4:
            hits.append(x)
    if not hits:
        return None
    # group into clusters — adjacent widgets (e.g. a Save button) also
    # produce lit pixels; the eye is a compact ~15-45px cluster nearest
    # the entry edge
    clusters = []
    for x in hits:
        if clusters and x - clusters[-1][-1] <= 4:
            clusters[-1].append(x)
        else:
            clusters.append([x])
    clusters = [c for c in clusters if 6 <= len(c) <= 60]
    if not clusters:
        return None
    best = min(clusters, key=lambda c: abs(min(c) - x1))
    return ((min(best) + max(best)) // 2, (y0 + y1) // 2)


def eye_toggle_test(win, row, tag):
    """row = (x0,x1,y0,y1) shot coords of the masked entry."""
    shot = agv.win_shot(win)
    pt = find_eye_point(shot, row)
    if pt is None:
        record(f"pwfield: eye toggle mouse+keyboard ({tag})", "FAIL",
               "eye icon not found")
        return False
    r = win.rectangle()
    band = (max(0, row[0] - 10), max(0, row[2] - 10),
            min(shot.size[0], row[1] + 120),
            min(shot.size[1], row[3] + 10))
    return agv.eye_test(win, (r.left + pt[0], r.top + pt[1]), band, tag)


def type_into_row(win, row, text):
    r = win.rectangle()
    x0, x1, y0, y1 = row
    smoke.force_foreground(win)
    smoke.click_phys(r.left + (x0 + x1) // 2, r.top + (y0 + y1) // 2)
    smoke.pump(0.4)
    smoke.type_text_raw(text, delay=0.02)
    smoke.pump(0.3)


def open_via_palette(win, pid, query):
    smoke.force_foreground(win)
    smoke.click_widget_at_fraction(win, 0.5, 0.4)
    smoke.pump(0.4)
    pal = smoke._open_palette(pid)
    if pal is None:
        return None
    hwnd, rect = pal
    smoke._focus_palette_entry(hwnd, rect)
    smoke.type_text_raw(query, delay=0.04)
    smoke.pump(0.9)
    smoke.enter_key()
    smoke.pump(2.0)
    return True


def main() -> int:
    profile = Path(tempfile.mkdtemp(prefix="pw_gui_verify_"))
    print(f"[info] profile={profile}")
    print(f"[info] exe={EXE}")

    proc = smoke.launch(EXE, profile)
    try:
        win = smoke.main_window(pid=proc.pid)
        if win in (None, "BLOCKED"):
            record("desktop", "FAIL" if win is None else "SKIP")
            return 1
        smoke.pump(3.0)

        # ---------- Owner Console gate ----------
        # Gate entries use fg_color #0D1724, 420px wide in a 1120px
        # window -> min_run 300px (find_entry_rows' 55% rule is for the
        # 700px account window).
        if open_via_palette(win, proc.pid, "owner console"):
            oc = smoke.find_window("owner", timeout=15, pid=proc.pid)
            record("ownerconsole: window opens", "PASS" if oc else "FAIL")
            if oc:
                smoke.pump(2.0)
                shot = agv.win_shot(oc)
                shot.save(profile / "oc_gate.png")
                rows = [r for r in find_color_rows(shot, (13, 23, 36), 300)
                        if 20 <= r[3] - r[2] <= 60]
                record("ownerconsole: gate entries located",
                       "PASS" if len(rows) >= 2 else "FAIL",
                       f"{len(rows)} rows")
                if len(rows) >= 2:
                    # passphrase holder is the LOWEST entry row
                    # (token, handle, passphrase top->bottom)
                    pw_row = rows[-1]
                    type_into_row(oc, pw_row, "GateProbe!1")
                    eye_toggle_test(oc, pw_row, "owner gate passphrase")
                try:
                    oc.close()
                except Exception:
                    pass
                smoke.pump(1.0)
        else:
            record("ownerconsole: window opens", "FAIL", "palette")

        # ---------- Settings API-key field ----------
        if open_via_palette(win, proc.pid, "settings"):
            # window title is localised ("INSTELLINGEN" / "SETTINGS")
            st = smoke.find_window("instellingen", timeout=8,
                                   pid=proc.pid) or \
                smoke.find_window("settings", timeout=8, pid=proc.pid)
            record("settings: window opens", "PASS" if st else "FAIL")
            if st:
                smoke.pump(2.0)
                # Settings is a paged UI: the API-key field lives on the
                # "AI & chat" page (3rd nav item, ~fy 0.28) inside a
                # scrollable frame. Wheel scrolling only works once the
                # toplevel has Tk focus — click a neutral header area
                # first, then wheel down until the CTk-default entry
                # colour (#343638) shows a ~300px row below the search
                # box (shot y > 160).
                row = None
                shot = None
                r = st.rectangle()
                W, H = r.right - r.left, r.bottom - r.top
                for nav_fy in (0.28, 0.24, 0.32, 0.35, 0.20):
                    smoke.force_foreground(st)
                    smoke.click_phys(int(r.left + 0.09 * W),
                                     int(r.top + nav_fy * H))
                    smoke.pump(0.8)
                    # neutral click for Tk focus (header area)
                    smoke.click_phys(int(r.left + 0.5 * W),
                                     int(r.top + 0.06 * H))
                    smoke.pump(0.4)
                    win32api.SetCursorPos(((r.left + r.right) // 2,
                                           (r.top + r.bottom) // 2))
                    for it in range(15):
                        for _ in range(8):
                            win32api.mouse_event(0x0800, 0, 0, -120, 0)
                            smoke.pump(0.08)
                        shot = agv.win_shot(st)
                        shot.save(profile / f"settings_{nav_fy}_{it}.png")
                        rows = [b for b in find_color_rows(
                            shot, (52, 54, 56), 200, tol=9)
                            if 20 <= b[3] - b[2] <= 60]
                        low = [b for b in rows if b[2] > 160]
                        if low:
                            row = low[-1]
                            break
                        smoke.pump(0.4)
                    if row:
                        break
                    # scroll back to top for the next nav attempt
                    for _ in range(30):
                        win32api.mouse_event(0x0800, 0, 0, 120, 0)
                        smoke.pump(0.05)
                if shot is not None:
                    shot.save(profile / "settings.png")
                record("settings: api-key field located",
                       "PASS" if row else "FAIL")
                if row:
                    type_into_row(st, row, "sk-probe-123")
                    eye_toggle_test(st, row, "settings api key")
                try:
                    st.close()
                except Exception:
                    pass
                smoke.pump(1.0)
        else:
            record("settings: window opens", "FAIL", "palette")

        smoke.close_app(win)
    finally:
        try:
            proc.wait(timeout=15)
        except Exception:
            proc.kill()

    # agv.eye_test records into account_gui_verify's RESULTS — merge
    RESULTS.extend(r for r in agv.RESULTS
                   if r[0].startswith("pwfield:"))
    fails = [r for r in RESULTS if r[1] == "FAIL"]
    print(f"\n===== PASSWORD GUI VERIFY: "
          f"{len(RESULTS) - len(fails)}/{len(RESULTS)} pass =====")
    return 1 if fails else 0


def find_api_key_row(img):
    """Locate the API-key masked entry in the Settings window.

    The entry uses the CTk default dark fg_color #343638 (52,54,56);
    the eye toggle shares that colour so the run includes it. Returns
    the lowest qualifying band — the cloud/API section is the only
    place a lone ~300px entry of this colour appears."""
    bands = [b for b in find_color_rows(img, (52, 54, 56), 240, tol=9)
             if 20 <= b[3] - b[2] <= 60]
    return bands[-1] if bands else None


if __name__ == "__main__":
    sys.exit(main())
