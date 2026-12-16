# Increment 5.5 — Provider Dialog Audit

Target: `apps/marwana_chat_parts/providers.py`
(untracked WIP, M6-6).

## Dialog found

`_ask_cloud_consent` (L223-~290): modal per-request consent
before data may reach Gemini. Shows bridge-generated consent
text (G3.6 image-upload wording), "Onthouden" remember-checkbox
(G3.5.3 standing consent, revocable in Settings), Ja/Nee buttons.
Returns `{"ok": bool}`; remember path persists standing consent.

## Current contract behavior (inspected, not modified)

- CTkToplevel + transient + grab_set inside try/except.
- No Escape binding → Escape inert; consent can only be granted
  or denied via buttons — **fail-closed by accident** (Escape
  does NOT grant consent, which is the safe direction).
- Wrapped in try/except throughout — defensive WIP style.

## Classification: PROTECTED-WIP — DEFERRED

Why unsafe: untracked active WIP; consent semantics are
security-adjacent (cloud data egress). The remember-checkbox
state must map cleanly to contract migration — needs the
feature owner's intent, not a mechanical swap.

Future safe migration: `open_dialog(modal=True,
escape_closes=True)` where Escape = deny (result["ok"]=False) —
strictly safer than today's inert Escape. Must preserve the
remember-checkbox → standing-consent persistence path.
Condition: M6-6 providers lands/commits.
