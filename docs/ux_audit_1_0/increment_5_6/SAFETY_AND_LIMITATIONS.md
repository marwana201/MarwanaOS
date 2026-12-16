# Safety & Limitations

## Safety measures taken

- Pre-launch `tasklist` check: no MarwanaOS.exe running.
- User explicitly approved GUI benchmark (fullscreen takeover
  ~15s per run ×3 + probes).
- Mutex never bypassed; each launch was the sole instance.
- Only spawned pid trees killed; no user processes touched.
- No config/layout/WIP files modified; user edits to
  calendar.py/math_render.py untouched.

## Limitations (honest)

1. **Stale exe**: measured build = 1.0.0-beta.2.1 (Dec 2),
   not current source. Numbers are a reference baseline for
   that build; current-source timing unverified until a new
   frozen build is approved+built.
2. **Warm cache only**: true cold start needs post-reboot or
   controlled cache purge — not reliably scriptable; labeled
   `warm_cache: true`.
3. **n=3**: small sample; spread 12.0–14.9s. More runs would
   tighten median but diminishing returns.
4. **First-attempt anomaly**: 3 consecutive marker timeouts
   then clean success — cause undetermined (AV/OneDrive/indexer
   interference suspected); app stayed alive, so likely
   environment, but not proven.
5. **M1–M4 unmeasured on exe**: only external milestones;
   per-phase breakdown needs future opt-in trace.
6. Marker measures "desktop ready" (event loop + mapped),
   a strong proxy for interactivity but not pixel-level
   first-visible-frame proof.
