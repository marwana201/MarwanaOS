# MS-06d.1 — P3b Implementation: Second-Instance Channel UX

## Approved scope (confirmed)

From `MS06C4_SINGLE_INSTANCE_UX_PROPOSAL.md` + MS06C5 backlog P3b:
improve the second-launch message so it (a) says MarwanaOS is already
running, (b) identifies the active distribution channel **only when
reliably known**, (c) tells the user what to do, (d) exposes no internal
identifiers or paths. Global mutex and mutual exclusion unchanged.

## Implementation

### `.channel` marker — `core/distribution_channel.py`

- `CHANNEL_MARKER_NAME = ".channel"` at the data root.
- `write_channel_marker(channel=None)` — called by the **primary**
  instance in `main()` AFTER the mutex is acquired, so only the running
  instance's channel is recorded. Auto-detects via
  `detect_distribution_channel()`; writes through
  `storage.atomic_write`; failures are swallowed (advisory only).
- `read_channel_marker()` — returns `"github"|"store"|"unknown"` or `""`;
  content is sanitized against the channel whitelist — a corrupted or
  hostile marker can never inject text into the UX.

### Second-launch flow — `main.py`

```
MarwanaOS draait al (GitHub-versie).        ← suffix only when marker known
MarwanaOS draait al (Microsoft Store-versie).

Sluit eerst het openstaande MarwanaOS-venster, of werk
verder in dat venster.

MarwanaOS kan niet tweemaal tegelijk starten — dit voorkomt
dat instellingen en gegevens door elkaar lopen.
```

- Marker `""` or `"unknown"` → **no suffix** (fail-safe: unknown
  channel is never named).
- No paths, mutex names, PIDs or version strings in the message.
- Message is Dutch, matching existing UI language.

## Trust analysis

- The marker is **advisory UX metadata only** — it is never consulted
  by `updater_permitted()`, channel detection for security decisions,
  or any authorization path. `detect_distribution_channel()` uses
  package identity / env / `channel.marker` (the MS-06b installer
  marker), NOT `.channel`.
- A stale marker (e.g. GitHub instance wrote it, then Store instance
  runs) is corrected on every primary launch — the value always
  reflects the LAST running instance, which under mutual exclusion IS
  the currently running one.
- Worst-case misuse: user sees a wrong channel suffix in a rare
  crash-between-write-and-mutex scenario — cosmetic only, no security
  or data impact.

## Mutex guarantee

`MarwanaOS_SingleInstance` acquisition order in `main()` is unchanged:
mutex first, `.channel` write second, app start third. A second launch
still exits before touching the marker — it only READS it for the
message. Mutual exclusion (N7) fully preserved.
