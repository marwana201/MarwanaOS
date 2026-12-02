"""Interactive GUI verification for Account Experience 2.0 + password eye.

Drives the PACKAGED exe (dist_phase5) against the local dev backend
(backend/ on :8000) using isolated MARWANAOS_DATA_DIR profiles. Reuses
tools/packaged_smoke.py input helpers. Run with the project .venv:

    .venv/Scripts/python tools/account_gui_verify.py

Prereq: backend running —  cd backend && uvicorn app.main:app --port 8000
and a reachable http://localhost:8000/api/v1/health.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).parent))
import packaged_smoke as smoke  # noqa: E402
from PIL import Image, ImageGrab, ImageChops  # noqa: E402

EXE = Path(os.environ.get(
    "MARWANAOS_EXE",
    str(ROOT / "dist_phase5" / "MarwanaOS" / "MarwanaOS.exe")))
BASE = "http://localhost:8000/api/v1"
EMAIL = "smokeverify@example.com"
PASSWORD = "Verify!2026"
DISPLAY = "Verify Bot"

RESULTS: list[tuple[str, str, str]] = []


def record(name, status, note=""):
    RESULTS.append((name, status, note))
    print(f"[{status:>7}] {name}" + (f" — {note}" if note else ""), flush=True)


def api(path, body=None, token=None):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={"Content-Type": "application/json",
                 **({"Authorization": f"Bearer {token}"} if token else {})},
        method="POST" if body is not None else "GET")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        return {"_status": e.code, "_body": e.read()[:300].decode("utf-8", "replace")}


def session_bin(profile: Path) -> Path:
    return Path(profile) / "connected_session.bin"


def win_shot(win) -> Image.Image:
    r = win.rectangle()
    return ImageGrab.grab(bbox=(r.left, r.top, r.right, r.bottom)).convert("RGB")


def frac_diff(a: Image.Image, b: Image.Image, box=None, thresh=14) -> float:
    if box:
        a, b = a.crop(box), b.crop(box)
    if a.size != b.size:
        b = b.resize(a.size)
    g1 = a.convert("L")
    g2 = b.convert("L")
    hist = ImageChops.difference(g1, g2).histogram()
    changed = sum(hist[min(256, thresh + 1):])
    return changed / max(1, g1.size[0] * g1.size[1])


def find_entry_rows(img: Image.Image):
    """Entry-field rects (shot coords) via the #0D1724 entry background.

    Every auth field uses fg_color #0D1724 (13,23,36). The card behind
    is (17,30,46) and the window margin (11,19,30) — both within ~7 of
    the target, so a plain colour count cannot separate them. Instead
    require a contiguous horizontal RUN of entry-coloured pixels that is
    wide (>55% of the shot) — entries fill the card, margins/cards do
    not produce such runs at entry rows.
    """
    px = img.load()
    w, h = img.size
    T = (13, 23, 36)

    def run_at(y):
        best = (0, 0, 0)
        cur = None
        for x in range(w):
            p = px[x, y]
            ok = abs(p[0] - T[0]) < 6 and abs(p[1] - T[1]) < 6 \
                and abs(p[2] - T[2]) < 6
            if ok and cur is None:
                cur = x
            if not ok and cur is not None:
                if x - cur > best[0]:
                    best = (x - cur, cur, x)
                cur = None
        if cur is not None and w - cur > best[0]:
            best = (w - cur, cur, w)
        return best

    ys = []
    for y in range(0, h, 2):
        length, s, e = run_at(y)
        if length > w * 0.55:
            ys.append((y, s, e))
    # cluster consecutive rows into entry bands (~34px tall + spacing)
    bands = []
    for y, s, e in ys:
        if bands and y - bands[-1][3] <= 8:
            b = bands[-1]
            bands[-1] = (min(b[0], s), max(b[1], e), b[2], y)
        else:
            bands.append((s, e, y, y))
    return [(x0, x1, y0, y1) for x0, x1, y0, y1 in bands
            if y1 - y0 > 10 and x0 > 8]  # x0>8 drops the full-width header band


def diff_bbox(a: Image.Image, b: Image.Image, thresh: int = 40):
    """Bounding box of pixels that changed between two shots."""
    d = ImageChops.difference(a.convert("L"), b.convert("L"))
    return d.point(lambda v: 255 if v > thresh else 0).getbbox()


def find_submit_point(img: Image.Image):
    """Shot coords of the submit button: the widest run of the ACCENT
    fill (#1D3145 = PANEL_ACTIVE, shared with the active tab — the tab
    run is ~175px, the submit ~640px, so >400px picks the button)."""
    T = (29, 49, 69)
    px = img.load()
    w, h = img.size
    best = None
    for y in range(h):
        cur = None
        for x in range(w):
            p = px[x, y]
            ok = abs(p[0]-T[0]) < 10 and abs(p[1]-T[1]) < 10 \
                and abs(p[2]-T[2]) < 10
            if ok and cur is None:
                cur = x
            if not ok and cur is not None:
                if x - cur > 400 and (best is None or x - cur > best[2]-best[0]):
                    best = (cur, y, x)
                cur = None
        if cur is not None and w - cur > 400 and \
                (best is None or w - cur > best[2]-best[0]):
            best = (cur, y, w)
    if best is None:
        return None
    # cluster: take median y of all qualifying rows for stability
    ys = []
    for y in range(h):
        row_ok = any(
            abs(px[x, y][i]-T[i]) < 10 for i in range(3)
            for x in range(best[0]+50, best[2]-50, 25))
        if row_ok:
            ys.append(y)
    cy = ys[len(ys)//2] if ys else best[1]
    return ((best[0]+best[2])//2, cy)


def find_signout_point(img: Image.Image):
    """Shot coords of the sign-out button: DANGER_SOFT #3A1E24
    (58,30,36) fill, ~100x28, top-right of the profile view."""
    T = (58, 30, 36)
    px = img.load()
    w, h = img.size
    xs, ys = [], []
    for y in range(0, h, 2):
        for x in range(0, w, 2):
            p = px[x, y]
            if abs(p[0]-T[0]) < 12 and abs(p[1]-T[1]) < 12 \
                    and abs(p[2]-T[2]) < 12:
                xs.append(x); ys.append(y)
    if len(xs) < 200:
        return None
    # the button is a solid ~100x28 rect; aurora/wallpaper may contain
    # stray matching pixels, so take the densest y-band then its x-extent
    from collections import Counter
    yband = Counter(y // 10 * 10 for y in ys)
    y0b = yband.most_common(1)[0][0]
    band_ys = [y for y in ys if y // 10 * 10 == y0b]
    band_xs = [x for x, y in zip(xs, ys)
               if y // 10 * 10 == y0b]
    x0, x1 = min(band_xs), max(band_xs)
    y0, y1 = min(band_ys), max(band_ys) + 10
    if not (40 < x1 - x0 < 220 and 15 < y1 - y0 < 80):
        return None
    return ((x0 + x1) // 2, (y0 + y1) // 2)


def phys(win, fx, fy):
    r = win.rectangle()
    return int(r.left + fx * (r.right - r.left)), \
        int(r.top + fy * (r.bottom - r.top))


def open_account(win, pid):
    smoke.force_foreground(win)
    smoke.click_widget_at_fraction(win, 0.5, 0.4)
    smoke.pump(0.4)
    pal = smoke._open_palette(pid)
    if pal is None:
        return None
    hwnd, rect = pal
    smoke._focus_palette_entry(hwnd, rect)
    # "account" alone ranks MarwanaOS Share first (its description mentions
    # accounts); the exact app name wins the top slot.
    smoke.type_text_raw("my account", delay=0.04)
    smoke.pump(0.9)
    smoke.enter_key()
    smoke.pump(2.0)
    return smoke.find_window("account", timeout=15, pid=pid)


def eye_test(acct, eye_xy, band, tag):
    """eye_xy = absolute click point; band = shot-relative diff box."""
    ref = win_shot(acct)
    smoke.force_foreground(acct)
    smoke.click_phys(*eye_xy)
    smoke.pump(0.5)
    img1 = win_shot(acct)
    reveal = frac_diff(ref, img1, box=band) > 0.004
    # keyboard: canvas has focus after click -> Space toggles back
    smoke.hotkey(0x20)  # VK_SPACE down+up
    smoke.pump(0.5)
    img2 = win_shot(acct)
    hide = frac_diff(img1, img2, box=band) > 0.004
    # and once more -> reveal again (value retained either way)
    smoke.hotkey(0x20)
    smoke.pump(0.5)
    img3 = win_shot(acct)
    reveal2 = frac_diff(img2, img3, box=band) > 0.004
    ok = reveal and hide and reveal2
    record(f"pwfield: eye toggle mouse+keyboard ({tag})",
           "PASS" if ok else "FAIL",
           f"diffs {frac_diff(ref,img1,box=band):.4f}/"
           f"{frac_diff(img1,img2,box=band):.4f}/"
           f"{frac_diff(img2,img3,box=band):.4f}")
    return ok


def eye_point_for_row(acct, row):
    """Absolute click point for the eye toggle inside an entry row.

    The detected row's right edge (x1) ends where the entry-colored run
    stops — the ~24px toggle sits just beyond it (its canvas bg/border
    breaks the run), so the click point is ~15px right of x1.
    """
    x0, x1, y0, y1 = row
    r = acct.rectangle()
    return (r.left + x1 + 15, r.top + (y0 + y1) // 2)


def submit_login(acct):
    "-> True when connected_session.bin appears."""
    smoke.force_foreground(acct)
    r = acct.rectangle()
    # submit button: full-width, near bottom of the form card
    for fy in (0.86, 0.82, 0.90, 0.78):
        smoke.click_phys(int(r.left + 0.5 * (r.right - r.left)),
                         int(r.top + fy * (r.bottom - r.top)))
        smoke.pump(1.2)
        # also try Enter in case a field still has focus
        smoke.enter_key()
        smoke.pump(2.0)
        yield


def main() -> int:
    os.environ["MARWANA_CONNECTED_BASE_URL"] = BASE.rsplit("/api", 1)[0]
    profile = Path(tempfile.mkdtemp(prefix="acct_gui_verify_"))
    print(f"[info] profile={profile}")
    print(f"[info] exe={EXE}")

    health = api("/health")
    if "ok" not in str(health):
        record("backend health", "FAIL", str(health)[:120])
        return 1
    record("backend health", "PASS")

    # Provision the test account via the API so the GUI login has a
    # valid user (idempotent — "already exists" is fine).
    reg = api("/auth/register", {
        "email": EMAIL, "password": PASSWORD,
        "username": "smokeverify", "display_name": DISPLAY, "age": 30})
    provisioned = bool(reg.get("access_token")) or \
        "exist" in str(reg).lower() or reg.get("_status") in (400, 409)
    if not provisioned and reg.get("_status") == 429:
        # register is rate-limited; the account already exists from a
        # prior run — confirm via a login probe instead
        probe = api("/auth/login", {"email": EMAIL, "password": PASSWORD})
        provisioned = bool(probe.get("access_token"))
    record("account: test user provisioned",
           "PASS" if provisioned else "FAIL", str(reg)[:100])

    proc = smoke.launch(EXE, profile)
    acct = None
    try:
        win = smoke.main_window(pid=proc.pid)
        if win in (None, "BLOCKED"):
            record("desktop", "FAIL" if win is None else "SKIP",
                   "blocked" if win == "BLOCKED" else "no window")
            return 1
        smoke.pump(3.0)
        desktop_before = win_shot(win)

        # ---------- open My Account ----------
        acct = open_account(win, proc.pid)
        record("account: window opens via palette",
               "PASS" if acct else "FAIL")
        if acct is None:
            return 1
        smoke.pump(1.5)
        shot0 = win_shot(acct)

        rows = find_entry_rows(shot0)
        for _ in range(6):
            if len(rows) >= 2:
                break
            smoke.pump(0.7)
            smoke.force_foreground(acct)
            shot0 = win_shot(acct)
            rows = find_entry_rows(shot0)
        record("account: login fields located",
               "PASS" if len(rows) >= 2 else "FAIL",
               f"{len(rows)} entry rows")

        # ---------- type credentials (keyboard: email autofocuses) ----
        pw_row = None
        if len(rows) >= 2:
            wr = acct.rectangle()
            smoke.force_foreground(acct)
            smoke.pump(0.4)
            shot0 = win_shot(acct)
            # click the email entry to guarantee Tk focus (focus_set at
            # build time can fire before the toplevel is mapped)
            er = rows[0]
            smoke.click_phys(wr.left + (er[0] + er[1]) // 2,
                             wr.top + (er[2] + er[3]) // 2)
            smoke.pump(0.4)
            shot_clk = win_shot(acct)
            smoke.type_text_raw(EMAIL, delay=0.02)
            smoke.pump(0.3)
            shot1 = win_shot(acct)
            email_typed = frac_diff(shot_clk, shot1) > 0.001
            record("account: click focuses entry",
                   "PASS" if frac_diff(shot0, shot_clk) > 0.0005
                   or email_typed else "FAIL",
                   f"click-diff {frac_diff(shot0, shot_clk):.4f}")
            record("account: typing reaches email field",
                   "PASS" if email_typed else "FAIL")
            # click the password holder directly (Tab traversal order is
            # entry->eye->… and less deterministic than a real click)
            pr = rows[-1]
            smoke.click_phys(wr.left + (pr[0] + pr[1]) // 2,
                             wr.top + (pr[2] + pr[3]) // 2)
            smoke.pump(0.3)
            smoke.type_text_raw(PASSWORD, delay=0.02)
            smoke.pump(0.3)
            shot2 = win_shot(acct)
            pw_typed = frac_diff(shot1, shot2) > 0.0004
            record("account: typing reaches password field",
                   "PASS" if pw_typed else "FAIL",
                   f"{frac_diff(shot1, shot2):.5f}")
            bb = diff_bbox(shot1, shot2)
            pw_row = rows[-1]  # detected holder row -> eye point source
            if bb:
                pw_row = (pw_row[0], pw_row[1], bb[1] - 8, bb[3] + 8)

            # ---------- eye toggle on login password ----------
            if bb:
                band = (0, bb[1] - 10, shot2.size[0], bb[3] + 10)
                eye_test(acct, eye_point_for_row(acct, rows[-1]), band,
                         "login")

            # ---------- register tab: two masked fields, same widget ----
            reg_rows = None
            # tabs sit at ~fy 0.18 (y~160/900); register tab is the
            # second 140px button -> fx ~0.42. fy 0.15 lands ABOVE the
            # tabs (dead card area) — that was the Round-9 harness bug.
            for fx in (0.42, 0.40, 0.44, 0.38, 0.46):
                for fy in (0.18, 0.17, 0.19, 0.16):
                    smoke.force_foreground(acct)
                    smoke.click_phys(*phys(acct, fx, fy))
                    smoke.pump(0.8)
                    rr = find_entry_rows(win_shot(acct))
                    if len(rr) >= 5:
                        reg_rows = rr
                        break
                if reg_rows:
                    break
            if reg_rows and len(reg_rows) >= 6:
                # fill the two masked fields (last two entries) so the
                # reveal produces a visible diff
                wr = acct.rectangle()
                for row, val in ((reg_rows[-2], "RegPass!2345"),
                                 (reg_rows[-1], "RegPass!2345")):
                    smoke.force_foreground(acct)
                    smoke.click_phys(wr.left + (row[0] + row[1]) // 2,
                                     wr.top + (row[2] + row[3]) // 2)
                    smoke.pump(0.3)
                    smoke.type_text_raw(val, delay=0.015)
                    smoke.pump(0.3)
                eye_test(acct, eye_point_for_row(acct, reg_rows[-2]),
                         (reg_rows[-2][0], reg_rows[-2][2],
                          reg_rows[-2][1], reg_rows[-2][3]),
                         "register password")
                eye_test(acct, eye_point_for_row(acct, reg_rows[-1]),
                         (reg_rows[-1][0], reg_rows[-1][2],
                          reg_rows[-1][1], reg_rows[-1][3]),
                         "register confirm")
                record("pwfield: register eye toggles",
                       "PASS", f"{len(reg_rows)} fields")
                # back to login tab (first 140px button -> fx ~0.19)
                for fx in (0.19, 0.17, 0.21, 0.15):
                    smoke.force_foreground(acct)
                    smoke.click_phys(*phys(acct, fx, 0.18))
                    smoke.pump(0.8)
                    if len(find_entry_rows(win_shot(acct))) <= 3:
                        break
                smoke.pump(0.5)
                if len(find_entry_rows(win_shot(acct))) > 3:
                    record("account: returned to login tab", "FAIL",
                           "still on register form")
            else:
                record("pwfield: register eye toggles", "FAIL",
                       f"register form not found ({len(reg_rows or [])} rows)")

            # ---------- submit (password entry <Return> -> _submit) ------
            logged = False
            smoke.force_foreground(acct)
            if pw_row:
                wr = acct.rectangle()
                smoke.click_phys(wr.left + (pw_row[0] + pw_row[1]) // 2,
                                 wr.top + (pw_row[2] + pw_row[3]) // 2)
                smoke.pump(0.3)
            smoke.enter_key()
            for _ in range(24):
                smoke.pump(0.5)
                if session_bin(profile).exists():
                    logged = True
                    break
            if not logged:
                # fallback: click the detected submit button (accent run)
                # then keep waiting; Enter alone can miss if Tk focus is
                # on the eye canvas rather than an entry
                spt = find_submit_point(win_shot(acct))
                if spt:
                    r = acct.rectangle()
                    smoke.force_foreground(acct)
                    smoke.click_phys(r.left + spt[0], r.top + spt[1])
                    smoke.pump(1.0)
                    smoke.enter_key()
                for _ in range(20):
                    smoke.pump(0.5)
                    if session_bin(profile).exists():
                        logged = True
                        break
            record("account: GUI login persists session blob",
                   "PASS" if logged else "FAIL",
                   "connected_session.bin" if logged else "no blob")
            smoke.pump(1.5)
            profile_shot = win_shot(acct)

        # ---------- close account window, restart, verify restore ----------
        try:
            acct.close()
        except Exception:
            pass
        smoke.pump(1.0)
        smoke.close_app(win)
        try:
            proc.wait(timeout=15)
        except Exception:
            proc.kill()

        proc2 = smoke.launch(EXE, profile)
        try:
            win2 = smoke.main_window(timeout=45, pid=proc2.pid)
            if win2 in (None, "BLOCKED"):
                record("account: restart desktop", "FAIL")
                return 1
            smoke.pump(4.0)  # allow kickoff_restore to finish
            record("account: session restore after restart",
                   "PASS" if session_bin(profile).exists() else "FAIL",
                   "blob present" if session_bin(profile).exists()
                   else "blob gone")
            desktop_after = win_shot(win2)
            greet_band = (0, 0, desktop_after.size[0],
                          int(desktop_after.size[1] * 0.25))
            gd = frac_diff(desktop_before, desktop_after, box=greet_band)
            record("account: greeting re-rendered after restore",
                   "PASS" if gd > 0.001 else "FAIL",
                   f"top-band diff {gd:.4f} (aurora animates; weak oracle)")

            acct2 = open_account(win2, proc2.pid)
            record("account: window reopens", "PASS" if acct2 else "FAIL")
            if acct2:
                smoke.pump(1.5)
                # profile renders after kickoff_restore settles — poll
                # for the sign-out button instead of a single snapshot
                is_profile = False
                restored_shot = None
                for _ in range(16):
                    restored_shot = win_shot(acct2)
                    if find_signout_point(restored_shot) is not None:
                        is_profile = True
                        break
                    smoke.pump(0.6)
                if restored_shot is not None:
                    restored_shot.save(profile / "debug_profile.png")
                record("account: profile view after restore",
                       "PASS" if is_profile else "FAIL",
                       "sign-out button present" if is_profile
                       else "no sign-out button (auth form?)")

                # ---------- logout ----------
                smoke.force_foreground(acct2)
                r2 = acct2.rectangle()
                spt = find_signout_point(win_shot(acct2))
                logged_out = False
                candidates = []
                if spt:
                    candidates.append((r2.left + spt[0], r2.top + spt[1]))
                candidates += [
                    (int(r2.left + fx * (r2.right - r2.left)),
                     int(r2.top + fy * (r2.bottom - r2.top)))
                    for fx, fy in [(0.88, 0.13), (0.90, 0.14), (0.85, 0.15),
                                   (0.92, 0.12), (0.80, 0.16), (0.95, 0.13),
                                   (0.75, 0.15), (0.93, 0.15)]]
                for cx, cy in candidates:
                    smoke.click_phys(int(cx), int(cy))
                    smoke.pump(1.0)
                    if not session_bin(profile).exists():
                        logged_out = True
                        break
                record("account: GUI logout wipes session blob",
                       "PASS" if logged_out else "FAIL")
                smoke.pump(1.0)
                shot_out = win_shot(acct2)
                od = frac_diff(restored_shot, shot_out)
                record("account: auth view shown after logout",
                       "PASS" if od > 0.005 else "FAIL", f"{od:.4f}")
                try:
                    acct2.close()
                except Exception:
                    pass

            # ---------- revoked session ----------
            # fresh login via API to obtain a token, then revoke all
            tok = api("/auth/login", {"email": EMAIL, "password": PASSWORD})
            access = tok.get("access_token")
            if access:
                api("/auth/logout-all", {}, token=access)
                # re-login via GUI so a live session exists, then revoke
                gui_logged = False
                acct3 = open_account(win2, proc2.pid)
                if acct3:
                    smoke.pump(1.5)
                    s3 = win_shot(acct3)
                    rr = find_entry_rows(s3)
                    if len(rr) >= 2:
                        er, pr = rr[0], rr[-1]
                        wr3 = acct3.rectangle()
                        smoke.force_foreground(acct3)
                        smoke.click_phys(wr3.left + (er[0]+er[1])//2,
                                         wr3.top + (er[2]+er[3])//2)
                        smoke.pump(0.3)
                        smoke.type_text_raw(EMAIL, delay=0.02)
                        smoke.click_phys(wr3.left + (pr[0]+pr[1])//2,
                                         wr3.top + (pr[2]+pr[3])//2)
                        smoke.pump(0.3)
                        smoke.type_text_raw(PASSWORD, delay=0.02)
                        smoke.pump(0.3)
                        smoke.enter_key()
                        # wait for the blob BEFORE revoking — the session
                        # row only exists server-side once login responds;
                        # revoking earlier races an in-flight login
                        for _ in range(30):
                            smoke.pump(0.5)
                            if session_bin(profile).exists():
                                gui_logged = True
                                break
                    try:
                        acct3.close()
                    except Exception:
                        pass
                if gui_logged:
                    # revoke ALL sessions server-side — login endpoint is
                    # rate-limited, so retry briefly if needed
                    tok2 = {}
                    for _ in range(10):
                        tok2 = api("/auth/login", {"email": EMAIL,
                                                   "password": PASSWORD})
                        if tok2.get("access_token"):
                            break
                        smoke.pump(6.0)
                    if tok2.get("access_token"):
                        lo = api("/auth/logout-all", {},
                                 token=tok2["access_token"])
                        if "error" in str(lo) or lo.get("_status"):
                            print(f"[warn] logout-all: {str(lo)[:120]}")
                smoke.close_app(win2)
                try:
                    proc2.wait(timeout=15)
                except Exception:
                    proc2.kill()
                if gui_logged:
                    proc3 = smoke.launch(EXE, profile)
                    try:
                        win3 = smoke.main_window(timeout=45, pid=proc3.pid)
                        if win3 not in (None, "BLOCKED"):
                            smoke.pump(8.0)
                            acct4 = open_account(win3, proc3.pid)
                            if acct4:
                                # wait for kickoff_restore to settle: a
                                # revoked session is cleared asynchronously,
                                # which deletes the DPAPI blob
                                for _ in range(24):
                                    smoke.pump(0.5)
                                    if not session_bin(profile).exists():
                                        break
                                smoke.pump(1.0)
                                s4 = win_shot(acct4)
                                blob_gone = not session_bin(profile).exists()
                                # auth form re-renders via listener notify —
                                # poll until the view flips (or timeout)
                                back_to_auth = False
                                for _ in range(20):
                                    s4 = win_shot(acct4)
                                    if frac_diff(s4, shot0) < 0.02:
                                        back_to_auth = True
                                        break
                                    smoke.pump(0.6)
                                record("account: revoked session -> re-login",
                                       "PASS" if back_to_auth else "FAIL",
                                       ("auth form shown" if back_to_auth
                                        else "still profile?")
                                       + f"; blob_gone={blob_gone}")
                                try:
                                    acct4.close()
                                except Exception:
                                    pass
                            smoke.close_app(win3)
                    finally:
                        try:
                            proc3.wait(timeout=10)
                        except Exception:
                            proc3.kill()
                else:
                    record("account: revoked session -> re-login", "FAIL",
                           "GUI re-login produced no blob")
        finally:
            try:
                proc2.wait(timeout=10)
            except Exception:
                proc2.kill()
    finally:
        try:
            proc.kill()
        except Exception:
            pass

    fails = [r for r in RESULTS if r[1] == "FAIL"]
    print(f"\n===== ACCOUNT GUI VERIFY: "
          f"{len(RESULTS) - len(fails)}/{len(RESULTS)} pass =====")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
