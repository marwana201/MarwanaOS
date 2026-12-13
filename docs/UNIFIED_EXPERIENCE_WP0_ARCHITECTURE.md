# MarwanaOS Unified Experience — WP-0 Architecture

**Status:** ✅ **APPROVED** by owner, 2026-12-12 (D1–D7 approved with
three additional binding conditions — see §0) · **Date:** 2026-12-12
**Design identity:** Elegant Floating Glass + Scientific Minimalism —
calm, premium, consistent; light + dark themes.
**Basis:** `docs/UNIFIED_EXPERIENCE_READINESS.md` (inventory verified
against code), Connected-13 audit (PASS WITH LIMITATIONS).

This document is decidable: every section ends in a concrete decision
request. No implementation before approval.

## 0. Binding owner conditions (approved alongside D1–D7)

These three conditions are **architectural rules**, binding on every
Unified Experience WP:

1. **One integrated experience ≠ one window.** Not all applications
   have to be pressed into a single window; dedicated workspace
   windows remain a first-class outcome.
2. **No standalone functionality may disappear** before a full,
   tested replacement exists. Standalone entry points stay until the
   integrated equivalent passes its acceptance criteria.
3. **WP-DS-01 precedes** any cosmetic or structural module integration
   — design tokens land before modules adopt them.

---

## 1. Central desktop shell — EXISTS, keep

- `main.py` MarwanaOS shell + `core/app_registry.py` remain the single
  authority for windows, app definitions and lifecycle.
- **Decision D1:** the unified experience is a *navigation + design*
  layer over the existing shell — not a new shell, not an embedded
  browser. Apps keep their current windows until a module equivalent
  is verified.

## 2. Navigation & activation contract — PARTIALLY EXISTS, extend

- **Exists:** Connected `Destination` typed navigation +
  `activate_connected` reuse/focus/pending-nav/re-authorization
  (`core/connected/navigation.py`); symmetric deep links Chat ↔
  Connected and Workspaces ↔ Connected (WP-13.3/13.5).
- **New (WP-U-1):** generalize to `activate_app(app_id, kind, target_id)`
  in `app_registry` — one contract every module implements:
  `kind` ∈ {conversation, workspace, document, session, board, …},
  `target_id` validated + re-authorized on arrival, window reuse via
  registry, pending-nav queue, graceful fallback surface when the
  destination is unavailable.
- **Decision D2:** approve the generic contract as THE cross-app
  linking standard; Connected's implementation becomes the reference.

## 3. Design system — PARTIALLY EXISTS, promote first

- **Exists:** Floating Glass palette + card/section/list-row patterns
  in `ui/connected_common.py`; shared `ui/design.py`, `ui/motion.py`.
- **New (WP-DS-01, must precede app integration):** promote Connected's
  surface widgets + tokens to `ui/design.py` level; define spacing,
  typography, elevation, theme (light/dark) tokens; shared toast/
  transient-notification plumbing (`core/connected/toast`,
  `notification_center`) exposed app-wide.
- **Decision D3:** approve WP-DS-01 as the first implementation WP;
  no app is reskinned before tokens land.

## 4. Collaboration environment — EXISTS, integrated

Connected (`ui/connected_window.py` + panes) is the canonical hub:
Overview, Conversations, Teams, Activity, Colleagues; notification
escape hatch; SSE + polling; toasts. Audit-verified.
- **Decision D4:** Connected stays the collaboration surface; it gains
  only the unified nav entry point — no duplicated inboxes, no new
  tabs (R1 growth risk documented).

## 5. Creation & productivity surfaces — dedicated windows, linked

These are volwaardige onderdelen reached from unified nav; each keeps
its own window (renderer/workspace density justifies it) and gains a
deep-link destination:

| Module | Window today | Deep-link kind | Notes |
|---|---|---|---|
| Whiteboard | `apps/whiteboard*.py` + JS canvas | `board`/`document` | Animation objects + preview bridge preserved |
| Math Studio | `apps/math_studio.py` | `document` | Animation blocks preserved |
| MarwanAI | `apps/marwanai_web/` (WebView2) | `session` | Cannot be a Tk pane — stays dedicated; Tk fallback preserved |
| File Manager, Terminal, System Monitor, Display Guard | standalone | — | Stay standalone (utility class) |

- **Decision D5:** approve dedicated-window classification for the
  four dense surfaces above; they are "volwaardig" via nav + deep
  links, not pane embedding.

## 6. Pane-able module candidates — classify at WP-U-1

Notes, Calculator, Classroom Timer/Mode, Display Guard, Lesson
Planner, Teaching Library, Task Manager, Marwana Chat — small,
self-contained tools that *may* become tabs/panes inside a unified
workspace window. Each requires an individual inventory pass
(capabilities, state, tests) before classification; nothing is moved
before its standalone entry point is verified redundant.
- **Decision D6:** approve the two-tier model (dedicated windows now,
  pane-able evaluated per-module in WP-U-1) rather than forcing all
  apps into one window.

## 7. Settings & account — centralize

- **Exists:** `ui/account_window.py` (profile/sign-in), owner console
  (`ui/owner_accounts.py`), per-app settings scattered.
- **New:** one Settings entry in unified nav aggregating account,
  Connected preferences, notification preferences, appearance
  (theme), language; per-app settings stay in-app but discoverable.
- **Decision D7:** approve central Settings surface as WP-U-3 scope;
  account/backend logic unchanged (incl. the interpreter fix `95c936c`).

## 8. Preservation guarantees (binding for all integration WPs)

- Standalone Chat / Workspaces / Notifications remain functional until
  Connected equivalents are verified superior; deep links stay
  symmetric in both directions.
- All documents, sessions, `core/connected` data, locales (en/nl
  parity), and existing tests untouched by navigation/design changes.
- No cosmetic reskin: integration = module embedding with shared
  tokens, not restyling legacy apps.
- Every integration WP must pass: relevant regression suite, locale
  parity, deep-link round-trip, and a preserve-standalone gate.

## 9. Migration order & acceptance criteria

| WP | Scope | Acceptance |
|---|---|---|
| **WP-U-0** | This document sign-off | ✅ **DONE 2026-12-12** — D1–D7 approved + §0 conditions |
| **WP-U-1** | `activate_app` contract + per-module inventory of pane-able candidates | Contract implemented + tested; classification table ratified |
| **WP-DS-01** | Design-system foundation (tokens, surfaces, toasts) | Tokens live in `ui/design.py`; Connected adopts without visual regression; parity tests green |
| **WP-U-2…n** | Per-module integration (order: Whiteboard → Math Studio → MarwanAI → pane-able candidates → Settings) | Each: deep links, shared tokens, standalone preserved, regressions green |

**Stop conditions:** any WP that cannot preserve standalone access or
regresses Connected/locale/tests halts for owner review.

## 10. Explicit new-build list

Already exists (reuse, don't rebuild): shell, app_registry,
Connected window+panes, navigation/deep-link machinery, Floating Glass
palette, i18n, toast plumbing, all module windows and services.

Actually new: `activate_app` generic contract, unified launcher/nav
surface, promoted design tokens + surface widgets, central Settings
aggregator, per-module deep-link registrations, pane container (only
if WP-U-1 approves pane-able modules).
