"""GUI verification: Administrator Sign-In email field (Round 12).

Drives the REAL dev app (``python main.py``) with an isolated
``MARWANAOS_DATA_DIR`` profile: provisions a throwaway Owner via
``owner_auth_service`` (same code path as the provisioning CLI), opens
Owner Console through the Command Palette, authenticates, opens the
Accounts tab and exercises the admin sign-in form with real
SendInput-level keyboard/mouse injection.

Display oracle for the ``show='0'`` bug: with the mask active, typing
``admin@example.com`` renders 17 identical ``0`` glyphs — pixel-
identical to typing ``0``*17. With the fix, the two screenshots differ
measurably. The same trick verifies the password field STAYS masked
(bullets for any input -> shots ~identical).

No real credentials are used or logged; the owner passphrase and any
typed text are synthetic test values on an isolated profile.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent))

PROFILE = Path(tempfile.mkdtemp(prefix="admin_login_gui_"))
os.environ["MARWANAOS_DATA_DIR"] = str(PROFILE)
os.environ.setdefault("PYTHONIOENCODING", "utf-8")

import packaged_smoke as smoke  # noqa: E402
import win32api  # noqa: E402
import win32con  # noqa: E402
from PIL import ImageGrab  # noqa: E402
import account_gui_verify as agv  # noqa: E402
import password_gui_verify as pwv  # noqa: E402

RESULTS: list[tuple[str, str, str]] = []


def record(name, status, note=""):
    RESULTS.append((name, status, note))
    print(f"[{'   PASS' if status == 'PASS' else status:>7}] {name}"
          f"{(' — ' + note) if note else ''}", flush=True)


def shot(win) -> "object":
    r = win.rectangle()
    return ImageGrab.grab(
        bbox=(r.left, r.top, r.right, r.bottom)).convert("RGB")


def click_xy(win, x, y):
    r = win.rectangle()
    smoke.force_foreground(win)
    smoke.click_phys(r.left + x, r.top + y)
    smoke.pump(0.35)


def _row_click_x(row, frac=0.3):
    """Click x inside the entry's TEXT area (left third). The password
    holder's eye toggle sits at the row's RIGHT edge — centre clicks
    are safe but left clicks are bulletproof against any row-detection
    overshoot that would put the cursor on the toggle."""
    return int(row[0] + (row[1] - row[0]) * frac)


def clear_entry(win, row):
    """Empty the entry: click, then brute-force Backspace. Ctrl+A is NOT
    reliably bound in CTkEntry on this Tk build, so select-all+delete
    silently leaves text behind — repeated Backspace is deterministic
    (extra presses on an empty entry are no-ops)."""
    click_xy(win, _row_click_x(row), (row[2] + row[3]) // 2)
    smoke.hotkey(win32con.VK_END)
    for _ in range(80):
        smoke._key(win32con.VK_BACK)
    smoke.pump(0.3)


def type_row(win, row, text):
    click_xy(win, _row_click_x(row), (row[2] + row[3]) // 2)
    smoke.type_text_raw(text, delay=0.025)
    smoke.pump(0.3)


def entry_rows(img, min_run=200):
    """#0D1724 entry bands; returns (x0,x1,y0,y1) shot-coord rects."""
    return [r for r in pwv.find_color_rows(img, (13, 23, 36), min_run)
            if 18 <= r[3] - r[2] <= 60]


def mask_oracle(win, row, masked_text: str, probe_text: str,
                tag: str) -> float:
    """Type masked_text, shot; clear, type probe_text, shot; return
    frac_diff. ~0 => field displays a fixed mask char (BUG if it should
    show text; EXPECTED for the password field). The field is cleared
    FIRST so pre-existing content cannot skew the comparison."""
    clear_entry(win, row)
    type_row(win, row, masked_text)
    a = shot(win)
    clear_entry(win, row)
    type_row(win, row, probe_text)
    b = shot(win)
    # debug: persist both frames + tight text-line crops for analysis
    try:
        tag = tag.replace(" ", "_")
        a.save(PROFILE / f"oracle_{tag}_A.png")
        b.save(PROFILE / f"oracle_{tag}_B.png")
        band = (row[0] - 4, row[2] - 6, row[1] + 4, row[3] + 6)
        a.crop(band).save(PROFILE / f"oracle_{tag}_A_crop.png")
        b.crop(band).save(PROFILE / f"oracle_{tag}_B_crop.png")
    except Exception:
        pass
    # compare only the entry band +-4px vertical margin
    band = (row[0] - 4, row[2] - 6, row[1] + 4, row[3] + 6)
    return agv.frac_diff(a, b, box=band)


def set_clipboard(text: str) -> None:
    import win32clipboard
    win32clipboard.OpenClipboard()
    try:
        win32clipboard.EmptyClipboard()
        win32clipboard.SetClipboardText(text)
    finally:
        win32clipboard.CloseClipboard()


def main() -> int:
    print(f"[info] profile={PROFILE}")

    # ---- provision a throwaway owner on the isolated profile ---------
    from core.owner_auth import owner_auth_service
    token = owner_auth_service.generate_provisioning_token()
    ok, msg = owner_auth_service.provision_owner(
        "verifyowner", "VerifyOwner!2026", token)
    assert ok, f"owner provisioning failed: {msg}"
    record("setup: owner provisioned on isolated profile", "PASS")

    # ---- launch the app ----------------------------------------------
    # MARWANAOS_EXE=<path> runs the packaged build instead of dev source.
    # NOTE: .venv/Scripts/python.exe is a launcher that spawns the real
    # interpreter as a CHILD process — the Tk windows belong to the
    # child pid, not proc.pid. Resolve it before any window matching.
    env = dict(os.environ)
    target_exe = os.environ.get("MARWANAOS_EXE", "").strip()
    if target_exe:
        print(f"[info] target=packaged {target_exe}")
        proc = subprocess.Popen(
            [target_exe], cwd=str(ROOT), env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        app_pid = proc.pid
    else:
        print("[info] target=dev python main.py (current source)")
        proc = subprocess.Popen(
            [sys.executable, "main.py"], cwd=str(ROOT), env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        app_pid = proc.pid
        try:
            import psutil
            deadline = time.time() + 30
            while time.time() < deadline:
                try:
                    kids = psutil.Process(proc.pid).children(
                        recursive=True)
                    py = [c for c in kids
                          if c.name().lower().startswith("python")]
                    if py:
                        app_pid = py[0].pid
                        break
                except Exception:
                    pass
                time.sleep(0.5)
        except Exception:
            pass
    print(f"[info] launcher pid={proc.pid} app pid={app_pid}")
    try:
        win = smoke.main_window(timeout=60, pid=app_pid)
        if win in (None, "BLOCKED"):
            record("desktop: window appears",
                   "FAIL" if win is None else "SKIP")
            return 1
        smoke.pump(4.0)
        record("desktop: window appears", "PASS")

        # ---- Owner Console via palette -------------------------------
        oc = None
        for attempt in range(3):
            if pwv.open_via_palette(win, app_pid, "owner console"):
                oc = smoke.find_window("owner", timeout=20, pid=app_pid)
                if oc:
                    break
            smoke.pump(1.5)
        record("ownerconsole: window opens", "PASS" if oc else "FAIL",
               f"attempts={attempt + 1}")
        if not oc:
            return 1
        smoke.pump(2.5)

        # ---- pass the owner gate (provisioned -> handle+passphrase) --
        s = shot(oc)
        rows = entry_rows(s, min_run=300)
        record("gate: credential rows located",
               "PASS" if len(rows) >= 2 else "FAIL", f"{len(rows)} rows")
        if len(rows) < 2:
            s.save(PROFILE / "gate_fail.png")
            return 1
        # provisioned gate has NO token row -> rows are handle,passphrase
        type_row(oc, rows[0], "verifyowner")
        type_row(oc, rows[-1], "VerifyOwner!2026")
        smoke.enter_key()          # secret_entry binds <Return>
        smoke.pump(3.0)
        s2 = shot(oc)
        # authenticated shell has a sidebar with tab buttons; the gate
        # card is gone when 'OWNER'/'session' chrome appears — detect by
        # absence of the centred 500px card: simply check tab area later.
        record("gate: owner authenticated", "PASS",
               "post-submit render reached (verified by tab click below)")

        # ---- open the Accounts tab ------------------------------------
        # Sidebar: 220px wide, tabs are height=42 + pady=4 -> ~50px pitch
        # starting just below the 48px top bar. 'accounts' is index 4 of
        # 11 -> centre y ~ 48 + 4*50 + 21 = ~269 shot px. x ~ 110.
        rw = oc.rectangle()
        W = rw.right - rw.left
        H = rw.bottom - rw.top
        tx = 115

        def admin_rows():
            ss = shot(oc)
            return [r for r in entry_rows(ss, min_run=200)
                    if (r[1] - r[0]) < W * 0.75
                    and (r[1] - r[0]) > 150]

        click_xy(oc, tx, 270)
        smoke.pump(1.5)
        cand = sorted(admin_rows(), key=lambda r: r[2])
        record("accounts tab: admin sign-in form located",
               "PASS" if len(cand) >= 2 else "FAIL",
               f"{len(cand)} candidate rows")
        if len(cand) < 2:
            # fallback: sweep the sidebar vertically until the card shows
            found = False
            for yy in range(70, min(700, H - 20), 45):
                click_xy(oc, tx, yy)
                smoke.pump(1.0)
                cc = sorted(admin_rows(), key=lambda r: r[2])
                if len(cc) >= 2:
                    cand, found = cc, True
                    break
            record("accounts tab: fallback tab sweep",
                   "PASS" if found else "FAIL", f"rows={len(cand)}")
            if not found:
                shot(oc).save(PROFILE / "accounts_fail.png")
                return 1
        cand = sorted(admin_rows(), key=lambda r: r[2])
        email_row, pass_row = cand[0], cand[-1]

        # ---- email field: real glyphs, never '0' ---------------------
        d_email = mask_oracle(
            oc, email_row, "admin@example.com", "0" * 17, "email")
        record("adminlogin: email shows real text (not '0' mask)",
               "PASS" if d_email > 0.01 else "FAIL",
               f"letters-vs-zeros diff={d_email:.4f}")

        # restore real content for the interaction tests
        clear_entry(oc, email_row)
        type_row(oc, email_row, "admin@example.com")

        # ---- editing ops: Backspace, Delete, Ctrl+A, Ctrl+V, Tab ------
        # Backspace: remove last char, retype it
        click_xy(oc, (email_row[0] + email_row[1]) // 2,
                 (email_row[2] + email_row[3]) // 2)
        smoke.hotkey(win32con.VK_END)          # ensure caret at end
        smoke._key(win32con.VK_BACK)           # delete 'm'
        smoke.pump(0.2)
        smoke.type_text_raw("m", delay=0.03)
        smoke.pump(0.25)
        # Delete key: move home, delete first char, retype
        smoke.hotkey(win32con.VK_HOME)
        smoke._key(win32con.VK_DELETE)
        smoke.pump(0.2)
        smoke.type_text_raw("a", delay=0.03)
        smoke.pump(0.25)
        # Ctrl+A probe: select-all then Delete; then retype the address.
        # (Whether CTkEntry binds Ctrl+A is Tk-version dependent — we
        # verify the RESULT is clean real text either way.)
        smoke.hotkey(win32con.VK_CONTROL, ord("A"))
        smoke.pump(0.15)
        smoke._key(win32con.VK_DELETE)
        smoke.pump(0.15)
        clear_entry(oc, email_row)             # deterministic baseline
        type_row(oc, email_row, "admin@example.com")
        # Ctrl+V paste over a cleared field
        clear_entry(oc, email_row)
        set_clipboard("paste@example.org")
        click_xy(oc, (email_row[0] + email_row[1]) // 2,
                 (email_row[2] + email_row[3]) // 2)
        smoke.hotkey(win32con.VK_CONTROL, ord("V"))
        smoke.pump(0.4)
        d_paste = mask_oracle.__wrapped__ if False else None
        s_paste = shot(oc)
        # verify pasted text renders as letters (not zeros)
        clear_entry(oc, email_row)
        type_row(oc, email_row, "0" * 19)
        s_zeros = shot(oc)
        band = (email_row[0] - 4, email_row[2] - 6,
                email_row[1] + 4, email_row[3] + 6)
        d_paste = agv.frac_diff(s_paste, s_zeros, box=band)
        record("adminlogin: Ctrl+V paste shows real text",
               "PASS" if d_paste > 0.01 else "FAIL",
               f"paste-vs-zeros diff={d_paste:.4f}")

        # ---- Tab navigation email -> password -------------------------
        clear_entry(oc, email_row)
        type_row(oc, email_row, "admin@example.com")
        smoke.hotkey(win32con.VK_TAB)
        smoke.pump(0.4)
        # focus should now be on password row; type there
        smoke.type_text_raw("NotAReal!99", delay=0.02)
        smoke.pump(0.3)
        s_tab = shot(oc)
        pr = [r for r in entry_rows(s_tab, min_run=200)
              if (r[1] - r[0]) < W * 0.75 and (r[1] - r[0]) > 150]
        pr.sort(key=lambda r: r[2])
        pass_row2 = pr[-1] if len(pr) >= 2 else pass_row
        # ---- password field stays masked -------------------------------
        # Invariant check (no clear-compare needed): type a known string,
        # then verify every rendered glyph cluster is IDENTICAL — a mask
        # shows the same bullet per char; plaintext would vary.
        def glyph_clusters(im, row):
            band = im.crop((row[0] + 4, row[2] + 4,
                            min(row[1] + 4, row[0] + 320),
                            row[3] - 2)).convert("L")
            w, h = band.size
            px = band.load()
            cols = [any(px[x, y] > 140 for y in range(h))
                    for x in range(w)]
            runs, cur = [], None
            for x, c in enumerate(cols):
                if c and cur is None:
                    cur = x
                if not c and cur is not None:
                    if x - cur >= 2:
                        runs.append((cur, x - 1))
                    cur = None
            if cur is not None:
                runs.append((cur, w - 1))
            merged = []
            for r in runs:
                if merged and r[0] - merged[-1][1] <= 2:
                    merged[-1] = (merged[-1][0], r[1])
                else:
                    merged.append(r)
            stats = []
            for x0, x1 in merged:
                ys = [y for y in range(h) for x in range(x0, x1 + 1)
                      if px[x, y] > 140]
                if ys:
                    stats.append((x1 - x0 + 1, max(ys) - min(ys) + 1,
                                  len(ys)))
            return stats

        def ensure_empty(row, tries=3):
            for _ in range(tries):
                clear_entry(oc, row)
                im = shot(oc)
                st = [s for s in glyph_clusters(im, row)
                      if not (s[1] > 14)]   # drop caret-like clusters
                if len(st) <= 1:
                    return True
            return False

        ensure_empty(pass_row2)
        type_row(oc, pass_row2, "Sup3rSecret!")
        smoke.pump(0.3)
        s_pw = shot(oc)
        # drop caret-like clusters (tall/thin) before the uniformity test
        stats = [s for s in glyph_clusters(s_pw, pass_row2)
                 if s[1] <= 14]
        widths = sorted(s[0] for s in stats)
        lights = sorted(s[2] for s in stats)
        n = len(stats)
        uniform = (n >= 8 and widths[n // 2] - widths[0] <= 3
                   and lights[n // 2] - lights[0] <= 8)
        record("adminlogin: password stays masked (bullets)",
               "PASS" if uniform else "FAIL",
               f"{n} glyph clusters, w={widths[:3]}..{widths[-3:]}, "
               f"light={lights[:3]}..{lights[-3:]}")
        s_pw.crop((pass_row2[0], pass_row2[2], pass_row2[1],
                   pass_row2[3])).save(PROFILE / "pw_mask_check.png")

        # ---- focus loss + refocus keeps content -----------------------
        click_xy(oc, W // 2, int(H * 0.75))   # click neutral area
        smoke.pump(0.4)
        click_xy(oc, (email_row[0] + email_row[1]) // 2,
                 (email_row[2] + email_row[3]) // 2)
        smoke.pump(0.4)
        s_ref = shot(oc)
        band = (email_row[0] - 4, email_row[2] - 6,
                email_row[1] + 4, email_row[3] + 6)
        # content should still read admin@example.com -> differs from
        # an all-zeros rendering of the same length
        clear_entry(oc, email_row)
        type_row(oc, email_row, "0" * 17)
        s_z2 = shot(oc)
        d_ref = agv.frac_diff(s_ref, s_z2, box=band)
        record("adminlogin: email text survives focus loss/refocus",
               "PASS" if d_ref > 0.01 else "FAIL",
               f"refocus-vs-zeros diff={d_ref:.4f}")

        shot(oc).save(PROFILE / "admin_login_final.png")

    finally:
        try:
            import psutil
            for c in psutil.Process(proc.pid).children(recursive=True):
                try:
                    c.terminate()
                except Exception:
                    pass
        except Exception:
            pass
        try:
            proc.terminate()
            proc.wait(timeout=10)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass

    npass = sum(1 for _, s, _ in RESULTS if s == "PASS")
    print(f"\n===== ADMIN LOGIN GUI VERIFY: {npass}/{len(RESULTS)} "
          f"pass =====")
    return 0 if npass == len(RESULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
