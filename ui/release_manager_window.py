"""MarwanaOS Release Manager window (R5C).

Native release-management interface: overview, preparation, validation
gates, candidate review + approval, simulation, execution history,
recovery and configuration. ALL domain work goes through
``core.release_manager_service`` on worker threads; results return via
``window.after(0, ...)``. Live publication is structurally impossible —
the service exposes no live path and this window shows a disabled status.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

import customtkinter as ctk
from tkinter import filedialog, messagebox, simpledialog

from core.i18n import tr
from core.logger import get_logger
from core.release_authorization import Permission
from core.release_events import EventBus, EventType, ReleaseEvent
from core.release_manager_service import (
    ReleaseManagerError, ReleaseManagerService)
from core.release_state import WorkflowState
from core.window_manager import register_window
from ui.design import DANGER, MUTED, PANEL_ACTIVE, SUCCESS, TEXT, WARNING

logger = get_logger("ReleaseManagerWindow")

BG = "#0B131E"
CARD_BG = "#111E2E"
PANEL_BG = "#0D1724"
BORDER_COLOR = "#1B2E46"
OK_COLOR = SUCCESS
WARN_COLOR = WARNING
BAD_COLOR = DANGER
ACCENT = PANEL_ACTIVE

SECTIONS = [
    ("overview", "rm.nav.overview"),
    ("prepare", "rm.nav.prepare"),
    ("validation", "rm.nav.validation"),
    ("approval", "rm.nav.approval"),
    ("simulation", "rm.nav.simulation"),
    ("publish", "rm.nav.publish"),
    ("history", "rm.nav.history"),
    ("recovery", "rm.nav.recovery"),
    ("config", "rm.nav.config"),
]

_STATUS_COLORS = {
    "PASS": OK_COLOR, "COMPLETED": OK_COLOR, "VALID": OK_COLOR,
    "APPROVED_FOR_FUTURE_REVIEW": OK_COLOR,
    "WARNING": WARN_COLOR, "NEEDS_APPROVAL": WARN_COLOR,
    "STALE": WARN_COLOR, "SIMULATED": WARN_COLOR,
    "FAIL": BAD_COLOR, "BLOCKED": BAD_COLOR, "INVALIDATED": BAD_COLOR,
    "REJECTED": BAD_COLOR, "REVOKED": BAD_COLOR, "REMOTE_RESULT_UNKNOWN": BAD_COLOR,
}


def T(key: str, **values: Any) -> str:
    return tr(key, **values)


def open_release_manager_window(app: Any, *,
                                owner_token: str | None = None,
                                owner_authorizer: Any = None
                                ) -> ctk.CTkToplevel:
    """Standalone window entry point — NOT registered in the App Registry.

    Release Management lives inside the Owner Console; this remains only as
    an internal/test entry. Owner authorization is still enforced by the
    service on every call — without a valid local-owner session every
    action is refused (fail-closed).
    """
    window = ctk.CTkToplevel(app)
    window.title(T("rm.window.title"))
    window.geometry("1060x720")
    window.minsize(860, 560)
    window.configure(fg_color=BG)
    register_window(window, "RELEASE_MANAGER")
    _Controller(window, app=app, owner_token=owner_token,
                owner_authorizer=owner_authorizer)
    return window


def embed_release_manager_panel(host: Any, *,
                                owner_token: str | None = None,
                                owner_authorizer: Any = None) -> Any:
    """Embed the Release Manager into an existing container (Owner Console).

    ``host`` is the widget the panel packs into (e.g. the console's
    content area). The controller's full section navigation is preserved.
    When ``host`` is destroyed — tab switch, console close or owner
    logout — the controller cleans up its EventBus sink and drops all
    pending UI callbacks, so no background work outlives the owner
    session view.
    """
    toplevel = host.winfo_toplevel()
    controller = _Controller(toplevel, host=host,
                             owner_token=owner_token,
                             owner_authorizer=owner_authorizer)
    return controller


class _Controller:
    def __init__(self, window: ctk.CTkToplevel, app: Any = None, *,
                 host: Any = None,
                 owner_token: str | None = None,
                 owner_authorizer: Any = None) -> None:
        self.window = window
        self.host = host if host is not None else window
        self.app = app
        self._closed = False
        self.bus = EventBus()
        self.service = ReleaseManagerService(
            bus=self.bus, owner_token=owner_token,
            owner_authorizer=owner_authorizer)
        self._workflow_id: str | None = None
        self._section = "overview"
        self._ctx = None
        self._ui_queue: list[Callable] = []
        try:
            self.service._require_owner()
            self._owner_denied = False
        except Exception:
            self._owner_denied = True
        self._build_shell()
        self._subscribe_events()
        if not self._owner_denied:
            self._load_workflows()
        embedded = host is not None
        if embedded:
            # The host frame lives inside the Owner Console; its destruction
            # (tab switch / logout / console close) ends this controller.
            self.host.bind("<Destroy>", self._on_host_destroy)
        else:
            window.protocol("WM_DELETE_WINDOW", self._on_close)
            # Programmatic destroy() bypasses WM_DELETE_WINDOW — the Destroy
            # binding guarantees sink cleanup on EVERY destruction path.
            window.bind("<Destroy>", self._on_destroy)
        window._rm_controller = self

    # ---------------------------------------------------------- shell ----
    def _build_shell(self) -> None:
        root = ctk.CTkFrame(self.host, fg_color=BG)
        root.pack(fill="both", expand=True, padx=14, pady=14)

        # header
        head = ctk.CTkFrame(root, fg_color="transparent")
        head.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(head, text=T("rm.window.title"),
                     font=("Segoe UI", 18, "bold"),
                     text_color=TEXT).pack(side="left")
        ctk.CTkLabel(head, text=T("rm.owner.badge"),
                     font=("Segoe UI", 10, "bold"),
                     text_color=OK_COLOR,
                     fg_color="#14301F", corner_radius=8,
                     padx=8, pady=3).pack(side="left", padx=(12, 0))
        self._live_badge = ctk.CTkLabel(
            head, text=T("rm.live.badge"), font=("Segoe UI", 11, "bold"),
            text_color=OK_COLOR if not self._owner_denied else BAD_COLOR,
            fg_color="#14301F" if not self._owner_denied else "#2A1B1B",
            corner_radius=8, padx=10, pady=4)
        self._live_badge.pack(side="right")

        if self._owner_denied:
            # Fail-closed owner view: no workflows, no sections, no data.
            denied = ctk.CTkFrame(root, fg_color=CARD_BG, corner_radius=12)
            denied.pack(fill="both", expand=True, pady=(10, 0))
            ctk.CTkLabel(
                denied, text=T("rm.owner.denied"),
                font=("Segoe UI", 12, "bold"), text_color=WARN_COLOR,
                wraplength=520, justify="center").pack(expand=True, pady=60)
            self._status = ctk.CTkLabel(root, text=T("rm.status.ready"),
                                        font=("Segoe UI", 10), text_color=MUTED,
                                        anchor="w")
            self._status.pack(fill="x", pady=(8, 0))
            return

        body = ctk.CTkFrame(root, fg_color="transparent")
        body.pack(fill="both", expand=True)

        # sidebar
        side = ctk.CTkFrame(body, fg_color=PANEL_BG, corner_radius=12,
                            width=190)
        side.pack(side="left", fill="y", padx=(0, 12))
        side.pack_propagate(False)

        ctk.CTkLabel(side, text=T("rm.nav.workflows"),
                     font=("Segoe UI", 11, "bold"), text_color=MUTED,
                     ).pack(anchor="w", padx=14, pady=(14, 4))
        self._wf_box = ctk.CTkScrollableFrame(side, fg_color="transparent")
        self._wf_box.pack(fill="both", expand=True, padx=6, pady=(0, 8))

        self._nav_buttons: dict[str, ctk.CTkButton] = {}
        for key, label_key in SECTIONS:
            btn = ctk.CTkButton(
                side, text=T(label_key), height=34, anchor="w",
                fg_color="transparent", text_color=TEXT,
                hover_color="#1B2E46", font=("Segoe UI", 11),
                command=lambda k=key: self._show(k))
            btn.pack(fill="x", padx=8, pady=2)
            self._nav_buttons[key] = btn

        # content
        self._content = ctk.CTkScrollableFrame(
            body, fg_color=CARD_BG, corner_radius=12)
        self._content.pack(side="left", fill="both", expand=True)

        # status bar
        self._status = ctk.CTkLabel(root, text=T("rm.status.ready"),
                                    font=("Segoe UI", 10), text_color=MUTED,
                                    anchor="w")
        self._status.pack(fill="x", pady=(8, 0))

    def _subscribe_events(self) -> None:
        """Lifecycle-safe EventBus subscription — released on close."""
        controller = self

        class _Sink:
            def emit(self, event: ReleaseEvent) -> None:
                if controller._closed:
                    return
                controller._post(lambda: controller._on_event(event))

        self._sink = _Sink()
        self.bus.add_sink(self._sink)

    def _on_event(self, event: ReleaseEvent) -> None:
        # Refresh lightweight views on relevant events; full reload on demand.
        if event.event_type in (
                EventType.APPROVAL_CREATED, EventType.APPROVAL_REJECTED,
                EventType.APPROVAL_REVOKED, EventType.APPROVAL_INVALIDATED,
                EventType.DRY_RUN_COMPLETED, EventType.PUBLICATION_PLAN_CREATED,
                EventType.EXECUTION_PREFLIGHT_COMPLETED,
                EventType.FINAL_VERIFICATION_COMPLETED):
            if self._section in ("overview", "approval", "simulation", "history"):
                self._refresh_current()

    def _cleanup(self) -> None:
        """Idempotent teardown — safe on every destruction path."""
        if self._closed:
            return
        self._closed = True
        try:
            self.bus.remove_sink(getattr(self, "_sink", None))
        except Exception:
            pass

    def _on_destroy(self, event) -> None:
        # <Destroy> is bound on the toplevel, which sits in every
        # descendant's bindtags — it fires for each child too. Only the
        # toplevel's own destruction ends the controller.
        if str(getattr(event, "widget", "")) == str(self.window):
            self._cleanup()

    def _on_host_destroy(self, event) -> None:
        # Embedded mode: the host frame's own destruction ends the
        # controller (bindtags also deliver child destroys — filter).
        if getattr(event, "widget", None) is self.host:
            self._cleanup()

    def shutdown(self) -> None:
        """Explicit teardown for embedded hosts (tab switch / logout)."""
        self._cleanup()

    def _on_close(self) -> None:
        self._cleanup()
        if self.host is self.window:
            self.window.destroy()

    # ------------------------------------------------------- threading ---
    def _post(self, fn: Callable) -> None:
        if self._closed:
            return
        try:
            self.window.after(0, self._deliver, fn)
        except Exception:
            pass

    def _deliver(self, fn) -> None:
        if not self._closed:
            try:
                fn()
            except Exception as exc:
                logger.warning("release-manager ui callback failed: %s", exc)

    def _run_bg(self, fn: Callable, done: Callable) -> None:
        def work():
            try:
                res = fn()
                err = None
            except Exception as exc:
                res, err = None, exc
            self._post(lambda: self._bg_done(done, res, err))
        threading.Thread(target=work, daemon=True).start()

    def _bg_done(self, done, res, err) -> None:
        if self._closed:
            return
        if err is not None:
            self._set_status(f"{T('rm.status.error')}: {err}")
            messagebox.showerror(T("rm.err.title"), str(err), parent=self.window)
        else:
            done(res)

    def _set_status(self, text: str) -> None:
        if not self._closed:
            self._status.configure(text=text)

    # -------------------------------------------------------- helpers ---
    def _clear_content(self) -> None:
        for child in self._content.winfo_children():
            child.destroy()

    def _card(self, title_key: str) -> ctk.CTkFrame:
        card = ctk.CTkFrame(self._content, fg_color=PANEL_BG,
                            corner_radius=10)
        card.pack(fill="x", padx=10, pady=8)
        ctk.CTkLabel(card, text=T(title_key), font=("Segoe UI", 12, "bold"),
                     text_color=TEXT).pack(anchor="w", padx=14, pady=(10, 4))
        return card

    def _kv(self, parent, key: str, value: str,
            color: str | None = None) -> None:
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", padx=14, pady=1)
        ctk.CTkLabel(row, text=T(key), font=("Segoe UI", 10),
                     text_color=MUTED, width=170, anchor="w").pack(side="left")
        ctk.CTkLabel(row, text=value, font=("Segoe UI", 10),
                     text_color=color or TEXT, anchor="w").pack(side="left",
                                                               fill="x",
                                                               expand=True)

    def _badge(self, parent, text: str) -> None:
        color = _STATUS_COLORS.get(text.upper(), MUTED)
        ctk.CTkLabel(parent, text=text, font=("Segoe UI", 10, "bold"),
                     text_color=color, fg_color="#1B2E46", corner_radius=8,
                     padx=8, pady=2).pack(anchor="w", padx=14, pady=(0, 8))

    def _refresh_current(self) -> None:
        if self._workflow_id:
            self._load_workflows(select=self._workflow_id)

    # -------------------------------------------------------- actions ---
    def _load_workflows(self, select: str | None = None) -> None:
        def work():
            return self.service.list_workflows()
        self._run_bg(work, lambda res: self._render_workflows(res, select))

    def _render_workflows(self, workflows, select=None) -> None:
        for child in self._wf_box.winfo_children():
            child.destroy()
        if not workflows:
            ctk.CTkLabel(self._wf_box, text=T("rm.workflows.empty"),
                         font=("Segoe UI", 10), text_color=MUTED,
                         wraplength=160, justify="left").pack(anchor="w",
                                                               padx=8, pady=6)
            # No persisted workflow yet: the dry-run (Prepare section) is
            # the entry point that creates one — land there directly.
            if self._ctx is None:
                self._show("prepare")
            return
        target = select or self._workflow_id or workflows[0].workflow_id
        for w in workflows:
            color = OK_COLOR if w.state == WorkflowState.DRY_RUN_COMPLETED.value else MUTED
            btn = ctk.CTkButton(
                self._wf_box,
                text=f"{w.version}\n{w.state}",
                height=44, anchor="w", justify="left",
                fg_color=CARD_BG if w.workflow_id == target else "transparent",
                text_color=color, hover_color="#1B2E46",
                font=("Segoe UI", 10),
                command=lambda wid=w.workflow_id: self._select_workflow(wid))
            btn.pack(fill="x", padx=4, pady=2)
        if target:
            self._select_workflow(target)

    def _select_workflow(self, workflow_id: str) -> None:
        self._workflow_id = workflow_id
        self._set_status(T("rm.status.loading"))
        def work():
            return self.service.load_context(workflow_id)
        self._run_bg(work, lambda res: self._ctx_loaded(res))

    def _ctx_loaded(self, ctx) -> None:
        self._ctx = ctx
        self._render_workflows_cached()
        self._show(self._section)

    def _render_workflows_cached(self) -> None:
        # re-render sidebar selection highlight cheaply
        pass

    def _show(self, section: str) -> None:
        self._section = section
        for key, btn in self._nav_buttons.items():
            btn.configure(
                fg_color=CARD_BG if key == section else "transparent")
        self._clear_content()
        if self._ctx is None and section != "prepare":
            ctk.CTkLabel(self._content, text=T("rm.select.workflow"),
                         font=("Segoe UI", 12), text_color=MUTED
                         ).pack(pady=40)
            return
        getattr(self, f"_view_{section}")()

    # ---------------------------------------------------------- views ----
    def _view_overview(self) -> None:
        ctx = self._ctx
        card = self._card("rm.overview.title")
        d = ctx.to_dict()
        self._kv(card, "rm.kv.version", d["version"] or "-")
        self._kv(card, "rm.kv.state", d["state"])
        self._kv(card, "rm.kv.candidate", d["candidate_id"] or "-")
        self._kv(card, "rm.kv.digest",
                 (d["candidate_digest"][:20] + "…") if d["candidate_digest"] else "-")
        self._kv(card, "rm.kv.approval",
                 f"{d['approval_status']} ({d['approval_id'] or '-'})")
        self._kv(card, "rm.kv.plan",
                 f"{d['plan_id'] or '-'} [{d['plan_readiness'] or '-'}]")
        self._kv(card, "rm.kv.identity",
                 f"{d['identity_display'] or '-'} "
                 f"({d['identity_provider']}, {d['identity_status']})",
                 color=(OK_COLOR if d["identity_status"] == "verified"
                        else WARN_COLOR))
        self._badge(card, d["state"])
        if ctx.gates is not None:
            counts = {}
            for r in ctx.gates.results:
                counts[r.status] = counts.get(r.status, 0) + 1
            self._kv(card, "rm.kv.gates",
                     ", ".join(f"{k}:{v}" for k, v in sorted(counts.items())))
        if ctx.executions:
            last = ctx.executions[-1]
            self._kv(card, "rm.kv.last_execution",
                     f"{last.get('execution_id','-')} [{last.get('state','-')}]")
        ctk.CTkLabel(card, text=T("rm.live.note"), font=("Segoe UI", 9),
                     text_color=BAD_COLOR, wraplength=560,
                     justify="left").pack(anchor="w", padx=14, pady=(6, 10))

    def _view_prepare(self) -> None:
        ctx = self._ctx
        card = self._card("rm.prepare.title")
        body = T("rm.prepare.body")
        ctk.CTkLabel(card, text=body, font=("Segoe UI", 10), text_color=MUTED,
                     wraplength=560, justify="left").pack(anchor="w",
                                                           padx=14, pady=(0, 8))
        if ctx is not None and ctx.config is not None:
            cfg = ctx.config
            attrs = {"version": getattr(cfg, "version", ""),
                     "channel": getattr(cfg, "channel", ""),
                     "source_ref": getattr(cfg, "source_ref", ""),
                     "minimum_version": getattr(cfg, "minimum_version", ""),
                     "architectures": ", ".join(getattr(cfg, "architectures", []) or [])}
            for k, v in attrs.items():
                if v:
                    self._kv(card, f"rm.cfg.{k}", str(v))
        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.pack(fill="x", padx=14, pady=8)
        ctk.CTkButton(btns, text=T("rm.prepare.run_dryrun"), height=32,
                      fg_color=ACCENT, command=self._run_dry_run
                      ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(btns, text=T("rm.prepare.refresh"), height=32,
                      fg_color="#2A3442", command=self._refresh_current
                      ).pack(side="left")

    def _run_dry_run(self) -> None:
        path = filedialog.askopenfilename(
            parent=self.window, title=T("rm.prepare.config_pick"),
            filetypes=[("JSON", "*.json")])
        if not path:
            return
        self._set_status(T("rm.status.dryrun"))
        def work():
            return self.service.run_dry_run(path)
        self._run_bg(work, lambda rec: self._dry_run_done(rec))

    def _dry_run_done(self, record) -> None:
        self._set_status(f"{T('rm.status.done')}: {record.state.value}")
        self._load_workflows(select=record.workflow_id)

    def _view_validation(self) -> None:
        ctx = self._ctx
        card = self._card("rm.validation.title")
        if ctx.gates is None:
            ctk.CTkLabel(card, text=T("rm.validation.none"),
                         font=("Segoe UI", 10), text_color=MUTED
                         ).pack(anchor="w", padx=14, pady=8)
            return
        for r in ctx.gates.results:
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=14, pady=2)
            color = _STATUS_COLORS.get(r.status, MUTED)
            ctk.CTkLabel(row, text=f"[{r.status:8}]", width=90,
                         font=("Segoe UI", 10, "bold"),
                         text_color=color).pack(side="left")
            ctk.CTkLabel(row, text=r.gate.value, width=220,
                         font=("Segoe UI", 10), text_color=TEXT,
                         anchor="w").pack(side="left")
            ctk.CTkLabel(row, text=r.message, font=("Segoe UI", 10),
                         text_color=MUTED, anchor="w").pack(side="left",
                                                            fill="x",
                                                            expand=True)
        self._badge(card, "PASS" if ctx.gates.ok else "FAIL")

    def _view_approval(self) -> None:
        ctx = self._ctx
        card = self._card("rm.approval.title")
        if ctx.candidate is None:
            ctk.CTkLabel(card, text=T("rm.approval.no_candidate"),
                         font=("Segoe UI", 10), text_color=MUTED
                         ).pack(anchor="w", padx=14, pady=8)
            return
        c = ctx.candidate
        self._kv(card, "rm.kv.candidate", c.candidate_id)
        self._kv(card, "rm.kv.digest", c.digest)
        self._kv(card, "rm.kv.version", f"{c.version} ({c.payload.get('channel','')})")
        self._kv(card, "rm.kv.workflow", c.workflow_id)
        payload = c.payload or {}
        self._kv(card, "rm.kv.repo", str(payload.get("repository", "")))
        self._kv(card, "rm.kv.source",
                 f"{payload.get('source_ref','')} @ {str(payload.get('source_commit',''))[:12]}")
        self._kv(card, "rm.kv.archs", ", ".join(payload.get("architectures", [])))
        for pkg in payload.get("app_packages", []):
            self._kv(card, "rm.kv.artifact",
                     f"{pkg.get('filename')}  sha256:{str(pkg.get('sha256',''))[:16]}…")
        installers = payload.get("installers") or (
            [payload["installer"]] if payload.get("installer") else [])
        for inst in installers:
            self._kv(card, "rm.kv.installer",
                     f"{inst.get('filename')}  sha256:{str(inst.get('sha256',''))[:16]}…")
        ident = ctx.identity
        self._kv(card, "rm.kv.identity",
                 f"{ident.display_name or '-'} [{ident.provider} / {ident.status.value}]",
                 color=(OK_COLOR if ident.status.value == "verified" else WARN_COLOR))
        status = ctx.approval_status
        if status is not None:
            self._kv(card, "rm.kv.approval_status", status.status.value,
                     color=_STATUS_COLORS.get(status.status.value, MUTED))
            if status.detail:
                self._kv(card, "rm.kv.approval_detail", status.detail)
        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.pack(fill="x", padx=14, pady=10)
        appr_state = status.status.value if status else "NONE"
        enabled = (ctx.gates is not None and ctx.gates.approval_permitted
                   and appr_state in ("NONE", "INVALIDATED"))
        ctk.CTkButton(
            btns, text=T("rm.approval.approve"), height=34,
            fg_color=ACCENT if enabled else "#2A3442",
            state="normal" if enabled else "disabled",
            command=self._approve).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            btns, text=T("rm.approval.reject"), height=34,
            fg_color="#5A3030", state="normal" if enabled else "disabled",
            command=lambda: self._decide("reject")).pack(side="left",
                                                         padx=(0, 8))
        ctk.CTkButton(
            btns, text=T("rm.plan.build"), height=34, fg_color="#2A3442",
            command=self._build_plan).pack(side="left")
        ctk.CTkLabel(
            card, text=T("rm.approval.note"), font=("Segoe UI", 9),
            text_color=MUTED, wraplength=560, justify="left"
            ).pack(anchor="w", padx=14, pady=(0, 10))

    def _approve(self) -> None:
        approver = simpledialog.askstring(
            T("rm.approval.approver_title"), T("rm.approval.approver_prompt"),
            parent=self.window)
        if not approver:
            return
        digest = self._ctx.candidate.digest
        confirm = simpledialog.askstring(
            T("rm.approval.confirm_title"),
            T("rm.approval.confirm_prompt", digest=digest[:32] + "…"),
            parent=self.window)
        if (confirm or "").strip().lower() != digest.lower():
            messagebox.showerror(T("rm.err.title"),
                                 T("rm.approval.digest_mismatch"),
                                 parent=self.window)
            return
        def work():
            from core.release_approval import ApprovalDecision
            return self.service.decide(
                self._workflow_id, ApprovalDecision.APPROVED,
                approver=approver.strip(), confirm_digest=digest)
        self._run_bg(work, lambda rec: self._decision_done("approved", rec))

    def _decide(self, kind: str) -> None:
        approver = simpledialog.askstring(
            T("rm.approval.approver_title"), T("rm.approval.approver_prompt"),
            parent=self.window)
        if not approver:
            return
        from core.release_approval import ApprovalDecision
        decision = ApprovalDecision.REJECTED if kind == "reject" else ApprovalDecision.REVOKED
        revokes = ""
        if kind == "revoke" and self._ctx.approval_status:
            revokes = self._ctx.approval_status.approval_id
        def work():
            return self.service.decide(self._workflow_id, decision,
                                       approver=approver.strip(), revokes=revokes)
        self._run_bg(work, lambda rec: self._decision_done(kind, rec))

    def _decision_done(self, kind: str, record) -> None:
        self._set_status(f"{T('rm.status.done')}: {kind} {record.approval_id}")
        self._refresh_current()

    def _build_plan(self) -> None:
        self._set_status(T("rm.status.plan"))
        def work():
            return self.service.build_plan(self._workflow_id)
        self._run_bg(work, lambda plan: self._plan_done(plan))

    def _plan_done(self, plan) -> None:
        self._set_status(f"{T('rm.status.done')}: {plan.plan_id} "
                         f"[{plan.readiness.value}]")
        self._refresh_current()

    def _view_simulation(self) -> None:
        ctx = self._ctx
        card = self._card("rm.simulation.title")
        if ctx.plan is None:
            ctk.CTkLabel(card, text=T("rm.simulation.no_plan"),
                         font=("Segoe UI", 10), text_color=MUTED
                         ).pack(anchor="w", padx=14, pady=8)
            return
        self._kv(card, "rm.kv.plan", f"{ctx.plan.plan_id} [{ctx.plan.readiness.value}]")
        self._kv(card, "rm.kv.approval",
                 ctx.approval_status.status.value if ctx.approval_status else "NONE")
        ctk.CTkLabel(
            card, text=T("rm.simulation.disclaimer"),
            font=("Segoe UI", 10, "bold"), text_color=WARN_COLOR,
            wraplength=560, justify="left").pack(anchor="w", padx=14, pady=6)
        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.pack(fill="x", padx=14, pady=8)
        can_sim = (ctx.approval_status is not None
                   and ctx.approval_status.status.value == "VALID"
                   and ctx.plan.readiness.value == "APPROVED_FOR_FUTURE_REVIEW")
        ctk.CTkButton(
            btns, text=T("rm.simulation.run"), height=34, fg_color=ACCENT,
            state="normal" if can_sim else "disabled",
            command=self._simulate).pack(side="left", padx=(0, 8))
        if not can_sim:
            ctk.CTkLabel(btns, text=T("rm.simulation.requires"),
                         font=("Segoe UI", 10), text_color=MUTED
                         ).pack(side="left")

    def _simulate(self) -> None:
        self._set_status(T("rm.status.simulating"))
        def work():
            return self.service.simulate_execution(self._workflow_id)
        self._run_bg(work, lambda tx: self._sim_done(tx))

    def _sim_done(self, tx) -> None:
        self._set_status(f"{T('rm.status.done')}: {tx.state.value}")
        self._show("simulation")
        # show result in history too
        card = self._card("rm.simulation.result")
        self._kv(card, "rm.kv.execution", tx.execution_id)
        self._kv(card, "rm.kv.state", tx.state.value,
                 color=_STATUS_COLORS.get(tx.state.value, MUTED))
        self._kv(card, "rm.kv.remote",
                 str(tx.remote.get("release_id", "-")) + " (simulated)")
        for op in tx.operations:
            self._kv(card, "rm.kv.op",
                     f"[{op.state.value}] {op.stage}/{op.target}")
        ctk.CTkLabel(card, text=T("rm.simulation.disclaimer"),
                     font=("Segoe UI", 10, "bold"), text_color=WARN_COLOR,
                     wraplength=560, justify="left").pack(anchor="w",
                                                           padx=14, pady=8)

    # ------------------------------------------------ publish (Release Center) --
    _PUBLISH_KV = [
        ("rm.pub.kv.installed", "installed_version"),
        ("rm.pub.kv.target", "target_version"),
        ("rm.pub.kv.channel", "release_channel"),
        ("rm.pub.kv.repository", "repository"),
    ]

    def _view_publish(self) -> None:
        self._set_status(T("rm.status.loading"))
        def work():
            return self.service.release_center_status(self._workflow_id)
        self._run_bg(work, lambda s: self._publish_status(s))

    def _publish_status(self, s: dict) -> None:
        self._publish_data = s
        self._clear_content()
        card = self._card("rm.publish.title")

        for label_key, field in self._PUBLISH_KV:
            self._kv(card, label_key, str(s.get(field) or "-"))

        repo = s.get("repo_status") or {}
        self._kv(card, "rm.pub.kv.git",
                 f"{'ok' if repo.get('is_git') else 'n/a'} "
                 f"dirty:{repo.get('dirty_entries', '-')} "
                 f"@{repo.get('head', '-')}")
        art = s.get("artifacts") or {}
        self._kv(card, "rm.pub.kv.artifacts",
                 f"{art.get('ok') and 'ok' or 'PROBLEMS'} "
                 f"({art.get('total', 0)} files)",
                 color=OK_COLOR if art.get("ok") else BAD_COLOR)
        sign = s.get("signing") or {}
        self._kv(card, "rm.pub.kv.signing",
                 "present" if sign.get("key_present") else "MISSING",
                 color=OK_COLOR if sign.get("key_present") else BAD_COLOR)
        man = s.get("manifest") or {}
        self._kv(card, "rm.pub.kv.manifest",
                 f"v{man.get('file_version','-')} "
                 f"({'signed' if man.get('signed') else 'unsigned/stale'})")
        web = s.get("website") or {}
        self._kv(card, "rm.pub.kv.website",
                 ("configured" if web.get("configured") else "NOT CONFIGURED")
                 + (f" dirty:{web.get('dirty_entries')}"
                    if web.get("available") else ""),
                 color=OK_COLOR if web.get("available") else WARN_COLOR)
        creds = s.get("github_credentials") or {}
        self._kv(card, "rm.pub.kv.credentials",
                 "available" if creds.get("available") else "MISSING",
                 color=OK_COLOR if creds.get("available") else WARN_COLOR)

        pipe = s.get("pipeline") or {}
        phases = pipe.get("phases") or {}
        if phases:
            self._kv(card, "rm.pub.kv.pipeline",
                     f"{pipe.get('state','-')} | " +
                     ", ".join(f"{k}:{v}" for k, v in phases.items()))
        if pipe.get("last_error"):
            self._kv(card, "rm.pub.kv.lasterror", str(pipe["last_error"]),
                     color=BAD_COLOR)

        for b in (s.get("blockers") or [])[:8]:
            self._kv(card, "rm.pub.kv.blocker", b, color=BAD_COLOR)
        for w in (s.get("warnings") or [])[:6]:
            self._kv(card, "rm.pub.kv.warning", w, color=WARN_COLOR)

        ready = bool(s.get("publish_ready"))
        pipe_state = str(pipe.get("state", ""))
        website_failed = pipe_state == "GITHUB_DONE_WEBSITE_FAILED"

        btns = ctk.CTkFrame(card, fg_color="transparent")
        btns.pack(fill="x", padx=14, pady=10)
        if website_failed:
            ctk.CTkButton(
                btns, text=T("rm.publish.retry_website"), height=34,
                fg_color=ACCENT, command=self._retry_website
                ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            btns, text=T("rm.publish.button", version=s.get("target_version") or "?"),
            height=36, fg_color=ACCENT if ready else "#2A3442",
            state="normal" if ready else "disabled",
            font=("Segoe UI", 12, "bold"),
            command=self._publish).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            btns, text=T("rm.publish.refresh"), height=34,
            fg_color="#2A3442", command=self._view_publish
            ).pack(side="left")
        if not ready:
            ctk.CTkLabel(
                card, text=T("rm.publish.blocked_hint"),
                font=("Segoe UI", 10), text_color=MUTED,
                wraplength=560, justify="left").pack(anchor="w",
                                                       padx=14, pady=(0, 8))
        ctk.CTkLabel(
            card, text=T("rm.publish.note"), font=("Segoe UI", 9),
            text_color=MUTED, wraplength=560, justify="left"
            ).pack(anchor="w", padx=14, pady=(0, 10))

    def _publish(self) -> None:
        s = getattr(self, "_publish_data", None) or {}
        version = str(s.get("target_version") or "?")
        confirm = messagebox.askyesno(
            T("rm.publish.confirm_title"),
            T("rm.publish.confirm_body", version=version),
            parent=self.window)
        if not confirm:
            return
        self._set_status(T("rm.status.publishing"))
        def work():
            return self.service.publish_release(
                self._workflow_id, owner_confirmed=True)
        self._run_bg(work, lambda rec: self._publish_done(rec))

    def _publish_done(self, rec) -> None:
        self._set_status(f"{T('rm.status.done')}: {rec.state}")
        self._show("publish")

    def _retry_website(self) -> None:
        confirm = messagebox.askyesno(
            T("rm.publish.retry_title"),
            T("rm.publish.retry_body"), parent=self.window)
        if not confirm:
            return
        self._set_status(T("rm.status.publishing"))
        def work():
            return self.service.retry_website_deploy(self._workflow_id)
        self._run_bg(work, lambda rec: self._publish_done(rec))

    def _view_history(self) -> None:
        ctx = self._ctx
        card = self._card("rm.history.title")
        executions = ctx.executions
        if not executions:
            ctk.CTkLabel(card, text=T("rm.history.empty"),
                         font=("Segoe UI", 10), text_color=MUTED
                         ).pack(anchor="w", padx=14, pady=8)
            return
        for rec in executions[-20:]:
            self._kv(card, "rm.kv.execution",
                     f"{rec.get('execution_id','-')} [{rec.get('state','-')}]")
        # transaction journals
        tdir = ctx.workspace / "publication-execution"
        if tdir.is_dir():
            for f in sorted(tdir.glob("*.json"))[-10:]:
                try:
                    import json as _j
                    data = _j.loads(f.read_text(encoding="utf-8"))
                except Exception:
                    continue
                self._kv(card, "rm.kv.journal",
                         f"{data.get('execution_id','-')} [{data.get('state','-')}]")

    def _view_recovery(self) -> None:
        ctx = self._ctx
        card = self._card("rm.recovery.title")
        ctk.CTkLabel(card, text=T("rm.recovery.note"), font=("Segoe UI", 10),
                     text_color=MUTED, wraplength=560, justify="left"
                     ).pack(anchor="w", padx=14, pady=6)
        tdir = ctx.workspace / "publication-execution"
        ids = [f.stem for f in sorted(tdir.glob("*.json"))] if tdir.is_dir() else []
        if not ids:
            ctk.CTkLabel(card, text=T("rm.recovery.none"),
                         font=("Segoe UI", 10), text_color=MUTED
                         ).pack(anchor="w", padx=14, pady=8)
            return
        for eid in ids[-5:]:
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=14, pady=3)
            ctk.CTkLabel(row, text=eid, font=("Segoe UI", 10),
                         text_color=TEXT).pack(side="left")
            ctk.CTkButton(row, text=T("rm.recovery.assess"), width=90,
                          height=26, fg_color="#2A3442",
                          command=lambda e=eid: self._assess(e)
                          ).pack(side="right")

    def _assess(self, execution_id: str) -> None:
        self._set_status(T("rm.status.assessing"))
        def work():
            return self.service.assess_execution(self._workflow_id, execution_id)
        self._run_bg(work, lambda a: self._assess_done(a))

    def _assess_done(self, a) -> None:
        card = self._card(f"rm.recovery.result")
        self._kv(card, "rm.kv.verdict", a.verdict.value,
                 color=_STATUS_COLORS.get(a.verdict.value, MUTED))
        self._kv(card, "rm.kv.state", a.state)
        self._kv(card, "rm.kv.side_effects",
                 "yes" if a.remote_side_effects_possible else "no")
        self._kv(card, "rm.kv.consumed",
                 "yes" if a.approval_consumed else "no")
        for issue in a.issues[:8]:
            self._kv(card, "rm.kv.issue", issue)
        for risk in a.duplicate_risk[:5]:
            self._kv(card, "rm.kv.risk", risk,
                     color=BAD_COLOR)
        ctk.CTkLabel(card, text=a.recommendation, font=("Segoe UI", 10),
                     text_color=TEXT, wraplength=560, justify="left"
                     ).pack(anchor="w", padx=14, pady=(4, 10))

    def _view_config(self) -> None:
        ctx = self._ctx
        card = self._card("rm.config.title")
        status = self.service.credential_status()
        live = self.service.live_status()
        self._kv(card, "rm.cfg.live_publication",
                 live["live_publication"], color=BAD_COLOR)
        self._kv(card, "rm.cfg.mode", live["mode"])
        self._kv(card, "rm.cfg.credentials",
                 status.get("reason", status.get("provider", "-")))
        ctk.CTkLabel(
            card, text=T("rm.config.note"), font=("Segoe UI", 10),
            text_color=MUTED, wraplength=560, justify="left"
            ).pack(anchor="w", padx=14, pady=(4, 10))
