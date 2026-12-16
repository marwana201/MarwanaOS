"""Calendar and appointment management with MarwanaOS Event Bus integration."""
import re
import customtkinter as ctk
from core.i18n import tr
from datetime import date, datetime, timedelta

from core.app_contract import AppContract
from core.data_store import read_json, write_json
from core.event_catalog import CalendarEvents, SystemEvents
from core.window_manager import register_window
from ui.design import (ACCENT, DANGER,
    BG,
    BG_DEEPEST,
    BORDER,
    MUTED,
    PANEL,
    PANEL_ACTIVE,
    PANEL_HOVER,
    SUCCESS, TEXT,
    font,
    primary)
from ui.dialogs import open_dialog

MONTHS_NL = ["", "januari", "februari", "maart", "april", "mei", "juni",
             "juli", "augustus", "september", "oktober", "november", "december"]
DAYS_NL = ("ma", "di", "wo", "do", "vr", "za", "zo")


def _month_matrix(year, month):
    """6x7 grid (Mon-first) of day numbers for the given month."""
    import calendar as cal
    weeks = cal.monthcalendar(year, month)
    return weeks


def open_calendar(app):
    w = ctk.CTkToplevel(app)
    w.title("MarwanaOS // " + tr("cal.title"))
    w.geometry("880x640")
    w.minsize(720, 540)
    w.configure(fg_color=BG)
    register_window(w, "AGENDA")

    # Connect with MarwanaOS Application Contract
    contract = AppContract(app_id="calendar", window=w)

    events = read_json("calendar.json", [])
    tasks = read_json("tasks.json", [])
    state = {"year": date.today().year, "month": date.today().month,
             "view": "agenda", "task_filter": "", "task_project": None}
    header = ctk.CTkFrame(w, fg_color=BG_DEEPEST, corner_radius=12,
                          border_width=1, border_color=BORDER)
    header.pack(fill="x", padx=18, pady=(18, 12))
    ctk.CTkLabel(header, text="▦", font=font("heading", "bold"),
                 text_color=ACCENT).pack(side="left", padx=(14, 8), pady=10)
    label = ctk.CTkLabel(header, font=font("heading", "bold"), text_color=TEXT)
    label.pack(side="left")

    # Agenda | Taken toggle — two programs in one window.
    view_bar = ctk.CTkFrame(header, fg_color="transparent")
    view_bar.pack(side="right", padx=(0, 8))
    view_buttons = {}

    def set_view(view):
        state["view"] = view
        for key, btn in view_buttons.items():
            on = key == view
            btn.configure(
                fg_color=PANEL_ACTIVE if on else "transparent",
                border_color=ACCENT if on else BORDER,
                text_color=ACCENT if on else MUTED)
        render()

    for key, text in (("agenda", "▦ Agenda"), ("tasks", "✓ Taken")):
        btn = primary(view_bar, text, lambda k=key: set_view(k),
                      width=86, height=30, fg_color="transparent",
                      hover_color=PANEL_HOVER, border_width=1,
                      border_color=BORDER, text_color=MUTED,
                      font=font("small", "bold"))
        btn.pack(side="left", padx=2)
        view_buttons[key] = btn

    grid = ctk.CTkFrame(w, fg_color="transparent")
    grid.pack(fill="both", expand=True, padx=16, pady=(0, 16))

    # Tasks view: quick-add bar + scrollable sectioned list.
    tasks_view = ctk.CTkFrame(w, fg_color="transparent")
    add_bar = ctk.CTkFrame(tasks_view, fg_color="transparent")
    add_bar.pack(fill="x", padx=4, pady=(4, 8))
    task_entry = ctk.CTkEntry(
        add_bar, placeholder_text=tr("cal.add_hint"),
        height=36, corner_radius=10, fg_color=PANEL, border_width=1,
        border_color=BORDER, text_color=TEXT, font=font("small"))
    task_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
    from core import text_limits
    text_limits.guard_paste(task_entry, "title")

    def submit_task(_e=None):
        raw = task_entry.get().strip()
        if raw:
            task_entry.delete(0, "end")
            add_task(raw)
            set_view("tasks")

    primary(add_bar, "＋", submit_task, width=44, height=36,
            font=font("body", "bold")).pack(side="left")
    task_entry.bind("<Return>", submit_task)
    ctk.CTkLabel(tasks_view,
                 text=tr("cal.syntax_hint"),
                 font=font("micro"), text_color=MUTED,
                 anchor="w").pack(fill="x", padx=4, pady=(0, 4))

    # Filter bar: live search + stats + clear-completed.
    filter_bar = ctk.CTkFrame(tasks_view, fg_color="transparent")
    filter_bar.pack(fill="x", padx=4, pady=(0, 4))
    filter_entry = ctk.CTkEntry(
        filter_bar, placeholder_text=tr("cal.filter_hint"),
        height=30, corner_radius=8, fg_color=PANEL, border_width=1,
        border_color=BORDER, text_color=TEXT, font=font("small"))
    filter_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
    filter_entry.bind("<KeyRelease>",
                      lambda _e: (state.update(
                          task_filter=filter_entry.get()), render_tasks()))
    stats_label = ctk.CTkLabel(filter_bar, text="", font=font("micro"),
                               text_color=MUTED, anchor="e")
    stats_label.pack(side="left", padx=(0, 8))
    clear_done_btn = ctk.CTkButton(
        filter_bar, text="Wis voltooid", height=24, corner_radius=8,
        fg_color="transparent", hover_color="#5A2A33",
        border_width=1, border_color=BORDER, text_color=MUTED,
        font=font("micro"), command=lambda: _clear_done())
    clear_done_btn.pack(side="right")

    # Project chips — rebuilt on every render (cheap, few projects).
    proj_bar = ctk.CTkFrame(tasks_view, fg_color="transparent")
    proj_bar.pack(fill="x", padx=4, pady=(0, 4))

    tasks_box = ctk.CTkScrollableFrame(tasks_view, fg_color="transparent")
    tasks_box.pack(fill="both", expand=True, padx=4, pady=(0, 12))
    try:
        from ui.design import style_scroll
        style_scroll(tasks_box)
    except Exception:
        pass

    def persist():
        write_json("calendar.json", events)

    def persist_tasks():
        write_json("tasks.json", tasks)

    # ------------------------------------------------------- todo system
    # Todoist-inspired: quick-add syntax "taak !2 @morgen", priorities
    # P1..P4, due dates that also render on the calendar grid.

    _DUE_WORDS = {"vandaag": 0, "morgen": 1, "overmorgen": 2,
                  "today": 0, "tomorrow": 1}
    _DUE_WEEKDAYS = {"ma": 0, "di": 1, "wo": 2, "do": 3,
                     "vr": 4, "za": 5, "zo": 6,
                     "maandag": 0, "dinsdag": 1, "woensdag": 2,
                     "donderdag": 3, "vrijdag": 4, "zaterdag": 5,
                     "zondag": 6}
    # Bare words Todoist-style: '@week' = next Monday, '@eow' = Friday,
    # '@eom' = last day of month, '@eoy' = Dec 31.
    _DUE_SPECIAL = {"week": "week", "volgendeweek": "week",
                    "eow": "eow", "eom": "eom", "eoy": "eoy"}

    def _next_monday(today):
        delta = (7 - today.weekday()) % 7 or 7
        return today.fromordinal(today.toordinal() + delta)

    def _month_end(today):
        nxt = today.replace(day=28) + timedelta(days=4)
        return nxt.replace(day=1) - timedelta(days=1)

    def _parse_due(key):
        """'vandaag'|'vr'|'maandag'|'week'|'eow'|'15-12'|'2025-12-24'|'15dec'
        -> ISO date or None."""
        key = key.lower().strip()
        today = date.today()
        if key in _DUE_WORDS:
            return (today.fromordinal(
                today.toordinal() + _DUE_WORDS[key])).isoformat()
        if key in _DUE_WEEKDAYS:
            delta = (_DUE_WEEKDAYS[key] - today.weekday()) % 7 or 7
            return (today.fromordinal(
                today.toordinal() + delta)).isoformat()
        special = _DUE_SPECIAL.get(key)
        if special == "week":
            return _next_monday(today).isoformat()
        if special == "eow":
            delta = (4 - today.weekday()) % 7  # today if Friday
            return (today.fromordinal(
                today.toordinal() + delta)).isoformat()
        if special == "eom":
            return _month_end(today).isoformat()
        if special == "eoy":
            return date(today.year, 12, 31).isoformat()
        # ISO / numeric forms: YYYY-MM-DD, DD-MM-YYYY, DD-MM, D-M-Y.
        parts = key.split("-")
        try:
            nums = [int(p) for p in parts]
            if len(nums) == 3:
                if nums[0] > 31:      # Y-M-D
                    return date(nums[0], nums[1], nums[2]).isoformat()
                return date(nums[2], nums[1], nums[0]).isoformat()  # D-M-Y
            if len(nums) == 2 and 1 <= nums[0] <= 31 and 1 <= nums[1] <= 12:
                d, m = nums
                yr = today.year
                try:
                    cand = date(yr, m, d)
                    if cand < today:
                        cand = date(yr + 1, m, d)
                    return cand.isoformat()
                except Exception:
                    return None
        except Exception:
            pass
        # '15dec' / '15december' — day + Dutch month-name suffix.
        m = re.match(r"^(\d{1,2})([a-z]+)$", key)
        if m:
            day_n = int(m.group(1))
            for i, name in enumerate(MONTHS_NL[1:], start=1):
                if name.startswith(m.group(2)):
                    try:
                        cand = date(today.year, i, day_n)
                        if cand < today:
                            cand = date(today.year + 1, i, day_n)
                        return cand.isoformat()
                    except Exception:
                        return None
        return None

    def _coerce_due(text):
        """Free-text due -> ISO date or None ('vr', '2025-12-24', '').""",
        text = (text or "").strip().lower()
        if not text:
            return None
        parsed = _parse_due(text)
        if parsed:
            return parsed
        try:
            return date.fromisoformat(text).isoformat()
        except Exception:
            return None

    def _coerce_time(text):
        """'14:30'|'14.30'|'14u30'|'2pm' -> 'HH:MM' or None.""",
        text = (text or "").strip().lower()
        if not text:
            return None
        m = re.match(r"^(\d{1,2})[:.h](\d{2})$", text)
        if not m:
            m = re.match(r"^(\d{1,2})u(\d{2})$", text)
        if not m:
            m = re.match(r"^(\d{1,2})(am|pm)$", text)
            if m:
                hh = int(m.group(1)) % 12 + (12 if m.group(2) == "pm" else 0)
                return f"{hh:02d}:00"
            return None
        hh, mm = int(m.group(1)), int(m.group(2))
        if hh > 23 or mm > 59:
            return None
        return f"{hh:02d}:{mm:02d}"

    def _advance_due(due_iso, recur):
        """Next occurrence for recurring tasks -> ISO or None."""
        try:
            d = date.fromisoformat(due_iso)
        except Exception:
            return None
        if recur == "daily":
            return (d + timedelta(days=1)).isoformat()
        if recur == "weekly":
            return (d + timedelta(days=7)).isoformat()
        if recur == "monthly":
            y, m = d.year + (d.month == 12), d.month % 12 + 1
            day = min(d.day, _month_end(date(y, m, 1)).day)
            return date(y, m, day).isoformat()
        if recur.startswith("weekday:"):
            target = int(recur.split(":", 1)[1])
            delta = (target - d.weekday()) % 7 or 7
            return (d + timedelta(days=delta)).isoformat()
        if recur.startswith("every:"):
            try:
                return (d + timedelta(
                    days=int(recur.split(":", 1)[1]))).isoformat()
            except Exception:
                return None
        return None

    _RECUR_PATTERNS = [
        (r"\b(?:elke|iedere)\s+(\d+)\s+dagen?\b|\b(?:every)\s+(\d+)\s+days?\b",
         "every"),
        (r"\b(?:elke|iedere)\s+(maandag|dinsdag|woensdag|donderdag|vrijdag|zaterdag|zondag|ma|di|wo|do|vr|za|zo)\b|\bevery\s+(ma|di|wo|do|vr|za|zo)\b",
         "weekday"),
        (r"\b(?:elke|iedere)\s+dag\b|\bdagelijks\b|\bevery\s+day\b|\bdaily\b",
         "daily"),
        (r"\b(?:elke|iedere)\s+week\b|\bwekelijks\b|\bevery\s+week\b|\bweekly\b",
         "weekly"),
        (r"\b(?:elke|iedere)\s+maand\b|\bmaandelijks\b|\bevery\s+month\b|\bmonthly\b",
         "monthly"),
    ]

    def _detect_recur(text):
        """'elke week' / 'every friday' / 'elke 3 dagen' -> recur key."""
        low = text.lower()
        for pattern, kind in _RECUR_PATTERNS:
            m = re.search(pattern, low)
            if not m:
                continue
            if kind == "every":
                n = next((g for g in m.groups() if g), None)
                if n:
                    return f"every:{n}"
            elif kind == "weekday":
                day = next((g for g in m.groups() if g), None)
                if day:
                    return f"weekday:{_DUE_WEEKDAYS.get(day, 0)}"
            else:
                return kind
        return None

    def parse_quick(text):
        """'Wiskunde !2 @vr 14:30 #school elke week' ->
        (title, due, prio, project, time, recur).

        Bare due-words also work Todoist-style ('taak morgen', 'taak vr'),
        plus phrases 'over 3 dagen' / 'in 2 weken'? (only dagen supported)
        and 'volgende week'."""
        work = " " + text + " "
        recur = _detect_recur(work)
        if recur:
            # Strip the recurrence phrase so it never lands in the title.
            for pattern, _k in _RECUR_PATTERNS:
                work = re.sub(pattern, " ", work, flags=re.I)
        # Relative phrases: 'over 3 dagen', 'in 2 dagen', 'volgende week'.
        phrase_due = None
        m = re.search(r"\b(?:over|in)\s+(\d+)\s+dagen?\b", work, re.I)
        if m:
            phrase_due = (date.today() + timedelta(
                days=int(m.group(1)))).isoformat()
            work = re.sub(m.group(0), " ", work, flags=re.I)
        m = re.search(r"\bvolgende\s+week\b", work, re.I)
        if m and phrase_due is None:
            phrase_due = _next_monday(date.today()).isoformat()
            work = re.sub(m.group(0), " ", work, flags=re.I)

        parts, due, prio, project, due_time = [], None, 4, None, None
        for tok in work.split():
            # ``sig`` keeps leading ! # @ (priority/project/date sigils)
            # while dropping surrounding punctuation; ``tl`` is the fully
            # stripped form for bare-word matching.
            sig = tok.lower().strip(".,;:"),
            tl = sig.rstrip("!?")
            if not tl:
                continue
            # Todoist priority sigils: '!2' and 'p2' both work.
            if sig in ("!1", "!2", "!3", "!4", "p1", "p2", "p3", "p4") \
                    or tl in ("!1", "!2", "!3", "!4", "p1", "p2", "p3",
                              "p4"):
                src = tl if tl.startswith(("!", "p")) else sig
                prio = int(src[1])
                continue
            if sig.startswith("#") and len(sig) > 1:
                project = sig[1:].strip(".,;:!?")
                if project:
                    continue
            has_at = sig.startswith("@"),
            candidate = (sig[1:] if has_at else tl).rstrip("!?")
            if has_at and not candidate:
                continue  # bare '@' — drop it, don't pollute the title
            # Bare due-words only for the strong date vocabulary
            # (vandaag/morgen/weekdays) — 'week'/'eow'/'15-12' need '@'.
            bare_due = (not has_at) and candidate in (
                set(_DUE_WORDS) | set(_DUE_WEEKDAYS))
            parsed_due = _parse_due(candidate) if (has_at or bare_due) \
                else None
            if parsed_due:
                due = parsed_due
                continue
            time_like = re.match(
                r"^\d{1,2}[:.h]\d{2}$|^\d{1,2}u\d{2}$|^\d{1,2}(am|pm)$",
                candidate)
            parsed_time = _coerce_time(candidate) if (
                has_at or time_like) else None
            if parsed_time:
                due_time = parsed_time
                continue
            parts.append(tok)
        if phrase_due and due is None:
            due = phrase_due
        return " ".join(parts).strip(), due, prio, project, due_time, recur

    def add_task(raw):
        title, due, prio, project, due_time, recur = parse_quick(raw)
        if not title:
            return
        task = {
            "id": datetime.now().strftime("%H%M%S%f"),
            "title": title, "due": due, "priority": prio,
            "project": project, "done": False,
            "created": datetime.now().isoformat()}
        if due_time:
            task["time"] = due_time
        if recur:
            task["recur"] = recur
        tasks.append(task)
        persist_tasks()
        render()

    def toggle_task(task):
        task["done"] = not task.get("done", False)
        now_iso = datetime.now().isoformat()
        if task["done"]:
            task["completed"] = now_iso
            # Todoist recurrence: completing spawns the next occurrence.
            if task.get("recur") and task.get("due"):
                nxt = _advance_due(task["due"], task["recur"])
                # Guard: uncheck→recheck must not spawn a second
                # follow-up for the same completed instance.
                already = any(t.get("spawned_from") == task.get("id")
                              for t in tasks)
                if nxt and not already:
                    follow = dict(task)
                    follow["id"] = (datetime.now().strftime("%H%M%S%f")
                                    + "r")
                    follow["spawned_from"] = task.get("id")
                    follow["due"] = nxt
                    follow["done"] = False
                    follow["created"] = now_iso
                    follow.pop("completed", None)
                    tasks.append(follow)
        else:
            task.pop("completed", None)
        persist_tasks()
        render()

    def remove_task(task):
        tasks.remove(task)
        persist_tasks()
        render()

    _PRIO_COLORS = {1: "#FF6B6B", 2: "#FFB84D", 3: "#5AA9FF", 4: MUTED}
    _PRIO_LABELS = {1: "P1", 2: "P2", 3: "P3", 4: "P4"}

    def _due_label(task):
        """'vandaag · 14:30' / 'vr · 9 dec' — date hint + optional time."""
        parts = []
        due = task.get("due") if isinstance(task, dict) else task
        if due:
            try:
                d = date.fromisoformat(due)
            except Exception:
                parts.append(str(due))
            else:
                delta = (d - date.today()).days
                if delta == 0:
                    parts.append("vandaag")
                elif delta == 1:
                    parts.append("morgen")
                elif delta == -1:
                    parts.append("gisteren")
                elif delta < 0:
                    parts.append(f"-{abs(delta)}d")
                else:
                    parts.append(d.strftime("%d %b"))
        if isinstance(task, dict) and task.get("time"):
            parts.append(str(task["time"]))
        return " · ".join(parts)

    def _task_filter():
        """Todoist-style filter query -> structured filter.

        Terms: p1..p4 · vandaag/overdue/nodate/week/maand ·
        gedaan/open · #project · free text (AND-ed)."""
        f = {"text": [], "prio": set(), "due": None,
             "project": None, "done": None}
        today = date.today()
        for tok in (state.get("task_filter", "") or "").lower().split():
            if not tok:
                continue
            if tok in ("p1", "p2", "p3", "p4"):
                f["prio"].add(int(tok[1]))
            elif tok in ("vandaag", "today"):
                f["due"] = "today"
            elif tok in ("overdue", "verlopen", "laat", "achterstallig"):
                f["due"] = "overdue"
            elif tok in ("nodate", "inbox", "zonder"):
                f["due"] = "none"
            elif tok in ("week", "7d", "deze"):
                f["due"] = "week"
            elif tok in ("maand", "30d"):
                f["due"] = "month"
            elif tok in ("gedaan", "done", "klaar", "voltooid"):
                f["done"] = True
            elif tok in ("open", "todo", "doen", "openstaand"):
                f["done"] = False
            elif tok.startswith("#") and len(tok) > 1:
                f["project"] = tok[1:]
            else:
                f["text"].append(tok)
        return f

    def _task_visible(t, f=None):
        """Structured filter match (AND over all terms)."""
        f = f if f is not None else _task_filter()
        if f["prio"] and t.get("priority", 4) not in f["prio"]:
            return False
        if f["project"] and t.get("project") != f["project"]:
            return False
        title = str(t.get("title", "")).lower()
        for term in f["text"]:
            if term not in title:
                return False
        due = t.get("due"),
        today = date.today()
        today_iso = today.isoformat()
        kind = f["due"]
        if kind == "today" and due != today_iso:
            return False
        if kind == "overdue" and not (due and due < today_iso):
            return False
        if kind == "none" and due:
            return False
        if kind in ("week", "month"):
            try:
                d = date.fromisoformat(due) if due else None
            except Exception:
                d = None
            horizon = 7 if kind == "week" else 31
            if d is None or not (today <= d <=
                                 today + timedelta(days=horizon)):
                return False
        return True

    def _date_group_label(iso):
        try:
            d = date.fromisoformat(iso)
        except Exception:
            return iso
        return f"{DAYS_NL[d.weekday()]} {d.day} {MONTHS_NL[d.month][:3]}".upper()

    def _task_groups():
        """Todoist-style sections: overdue / today / per-date upcoming /
        inbox / done — behind the structured filter query."""
        f = _task_filter()
        # Project chip is an extra AND-filter on top of the query.
        if state.get("task_project") and not f["project"]:
            f["project"] = state["task_project"]
        today = date.today().isoformat()
        visible = [t for t in tasks if _task_visible(t, f)]
        undone = [t for t in visible if not t.get("done")]
        done = [t for t in visible if t.get("done")]
        # 'gedaan' filter → only the done pool; 'open' → only undone;
        # no flag → both (Todoist inbox+today behavior).
        if f["done"] is True:
            undone = []
        elif f["done"] is False:
            done = []
        overdue = sorted((t for t in undone
                          if t.get("due") and t["due"] < today),
                         key=lambda t: (t["due"], -t.get("priority", 4)))
        todays = sorted((t for t in undone if t.get("due") == today),
                        key=lambda t: -t.get("priority", 4))
        upcoming_map = {}
        for t in undone:
            if t.get("due") and t["due"] > today:
                upcoming_map.setdefault(t["due"], []).append(t)
        inbox = sorted((t for t in undone if not t.get("due")),
                       key=lambda t: -t.get("priority", 4))
        done.sort(key=lambda t: t.get("completed", ""), reverse=True)
        groups = [("OVERDALLEN", overdue), ("VANDAAG", todays)]
        for due_iso in sorted(upcoming_map):
            groups.append((_date_group_label(due_iso),
                           sorted(upcoming_map[due_iso],
                                  key=lambda t: -t.get("priority", 4))))
        groups += [("INBOX", inbox), ("VOLTOOID", done)]
        return groups

    def _task_row(parent, task, dim=False):
        done = bool(task.get("done"))
        prio = task.get("priority", 4)
        # Card-style row (Todoist list item): subtle panel, priority accent
        # bar on the left edge — done tasks lose the accent to muted.
        card = ctk.CTkFrame(parent, fg_color=PANEL, corner_radius=10,
                            border_width=1, border_color=BORDER)
        card.pack(fill="x", pady=3)
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="both", expand=True, padx=10, pady=7)
        accent = ctk.CTkFrame(row, width=3, corner_radius=2,
                              fg_color=MUTED if done
                              else _PRIO_COLORS.get(prio, BORDER))
        accent.pack(side="left", fill="y", padx=(0, 9))
        # Checkbox — border carries the priority color like Todoist's flag.
        box_color = SUCCESS if done else "transparent"
        chk_border = SUCCESS if done else _PRIO_COLORS.get(prio, BORDER)
        chk = ctk.CTkButton(
            row, text="✓" if done else "", width=24, height=24,
            corner_radius=12, fg_color=box_color,
            hover_color=PANEL_HOVER, border_width=2,
            border_color=chk_border,
            text_color=BG_DEEPEST if done else "transparent",
            font=font("small", "bold"),
            command=lambda t=task: toggle_task(t))
        chk.pack(side="left", padx=(0, 8))
        ctk.CTkLabel(row, text=_PRIO_LABELS.get(prio, "P4"),
                     font=font("micro", "bold", mono=True),
                     text_color=_PRIO_COLORS.get(prio, MUTED),
                     width=26).pack(side="left")
        # Title column: title + optional note line (Todoist description).
        col = ctk.CTkFrame(row, fg_color="transparent")
        col.pack(side="left", fill="x", expand=True)
        title_color = MUTED if done else TEXT
        title_text = ("✓ " if done else "")
        if task.get("recur"):
            title_text += "↻ "
        title_text += task["title"]
        ctk.CTkLabel(col, text=title_text, font=font("small"),
                     text_color=title_color, anchor="w",
                     wraplength=360, justify="left").pack(anchor="w")
        if task.get("notes"):
            ctk.CTkLabel(col, text=task["notes"], font=font("micro"),
                         text_color=MUTED, anchor="w",
                         wraplength=360, justify="left").pack(anchor="w"),
        meta = ctk.CTkFrame(row, fg_color="transparent")
        meta.pack(side="right", padx=(8, 0))
        if task.get("project"):
            ctk.CTkLabel(meta, text="#" + task["project"],
                         font=font("micro"), text_color=ACCENT,
                         anchor="e").pack(side="left", padx=(0, 6))
        due = _due_label(task)
        if due:
            overdue = bool(task.get("due") and task["due"] <
                           date.today().isoformat() and not done)
            ctk.CTkLabel(meta, text=due, font=font("micro"),
                         text_color=DANGER if overdue else MUTED,
                         width=70, anchor="e").pack(side="left")
        if done:
            # Undo-complete (Todoist reopen) + delete.
            ctk.CTkButton(meta, text="↩", width=26, height=22,
                          corner_radius=6, fg_color="transparent",
                          hover_color=PANEL_HOVER, text_color=MUTED,
                          font=font("micro"),
                          command=lambda t=task: toggle_task(t)
                          ).pack(side="left", padx=(2, 0))
        else:
            ctk.CTkButton(meta, text="✎", width=24, height=22,
                          corner_radius=6, fg_color="transparent",
                          hover_color=PANEL_HOVER, text_color=MUTED,
                          font=font("micro"),
                          command=lambda t=task: edit_task(t)
                          ).pack(side="left", padx=(2, 0))
        ctk.CTkButton(meta, text="✕", width=24, height=22, corner_radius=6,
                      fg_color="transparent", hover_color="#5A2A33",
                      text_color=MUTED, font=font("micro"),
                      command=lambda t=task: remove_task(t)
                      ).pack(side="left", padx=(2, 0))

    def edit_task(task):
        """Todoist-style task editor: title / due / priority / project."""
        dlg = open_dialog(w, title=tr("cal.edit_task_title"), geometry="400x420",
                          modal=True, escape_closes=True, resizable=True)
        dlg.configure(fg_color=BG)
        from ui.motion import animate_popup
        animate_popup(dlg)
        box = ctk.CTkFrame(dlg, fg_color="transparent")
        box.pack(fill="both", expand=True, padx=16, pady=16)

        ctk.CTkLabel(box, text=tr("cal.field_title"), font=font("micro", "bold", mono=True),
                     text_color=MUTED, anchor="w").pack(fill="x"),
        title_e = ctk.CTkEntry(box, height=34, corner_radius=10,
                               fg_color=PANEL, border_width=1,
                               border_color=BORDER, text_color=TEXT,
                               font=font("small"))
        title_e.insert(0, task.get("title", ""))
        title_e.pack(fill="x", pady=(2, 10))

        ctk.CTkLabel(box, text=tr("cal.field_due"),
                     font=font("micro", "bold", mono=True),
                     text_color=MUTED, anchor="w").pack(fill="x"),
        due_e = ctk.CTkEntry(box, height=34, corner_radius=10,
                             fg_color=PANEL, border_width=1,
                             border_color=BORDER, text_color=TEXT,
                             font=font("small"))
        due_e.insert(0, task.get("due") or "")
        due_e.pack(fill="x", pady=(2, 10))

        row = ctk.CTkFrame(box, fg_color="transparent")
        row.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(row, text=tr("cal.field_time"), font=font("micro", "bold", mono=True),
                     text_color=MUTED).pack(side="left"),
        time_e = ctk.CTkEntry(row, width=90, height=30, corner_radius=8,
                              fg_color=PANEL, border_width=1,
                              border_color=BORDER, text_color=TEXT,
                              font=font("small"),
                              placeholder_text="14:30")
        time_e.insert(0, task.get("time") or "")
        time_e.pack(side="left", padx=(10, 16))
        ctk.CTkLabel(row, text=tr("cal.field_recur"), font=font("micro", "bold", mono=True),
                     text_color=MUTED).pack(side="left"),
        recur_labels = {"eenmalig": tr("cal.recur.once"), "daily": tr("cal.recur.daily"),
                        "weekly": tr("cal.recur.weekly"), "monthly": tr("cal.recur.monthly"),
                        "weekday:0": tr("cal.recur.mon"), "weekday:4": tr("cal.recur.fri"),
                        "every:3": tr("cal.recur.every3")}
        _rev = {v: k for k, v in recur_labels.items()}
        current_recur = task.get("recur") or "eenmalig"
        recur_var = ctk.StringVar(
            value=recur_labels.get(current_recur, "Eenmalig"))
        ctk.CTkOptionMenu(
            row, values=list(recur_labels.values()),
            variable=recur_var, width=120, height=30,
            fg_color=PANEL, button_color=PANEL_ACTIVE,
            button_hover_color=PANEL_HOVER, text_color=TEXT,
            font=font("small")).pack(side="left", padx=(10, 0))

        row2 = ctk.CTkFrame(box, fg_color="transparent")
        row2.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(row2, text="Prioriteit", font=font("micro", "bold", mono=True),
                     text_color=MUTED).pack(side="left"),
        prio_var = ctk.StringVar(value=f"P{task.get('priority', 4)}")
        ctk.CTkOptionMenu(row2, values=["P1", "P2", "P3", "P4"],
                          variable=prio_var, width=80, height=30,
                          fg_color=PANEL, button_color=PANEL_ACTIVE,
                          button_hover_color=PANEL_HOVER,
                          text_color=TEXT, font=font("small")
                          ).pack(side="left", padx=(10, 16))
        ctk.CTkLabel(row2, text="Project", font=font("micro", "bold", mono=True),
                     text_color=MUTED).pack(side="left"),
        proj_e = ctk.CTkEntry(row2, width=110, height=30, corner_radius=8,
                              fg_color=PANEL, border_width=1,
                              border_color=BORDER, text_color=TEXT,
                              font=font("small"))
        proj_e.insert(0, task.get("project") or "")
        proj_e.pack(side="left", padx=(10, 0))

        ctk.CTkLabel(box, text="Notitie",
                     font=font("micro", "bold", mono=True),
                     text_color=MUTED, anchor="w").pack(fill="x", pady=(0, 2))
        notes_e = ctk.CTkTextbox(box, height=56, corner_radius=10,
                                 fg_color=PANEL, border_width=1,
                                 border_color=BORDER, text_color=TEXT,
                                 font=font("small"))
        notes_e.insert("1.0", task.get("notes") or "")
        notes_e.pack(fill="x", pady=(0, 10))

        def save(_e=None):
            new_title = title_e.get().strip()
            if not new_title:
                return
            task["title"] = new_title
            task["due"] = _coerce_due(due_e.get())
            new_time = _coerce_time(time_e.get())
            if new_time:
                task["time"] = new_time
            else:
                task.pop("time", None)
            recur = _rev.get(recur_var.get(), "eenmalig")
            if recur == "eenmalig":
                task.pop("recur", None)
            else:
                task["recur"] = recur
            task["priority"] = int(prio_var.get()[1])
            proj = proj_e.get().strip().lstrip("#")
            task["project"] = proj or None
            note = notes_e.get("1.0", "end").strip()
            if note:
                task["notes"] = note
            else:
                task.pop("notes", None)
            persist_tasks()
            dlg.destroy()
            render()

        primary(box, "Opslaan", save, kind="accent", height=34,
                font=font("small", "bold")).pack(fill="x", pady=(4, 0))
        dlg.bind("<Return>", save)

    def _all_projects():
        return sorted({t["project"] for t in tasks if t.get("project")})

    _QUICK_VIEWS = [(tr("cal.view.all"), ""), (tr("cal.view.today"), "vandaag"),
                    (tr("cal.view.overdue"), "overdue"), (tr("cal.view.week"), "week"),
                    (tr("cal.view.nodate"), "nodate")]

    def _render_project_chips():
        for child in proj_bar.winfo_children():
            child.destroy()
        projects = _all_projects()
        current_filter = (state.get("task_filter") or "").strip().lower()
        active_proj = state.get("task_project")

        def chip(text, on, command):
            ctk.CTkButton(
                proj_bar, text=text, height=24, corner_radius=12,
                fg_color=PANEL_ACTIVE if on else "transparent",
                hover_color=PANEL_HOVER, border_width=1,
                border_color=ACCENT if on else BORDER,
                text_color=ACCENT if on else MUTED,
                font=font("micro"), command=command
                ).pack(side="left", padx=(0, 6), pady=2)

        def set_filter(q):
            state["task_filter"] = q
            filter_entry.delete(0, "end")
            if q:
                filter_entry.insert(0, q)
            render_tasks()

        # Quick views — Todoist's sidebar (Today / Overdue / Next 7 days).
        for label, q in _QUICK_VIEWS:
            chip(label, current_filter == q and not active_proj,
                 lambda v=q: set_filter(v))
        if projects:
            ctk.CTkLabel(proj_bar, text="·", font=font("micro"),
                         text_color=MUTED).pack(side="left", padx=(2, 6))
        for p in projects:
            count = sum(1 for t in tasks
                        if t.get("project") == p and not t.get("done"))
            chip(f"#{p} ·{count}", active_proj == p,
                 lambda v=p: (state.update(task_project=v), render_tasks()))
        # 'Alle' chip resets project selection only when it was set.
        if active_proj is not None:
            chip("✕ project", True,
                 lambda: (state.update(task_project=None), render_tasks()))

    def _clear_done():
        tasks[:] = [t for t in tasks if not t.get("done")]
        persist_tasks()
        render()

    def render_tasks():
        for child in tasks_box.winfo_children():
            child.destroy()
        _render_project_chips()
        # Stats line: open / today progress (done/total) / done total.
        today_iso = date.today().isoformat()
        open_n = sum(1 for t in tasks if not t.get("done"))
        today_all = [t for t in tasks if t.get("due") == today_iso]
        today_done = sum(1 for t in today_all if t.get("done"))
        done_n = sum(1 for t in tasks if t.get("done"))
        stats_label.configure(
            text=(f"{open_n} open · vandaag {today_done}/"
                  f"{len(today_all)} · {done_n} klaar"))
        if done_n:
            clear_done_btn.pack(side="right")
        else:
            try:
                clear_done_btn.pack_forget()
            except Exception:
                pass
        groups = _task_groups()
        total_open = sum(len(g[1]) for g in groups if g[0] != "VOLTOOID"),
        _HEAD_COLORS = {"OVERDALLEN": DANGER, "VANDAAG": ACCENT,
                        "INBOX": MUTED, "VOLTOOID": SUCCESS}
        for name, group in groups:
            if not group:
                continue
            head = ctk.CTkFrame(tasks_box, fg_color="transparent")
            head.pack(fill="x", pady=(10 if name != "OVERDALLEN" else 2, 2))
            ctk.CTkFrame(head, width=8, height=8, corner_radius=4,
                         fg_color=_HEAD_COLORS.get(name, MUTED)
                         ).pack(side="left", padx=(2, 6))
            ctk.CTkLabel(head, text=name, font=font("micro", "bold", mono=True),
                         text_color=_HEAD_COLORS.get(name, MUTED)
                         ).pack(side="left")
            # Count chip — Todoist-style section badge.
            ctk.CTkLabel(head, text=f" {len(group)} ",
                         font=font("micro", "bold", mono=True),
                         text_color=MUTED, fg_color=PANEL,
                         corner_radius=8).pack(side="left", padx=(8, 0))
            # Completed collapses to a preview; expand on demand.
            shown = group
            if name == "VOLTOOID" and not state.get("task_done_open"):
                shown = group[:3]
            for task in shown:
                _task_row(tasks_box, task)
            if name == "VOLTOOID" and len(group) > 3:
                more = (tr("cal.show_less") if state.get("task_done_open")
                        else tr("cal.show_done", count=len(group)))
                ctk.CTkButton(
                    tasks_box, text=more, height=26, corner_radius=8,
                    fg_color="transparent", hover_color=PANEL_HOVER,
                    border_width=1, border_color=BORDER,
                    text_color=MUTED, font=font("micro"),
                    command=lambda: (state.update(
                        task_done_open=not state.get("task_done_open")),
                        render_tasks())).pack(anchor="w", pady=(2, 4))
        if total_open == 0:
            if tasks:
                ctk.CTkLabel(
                    tasks_box,
                    text=tr("cal.no_open_filtered"),
                    font=font("small"), text_color=MUTED,
                    anchor="w", wraplength=420,
                    justify="left").pack(anchor="w", pady=20)
            else:
                ctk.CTkLabel(tasks_box,
                             text=tr("cal.no_tasks"),
                             font=font("small"), text_color=MUTED,
                             anchor="w").pack(anchor="w", pady=20)

    def publish_created(entry):
        contract.publish(
            CalendarEvents.EVENT_CREATED,
            data={"date": entry["date"], "title": entry["title"], "created": entry["created"]},
        )
        contract.publish(
            SystemEvents.NOTIFICATION_DISPATCH,
            data={
                "title": tr("cal.ev_added"),
                "message": f"{entry['title']} op {entry['date']}",
                "source_app": "Calendar",
                "priority": "normal",
                "category": "calendar",
            },
        )

    def add(day):
        stamp = f"{state['year']}-{state['month']:02d}-{day:02d}"
        dialog = ctk.CTkInputDialog(text=tr("cal.new_event_text", stamp=stamp), title=tr("cal.new_event_title"))
        from core import text_limits
        text_limits.guard_paste(dialog.entry, "title"),
        text = dialog.get_input()
        if text:
            entry = {"date": stamp, "title": text, "created": datetime.now().isoformat()}
            events.append(entry)
            persist()
            render()
            publish_created(entry)

    def day_events(day):
        stamp = f"{state['year']}-{state['month']:02d}-{day:02d}"
        return [e for e in events if e.get("date") == stamp]

    def day_tasks(day):
        stamp = f"{state['year']}-{state['month']:02d}-{day:02d}"
        return [t for t in tasks if t.get("due") == stamp]

    def manage_day(day):
        """Click on a day: add when empty, otherwise offer edit/delete."""
        stamp = f"{state['year']}-{state['month']:02d}-{day:02d}"
        todays = day_events(day)
        if not todays:
            add(day)
            return
        dialog = open_dialog(w, title=f"Afspraken — {stamp}",
                             geometry="440x340", modal=False,
                             escape_closes=True, resizable=True)
        dialog.configure(fg_color=BG)
        from ui.motion import animate_popup; animate_popup(dialog)
        frame = ctk.CTkScrollableFrame(dialog, fg_color="transparent")
        frame.pack(fill="both", expand=True, padx=14, pady=14)
        ctk.CTkLabel(dialog, text=f"{stamp} — {len(todays)} afspraak(pen)",
                     font=font("heading", "bold"), text_color=TEXT).pack(anchor="w", padx=14, pady=(0, 6))

        def refresh():
            for child in frame.winfo_children():
                child.destroy()
            for event in [e for e in events if e.get("date") == stamp]:
                row = ctk.CTkFrame(frame, fg_color=PANEL, corner_radius=10,
                                   border_width=1, border_color=BORDER)
                row.pack(fill="x", pady=3)
                ctk.CTkLabel(row, text=event["title"], anchor="w",
                             font=font("small"), text_color=TEXT).pack(side="left", fill="x", expand=True, padx=10, pady=8)
                primary(row, "WIJZIG", lambda ev=event: edit_event(ev, refresh),
                        width=80, height=30, font=font("micro", "bold", mono=True)).pack(side="right", padx=4, pady=6)
                primary(row, "VERWIJDER", lambda ev=event: remove_event(ev, refresh),
                        kind="danger", width=96, height=30, font=font("micro", "bold", mono=True)).pack(side="right", padx=4, pady=6)
            # Due tasks for this day — checkbox toggles completion inline.
            day_ts = [t for t in tasks if t.get("due") == stamp]
            for task in day_ts:
                trow = ctk.CTkFrame(frame, fg_color="transparent")
                trow.pack(fill="x", pady=2)
                tdone = bool(task.get("done"))
                primary(trow, "✓" if tdone else "○",
                        lambda t=task: (toggle_task(t), refresh()),
                        width=34, height=30, fg_color="transparent",
                        hover_color=PANEL_HOVER, border_width=1,
                        border_color=SUCCESS if tdone else BORDER,
                        text_color=SUCCESS if tdone else MUTED,
                        font=font("small", "bold")).pack(side="left", padx=4)
                ctk.CTkLabel(trow, text=task["title"], anchor="w",
                             font=font("small"),
                             text_color=MUTED if tdone else TEXT).pack(
                    side="left", fill="x", expand=True, padx=6)
                primary(trow, "TAK VERWIJDER",
                        lambda t=task: (remove_task(t), refresh()),
                        kind="danger", width=110, height=28,
                        font=font("micro", "bold", mono=True)).pack(
                    side="right", padx=4)
            primary(frame, "+  Afspraak toevoegen", lambda: (dialog.destroy(), add(day)),
                    kind="accent", height=34, font=font("small", "bold")).pack(fill="x", pady=(8, 0))

        def edit_event(event, done):
            prompt = ctk.CTkInputDialog(text=f"Nieuwe titel voor '{event['title']}'", title="Afspraak wijzigen")
            from core import text_limits
            text_limits.guard_paste(prompt.entry, "title"),
            new_title = prompt.get_input()
            if new_title:
                event["title"] = new_title.strip()
                persist()
                render()
                done()

        def remove_event(event, done):
            events.remove(event)
            persist()
            render()
            done()
            if not [e for e in events if e.get("date") == stamp]:
                dialog.destroy()

        refresh()

    def render():
        # View switch: calendar grid vs todo list.
        if state["view"] == "tasks":
            try:
                grid.pack_forget()
            except Exception:
                pass
            tasks_view.pack(fill="both", expand=True, padx=16,
                            pady=(0, 16))
            render_tasks()
            return
        try:
            tasks_view.pack_forget()
        except Exception:
            pass
        grid.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        for x in grid.winfo_children():
            x.destroy()
        label.configure(text=f"{MONTHS_NL[state['month']]} {state['year']}")
        for i, name in enumerate(DAYS_NL):
            ctk.CTkLabel(grid, text=name.upper(), font=font("micro", "bold", mono=True),
                         text_color=MUTED).grid(row=0, column=i, pady=6)
        today = date.today()
        for row, week in enumerate(_month_matrix(state["year"], state["month"]), 1):
            for col, day in enumerate(week):
                if day:
                    titles = ([e["title"] for e in day_events(day)]
                              + [("✓ " if t.get("done") else "• ")
                                 + t["title"] for t in day_tasks(day)])
                    is_today = (day == today.day and state["month"] == today.month
                                and state["year"] == today.year)
                    btn = ctk.CTkButton(
                        grid,
                        text=f"{day}\n" + "\n".join(titles[:2]),
                        anchor="nw",
                        height=72,
                        corner_radius=10,
                        fg_color=PANEL_ACTIVE if is_today else PANEL,
                        hover_color=PANEL_HOVER,
                        border_width=1,
                        border_color=ACCENT if is_today else BORDER,
                        text_color=TEXT,
                        font=font("small"),
                        command=lambda d=day: manage_day(d),
                    )
                    btn.grid(row=row, column=col, sticky="nsew", padx=3, pady=3)
        for i in range(7):
            grid.grid_columnconfigure(i, weight=1)

    def change(delta):
        state['month'] += delta
        if state['month'] == 0:
            state.update(month=12, year=state['year'] - 1)
        if state['month'] == 13:
            state.update(month=1, year=state['year'] + 1)
        render()

    nav = ctk.CTkFrame(header, fg_color="transparent")
    nav.pack(side="right", padx=12)
    primary(nav, "‹", lambda: change(-1), width=40, height=34,
            font=font("body", "bold"), fg_color="transparent",
            hover_color=PANEL_HOVER, text_color=MUTED).pack(side="left", padx=2)
    primary(nav, "›", lambda: change(1), width=40, height=34,
            font=font("body", "bold"), fg_color="transparent",
            hover_color=PANEL_HOVER, text_color=MUTED).pack(side="left", padx=2)
    primary(nav, "Vandaag", lambda: state.update(
        year=date.today().year, month=date.today().month) or render(),
        width=76, height=34, fg_color="transparent", hover_color=PANEL_HOVER,
        border_width=1, border_color=BORDER, text_color=TEXT,
        font=font("small", "bold")).pack(side="left", padx=(6, 2))
    # Tutorial targets (Phase 9) — registration only, no behavior change.
    try:
        from ui.tutorials.widget_targets import tag as _ttag
        _ttag(header, "calendar.header", app_id="Calendar",
              role="calendar-header")
        _ttag(nav, "calendar.nav", app_id="Calendar",
              role="calendar-nav")
        _ttag(grid, "calendar.grid", app_id="Calendar",
              role="calendar-grid")
    except Exception:
        pass
    render()
    return w
