# MS-06c.1 — StartupTask Policy (owner decision D2: opt-in)

**Decision:** autostart is OPT-IN — never enabled automatically,
clear user setting, correct on both channels, no double autostart.

## Current state

- MSIX manifest declares `windows.startupTask` with
  `Enabled="false"` (MS-04-proven manifest basis; MS-06b template).
- No Run-key/registry autostart exists in the codebase (verified by
  grep — no `winreg`/`CurrentVersion\Run` writes found).
- GitHub/Inno channel therefore has NO autostart today.

## Required design (for implementation phase — NOT built now)

| Channel | Mechanism | Opt-in flow |
|---|---|---|
| Store (MSIX) | `StartupTask` API: `StartupTask.GetAsync("MarwanaOSStartup")` → `state`, `RequestEnableAsync()` | Settings toggle → request enable; Windows may show consent; state read back and displayed |
| GitHub | HKCU `...\CurrentVersion\Run` value (per-user, no admin) OR Task Scheduler | Settings toggle → write/remove Run value pointing at installed exe |

## Rules

1. **Default OFF** on fresh install, both channels.
2. Single Settings control ("Start MarwanaOS at sign-in") writing to
   the channel-appropriate mechanism — detected via
   `distribution_channel` (github→Run key; store→StartupTask;
   unknown→disable control with explanation).
3. **No double autostart**: exactly one mechanism per install; if both
   a Store and GitHub install coexist, each manages its OWN autostart —
   owner may enable both (two entries) or the UI warns. Document choice:
   allow per-install autostart, no cross-channel suppression (they are
   separate installations).
4. Uninstall: StartupTask auto-removed by platform; Run key must be
  removed by uninstaller (Inno `[Registry]` delete or uninsneverexe —
   verify in packaging phase).
5. Disabled StartupTask state (`DisabledByUser`/`DisabledByPolicy`)
   must be surfaced honestly in Settings, not hidden.

## Blockers

- Packaged verification of StartupTask API behavior → Tier-3.
- GitHub-channel Run-key implementation does not exist yet → future
  implementation task (small, but requires owner authorization as it
  touches installer + settings UI).
