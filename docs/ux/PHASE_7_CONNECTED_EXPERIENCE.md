# Phase 7 — Connected Experience

Date: 2026-11-27 · Verdict: PASSED WITH LIMITATIONS

## Scope inspected

- `ui/auth_gate.py` (user-built, verified): centralized sign-in gate —
  `install_gate` overlay, `request_login` → canonical "My Account",
  `consume_pending` return-to-app via registry-validated destination
  (allowlist = registered app names only; no URLs/injection). Thread-
  safe, Tk-free validation core. Well-designed; no changes needed.
- `core/app_registry.py`: `requires_authentication` flag added by user
  on 6 connected apps (Notifications, Share, Invitations, Chat,
  Workspaces) — compatible with registry contract.
- `backend/app/main.py` + `static/workspaces.html`: `/login` page +
  token persistence (localStorage+sessionStorage) + 401→login redirect.
- `ui/chat_window.py`: auth gate + **MarwanAI @mention** feature
  (ask/cancel/badge/status, `core/connected/chat_ai.py`, ai_response/
  ai_model flags end-to-end, backend tests). Preserved untouched.
- `core/connected/auth.py`: sign-in listeners (`add_listener`/
  `_notify`) — GUI-safe auth-state propagation.

## Finding: parallel "connected" palette

Connected windows use a consistent-but-off-token navy family:
`#234668`×41, `#0D1724`×36, `#0B131E`×14, `#111E2E`×13, `#1B2E46`×13,
`#16283C`×8, plus status variants (`#FF9B9B`, `#3A1D22`, `#4A2430`,
`#3D242C`, `#4A3A20`, `#1A1410`, `#1E3A2A`, `#0A1420`, `#58D6E8`×4).
Internally consistent per window but visually divergent from
`ui/design.py` tokens — the largest remaining design-system gap.

**Decision**: deferred to a dedicated palette-unification pass —
values are *near*-tokens (not exact), so blind substitution would
shift colors without visual verification. Documented, not skipped.

## Preserved

Auth flows (Argon2id/JWT/refresh — untouched), share/workspace/chat
API contracts, gate return-destination security, user's AI-mention
feature, all locale keys.

## Remaining

- Palette unification for ui/{account,share,chat,workspaces,
  invitations,notifications}_window + owner_* console files.
- Backend `/login` page visual pass (static HTML, out of CTk scope).
