# MS-06c.4 — Single-Instance UX Proposal (design only, NOT implemented)

## Current message

`messagebox.showinfo("MarwanaOS", "MarwanaOS draait al.")`
(main.py ~line 952) — tells the user it runs, not which channel, not
what to do.

## Proposed message (both locales — NL primary, EN fallback)

**NL:**
> "MarwanaOS draait al.
>
> Er is al een MarwanaOS venster open{channel_suffix}. Sluit dat
> venster eerst af, of werk verder in het reeds openstaande venster.
>
> Je kunt_marwanaos_niet tweemaal tegelijk starten — dit voorkomt
> dat instellingen en gegevens door elkaar lopen."

**EN:**
> "MarwanaOS is already running.
>
> A MarwanaOS window is already open{channel_suffix}. Close that
> window first, or continue in the already-open window.
>
> Two instances cannot run at the same time — this prevents settings
> and data from conflicting."

Where `{channel_suffix}` =
- `" (Microsoft Store-versie)"` / `" (Microsoft Store version)"` when
  channel reliably detected as store
- `" (GitHub-versie)"` / `" (GitHub version)"` when github
- `""` (empty) when unknown — NEVER guess a channel

## Channel-identification mechanism (proposal)

1. Primary instance writes `%LOCALAPPDATA%\MarwanaOS\.channel` at
   startup: `github` | `store` | `unknown` (via
   `detect_distribution_channel()`).
2. Second instance reads the marker BEFORE showing the message.
3. Fallback if marker missing/stale: omit suffix (generic message).
4. NO PID lookup, NO process enumeration, NO sensitive paths or
   internal identifiers in the message — user-facing text only.

## What the message must NOT contain

- File paths, mutex names, PIDs, package family strings.
- Technical jargon ("mutex", "channel detection failed").
- Any claim about WHICH install when detection is uncertain.

## Implementation notes (future phase)

- Write `.channel` marker early in `main()` after channel detection.
- Read marker in the second-instance branch; sanitize to
  github/store/unknown else empty.
- i18n via existing `core.i18n.tr()` pattern.
- Messagebox stays `showinfo` (informational, not error — app IS
  running, which is the desired state).
