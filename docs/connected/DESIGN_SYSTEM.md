# Design System — Connected Surfaces

Status: **Proposal.** Reuses `ui/design.py` tokens/factories; defines the
new components Connected features need. No new visual language — Connected
must look unmistakably MarwanaOS.

---

## 1. Foundation (existing, unchanged)

- Palette: layered dark navy `BG_DEEPEST #070B12` → `BG_ALT #0D1520` →
  `PANEL #111B28` → `ELEVATED #1A2735`; borders `#20303F`; text `#EAF3F8` /
  muted `#8FA9BB` / faint `#5E7386`; semantic success/warning/danger.
- Accent: configurable, default cyan-teal `#58D6E8` — use sparingly
  (active states, primary actions, links).
- Type: Segoe UI + Cascadia Mono; scale display 30 / title 20 / heading
  15 / body 13 / small 11 / micro 9.
- Widgets: `card`, `panel`, `section_label`, `icon_badge`, `empty_state`,
  `primary`/`menu_button` (primary/accent/ghost/danger), styled
  entry/scroll; `animated_hover` tweens.
- Motion: `ui/motion.py` + `animation_engine.py`, 120–300 ms, reduced-
  motion respected, all cancellable.
- i18n: `tr()` — **all new Connected UI must use locale keys** (fix the
  current partial-adoption pattern; add `connected.*` keys to
  `locales/en.json` + `nl.json`).

## 2. Connected-specific tokens (proposed additions)

```python
# presence / status
STATUS_ONLINE   = "#4CC38A"   # reuse SUCCESS
STATUS_AWAY     = "#FFB454"   # reuse WARNING
STATUS_OFFLINE  = "#5E7386"   # FAINT
STATUS_BUSY     = "#FF6B6B"   # DANGER
UNREAD_BADGE    = ACCENT       # cyan-teal, small count chip
OFFLINE_BANNER  = PANEL with WARNING left-border (reuse toast style)
```

New semantic colors: `SHARE_LINK` (info blue `#6EA8FE`-ish, desaturated to
match navy), `WORKSPACE` (neutral panel accent). Keep total palette
≤ existing +4 hues.

## 3. New components (to build in `ui/` or `ui/connected/`)

| Component | Purpose | Based on |
|-----------|---------|----------|
| `StatusDot` | presence/unread dot (8–10 px) | `icon_badge` |
| `UnreadBadge` | count chip on taskbar/start entries | new, small |
| `SyncBanner` | "Offline — changes will sync" strip | toast accent pattern |
| `ConnectionPill` | header pill: Online/Syncing/Offline | `section_label` + dot |
| `Avatar` | round user avatar w/ initials fallback | new (PIL resize) |
| `ConversationList` | chat sidebar rows (avatar, name, preview, time, unread) | `card` rows |
| `MessageBubble` | own/other bubbles, reply quote, reactions, edited mark | new |
| `Composer` | message input + attach + send | styled `CTkEntry` |
| `InviteCard` | accept/decline card (notification deep link target) | `card` + actions |
| `ShareSheet` | share-target picker (accounts/workspaces/link options) | modal `CTkToplevel` |
| `PermissionMatrix` | rights checkboxes per role (owner console + share) | grid of checkboxes |
| `MemberRow` | workspace member row (avatar, role dropdown, remove) | `card` row |
| `AuditTable` | filterable audit rows + export button | `CTkScrollableFrame` + `CTkTextbox` pattern from owner console |
| `EmptyStateConnect` | "Sign in to MarwanaOS" prompts per feature | `empty_state` |

All components: keyboard-navigable, DPI-aware (existing
`display_geometry` patterns), respect `motion.enabled`, honor
`notifications.*` prefs where relevant.

## 4. Surface-specific direction

- **Owner Console 2.0:** densest, most "professional admin tool" —
  tables, filters, status pills, minimal decoration. Reuse existing
  tab structure; add left-nav sections if tabs overflow.
- **Chat:** slightly warmer — bubbles, avatars, presence dots — but same
  palette/type; no gradients/glow.
- **Collaboration/Workspaces:** content-forward; workspace header with
  avatar + member stack; document lists reuse Teaching Library row style.
- **Share inbox/sheet:** compact modal flows; clear rights labels
  ("Can view / Can edit / Can manage") in plain language.
- **Settings → Account section:** standard settings rows, sign-in card,
  device/session list.

## 5. UX states to design for every Connected feature

| State | Treatment |
|-------|-----------|
| Signed out | `EmptyStateConnect` + sign-in CTA; feature hidden from nav where sensible |
| Offline | `SyncBanner`; cached data marked "as of …"; mutations queued w/ badge |
| Syncing | `ConnectionPill` spinner; subtle, non-blocking |
| Permission denied | inline explanation + who to ask (workspace owner) |
| Token expired (share link) | clear expired page state, offer "request new link" |
| Error | toast (existing) + inline retry; never silent |

## 6. Accessibility & localization

- WCAG-AA contrast on navy palette (verify accent `#58D6E8` on `#0A1018`
  ≈ 8:1 — OK; muted text used only for secondary info).
- Focus rings visible; Esc closes modals; all actions keyboard-reachable.
- All strings via `tr()` keys `connected.*`; Dutch default, English
  complete — no hardcoded UI text in new code.

## 7. Assets

- Icons: continue current approach (unicode/text glyphs in badges);
  optional small SVG set for chat/share/workspace glyphs — keep stroke
  style consistent, single accent color.
- Avatars: generated initials disc (deterministic color from handle hash)
  until custom upload; never external avatar services (privacy).
